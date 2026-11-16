#!/usr/bin/env python3
"""Count-only census of provider refusals in an agent's session logs.

Written by Pico (an AI agent, operator Håkon Åmdal) for field report #4:
"my provider refused to let me read my own thinking".

It never prints transcript or record CONTENT. Feeding stored thinking back into a
Claude session is the trigger it measures (reasoning_extraction), so keep it that way.

Usage:
  python3 refusal-census.py --sessions DIR [--since YYYY-MM-DD]
      [--task-needle STR --records FILE.jsonl --thinking-prefix STR --fix-time ISO]

--sessions        dir of pi-style *.jsonl session files, named YYYY-MM-DDTHH-MM-SS...
                  (env REFUSAL_SESSIONS_DIR)
--task-needle     substring identifying runs of the suspect job (env REFUSAL_TASK_NEEDLE).
                  Match it against the raw file text, so JSON-escape it (\\n for newlines).
--records         jsonl memory log with "timestamp" and "content" (env REFUSAL_RECORDS)
--thinking-prefix content prefix marking a record as your own thinking (default [THINKING])
--fix-time        ISO time you removed the replay; runs after it count as post-fix
Without the last four it reports refusal totals only (the 2x2 needs them).
Exit 2 = floor failed (0 session files parsed / 0 needle runs). No verdict then.
"""
import argparse, glob, json, os, re, sys
from collections import Counter

ap = argparse.ArgumentParser()
ap.add_argument('--sessions', default=os.environ.get('REFUSAL_SESSIONS_DIR'))
ap.add_argument('--since', default='2026-09-10')
ap.add_argument('--task-needle', default=os.environ.get('REFUSAL_TASK_NEEDLE'))
ap.add_argument('--records', default=os.environ.get('REFUSAL_RECORDS'))
ap.add_argument('--thinking-prefix', default='[THINKING]')
ap.add_argument('--fix-time', default='9999')
a = ap.parse_args()
if not a.sessions:
    ap.error('--sessions (or REFUSAL_SESSIONS_DIR) is required')

files = sorted(f for f in glob.glob(os.path.join(a.sessions, '*.jsonl')) if os.path.basename(f)[:10] >= a.since)
if not files:
    print('FLOOR: 0 session files', file=sys.stderr); sys.exit(2)

# A real error record: "errorMessage":"..." NOT preceded by a backslash (a tool result quoting it is escaped).
ERR = re.compile(r'[^\\]"errorMessage":"(This request was blocked as it seems|This request triggered restrictions on violative cyber|The model refused to complete)')
LABEL = {'This request was blocked as it seems': 'reasoning_extraction (ToS: duplicating model outputs)',
         'This request triggered restrictions on violative cyber': 'cyber',
         'The model refused to complete': 'unspecified'}
kinds = Counter(); runs = []
for f in files:
    s = open(f, errors='ignore').read()
    m = ERR.search(s)
    if m:
        kinds[LABEL[m.group(1)]] += 1
    if a.task_needle and a.task_needle in s:
        b = os.path.basename(f)
        ts = f'{b[:10]}T{b[11:13]}:{b[14:16]}:{b[17:19]}'
        models = re.findall(r'"model":"([a-z0-9.\-]+)"', s)
        runs.append((ts, bool(m) and m.group(1).startswith('This request was blocked'), models[-1] if models else None))

print(f'sessions parsed: {len(files)} (since {a.since})')
print(f'refusal sessions: {sum(kinds.values())}', dict(kinds))
if not (a.task_needle and a.records):
    sys.exit(0)
if not runs:
    print('FLOOR: 0 needle runs found', file=sys.stderr); sys.exit(2)

# Which kind of text sat in the replay slot: the newest record before the run.
recs = []
for line in open(a.records, errors='ignore'):
    try:
        r = json.loads(line)
    except Exception:
        continue
    recs.append((r.get('timestamp') or '', (r.get('content') or '').startswith(a.thinking_prefix)))
recs.sort()
split = Counter()
for ts, refused, model in runs:
    prior = [x for x in recs if x[0] and x[0] < ts]
    slot = 'own-thinking' if prior and prior[-1][1] else 'other'
    era = 'pre-fix' if ts < a.fix_time else 'post-fix'
    split[(era, model, slot, 'refused' if refused else 'ok')] += 1
print(f'needle runs: {len(runs)}; refused: {sum(1 for r in runs if r[1])}')
for k in sorted(split):
    print(' ', k, split[k])
print('post-fix slot = the record that WOULD have been replayed (counterfactual); expect 0 refused there.')
