"""Ask two AI makers to do every made-up case, and keep their answers in tests/answers/.

    python3 tests/run_cases.py                 only the answers that are missing or belong to an older prompt
    python3 tests/run_cases.py what-changed    the same for one task
    python3 tests/run_cases.py --check         ask nobody, only show what is wrong with the kept answers

It needs the `claude` and `codex` commands, signed in. Use made-up cases only, never real customer text.
Chat AIs know today's date, so give a new case a coming date whose weekday is right.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

import answers  # noqa: E402
import build  # noqa: E402

CHAT = 'You are a helpful assistant in a chat app.'
OPENAI_MODEL = 'gpt-6.2-sol'


def anthropic(prompt, place):
    done = subprocess.run(['claude', '-p', '--model', 'sonnet', '--restricted', '--strict-mcp-config', '--tools', '',
                           '--setting-sources', '', '--disable-slash-commands', '--no-session-persistence',
                           '--system-prompt', CHAT, '--output-format', 'json'],
                          input=prompt, cwd=place, capture_output=True, text=True, timeout=240, check=True)
    said = json.loads(done.stdout)
    if said.get('is_error'):
        raise RuntimeError(said['result'])
    return ', '.join(said['modelUsage']), said['result']


def openai(prompt, place):
    (Path(place) / 'chat.md').write_text(CHAT, encoding='utf-8')
    out = Path(place) / 'answer.txt'
    subprocess.run(['codex', 'exec', '--ephemeral', '--ignore-user-config', '--ignore-rules', '--skip-git-repo-check',
                    '-s', 'read-only', '-m', OPENAI_MODEL, '-c', 'model_reasoning_effort=low',
                    '-c', 'project_doc_max_bytes=0', '-c', f'model_instructions_file={place}/chat.md', '-o', str(out), '-'],
                   input=prompt, cwd=place, capture_output=True, text=True, timeout=240, check=True)
    return OPENAI_MODEL, out.read_text(encoding='utf-8')


MAKERS = {'Anthropic': anthropic, 'OpenAI': openai}


def ask(job, again=True):
    task, case, maker = job
    prompt = build.fill(task, case['blanks'])
    try:
        with tempfile.TemporaryDirectory() as place:
            model, answer = MAKERS[maker](prompt, place)
    except (subprocess.SubprocessError, RuntimeError, ValueError, OSError) as error:
        if again:  # the tool gave no answer at all
            return ask(job, again=False)
        print(f'{task["page"]["address"]} {case["id"]} {maker}: {str(error)[:200]} '
              f'{str(getattr(error, "stderr", "") or "")[-300:]}', file=sys.stderr)
        return None
    return {'case': case['id'], 'maker': maker, 'model': model, 'prompt': answers.mark(prompt), 'answer': answer.strip()}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('tasks', nargs='*', help='addresses of tasks, such as what-changed')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    tasks = [t for t in build.load()[1] if not args.tasks or t['page']['address'] in args.tasks]
    jobs, kept = [], {}
    for task in tasks:
        name = task['page']['address']
        kept[name] = {(a['case'], a['maker']): a for a in answers.kept(name)}
        for case in answers.cases(name):
            for maker in MAKERS:
                old = kept[name].get((case['id'], maker))
                if not old or old['prompt'] != answers.mark(build.fill(task, case['blanks'])):
                    jobs.append((task, case, maker))
    if not args.check:
        print(f'{len(jobs)} answers to get')
        with ThreadPoolExecutor(16) as pool:
            for (task, case, maker), new in zip(jobs, pool.map(ask, jobs)):
                if new:
                    kept[task['page']['address']][case['id'], maker] = new
    wrong = 0
    for task in tasks:
        name = task['page']['address']
        rows = [kept[name][c['id'], m] for c in answers.cases(name) for m in MAKERS if (c['id'], m) in kept[name]]
        if not args.check:
            answers.path('answers', name).write_text(
                json.dumps(rows, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
        for problem in answers.problems(task):
            wrong += 1
            print(f'{name}: {problem}')
    print(f'{wrong} problems')
    return 1 if wrong else 0


if __name__ == '__main__':
    sys.exit(main())
