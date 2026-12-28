import contextlib
import hashlib
import html
import io
import re
import sys
import unittest
import urllib.parse
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

FIRST_PROMPT = 'dff623afd9692c58059b7efe0ffb85247893f9c9fcbbf59a35792531609f9bd7'


class _Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.textarea = None
        self._in_textarea = False
        self.meta = {}
        self.links = []
        self.srcs = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'textarea' and attrs.get('id') == 'prompt':
            self._in_textarea, self.textarea = True, ''
        if tag == 'meta':
            self.meta[attrs.get('name') or attrs.get('http-equiv')] = attrs.get('content')
        if tag == 'a':
            self.links.append(attrs.get('href', ''))
        for key in ('src', 'href'):
            if tag in ('script', 'link', 'img', 'iframe') and key in attrs:
                self.srcs.append(attrs[key])

    def handle_endtag(self, tag):
        if tag == 'textarea':
            self._in_textarea = False

    def handle_data(self, data):
        if self._in_textarea:
            self.textarea += data


def parsed(page):
    collector = _Collect()
    collector.feed(page)
    return collector


class TemplateTests(unittest.TestCase):
    def setUp(self):
        self.product, self.tasks = build.load()

    def test_every_template_is_one_of_the_five_tasks(self):
        self.assertEqual(sorted(self.product['tasks']), sorted(f'templates/{p.name}' for p in (ROOT / 'templates').iterdir()))
        self.assertEqual(len(self.tasks), 5)

    def test_templates_have_the_espansr_required_fields(self):
        for task in self.tasks:
            self.assertTrue(task['name'].strip())
            self.assertTrue(task['content'].strip())
            self.assertRegex(task['trigger'], r'^:[a-z0-9-]{2,}$')
        for key in ('name', 'trigger', 'capability_id'):
            self.assertEqual(len({task[key] for task in self.tasks}), 5)

    def test_templates_have_no_unfilled_placeholders(self):
        for task in self.tasks:
            self.assertNotIn('{{', task['content'])
            self.assertEqual(task.get('variables', []), [])

    def test_prompts_ask_for_every_section_their_contract_requires(self):
        for task in self.tasks:
            contract = task['output_contract']
            for section in contract['required_sections']:
                self.assertRegex(task['content'], r'(?m)^' + re.escape(section) + r'$')
            for marker in contract.get('required_markers', []):
                self.assertIn(marker['pattern'], task['content'])

    def test_the_first_prompt_keeps_its_tested_wording(self):
        """The prompt of version 0.1.1. Change this only after new rehearsals (see AGENTS.md)."""
        self.assertEqual(hashlib.sha256(self.tasks[0]['content'].encode()).hexdigest(), FIRST_PROMPT)
        self.assertEqual(self.tasks[0]['output_contract']['required_sections'],
                         ['Draft reply', 'Already given', 'Check before sending'])

    def test_a_prompt_with_empty_blanks_is_the_template_itself(self):
        for task in self.tasks:
            self.assertEqual(build.fill(task, {}), task['content'])

    def test_tasks_are_complete_and_short(self):
        self.assertLessEqual(len(self.product['steps']), 5)
        for step in self.product['steps']:
            self.assertLessEqual(len(step), 160)
        self.assertEqual(len(self.product['feedback_questions']), 5)
        self.assertRegex(self.product['version'], r'^\d+\.\d+\.\d+$')
        for page in (task['page'] for task in self.tasks):
            self.assertRegex(page['address'], r'^[a-z-]+$')
            self.assertIn(len(page['blanks']), (2, 3, 4))
            self.assertFalse(page['blanks'][0].get('optional'))
            self.assertEqual(len(page['checks']), 3)
            self.assertEqual(set(page['example']['blanks']), {blank['id'] for blank in page['blanks']})


class PageTests(unittest.TestCase):
    def setUp(self):
        self.product, self.tasks = build.load()
        self.pages = build.render(self.product, self.tasks)

    def test_render_is_deterministic(self):
        self.assertEqual(self.pages, build.render(*build.load()))

    def test_committed_pages_match_a_fresh_render(self):
        there = {path.name: path.read_text(encoding='utf-8') for path in build.DOCS.glob('*.html')}
        self.assertEqual(there, self.pages, 'run python3 build.py and commit docs/')

    def test_prompt_box_holds_the_exact_template_text(self):
        for task in self.tasks:
            self.assertEqual(parsed(self.pages[task['page']['address'] + '.html']).textarea, task['content'])

    def test_pages_carry_the_version_marker_readback_looks_for(self):
        version = self.product['version']
        for page in self.pages.values():
            self.assertIn(f'<meta name="{build.MARKER_NAME}" content="{version}">', page)
            self.assertIn(f'{self.product["name"]} {version} from Cherry Bridge', page)

    def test_pages_load_nothing_and_have_nothing_that_could_send_or_store(self):
        for page in self.pages.values():
            doc = parsed(page)
            self.assertEqual(doc.srcs, [])
            self.assertNotRegex(page, r'(?i)<(script|link|img|iframe)[^>]+(src|href)=')
            self.assertNotRegex(page, r'(?i)<form\b')
            for word in ('localStorage', 'sessionStorage', 'indexedDB', 'document.cookie', 'fetch(', 'XMLHttpRequest',
                         'sendBeacon', 'WebSocket', 'history.', 'location.'):
                self.assertFalse(word in page, word)
            self.assertIn("default-src 'none'", doc.meta['Content-Security-Policy'])
            self.assertIn("form-action 'none'", doc.meta['Content-Security-Policy'])
            self.assertEqual(doc.meta['referrer'], 'no-referrer')

    def test_feedback_is_a_private_email_with_version_and_five_questions(self):
        for page in self.pages.values():
            mailto = [link for link in parsed(page).links if link.startswith('mailto:')]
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
            self.assertNotIn('github.com/josiahH-cf/cherry-template/issues', page)

    def test_every_page_says_what_has_and_has_not_been_checked(self):
        for page in self.pages.values():
            for text in (self.product['data'], self.product['checked'], self.product['not_checked']):
                self.assertIn(html.escape(text, quote=True), page)
        for step in self.product['steps']:
            self.assertIn(html.escape(step, quote=True), self.pages['index.html'])
        self.assertIn('Nothing to install', self.pages['index.html'])

    def test_check_mode_reports_drift_and_leftover_pages(self):
        page, extra = build.DOCS / 'follow-up.html', build.DOCS / 'old-task.html'
        original = page.read_text(encoding='utf-8')
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            try:
                page.write_text(original + '<!-- drift -->', encoding='utf-8')
                self.assertEqual(build.main(['--check']), 1)
                page.write_text(original, encoding='utf-8', newline='\n')
                extra.write_text('old', encoding='utf-8')
                self.assertEqual(build.main(['--check']), 1)
            finally:
                page.write_text(original, encoding='utf-8', newline='\n')
                extra.unlink(missing_ok=True)
            self.assertEqual(build.main(['--check']), 0)


if __name__ == '__main__':
    unittest.main()
