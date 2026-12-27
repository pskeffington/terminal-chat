# Optimization contract

Codex owns this repository only, from 81e1402 (same tree as GitHub 1c984b2).
M0 records measurements before runtime changes. M1 optimizes framing. M2 bounds
transport and output. M3 evaluates window sizes. M4 stabilizes automation.
M5 checks compatibility and sustained integrity. M6 documents evidence.
Each phase depends on the previous tests and has a separate revertible commit.
Keep Python 3.9+, standard library, private sockets, strict SSH, ordered v2
frames and output-before-ack. Treat stalls, lost events or leaked resources
as failures. Record unavailable SSH, OS or CI checks separately.
