# AGENTS.md

Cherry Template is a public, static page of prompt templates for small-business staff who work in a browser and an AI chat they already use. Product decisions belong to Cherry Bridge Product Research. How recipients receive and use it is checked with the Product Build Harness recipient kit (`hn_recipient`).

## Keep these true

- Nothing to install and no sign-in. The page loads nothing from other sites and has no forms, tracking, cookies or storage.
- At most five steps, each in plain language of at most 160 characters.
- Feedback goes privately to info@cherrybridge.ai. Never ask recipients to file public issues.
- The page says plainly what has and has not been checked. Do not claim support for an app, device or person that has not been checked.
- Templates stay valid Espansr templates: `name`, `content` and a `:` trigger, with no unfilled `{{placeholders}}`.

## Changing a template

1. Edit the template and, if needed, `product.json`. Bump `version` for any change a user would notice.
2. Rehearse the full prompt on made-up requests with at least two model families. Never use real customer text. Record the outputs in the Product Build Harness evidence for that version.
3. Run `python3 build.py`, then `python3 -m unittest discover -s tests -v` and `python3 build.py --check`.
4. Commit the change with `docs/index.html`. After it is live, run the harness readback against the version's handoff record and tag `vX.Y.Z`.

## Rollback

Revert the commit on `main`. The same link then serves the previous version. Every released version stays at its tag.
