# Performance methodology

Run python3 bench.py in a fresh process at each phase. The recorded HEAD
is the parent before committing the benchmark and changes together. Source
hashes identify the measured working tree. No SSH is involved.
Parser rates are median frames/s over five runs of roughly 200,000
8-byte frames each, including fresh buffer and list allocation.
The Unix socketpair links two fresh machine-mode session subprocesses.
ACK latency in microseconds includes local pipes and JSON, one ping at
a time, discarding 100 warmups and taking nearest ranks over 900 samples.
Then two producers and two consumers check every sequence, payload, count
and receipt in both directions. Rate includes harness overhead. Child CPU
(user plus system seconds) and max child RSS (KiB) include startup,
latency and throughput, excluding harness work. Host scheduling adds noise.

## Window experiment

Run python3 windows.py. A real sender pipes 128 eight-byte texts over a
socketpair to a synthetic receiver. Up to five cases run concurrently.
The receiver schedules each ACK one simulated RTT after parsing M. Tail
samples time receipt to ACK dispatch, excluding the return path and stdin
queue. Rate includes that sender's startup after ready through last ACK
dispatch. Peak outstanding wire bytes count framed payloads pending at the
receiver, excluding Python overhead. This is a delay simulation with no
bandwidth limit or packet loss. It does not measure SSH latency.

Use the smallest tested window reaching 90% of the fastest rate at every
delay. Only 64 qualified. At 250 ms, 64 gave 252.32 messages/s versus
15.91 with four. Maximum logical outstanding bytes rise from 16,396 to
262,336 at full frame size. Sender retains deadlines instead of payload
copies after writing. Queue high water remains separate. The old four-slot
case stays in the unsent-input regression. The default affects local
admission only and requires no wire negotiation.

## Results

[Paired CI run](https://github.com/pskeffington/terminal-chat/actions/runs/52069653496)
used the fixed baseline 9249e46 and candidate f59d980 in the same job.
Each row shows the median of three runs per version. The first record for
each job in [ci-paired.json](results/ci-paired.json) is the separate 100,000
message run, then three baseline/candidate pairs of 10,000 messages each.
Units are frames/s for a batch of 512, messages/s for duplex throughput,
microseconds for latency, seconds for CPU and KiB for RSS.

| Runner and Python | Version | Batch | Duplex | p50 | p95 | p99 | CPU | RSS |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Linux x86-64 3.15.2 | Before | 1877283 | 70332 | 51.1 | 56.9 | 66.9 | .347 | 21960 |
| Linux x86-64 3.15.2 | After | 24079143 | 138797 | 43.3 | 58.2 | 71.7 | .196 | 21920 |
| macOS arm64 3.15.3 | Before | 1990496 | 86915 | 66.8 | 100.2 | 137.6 | .310 | 14272 |
| macOS arm64 3.15.3 | After | 19064805 | 158117 | 63.2 | 93.6 | 126.3 | .198 | 14448 |
| Linux x86-64 3.9.25 | Before | 1539538 | 37823 | 94.6 | 112.8 | 138.2 | .632 | 8880 |
| Linux x86-64 3.9.25 | After | 13969570 | 69556 | 101.4 | 130.9 | 147.2 | .380 | 8868 |
| macOS arm64 3.9.13 | Before | 1740469 | 71248 | 76.0 | 88.8 | 114.0 | .349 | 9392 |
| macOS arm64 3.9.13 | After | 13161267 | 101829 | 69.9 | 134.1 | 219.4 | .244 | 9552 |

Batches improved 7.6–12.8× and single-frame rates improved 1.28–1.97×.
Duplex rates rose 43–97%. CPU fell on all four. Latency did not improve
uniformly. On macOS 3.9 the three candidate p99s were 99, 219 and 241 µs
against 183, 99 and 114 µs. The observed increase deserves monitoring.
Three pairs cannot isolate runner jitter or predict tail behavior over SSH.

Local Linux runs under a restricted shell varied widely. In results/ the
repeat-before and repeat-after files alternate baseline 77c6733 and bddb649
in separate worktrees. Their median rates were 19,927 and 20,903 messages/s.
The first M2 experiments fell below the initial baseline. Compare final
paired results instead of attributing improvements to one change. m2.json
predates vectored writes and transport.py hashing. For published checkouts
use GitHub commits from docs/validation.md rather than local history IDs.

## Backpressure

Each direction pauses input at 64 KiB of pending output. These are watermarks,
not hard allocation limits. One 4096-byte read can expand into many JSON
events. The bridge reads at most 8192 bytes per turn. The endpoint reserves
another 8192 bytes for reverse ACK traffic, then applies backpressure.
The parser keeps a bounded suffix and one input batch. Deadline checks
cover incomplete network frames, oldest unacknowledged send, each queued
write, handshake and close. Idle waiting is allowed. A blocked regular file
or kernel device that ignores nonblocking flags is outside these pipe,
terminal and socket guarantees. SSH results remain unavailable.

## Endpoint regression checks

The [M10 validation run](https://github.com/pskeffington/terminal-chat/actions/runs/52072764188)
retained the fixed M0 baseline and three paired trials on each runner.
The table shows median local duplex messages/s and p99 receipt latency
in microseconds. Endpoint application and SSH startup are outside the timed
socketpair path. These comparisons do not establish physical network rates.

| Runner | Before msg/s | After msg/s | Before p99 | After p99 |
|---|---:|---:|---:|---:|
| Ubuntu 3.9 | 66405 | 125735 | 65.0 | 60.7 |
| Ubuntu 3.15 | 24335 | 70665 | 177.1 | 179.5 |
| macOS arm64 3.9 | 40698 | 66679 | 290.1 | 311.5 |
| macOS arm64 3.15 | 53333 | 121182 | 349.2 | 332.8 |

The short-frame parser remained over 8× the original baseline across these
four paired trials. Throughput improved on every runner. Tail latency rose
in two jobs. The separate SSH fixture evaluates correctness, not latency.
