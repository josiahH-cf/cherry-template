# AGENTS.md

Cherry Template is a public, static site of prompt templates for small-business staff who work in a browser and an AI chat they already use: a start page and one page for each of five tasks. Product decisions belong to Cherry Bridge Product Research. How recipients receive and use it is checked with the Product Build Harness recipient kit (`hn_recipient`).

## Keep these true

- Nothing to install and no sign-in. The pages load nothing from other sites and have no tracking, cookies or storage.
- Nothing a person types leaves the page. No address, storage or other site gets it. It goes only to the clipboard, when they press a button. The AI's start page is opened without the text in its address.
- At most five steps, each in plain language of at most 160 characters.
- Each task is one file in `templates/`: the prompt, two to four blanks, a finished example with made-up people, three short checks and the AI's fixed answer form.
- No task promises a price or a date to a customer, or states something that nobody typed.
- The first task keeps its tested prompt, word for word.
- Feedback goes privately to info@cherrybridge.ai. Never ask recipients to file public issues.
- The pages say plainly what has and has not been checked. Do not claim support for an app, device or person that has not been checked.
- Templates stay valid Espansr templates: `name`, `content` and a `:` trigger, with no unfilled `{{placeholders}}`. Espansr ignores the `page` part.

## Changing a template

1. Edit the template and, if needed, `product.json`. Bump `version` for any change a user would notice.
2. Run `python3 tests/run_cases.py`. It asks two AI makers for every made-up case in `tests/cases/` whose prompt changed, and keeps the answers in `tests/answers/`. Read the new answers yourself; the checks can't see every invented fact. Never use real customer text. The example on a page is one of these answers, unedited, so copy it over if it changed.
3. Run `python3 build.py`, then `python3 -m unittest discover -s tests -v` and `python3 build.py --check`. The browser tests need Chrome or Chromium on Linux or Mac (`CHROME` sets the path).
4. Commit the change with `docs/`. After it is live, run the harness readback against the version's handoff record and tag `vX.Y.Z`.

## Rollback

Revert the commit on `main`. The same link then serves the previous version. Every released version stays at its tag.
