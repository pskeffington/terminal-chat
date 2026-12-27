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

## M7–M10 validation

The [hosted validation run](https://github.com/pskeffington/terminal-chat/actions/runs/52072764188)
at d1b1551 passed all eight jobs. See [the machine-readable record](results/ci-endpoints.json).
These jobs covered the following parts of deployment.

| Environment | Scope | Result |
|---|---|---|
| Ubuntu x86-64 and macOS arm64, Python 3.9 and 3.15 | 38 tests and 100,000 verified socketpair messages in each job, plus paired benchmark trials | PASS |
| Hosted Ubuntu x86-64 | Real ssh client and sshd -i over process streams, restricted command delivery, denial of shell, unknown key, wrong host key and revoked device | PASS |
| Hosted Ubuntu x86-64 | Tk navigation under Xvfb and three transient systemd unit restarts with socket cleanup | PASS |
| Hosted Ubuntu ARM64 | Build and inspect Debian package, install using dpkg, bootstrap user files, repeat install, purge user credentials, remove package | PASS |
| Hosted macOS arm64 | Build app and disk image, verify image checksum, bootstrap and restart a disposable LaunchAgent and remove it | PASS |
| Local restricted Garuda x86-64 | 36 tests passed, two Unix bind tests skipped, 100,000 messages verified | BLOCKED for two checks |

The local source for this run was d8668d0. Local commands included
python3 -m unittest discover -q, python3 bench.py --count 50000,
desktop-file-validate Terminal-Chat.desktop, sh -n install.sh and
python3 package.py. All exited 0. The [Garuda benchmark](results/garuda-endpoints.json)
records the environment. A separate temporary HOME check ran ./install.sh
twice, doctor and uninstall --purge-credentials, all with exit 0.
GIO invoked a harmless replacement installer from a directory containing
spaces and passed --launch. No real user home was provisioned.

Paired endpoint tests reverse roles with two isolated homes, real Unix
sockets and a substituted SSH command. The separate SSH job runs an
isolated sshd configuration with a test-only HOME and process streams.
No live TCP login or cross-network performance was measured. The systemd
test uses a transient unit under the runner UID. The launchd fixture uses
a disposable program. Neither establishes a successful physical boot.
Temporary Ed25519 keys exercised signed upgrades, tampering rejection,
rollback and release signature verification. No production key was used.

Failures found and corrected included macOS directory alias comparisons,
a missing directory in Debian archives, a stale socket after group
termination, shell quoting in the desktop file and too-early SSH stream
closure in the test harness. Independent code review rechecked the forced
command, host policy restrictions, signed downgrade rejection, device
identity checks, approval journal, handler ownership and GUI disconnect
changes. The latest review was by inspection.

### Physical and release gates

**BLOCKED.** No physical Garuda or Debian desktop, M3 Mac or Raspberry Pi
OS installation has been demonstrated. Before signing an approval, record
OS and hardware identifiers, installed version and artifact digest, first
launch and OS prompts, QR and manual pairing, independent fingerprint
confirmation, both directions over a real LAN, interrupted connection
recovery, revocation, service restart after login, updates and complete
uninstall. Include strict SSH policy and installer trust checks on each
target. Never place private keys or message contents in the evidence.

A hosted Apple Silicon runner does not verify M3 hardware. An Ubuntu ARM
runner does not verify Raspberry Pi OS. Successful DMG verification checks
image integrity only. Production signatures, Apple notarization and GitHub
release publication have not occurred.
