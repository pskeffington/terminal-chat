# Validation evidence

Local source started at 81e1402, tree-identical to public 1c984b2. GitHub
commits use the public ancestry. File tree hashes were checked during export.

| Phase | Local | Public | Evidence |
|---|---|---|---|
| M0 | 77c6733 | 9249e46 | 9 initial tests, results/m0.json |
| M1 | dcefcd4 | 61b5e58 | 11 tests, results/m1.json |
| M2 | 5eb3430 | c5a901e | 14 tests, results/m2-vector.json |
| M3 | 1ec6c90 | 7d9cbfd | 30 simulated cases in results/windows.json |
| M4 | 20e3f7a | 098d9d5 | 17 tests, results/sustained.json |
| M5 | bddb649 | 9737463 | 23 tests, results/ci-m5.json |
| M5 paired | 7bf5a55 | f59d980 | 24 tests, results/ci-paired.json |

Run from the checkout root with a clean working tree.

```sh
python3 -m unittest discover -v
python3 bench.py
python3 bench.py --count 50000
python3 windows.py
git diff --check
```

All four jobs in [the paired run](https://github.com/pskeffington/terminal-chat/actions/runs/52069653496)
passed on Linux x86-64 and macOS arm64 with Python 3.9 and 3.15. Each ran
24 tests and checked 50,000 sends in each direction with exact payload,
sequence, receipt count and shutdown assertions. No missing, duplicate or
out-of-order events were observed. See performance.md for tail regressions.
The local Linux sandbox denied pathname socket bind. That lifecycle test
skipped locally and ran in CI, where a bind failure fails the job.

Independent review identified a stalled incomplete frame and reverse
starvation under congestion in M4. M5 added a fragment deadline and space
for reverse ACKs. Tests cover both, plus fragmented UTF-8, randomized
boundaries, interrupted writes, stalled consumers, a v2 transcript, descriptor
restoration, reaped child processes, private room cleanup and SIGTERM.
The CLI tests substitute a child for SSH. The room test uses a real private
Unix socket and the local bridge. The sustained run uses socketpairs.
None of these exercise remote authentication, SSH encryption or a network.

## Live SSH check — BLOCKED

No authorized SSH test destination was available. Use two authorized machines
with verified host keys and the checkout in ~/github/terminal-chat. Start
python3 chat.py host on one and keep its stdin open. Run the following from
the other using its actual destination and the printed fresh room.

```sh
python3 smoke.py USER@HOST /tmp/termchat-XXXXXXXX
```

Require PASS, matching text, clean exits and removal of the room. Swap
roles and repeat. Check bidirectional replies in fresh interactive and DOT
sessions. Record OS, Python, revision and SSH measurements separately.
No live SSH result or deployment approval is implied by the CI results.
