"""Render the pages in docs/ from product.json and the Espansr-format templates.

One start page and one page for each task. Standard library only. The same inputs
always give the same bytes, so the committed pages can be checked against a fresh render.
"""
import argparse
import base64
import hashlib
import html
import json
import re
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / 'docs'
MARKER_NAME = 'cherry-template-version'


def load(root=ROOT):
    """The product and its tasks. A task is one Espansr template with a "page" part that Espansr ignores."""
    product = json.loads((root / 'product.json').read_text(encoding='utf-8'))
    return product, [json.loads((root / name).read_text(encoding='utf-8')) for name in product['tasks']]


def pieces(task):
    """The prompt cut at its blanks: what comes before each one, and what comes after the last.

    A blank with "after" goes under that line of the prompt. One with "add" gets its own line at the end,
    and only when it is filled in.
    """
    rest, cuts = task['content'], []
    for blank in task['page']['blanks']:
        if 'add' in blank:
            cuts.append({'id': blank['id'], 'before': rest, 'lead': '\n\n' + blank['add'], 'one_line': True})
            rest = ''
        else:
            line = f'\n{blank["after"]}\n'
            if rest.count(line) != 1:
                raise ValueError(f'{task["name"]}: the prompt needs the line "{blank["after"]}" exactly once')
            end = rest.index(line) + len(line)
            cuts.append({'id': blank['id'], 'before': rest[:end], 'lead': '', 'one_line': False})
            rest = rest[end:]
    return cuts, rest


def fill(task, typed):
    """The finished prompt, as the page makes it from what a person typed."""
    cuts, end = pieces(task)
    out = ''
    for cut in cuts:
        value = typed.get(cut['id'], '').strip()
        if cut['one_line']:
            value = re.sub(r'\s*\n\s*', ', ', value)
        out += cut['before'] + (cut['lead'] + value if value else '')
    return out + end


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
:root{color-scheme:light dark;--bg:#fbfaf8;--fg:#1d1b1a;--muted:#5d5752;--card:#ffffff;--line:#e4dfda;--edge:#8a827b;--accent:#a3162e;--accent-fg:#ffffff;--code:#f4f1ee}
@media (prefers-color-scheme: dark){:root{--bg:#151312;--fg:#f1ece8;--muted:#b3aba5;--card:#1f1c1a;--line:#3a3531;--edge:#8d857e;--accent:#ee7f90;--accent-fg:#151312;--code:#262220}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:17px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;overflow-wrap:break-word}
main{max-width:720px;margin:0 auto;padding:32px 16px 48px}
.label{color:var(--accent);font-weight:600;letter-spacing:.02em;margin:0 0 4px}
h1{font-size:1.9rem;line-height:1.2;margin:0 0 12px}
h2{font-size:1.25rem;margin:36px 0 8px}
h3{font-size:1rem;margin:16px 0 4px}
p,li{max-width:65ch}
.facts{display:flex;flex-wrap:wrap;gap:8px;padding:0;margin:16px 0 0;list-style:none}
.facts li{border:1px solid var(--line);border-radius:999px;padding:2px 12px;font-size:.92rem;color:var(--muted)}
ol,ul{padding-left:1.3rem}
.tasks{list-style:none;padding:0;margin:12px 0 0;display:grid;gap:12px}
.tasks li{max-width:none}
.tasks a{display:block;background:var(--card);border:1px solid var(--edge);border-radius:12px;padding:14px 16px;text-decoration:none;color:var(--fg)}
.tasks a:hover{border-color:var(--accent)}
.tasks b{display:block;color:var(--accent);line-height:1.35}
.result{font-size:.95rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:4px 16px 12px;margin-top:8px}
.card dl{margin:0}
.card dt{color:var(--muted);font-size:.92rem;margin-top:8px}
.card dd{margin:0;white-space:pre-line}
.card p,.card ol,.card ul{margin:0 0 8px}
table{border-collapse:collapse;width:100%;margin:4px 0 8px;font-size:.95rem}
th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
.blank{margin-top:16px}
.blank label{display:block;font-weight:600}
.hint{margin:0 0 6px;color:var(--muted);font-size:.95rem}
.missing{margin:0 0 6px;color:var(--accent);font-weight:600}
textarea{display:block;width:100%;resize:vertical;border:1px solid var(--edge);border-radius:8px;background:var(--card);color:var(--fg);font:inherit;padding:10px 12px}
textarea[aria-invalid=true]{border:2px solid var(--accent)}
.prompt{min-height:16rem;background:var(--code);font:14px/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
.ais{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px;margin:12px 0}
button{background:var(--accent);color:var(--accent-fg);border:0;border-radius:8px;min-height:48px;padding:10px 18px;font:inherit;font-weight:600;cursor:pointer}
button:focus-visible,a:focus-visible,textarea:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.status{margin:0 0 12px;font-weight:600}
.status:empty{display:none}
a{color:var(--accent)}
.muted{color:var(--muted)}
footer{margin-top:44px;border-top:1px solid var(--line);padding-top:4px;font-size:.95rem;color:var(--muted)}
footer h2{font-size:1rem;margin:20px 0 4px;color:var(--fg)}
footer p{margin:0 0 8px}
"""

# What a person types is read here, put into the prompt box, and goes nowhere else.
SCRIPT = """
(function(){
  var task=JSON.parse(document.getElementById('task').textContent);
  var box=document.getElementById('prompt');
  var status=document.getElementById('copy-status');
  var fields=task.blanks.map(function(blank){return document.getElementById('blank-'+blank.id);});
  function missing(field,yes){
    document.getElementById(field.id+'-missing').hidden=!yes;
    if(yes){field.setAttribute('aria-invalid','true');}else{field.removeAttribute('aria-invalid');}
  }
  function fill(field){
    var parts=task.blanks.map(function(blank,i){
      var typed=fields[i].value.trim();
      if(blank.one_line){typed=typed.replace(/\\s*\\n\\s*/g,', ');}
      return blank.before+(typed?blank.lead+typed:'');
    });
    var seen=box.scrollTop;
    if(field){  // measure how far down the words just typed end, to keep them in view
      box.value=parts.slice(0,fields.indexOf(field)+1).join('');
      box.scrollTop=box.scrollHeight;
      seen=box.scrollTop;
    }
    box.value=parts.join('')+task.end;
    box.scrollTop=seen;
  }
  fields.forEach(function(field){
    field.addEventListener('input',function(){fill(field);status.textContent='';if(field.value.trim()){missing(field,false);}});
  });
  window.addEventListener('pageshow',function(){fill();});
  function say(text,ai,link){
    var a=document.createElement('a');
    a.href=ai.url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=link;
    status.textContent=text+' ';status.appendChild(a);
  }
  // Copying at once, inside the press, is what lets every browser open the new tab as well.
  function copyNow(button){
    var ok=false;
    box.select();box.setSelectionRange(0,box.value.length);
    try{ok=document.execCommand('copy');}catch(error){}
    button.focus({preventScroll:true});
    return ok;
  }
  function open(ai){
    window.open(ai.url,'_blank','noopener,noreferrer');
    say('Copied. Now paste it into '+ai.name+' and send it. Then come back here to check the answer.',ai,ai.name+" didn't open? Open it here.");
  }
  function failed(ai){
    say('Copying did not work. Select the text in the box below and copy it. Then',ai,'open '+ai.name+'.');
  }
  document.querySelectorAll('[data-url]').forEach(function(button){
    var ai={name:button.dataset.ai,url:button.dataset.url};
    button.addEventListener('click',function(){
      var empty=fields.filter(function(field){return field.required&&!field.value.trim();});
      fill();
      status.textContent='';
      empty.forEach(function(field){missing(field,true);});
      if(empty.length){empty[0].focus();return;}
      if(copyNow(button)){open(ai);}
      else if(navigator.clipboard){navigator.clipboard.writeText(box.value).then(function(){open(ai);},function(){failed(ai);});}
      else{failed(ai);}
    });
  });
})();
"""


def e(text):
    return html.escape(text, quote=True)


def items(texts):
    return ''.join(f'<li>{e(text)}</li>' for text in texts)


def answer_html(task):
    """An AI answer as a chat shows it: part names, tables, lists and plain lines."""
    parts = task['output_contract']['required_sections']
    out, kind = [], None

    def switch(new):
        nonlocal kind
        if new != kind:
            out.append({'table': '</table>', 'ol': '</ol>', 'ul': '</ul>', 'p': '</p>', None: ''}[kind])
            out.append({'table': '<table>', 'ol': '<ol>', 'ul': '<ul>', 'p': '<p>', None: ''}[new])
            kind = new
        elif new == 'p':
            out.append('<br>')

    for line in task['page']['example']['answer'].splitlines():
        line = line.strip()
        numbered, dotted = re.match(r'\d+[.)] (.*)', line), re.match(r'[-*•] (.*)', line)
        if not line:
            switch(None)
        elif line in parts:
            switch(None)
            out.append(f'<h3>{e(line)}</h3>')
        elif re.fullmatch(r'[|\s:-]+', line):
            continue
        elif line.startswith('|'):
            cell = 'td' if kind == 'table' else 'th'
            switch('table')
            out.append('<tr>' + ''.join(f'<{cell}>{e(c.strip())}</{cell}>' for c in line.strip('|').split('|')) + '</tr>')
        elif numbered or dotted:
            switch('ol' if numbered else 'ul')
            out.append(f'<li>{e((numbered or dotted)[1])}</li>')
        else:
            switch('p')
            out.append(e(line))
    switch(None)
    return ''.join(out)


def shell(product, title, description, body, script=''):
    """What every page shares. The policy line makes the browser refuse to load or send anything."""
    allowed = "'sha256-" + base64.b64encode(hashlib.sha256(script.encode()).digest()).decode() + "'" if script else "'none'"
    version = product['version']
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src {allowed}; form-action 'none'; base-uri 'none'">
<meta name="referrer" content="no-referrer">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="{MARKER_NAME}" content="{e(version)}">
<meta name="description" content="{e(description)}">
<title>{e(title)} | {e(product['name'])}</title>
<style>{CSS.strip()}</style>
</head>
<body>
<main>
{body.strip()}

<h2>Your data</h2>
<p>{e(product['data'])}</p>

<h2>How well it has been checked</h2>
<p>{e(product['checked'])}</p>
<p>{e(product['not_checked'])}</p>

<p>{e(product['name'])} {e(version)} from Cherry Bridge. This link always shows the newest version; earlier versions stay in the <a href="{e(product['source_url'])}">source history</a>. The prompts are free to copy and reuse under the MIT License.</p>
</footer>
</main>
{f'<script>{script}</script>' if script else ''}
</body>
</html>
"""


FACTS = """<ul class="facts">
<li>Nothing to install</li>
<li>No sign-in on this page</li>
<li>No tracking</li>
</ul>"""


def feedback(product):
    return (f'<p><a href="{e(feedback_href(product))}">Email your feedback</a> to {e(product["feedback_address"])}. '
            "It goes to Cherry Bridge only; please leave out your customers' details. Stuck? Email the same address. "
            'We answer when we can, but no response time is promised.</p>')


def start_page(product, tasks):
    links = '\n'.join(f'<li><a href="{e(t["page"]["address"])}.html"><b>{e(t["page"]["title"])}</b>'
                      f'<span class="result">{e(t["page"]["result"])}</span></a></li>' for t in tasks)
    return shell(product, product['title'], product['lead'], f"""
<p class="label">{e(product['name'])} · free</p>
<h1>{e(product['title'])}</h1>
<p>{e(product['lead'])}</p>
{FACTS}

<h2>Pick a task</h2>
<ul class="tasks">
{links}
</ul>

<h2>How it works</h2>
<ol class="steps">{items(product['steps'])}</ol>

<h2>Tell us how it went</h2>
{feedback(product)}
<p>The email asks five things:</p>
<ul class="questions">{items(product['feedback_questions'])}</ul>

<footer>""")


def blank_html(blank):
    """One blank. Without autocomplete="off" the browser saves what was typed to disk; the other two switches keep
    it from sending the words to a spelling or writing service."""
    name, optional = 'blank-' + blank['id'], blank.get('optional')
    return f"""<div class="blank">
<label for="{name}">{e(blank['label'])}{' (optional)' if optional else ''}</label>
<p class="hint" id="{name}-hint">{e(blank['hint'])}</p>
<p class="missing" id="{name}-missing" hidden>Fill this in first.</p>
<textarea id="{name}" rows="{2 if optional else 4}" aria-describedby="{name}-hint {name}-missing"{'' if optional else ' required'} autocomplete="off" spellcheck="false" writingsuggestions="false"></textarea>
</div>"""


def task_page(product, task):
    page = task['page']
    cuts, end = pieces(task)
    data = json.dumps({'blanks': cuts, 'end': end}, ensure_ascii=False).replace('<', '\\u003c')
    typed = ''.join(f'<dt>{e(b["label"])}</dt><dd>{e(page["example"]["blanks"][b["id"]])}</dd>'
                    for b in page['blanks'] if b['id'] in page['example']['blanks'])
    buttons = '\n'.join(f'<button type="button" data-ai="{e(ai["name"])}" data-url="{e(ai["url"])}">'
                        f'Copy and open {e(ai["name"])}</button>' for ai in product['ais'])
    return shell(product, page['title'], page['result'], f"""
<p class="label"><a href="./index.html">{e(product['name'])}: all five tasks</a></p>
<h1>{e(page['title'])}</h1>
<p>You get: {e(page['result'][0].lower() + page['result'][1:])}. <a href="#fill">Skip the example</a></p>

<h2>A finished example</h2>
<p class="muted">The people and companies are made up.</p>
<h3>What was typed</h3>
<div class="card" id="example">
<dl>{typed}</dl>
</div>
<h3>What the AI answered</h3>
<div class="card" id="example-answer">
{answer_html(task)}
</div>

<h2 id="fill">1. Fill in the blanks</h2>
<p>What you type stays on this page until you copy it. Leave out anything your company does not allow in AI tools.</p>
{''.join(blank_html(blank) for blank in page['blanks'])}

<h2>2. Copy and open my AI</h2>
<p>Pick the one you use. The button copies the finished prompt and opens the AI in a new tab.</p>
<div class="ais">
{buttons}
</div>
<p id="copy-status" class="status" role="status" aria-live="polite"></p>
<label for="prompt" class="hint">The finished prompt. It changes as you type.</label>
<textarea id="prompt" class="prompt" readonly autocomplete="off" spellcheck="false">{e(task['content'])}</textarea>
<noscript><p>The blanks and buttons need JavaScript. Without it, copy this prompt and add your text in your AI chat.</p></noscript>

<h2>3. Check this before you use it</h2>
<ul class="checks">{items(page['checks'])}</ul>

<footer>
<h2>Tell us how it went</h2>
{feedback(product)}
<script type="application/json" id="task">{data}</script>""", SCRIPT.strip())


def render(product, tasks):
    """Every page of the site, by its file name in docs/."""
    return {'index.html': start_page(product, tasks),
            **{task['page']['address'] + '.html': task_page(product, task) for task in tasks}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='exit 1 if docs/ differs from a fresh render')
    args = parser.parse_args(argv)
    pages = render(*load())
    if args.check:
        there = {path.name: path.read_text(encoding='utf-8') for path in DOCS.glob('*.html')}
        wrong = sorted(name for name in {*there, *pages} if there.get(name) != pages.get(name))
        if wrong:
            print(f'out of date in docs/: {", ".join(wrong)}; run python3 build.py', file=sys.stderr)
            return 1
        print(f'docs/ matches a fresh render of {len(pages)} pages')
        return 0
    for path in DOCS.glob('*.html'):
        if path.name not in pages:
            path.unlink()
    for name, text in pages.items():
        (DOCS / name).write_text(text, encoding='utf-8', newline='\n')
    print(f'wrote {len(pages)} pages to docs/')
    return 0


if __name__ == '__main__':
    sys.exit(main())
