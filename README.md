# Cherry Template

Free prompt templates for small teams, from Cherry Bridge. Open the page, copy the prompt and paste it into the AI chat you already use. There is nothing to install and no sign-in.

**Use it:** https://josiahh-cf.github.io/cherry-template/

Version 0.1.0 has one template: **Reply to a request that's missing details**. You paste a customer request under the prompt and get back a short reply that asks only for what is still missing.

## For Espansr users

Templates are stored in [Espansr](https://github.com/josiahH-cf/espansr)'s JSON format in `templates/`, so you can also import them:

```bash
espansr import templates/reply-to-incomplete-request.json
```

## Feedback

Use the feedback link on the page, or email info@cherrybridge.ai. Feedback stays private. Please leave out your customers' details.

## Maintaining

Edit `product.json` or a template, then run:

```bash
python3 build.py
python3 -m unittest discover -s tests -v
python3 build.py --check
```

Commit `docs/index.html` together with the change. GitHub Pages serves `docs/` from `main`. Bump `version` in `product.json` for any change a user would notice, and tag the commit `vX.Y.Z` after it is live. See `AGENTS.md` for the rules a change must keep.

## License

MIT. See `LICENSE`.
