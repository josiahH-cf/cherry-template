# Cherry Template

Five office tasks you can finish with the AI you already have, from Cherry Bridge. Pick a task, fill in the blanks, and one button copies the finished prompt and opens ChatGPT, Claude, Copilot or Gemini. There is nothing to install and no sign-in, and nothing you type leaves the page until you paste it.

**Use it:** https://josiahh-cf.github.io/cherry-template/

Version 0.2.0 has five tasks:

1. Reply to a request that's missing details
2. Turn a customer's change email into a list of what changed
3. Write a friendly follow-up to someone who hasn't answered
4. Turn meeting notes into who does what by when
5. Write down how we do a task, so someone else can do it

## For Espansr users

Templates are stored in [Espansr](https://github.com/josiahH-cf/espansr)'s JSON format in `templates/`, so you can also import them:

```bash
espansr import templates/what-changed.json
```

## Feedback

Use the feedback link on the page, or email info@cherrybridge.ai. Feedback stays private. Please leave out your customers' details.

## Maintaining

Edit `product.json` or a template, then run:

```bash
python3 tests/run_cases.py    # only after a prompt changed; needs the claude and codex commands
python3 build.py
python3 -m unittest discover -s tests -v
python3 build.py --check
```

The browser tests need Chrome or Chromium on Linux or Mac. Everything else needs only Python.

`tests/cases/` has the made-up cases, six for each task. `tests/answers/` has what a Claude model and an OpenAI model answered.

Commit `docs/` together with the change. GitHub Pages serves `docs/` from `main`. Bump `version` in `product.json` for any change a user would notice, and tag the commit `vX.Y.Z` after it is live. See `AGENTS.md` for the rules a change must keep.

## License

MIT. See `LICENSE`.
