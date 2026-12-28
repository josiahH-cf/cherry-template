"""What a person sees and can do on the built pages, in a real browser. One class for each outcome of the spec."""
import re
import sys
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

import answers  # noqa: E402
import build  # noqa: E402
from browser import DESKTOP, PHONE, SMALL_PHONE, Browser, until  # noqa: E402

TITLES = [
    "Reply to a request that's missing details",
    "Turn a customer's change email into a list of what changed",
    "Write a friendly follow-up to someone who hasn't answered",
    'Turn meeting notes into who does what by when',
    'Write down how we do a task, so someone else can do it',
]
AIS = {'ChatGPT': 'https://chatgpt.com/', 'Claude': 'https://claude.ai/new',
       'Copilot': 'https://copilot.microsoft.com/', 'Gemini': 'https://gemini.google.com/app'}
BLANKS = '.blank textarea'


class InBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.product, cls.tasks = build.load()
        cls.browser = Browser()
        cls.addClassCleanup(cls.browser.forget)
        cls.addClassCleanup(cls.browser.close)

    def open(self, task=None, screen=DESKTOP):
        return self.browser.open(task['page']['address'] + '.html' if task else '', screen)

    def fields(self, task):
        return [f'#blank-{blank["id"]}' for blank in task['page']['blanks']]

    def opened(self, before):
        """The address and headers that the newly opened tab asked for."""
        tab = until(lambda: self.browser.tabs()[before:])[0]
        return until(lambda: self.browser.requests(tab['sessionId']))[0]['request']


class O1FiveTasks(InBrowser):
    def test_the_present_address_shows_the_five_tasks_with_one_line_each(self):
        for screen in (PHONE, DESKTOP):
            page = self.open(screen=screen)
            self.assertEqual(page.js('[...document.querySelectorAll(".tasks b")].map(e=>e.innerText)'), TITLES)
            lines = page.js('''[...document.querySelectorAll(".tasks .result")].map(e=>[e.innerText,e.checkVisibility(),
                e.getClientRects().length])''')
            self.assertEqual([text for text, _, _ in lines], [t['page']['result'] for t in self.tasks])
            for text, seen, rows in lines:
                self.assertTrue(seen and text)
                self.assertEqual(rows, 1, f'"{text}" takes more than one line at {screen["width"]} wide')

    def test_each_link_leads_to_its_own_address(self):
        page, seen = self.open(), set()
        start = page.js('location.href')
        for number, title in enumerate(TITLES, 1):
            page.follow(f'.tasks li:nth-child({number}) a')
            self.assertEqual(page.text('h1'), title)
            seen.add(page.js('location.href'))
            page.follow('.label a')
            self.assertEqual(page.js('document.querySelectorAll(".tasks a").length'), 5)
        self.assertEqual(len(seen - {start}), 5)


class O2NothingLeaves(InBrowser):
    def test_every_key_shows_in_the_prompt_at_once(self):
        for task in self.tasks:
            page, typed = self.open(task), {}
            self.assertEqual(page.value('#prompt'), task['content'])
            self.assertIn(page.js(f'document.querySelectorAll("{BLANKS}").length'), (2, 3, 4))
            for blank, field in zip(task['page']['blanks'], self.fields(task)):
                self.assertTrue(page.visible(field))
                page.js(f'document.querySelector("{field}").focus()')
                for letter in 'Zq7':
                    page.key(letter)
                    typed[blank['id']] = typed.get(blank['id'], '') + letter
                    self.assertEqual(page.value('#prompt'), build.fill(task, typed))
                self.assertGreater(page.js('document.querySelector("#prompt").scrollTop'), 0, 'the words are out of view')
            self.assertTrue(page.visible('#prompt'))

    def test_any_text_arrives_unchanged(self):
        odd = 'It costs $1,200 & more: $& $1 $$ \\n {{name}} </textarea><script>document.title="broken"</script> ¿Sí? 🙂\nSecond line'
        for task in self.tasks:
            page = self.open(task)
            for typed in [case['blanks'] for case in answers.cases(task['page']['address'])] + \
                    [{blank['id']: odd for blank in task['page']['blanks']}]:
                for blank, field in zip(task['page']['blanks'], self.fields(task)):
                    page.paste(field, typed.get(blank['id'], ''))
                self.assertEqual(page.value('#prompt'), build.fill(task, typed))
            self.assertNotEqual(page.js('document.title'), 'broken')

    def test_the_first_task_takes_the_checklist_in_its_tested_form(self):
        page = self.open(self.tasks[0])
        page.paste('#blank-request', 'Twenty mugs please.')
        page.paste('#blank-need', 'date\ndelivery address')
        self.assertTrue(page.value('#prompt').endswith('The request:\nTwenty mugs please.\n\nWe need: date, delivery address'))


class O2Watched(unittest.TestCase):
    """Marked words are typed on every page, and then looked for everywhere."""

    def test_no_marked_word_is_sent_or_stored(self):
        browser, marks = Browser(), []
        self.addCleanup(browser.forget)
        try:
            for task in build.load()[1]:
                name = task['page']['address']
                page = browser.open(name + '.html')
                address, asked = page.js('location.href'), len(browser.site.asked)
                for blank in task['page']['blanks']:
                    marks.append(f'zebra{len(marks)}quartz')
                    page.js(f'document.querySelector("#blank-{blank["id"]}").focus()')
                    page.type(marks[-1])
                    self.assertIn(marks[-1], page.value('#prompt'))
                before = len(browser.tabs())
                page.press('[data-ai=Claude]')
                until(lambda: browser.requests(until(lambda: browser.tabs()[before:])[0]['sessionId']))
                kept = page.js('''(async()=>JSON.stringify([location.href,document.referrer,document.title,window.name,
                    history.state,document.cookie,{...localStorage},{...sessionStorage},
                    await indexedDB.databases(),await caches.keys(),
                    (await navigator.serviceWorker.getRegistrations()).length]))()''')
                self.assertEqual(kept, f'["{address}","","{page.js("document.title")}","",null,"",{{}},{{}},[],[],0]')
                self.assertEqual(browser.site.asked[asked:], [], 'the page asked for something while a person typed')
                self.assertEqual(len(browser.requests(page.session)), 1, 'the page loads itself and nothing else')
                page.follow('.label a')  # when a person leaves a page, Chrome saves its fields to disk if it may
                page.go(address)
                self.assertEqual(page.js(f'[...document.querySelectorAll("{BLANKS}")].map(e=>e.value).join("")'), '')
                with self.assertRaises(RuntimeError):  # the browser itself refuses to send
                    page.js(f'fetch("/cherry-template/?{marks[-1]}")')
        finally:
            browser.close()
        self.assertGreaterEqual(len(marks), 10)
        self.assertTrue(browser.on_disk('chatgpt.com') or browser.on_disk('claude.ai'), 'the network log is empty')
        for mark in marks:
            self.assertNotIn(mark, repr(browser.requests()) + repr(browser.site.asked))
            self.assertEqual(browser.on_disk(mark), [])


class O3CopyAndOpen(InBrowser):
    def test_each_button_copies_the_exact_prompt_and_opens_its_ai(self):
        for task in self.tasks:
            typed = answers.cases(task['page']['address'])[0]['blanks']
            page = self.open(task)
            for blank, field in zip(task['page']['blanks'], self.fields(task)):
                page.paste(field, typed[blank['id']])
            here = page.js('location.href')
            self.assertEqual(page.js('[...document.querySelectorAll(".ais button")].map(e=>e.innerText)'),
                             [f'Copy and open {name}' for name in AIS])
            for name, address in AIS.items():
                page.forget_copy()
                before = len(self.browser.tabs())
                page.press(f'[data-ai={name}]')
                asked = self.opened(before)
                self.assertEqual((asked['url'], asked['method'], asked.get('postData')), (address, 'GET', None))
                self.assertNotIn('Referer', asked['headers'])
                self.assertEqual(page.clipboard(), build.fill(task, typed))
                self.assertIn(f'Now paste it into {name}', page.text('#copy-status'))
                self.assertTrue(page.visible('#copy-status'))
                self.assertEqual(page.js('location.href'), here)
                self.assertEqual(page.value(self.fields(task)[0]), typed[task['page']['blanks'][0]['id']])

    def test_an_empty_blank_is_pointed_out_first(self):
        for task in self.tasks:
            page, before = self.open(task), len(self.browser.tabs())
            page.press('[data-ai=ChatGPT]')
            first = self.fields(task)[0]
            self.assertTrue(page.visible(first + '-missing'))
            self.assertEqual(page.js('"#"+document.activeElement.id'), first)
            self.assertEqual(page.text('#copy-status'), '')
            page.type('x')
            self.assertFalse(page.visible(first + '-missing'))
            self.assertEqual(len(self.browser.tabs()), before)

    def test_a_browser_that_cannot_copy_says_so(self):
        page = self.open(self.tasks[0])
        page.js('document.execCommand=()=>false;navigator.clipboard.writeText=()=>Promise.reject()')
        page.js('document.querySelector("#blank-request").focus()')
        page.type('Two mugs')
        before = len(self.browser.tabs())
        page.press('[data-ai=Gemini]')
        until(lambda: 'Copying did not work' in page.text('#copy-status'))
        self.assertEqual(page.js('document.querySelector("#copy-status a").href'), AIS['Gemini'])
        self.assertEqual(len(self.browser.tabs()), before)


class O4FinishedExample(InBrowser):
    def test_a_finished_example_shows_before_anything_is_typed(self):
        for task in self.tasks:
            for screen in (PHONE, DESKTOP):
                page, example = self.open(task, screen), task['page']['example']
                self.assertTrue(page.visible('#example') and page.visible('#example-answer'))
                self.assertEqual(page.js(f'[...document.querySelectorAll("{BLANKS}")].map(e=>e.value).join("")'), '')
                shown, squeeze = page.text('#example') + page.text('#example-answer'), lambda text: re.sub(r'[\s|]+', '', text)
                for blank in task['page']['blanks']:
                    self.assertIn(blank['label'], shown)
                    self.assertIn(squeeze(example['blanks'][blank['id']]), squeeze(shown))
                for part in task['output_contract']['required_sections']:
                    self.assertIn(part, shown)
                self.assertTrue(page.js(f'''document.querySelector("#example-answer").getBoundingClientRect().bottom
                    <document.querySelector("{BLANKS}").getBoundingClientRect().top'''))
                self.assertIn('made up', page.text('main'))

    def test_the_example_is_a_real_answer_from_the_shown_prompt(self):
        for task in self.tasks:
            name, example = task['page']['address'], task['page']['example']
            case = answers.cases(name)[0]
            self.assertEqual(example['blanks'], case['blanks'])
            self.assertIn(example['answer'], [answers.bare(a['answer']) for a in answers.kept(name) if a['case'] == case['id']])

    def test_two_changes_side_by_side_and_a_question_about_the_delivery_time(self):
        page = self.open(self.tasks[1])
        rows = page.js('[...document.querySelectorAll("#example-answer tr")].map(r=>[...r.cells].map(c=>c.innerText))')
        self.assertEqual(rows[0], ['What', 'Before', 'Now'])
        self.assertEqual(len(rows), 3)
        self.assertIn('45', rows[1][1]), self.assertIn('60', rows[1][2])
        self.assertIn('Thursday', rows[2][1]), self.assertIn('Friday', rows[2][2])
        unclear = page.text('#example-answer').split('Still unclear')[1].split('Short confirmation')[0]
        self.assertRegex(unclear, r'(?i)11:30|delivery time')

    def test_a_job_without_a_date_says_so(self):
        page = self.open(self.tasks[3])
        rows = page.js('[...document.querySelectorAll("#example-answer tr")].map(r=>[...r.cells].map(c=>c.innerText))')
        self.assertEqual([row[2] for row in rows if row[0].startswith('Ben')], ['no date given'])


class O5CheckBeforeUse(InBrowser):
    def test_every_task_ends_with_three_short_points_of_its_own(self):
        words = [('told', 'promise', 'name'), ('number', 'price', 'mention'), ('date', 'question', 'pressure'),
                 ('name', 'no date given', 'decision'), ('tried', 'password', 'odd case')]
        every = []
        for task, about in zip(self.tasks, words):
            page = self.open(task, PHONE)
            points = page.js('[...document.querySelectorAll(".checks li")].filter(e=>e.checkVisibility()).map(e=>e.innerText)')
            self.assertEqual(len(points), 3)
            for point, word in zip(points, about):
                self.assertIn(word, point)
                self.assertLessEqual(len(point), 60)
            every += points
            last = page.js('[...document.querySelectorAll("main > h2")].pop().innerText')
            self.assertIn('Check this before you use it', last)
            self.assertTrue(page.js('''document.querySelector(".checks").getBoundingClientRect().top
                >document.querySelector("#prompt").getBoundingClientRect().bottom'''))
        self.assertEqual(len(set(every)), 15)


class O6PhoneAndKeyboard(InBrowser):
    def test_every_page_fits_phones_and_desktops(self):
        for screen in (SMALL_PHONE, PHONE, DESKTOP):
            for task in (None, *self.tasks):
                page = self.open(task, screen)
                self.assertLessEqual(page.js('document.documentElement.scrollWidth'), screen['width'])
                small = page.js('''[...document.querySelectorAll("button,.tasks a,.blank textarea")]
                    .filter(e=>e.getBoundingClientRect().height<44).map(e=>e.innerText||e.id)''')
                self.assertEqual(small, [], 'too small for a finger')
                self.assertEqual(page.js('''[...document.querySelectorAll(".blank textarea")]
                    .filter(e=>parseFloat(getComputedStyle(e).fontSize)<16).length'''), 0, 'an iPhone would zoom in')

    def test_a_whole_task_by_touch_on_a_phone(self):
        page = self.open(screen=PHONE)
        page.follow('.tasks li:nth-child(2) a')
        for field, text in zip(self.fields(self.tasks[1]), ('Lunch for 45 on Thursday', 'Make it 60, on Friday')):
            page.press(field)
            until(lambda: page.js('"#"+document.activeElement.id') == field)
            page.type(text)
        before = len(self.browser.tabs())
        page.press('[data-ai=Copilot]')
        self.assertEqual(self.opened(before)['url'], AIS['Copilot'])
        self.assertIn('Now paste it', page.text('#copy-status'))
        self.assertEqual(page.clipboard(), build.fill(
            self.tasks[1], {'agreement': 'Lunch for 45 on Thursday', 'email': 'Make it 60, on Friday'}))

    def tab_to(self, page, selector, shift=False):
        """Press Tab until the element has the focus, and see that the focus shows on every stop."""
        for _ in range(30):
            page.key('Tab', shift)
            self.assertNotEqual(page.js('getComputedStyle(document.activeElement).outlineStyle'), 'none')
            if page.js(f'document.activeElement===document.querySelector({selector!r})'):
                return
        self.fail(f'Tab never reaches {selector}')

    def test_a_whole_task_by_keyboard_alone(self):
        for number, task in enumerate(self.tasks, 1):
            page = self.open()
            self.tab_to(page, f'.tasks li:nth-child({number}) a')
            page._loads(lambda: page.key('Enter'))
            self.assertEqual(page.text('h1'), TITLES[number - 1])
            typed = {}
            for blank, field in zip(task['page']['blanks'], self.fields(task)):
                self.tab_to(page, field)
                typed[blank['id']] = f'Words for {blank["id"]}'
                page.type(typed[blank['id']])
            for name, key in (('ChatGPT', 'Enter'), ('Gemini', ' ')):
                self.tab_to(page, f'[data-ai={name}]')
                before = len(self.browser.tabs())
                page.key(key)
                self.assertEqual(self.opened(before)['url'], AIS[name])
                self.assertEqual(page.clipboard(), build.fill(task, typed))
                self.assertIn('Now paste it', page.text('#copy-status'))
                self.assertEqual(page.js('document.activeElement.dataset.ai'), name, 'the focus stays on the button')
            self.tab_to(page, self.fields(task)[-1], shift=True)


class O7FeedbackEmail(InBrowser):
    def test_one_email_opens_with_the_five_questions(self):
        for task in (None, *self.tasks):
            page = self.open(task)
            links = page.js('[...document.querySelectorAll("a[href^=\'mailto:\']")].map(e=>[e.href,e.checkVisibility()])')
            self.assertEqual([seen for _, seen in links], [True])
            address, _, query = links[0][0].removeprefix('mailto:').partition('?')
            self.assertEqual(address, 'info@cherrybridge.ai')
            body = urllib.parse.parse_qs(query)['body'][0]
            questions = [line for line in body.splitlines()[1:] if line]
            self.assertEqual(len(questions), 5)
            for asked in ('Which tasks did you use?', 'How many times in the last two weeks?'):
                self.assertIn(asked, questions)
            self.assertTrue(any('stuck' in q for q in questions))


if __name__ == '__main__':
    unittest.main()
