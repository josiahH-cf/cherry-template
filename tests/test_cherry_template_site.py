import html
import json
import re
import sys
import unittest
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build  # noqa: E402


class _Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.textarea = None
        self._in_textarea = False
        self.meta = {}
        self.links = []
        self.srcs = []
        self.steps = 0
        self._in_steps = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'textarea' and attrs.get('id') == 'prompt':
            self._in_textarea, self.textarea = True, ''
        if tag == 'meta' and 'name' in attrs:
            self.meta[attrs['name']] = attrs.get('content')
        if tag == 'a':
            self.links.append(attrs.get('href', ''))
        for key in ('src', 'href'):
            if tag in ('script', 'link', 'img', 'iframe') and key in attrs:
                self.srcs.append(attrs[key])
        if tag == 'ol':
            self._in_steps = True
        if tag == 'li' and self._in_steps:
            self.steps += 1

    def handle_endtag(self, tag):
        if tag == 'textarea':
            self._in_textarea = False
        if tag == 'ol':
            self._in_steps = False

    def handle_data(self, data):
        if self._in_textarea:
            self.textarea += data


def parsed(page):
    collector = _Collect()
    collector.feed(page)
    return collector


class TemplateTests(unittest.TestCase):
    def setUp(self):
        self.product, self.template = build.load()

    def test_template_has_the_espansr_required_fields(self):
        self.assertTrue(self.template['name'].strip())
        self.assertTrue(self.template['content'].strip())
        self.assertRegex(self.template['trigger'], r'^:[a-z0-9-]{2,}$')

    def test_template_has_no_unfilled_placeholders(self):
        self.assertNotIn('{{', self.template['content'])
        self.assertEqual(self.template.get('variables', []), [])

    def test_prompt_asks_for_every_section_its_contract_requires(self):
        contract = self.template['output_contract']
        for section in contract['required_sections']:
            self.assertRegex(self.template['content'], r'(?m)^' + re.escape(section) + r'$')
        for marker in contract['required_markers']:
            self.assertIn(marker['pattern'], self.template['content'])

    def test_product_keeps_the_page_short(self):
        self.assertLessEqual(len(self.product['steps']), 5)
        for step in self.product['steps']:
            self.assertLessEqual(len(step), 160)
        self.assertEqual(len(self.product['feedback_questions']), 5)
        self.assertRegex(self.product['version'], r'^\d+\.\d+\.\d+$')


class PageTests(unittest.TestCase):
    def setUp(self):
        self.product, self.template = build.load()
        self.page = build.render(self.product, self.template)
        self.doc = parsed(self.page)

    def test_render_is_deterministic(self):
        self.assertEqual(self.page, build.render(*build.load()))

    def test_committed_page_matches_a_fresh_render(self):
        self.assertEqual(build.OUT.read_text(encoding='utf-8'), self.page,
                         'run python3 build.py and commit docs/index.html')

    def test_prompt_box_holds_the_exact_template_text(self):
        self.assertEqual(self.doc.textarea, self.template['content'])

    def test_page_carries_the_version_marker_readback_looks_for(self):
        version = self.product['version']
        self.assertEqual(self.doc.meta[build.MARKER_NAME], version)
        self.assertIn(f'<meta name="{build.MARKER_NAME}" content="{version}">', self.page)
        self.assertIn(f'{self.product["name"]} {version} from Cherry Bridge', self.page)

    def test_page_loads_nothing_from_anywhere_else(self):
        self.assertEqual(self.doc.srcs, [])
        self.assertNotRegex(self.page, r'(?i)<(script|link|img|iframe)[^>]+(src|href)=')
        self.assertNotRegex(self.page, r'(?i)<form\b')
        self.assertNotIn('localStorage', self.page)
        self.assertNotIn('document.cookie', self.page)

    def test_feedback_is_a_private_email_with_version_and_five_questions(self):
        mailto = [link for link in self.doc.links if link.startswith('mailto:')]
        self.assertEqual(len(mailto), 1)
        parts = urllib.parse.urlsplit(mailto[0])
        self.assertEqual(parts.path, self.product['feedback_address'])
        query = urllib.parse.parse_qs(parts.query)
        version = self.product['version']
        self.assertEqual(query['subject'], [f'Cherry Template {version} feedback'])
        body = query['body'][0]
        self.assertTrue(body.startswith(f'Cherry Template {version}\n'))
        for question in self.product['feedback_questions']:
            self.assertIn(question, body)
        self.assertNotIn('github.com/josiahH-cf/cherry-template/issues', self.page)

    def test_page_shows_every_step_and_what_has_not_been_checked(self):
        self.assertEqual(self.doc.steps, len(self.product['steps']))
        for text in (self.product['useful_result'], self.product['checked'], self.product['not_checked']):
            self.assertIn(html.escape(text, quote=True), self.page)
        self.assertIn('Nothing to install', self.page)

    def test_check_mode_reports_drift(self):
        original = build.OUT.read_text(encoding='utf-8')
        try:
            build.OUT.write_text(original + '<!-- drift -->', encoding='utf-8')
            self.assertEqual(build.main(['--check']), 1)
        finally:
            build.OUT.write_text(original, encoding='utf-8', newline='\n')
        self.assertEqual(build.main(['--check']), 0)


class ProductFileTests(unittest.TestCase):
    def test_product_and_template_are_valid_json_files(self):
        for path in (ROOT / 'product.json', *sorted((ROOT / 'templates').glob('*.json'))):
            json.loads(path.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
