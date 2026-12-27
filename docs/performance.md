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
