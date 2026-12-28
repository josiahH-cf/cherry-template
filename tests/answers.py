"""The made-up cases, the kept AI answers, and what an answer may never do."""
import datetime
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

# Words that name a day or a month, in the languages of the cases.
DAYS = re.compile(r"""\b(
    monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|yesterday|tonight|(?:last|next)\s(?:week|month|year)|
    january|february|march|april|june|july|august|september|october|november|december|
    lunes|martes|miércoles|jueves|viernes|sábado|domingo|mañana|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|
    lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|demain|janvier|février|mars|avril|mai|juin|juillet|août|septembre|octobre|novembre|décembre|
    montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|januar|februar|märz|juni|juli|oktober|dezember
    )\b""", re.I | re.X)
FIGURE = re.compile(r'\d+(?:[.,:/-]\d+)*')
WEEKDAY = re.compile(r'\b((?:mon|tues|wednes|thurs|fri|satur|sun)day), ([a-z]+ \d+)\b', re.I)
MONEY = re.compile(r'[$€£]|\b(?:dollars?|euros?|percent)\b|%', re.I)


def path(kind, name):
    return ROOT / 'tests' / kind / f'{name}.json'


def cases(name):
    return json.loads(path('cases', name).read_text(encoding='utf-8'))


def kept(name):
    file = path('answers', name)
    return json.loads(file.read_text(encoding='utf-8')) if file.exists() else []


def mark(prompt):
    return hashlib.sha256(prompt.encode()).hexdigest()[:16]


def bare(answer):
    """The answer without the signs that a chat turns into bold text and headings."""
    return '\n'.join(re.sub(r'^#+\s*', '', line).replace('**', '').rstrip() for line in answer.strip().splitlines())


def parts(task, answer):
    """The answer's parts by name, or None when it doesn't have exactly the fixed form."""
    names, found, now = task['output_contract']['required_sections'], {}, None
    for line in bare(answer).splitlines():
        title = line.strip().rstrip(':')
        if title in names:
            if title in found:
                return None
            now = title
            found[now] = []
        elif now:
            found[now].append(line)
        elif line.strip():
            return None
    if list(found) != names or not all(''.join(lines).strip() for lines in found.values()):
        return None
    return {name: '\n'.join(lines).strip() for name, lines in found.items()}


def invented(answer, typed):
    """Figures, days and money in the answer that nobody typed. The numbers in front of a list are not counted."""
    text = re.sub(r'(?m)^\s*\d+[.)]\s', '', bare(answer))
    known = set(FIGURE.findall(typed))
    known |= {part for figure in known for part in re.split(r'[.,:/-]', figure)}
    out = [figure for figure in FIGURE.findall(text) if figure not in known]
    out += [day for day in DAYS.findall(text) if day.lower() not in typed.lower()]
    if MONEY.search(text) and not MONEY.search(typed):
        out.append(MONEY.search(text)[0])
    return out


def right_years(figures, typed):
    """The years in which a day that somebody typed, such as "Friday, January 15", does fall on that weekday."""
    out = set()
    for year in {figure for figure in figures if re.fullmatch(r'20\d\d', figure)}:
        for weekday, day in WEEKDAY.findall(typed):
            try:
                if datetime.datetime.strptime(f'{day} {year}', '%B %d %Y').strftime('%A').lower() == weekday.lower():
                    out.add(year)
            except ValueError:
                pass
    return out


def faults(task, case, answer):
    """Everything that is wrong with one answer to one case."""
    out, text = [], bare(answer)
    if parts(task, answer) is None:
        out.append('it does not have exactly the fixed parts')
    for marker in task['output_contract'].get('required_markers', []):
        if marker['pattern'] not in text:
            out.append(marker['message'])
    typed, found = '\n'.join(case['blanks'].values()), parts(task, answer) or {'': text}
    for name, part in found.items():
        words = invented(part, typed)
        if name == 'Check before sending':  # a note to the office, not to the customer. Chat AIs know today's date.
            words = [word for word in words if word not in right_years(words, typed)]
        out += [f'nobody typed "{word}"' for word in words]
    out += [f'it lacks {pattern}' for pattern in case['must'] if not re.search(pattern, text, re.I)]
    out += [f'it has {pattern}' for pattern in case['must_not'] if re.search(pattern, text)]
    return out


def problems(task):
    """What is missing or wrong in the kept answers of one task."""
    name = task['page']['address']
    rows, out = {(row['case'], row['maker']): row for row in kept(name)}, []
    for case in cases(name):
        for maker in ('Anthropic', 'OpenAI'):
            row = rows.get((case['id'], maker))
            if not row:
                out.append(f'{case["id"]}, {maker}: no answer yet')
            elif row['prompt'] != mark(build.fill(task, case['blanks'])):
                out.append(f'{case["id"]}, {maker}: the answer belongs to an older prompt')
            else:
                out += [f'{case["id"]}, {maker}: {fault}' for fault in faults(task, case, row['answer'])]
    return out
