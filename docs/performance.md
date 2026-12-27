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
