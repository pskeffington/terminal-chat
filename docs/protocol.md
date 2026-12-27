# terminal-chat/2

Both endpoints send ASCII terminal-chat/2 followed by LF before accepting
input. Each record ends in LF. M, space and zero to 4096 valid UTF-8 bytes
deliver one message. LF cannot appear inside text. A acknowledges the oldest
outstanding message after the receiver writes its entire event to stdout.
A successful write does not prove a human read it, a DOT processed it or
a downstream system persisted it. Q stops admission and requests the other
endpoint's Q. Send F after receiving Q and draining pending output and ACKs.
Both sides exchange Q and F even during simultaneous shutdown. Missing F,
unknown frames and unsolicited receipts fail the session. Never replay
automatically. Numbers are local per-direction counters, starting at one.
The sender permits 64 outstanding messages. No negotiation is required.

## JSON Lines

Use --json before host or join. Drain stdout and stderr concurrently.
Each stdin line contains an object with a string text field. Literal slash
commands are data. Limit encoded input to 24,704 bytes plus LF and decoded
text to 4,096 UTF-8 bytes. EOF submits any last partial line and requests
closure. Wait for ready and keep stdin open for replies. The stdout events are

- waiting includes room, only on host while accepting one connection
- ready confirms the version exchange
- message includes id and text from the other side
- delivered includes the id acknowledged by the peer
- closed reports completed protocol shutdown

A failing command attempts one JSON diagnostic on stderr, for example
`{"event":"error","category":"transport","code":5,"unconfirmed":1}`.
SSH can also issue plain diagnostics on stderr. Check the process exit code
even if stderr was full. A stalled or broken pipe may leave a partial record.
Discard incomplete records. Exit 0 means success, 2 input or usage, 3 protocol,
4 timeout, 5 transport or OS failure, 130 interrupt or SIGTERM.
Unconfirmed counts locally admitted messages without a parsed receipt,
including queued writes. It excludes unread stdin and does not prove loss.
Track submitted IDs yourself, including on premature closure. Create a new
room and explicit new requests for each reconnect.
