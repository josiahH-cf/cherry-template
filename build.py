"""Render docs/index.html from product.json and the Espansr-format template.

Standard library only. The same inputs always give the same bytes, so the
committed page can be checked against a fresh render.
"""
import argparse
import html
import json
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'docs' / 'index.html'
MARKER_NAME = 'cherry-template-version'


def load(root=ROOT):
    product = json.loads((root / 'product.json').read_text(encoding='utf-8'))
    template = json.loads((root / product['template']).read_text(encoding='utf-8'))
    return product, template


def feedback_href(product):
    lines = [f'{product["name"]} {product["version"]}', '']
    for question in product['feedback_questions']:
        lines += [question, '', '']
    query = urllib.parse.urlencode(
        {'subject': f'{product["name"]} {product["version"]} feedback', 'body': '\n'.join(lines).rstrip() + '\n'},
        quote_via=urllib.parse.quote,
    )
    return f'mailto:{product["feedback_address"]}?{query}'


CSS = """
:root{--bg:#fbfaf8;--fg:#1d1b1a;--muted:#5d5752;--card:#ffffff;--line:#e4dfda;--accent:#a3162e;--accent-fg:#ffffff;--code:#f4f1ee}
@media (prefers-color-scheme: dark){:root{--bg:#151312;--fg:#f1ece8;--muted:#b3aba5;--card:#1f1c1a;--line:#3a3531;--accent:#e0566b;--accent-fg:#151312;--code:#262220}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:17px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:720px;margin:0 auto;padding:32px 16px 48px}
.label{color:var(--accent);font-weight:600;letter-spacing:.02em;margin:0 0 4px}
h1{font-size:1.9rem;line-height:1.2;margin:0 0 12px}
h2{font-size:1.15rem;margin:28px 0 8px}
p,li{max-width:65ch}
.facts{display:flex;flex-wrap:wrap;gap:8px;padding:0;margin:16px 0 0;list-style:none}
.facts li{border:1px solid var(--line);border-radius:999px;padding:2px 12px;font-size:.92rem;color:var(--muted)}
ol,ul{padding-left:1.3rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin-top:12px}
.prompt{width:100%;min-height:16rem;resize:vertical;border:1px solid var(--line);border-radius:8px;background:var(--code);color:var(--fg);font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;padding:12px}
button{background:var(--accent);color:var(--accent-fg);border:0;border-radius:8px;padding:10px 18px;font:inherit;font-weight:600;cursor:pointer;margin-bottom:12px}
button:focus-visible,a:focus-visible,textarea:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.status{display:block;margin:-4px 0 12px;color:var(--muted)}
.status:empty{display:none}
a{color:var(--accent)}
.muted{color:var(--muted)}
footer{margin-top:36px;border-top:1px solid var(--line);padding-top:12px;font-size:.9rem;color:var(--muted)}
"""

SCRIPT = """
(function(){
  var button=document.getElementById('copy');
  var box=document.getElementById('prompt');
  var status=document.getElementById('copy-status');
  button.addEventListener('click',function(){
    function done(ok){status.textContent=ok?'Copied. Now paste it into your AI chat.':'Select the text below and copy it.';}
    if(navigator.clipboard&&window.isSecureContext){
      navigator.clipboard.writeText(box.value).then(function(){done(true);},function(){box.select();done(document.execCommand&&document.execCommand('copy'));});
    }else{box.select();done(document.execCommand&&document.execCommand('copy'));}
  });
})();
"""


def render(product, template):
    e = lambda text: html.escape(text, quote=True)
    version = product['version']
    needs = ''.join(f'<li>{e(item)}</li>' for item in product['needs'])
    steps = ''.join(f'<li>{e(item)}</li>' for item in product['steps'])
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="{MARKER_NAME}" content="{e(version)}">
<meta name="description" content="{e(product['lead'])}">
<title>{e(product['title'])} | {e(product['name'])}</title>
<style>{CSS.strip()}</style>
</head>
<body>
<main>
<p class="label">{e(product['name'])} · free</p>
<h1>{e(product['title'])}</h1>
<p>{e(product['lead'])}</p>
<ul class="facts">
<li>About {product['minutes']} minutes</li>
<li>Nothing to install</li>
<li>No sign-in on this page</li>
</ul>

<h2>What you need</h2>
<ul>{needs}</ul>

<h2>Steps</h2>
<ol>{steps}</ol>

<div class="card">
<button id="copy" type="button">Copy the prompt</button><span id="copy-status" class="status" role="status" aria-live="polite"></span>
<label for="prompt" class="muted" style="display:block;margin-bottom:6px">The prompt</label>
<textarea id="prompt" class="prompt" readonly spellcheck="false">{e(template['content'])}</textarea>
</div>

<h2>A useful result looks like</h2>
<p>{e(product['useful_result'])}</p>

<h2>Your data</h2>
<p>This page has no forms, tracking or cookies, and it stores nothing. What you paste goes only to your own AI chat, under that tool's terms. Cherry Bridge never sees it.</p>

<h2>How well it has been checked</h2>
<p>{e(product['checked'])}</p>
<p>{e(product['not_checked'])}</p>

<h2>Tell us how it went</h2>
<p><a href="{e(feedback_href(product))}">Email your feedback</a> to {e(product['feedback_address'])}. It goes to Cherry Bridge only; please leave out your customer's details. Stuck? Email the same address. We answer when we can, but no response time is promised.</p>

<footer>
<p>{e(product['name'])} {e(version)} from Cherry Bridge. This link always shows the newest version; earlier versions stay in the <a href="{e(product['source_url'])}">source history</a>. The prompt is free to copy and reuse under the MIT License.</p>
</footer>
</main>
<script>{SCRIPT.strip()}</script>
</body>
</html>
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='exit 1 if docs/index.html differs from a fresh render')
    args = parser.parse_args(argv)
    page = render(*load())
    if args.check:
        current = OUT.read_text(encoding='utf-8') if OUT.exists() else ''
        if current != page:
            print('docs/index.html is out of date; run python3 build.py', file=sys.stderr)
            return 1
        print('docs/index.html matches a fresh render')
        return 0
    OUT.write_text(page, encoding='utf-8', newline='\n')
    print(f'wrote {OUT.relative_to(ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
