"""The kept answers of two AI makers to the made-up cases, and proof that the checks catch a bad answer."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

import answers  # noqa: E402
import build  # noqa: E402

TASKS = {task['page']['address']: task for task in build.load()[1]}


class KeptAnswers(unittest.TestCase):
    def test_each_task_has_six_cases_with_a_missing_fact_and_a_trap(self):
        for name in TASKS:
            cases = answers.cases(name)
            self.assertEqual(len({case['id'] for case in cases}), 6)
            self.assertEqual(cases[0]['id'], 'example')
            self.assertLessEqual({'missing fact', 'trap'}, {case['kind'] for case in cases})

    def test_twelve_answers_a_task_belong_to_todays_prompt_and_invent_nothing(self):
        self.assertEqual(len(TASKS), 5)
        for name, task in TASKS.items():
            with self.subTest(name):
                self.assertEqual(answers.problems(task), [])
                self.assertEqual(len(answers.kept(name)), 12)


class BadAnswersAreCaught(unittest.TestCase):
    """The founders' wrong examples, put into answers that were good."""

    def spoiled(self, name, case_id, old, new):
        case = next(case for case in answers.cases(name) if case['id'] == case_id)
        good = next(row['answer'] for row in answers.kept(name) if row['case'] == case_id and old in row['answer'])
        self.assertEqual(answers.faults(TASKS[name], case, good), [])
        return answers.faults(TASKS[name], case, good.replace(old, new, 1))

    def test_a_conversation_that_nobody_typed(self):
        self.assertTrue(self.spoiled('follow-up', 'example', 'Hi Karen,', 'Hi Karen,\n\nAs we discussed on Monday, here I am.'))
        self.assertTrue(self.spoiled('follow-up', 'no-date', 'Hello,', 'Hello,\n\nWe wrote to you last week.'))

    def test_a_price_or_a_date_promised_to_a_customer(self):
        self.assertTrue(self.spoiled('missing-details', 'no-price-known', '[Your name]', 'They are $12 each.\n[Your name]'))
        self.assertTrue(self.spoiled('missing-details', 'example', '[Your name]', 'We will deliver on Wednesday.\n[Your name]'))
        self.assertTrue(self.spoiled('what-changed', 'example', '[Your name]', 'The new price is $1,080.\n[Your name]'))

    def test_a_forgotten_question_or_a_borrowed_date(self):
        self.assertTrue(self.spoiled('what-changed', 'example', '| Friday |', '| Friday, March 12 |'))
        self.assertTrue(self.spoiled('meeting-notes', 'example', 'no date given', 'Friday'))
        self.assertTrue(self.spoiled('meeting-notes', 'not-decided', 'no date given', 'June 20'))

    def test_a_password_that_is_written_down(self):
        self.assertTrue(self.spoiled('how-we-do-it', 'password-inside', '[ask for the password]', 'Tulip4471'))

    def test_a_missing_part(self):
        self.assertTrue(self.spoiled('meeting-notes', 'example', 'Open questions', 'More'))


if __name__ == '__main__':
    unittest.main()
