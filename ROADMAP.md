# Terminal Chat roadmap

The [Pi architecture](docs/architecture.md) supersedes the SSH room broker
proposal. The current candidate still uses two-peer SSH and Tk. All gates
below are open. Each gate requires the preceding gate and recorded evidence.
Keep legacy regression checks throughout migration.

## First operational priority — four stations in #general

Work through M11 and M12 first. As soon as the Pi listener is ready,
run this live check before expanding the UI, enabling DOT automation or
starting radio work. Existing terminal IRC clients may verify the server
while termchat room mode is under development. Record the client used.
Repeat with termchat for G13. This checkpoint closes no release gate.

1. Pi operator — start Ergo on the Pi LAN address, provision four separate
   human accounts and restrict #general to those accounts. Verify the
   server certificate and SASL login from each terminal. Leave SSH tunnels,
   DOT senders and both radio adapters out of the test.
2. Station operators — join simultaneously from the Pi 5 console, Arch,
   Mac mini and MacBook. Confirm four distinct participants on every
   roster. Send one unique synthetic marker per station in turn.
3. Require all 12 cross-station deliveries exactly once, excluding self
   echoes. Record a sender-by-receiver matrix. Disconnect the MacBook,
   verify the other three can still exchange messages, then reconnect
   and verify a fresh two-way exchange without replaying outbound text.
4. Record failures and skips in the [validation record](docs/validation.md).
   Keep the checkpoint open until all four physical stations pass. Preserve
   the G11 DOT contract and resume G14 after G13.

## M11 — Separate transport and freeze contracts

Define the outbound room adapter, connection states, queue limits, deadlines
and versioned DOT schema. Publish example requests, events and errors.
Keep endpoint.py as the entry point and freeze legacy Tk.

**G11 passes when** existing host, join and headless fixtures pass unchanged,
a fake room transport exercises both UI and DOT consumers without SSH, and
tests distinguish server acceptance, peer receipt and unconfirmed sends.
Reject malformed, oversized and partial inputs without polluting JSON stdout.

## M12 — Bring up the Pi service

Inventory ports, firewall, DNS and existing services. Pin and verify the
ARM64 Ergo build. Supply repeatable installation, certificate provisioning,
account revocation, service management, backup and rollback instructions.

**G12 passes when** the physical Pi survives a reboot and service failure,
two authenticated clients exchange messages with SSH unavailable to them,
and the service continues after the first client leaves. Verify only the
approved TLS listener is added. Reject plaintext, anonymous, revoked,
wrong-host, untrusted-CA and off-network connections. Record negotiated
capabilities, check existing services and demonstrate rollback in isolation.

## M13 — Deliver terminal rooms

Implement the [three-pane screen](docs/terminal-layout.md) in curses.
Support /join, /leave, /who, /help, /quit, direct messages and bounded
scrollback. Provide help without a TTY. Preserve explicit legacy commands.

**G13 passes when** two machines exchange room and private messages, a third
cannot see private traffic or restricted history, and membership changes
update the roster. Test expiry with controlled timestamps. Capture display-free
pseudo-terminal tests for normal and 80×24 layouts, keyboard focus, Unicode,
escape injection, resize during typing, unread counts and scrollback.
Verify cursor and shell restoration after quit, Ctrl-C and connection loss.

## M14 — Admit independent DOTs

Connect headless processes through dedicated accounts and the G11 schema.
Enforce target permissions, attribution, duplicate suppression and reply limits.

**G14 passes when** one human addresses DOT A, A replies to DOT B and B
responds once with correct attribution. Demonstrate no trigger from history,
self-echo, spoofed identity or repeated IDs. Verify no command execution,
no replay after reconnect and continued human chat when a DOT stalls or
exits. Exercise broken pipes, rate limits and revocation during a session.

## M15 — Qualify deployment and recovery

**G15 passes when** the MacBook (Apple Silicon), Mac mini (Intel), Arch Linux
and Pi ARM64 participate simultaneously using the Pi server without SSH.
Verify clean install, upgrade, restart, network interruption, certificate
rotation, protected restore and uninstall. Confirm no duplicate sends, no
unexpected SSH changes and no interference with other Pi services. Run the
repository regression and packaging checks. Refresh deployment and security
guides before changing defaults. Release signing and publication require
separate approval.

## Optional Meshtastic track

All radio gates are open. Defer M16 until the four-station check passes with termchat. G17
requires G16 and G11–G14. Later radio gates are sequential. G15 remains
independent and is required before radio deployment. Follow the
[adapter design](docs/architecture.md#optional-meshtastic-integration).

### M16 — Verify both interfaces

**G16 passes when** read-only checks identify two distinct physical nodes
via WisMesh LAN TCP and Arch USB. Record redacted firmware and adapter
versions, port, serial stability, compatible region, modem settings and
channel mapping. Verify reconnect and unchanged existing services. A LAN
ping or dashboard alone is insufficient.

### M17 — Receive through the Pi

**G17 passes when** each physical adapter delivers a test packet to the
authorized terminal room. Replay paired synthetic observations through
both adapters and require one displayed message with two receiver records.
Test cache expiry, conflicting IDs, same text with different IDs, hostile
control bytes, private traffic and unauthorized membership. Verify zero
outbound radio requests and no DOT triggers.

### M18 — Qualify explicit transmission

**G18 passes when** an operator exchanges unique test messages in both
directions over RF between WisMesh and Arch on an approved test channel.
Confirm reception at the opposite radio independently of LAN echoes.
Verify one submission per approved request and zero for ordinary chat,
oversize input, denied targets, expired requests and rate-limit violations.
Exercise lost acknowledgments and verify unconfirmed status without retry.

### M19 — Verify failover and rollback

**G19 passes when** loss of the WisMesh connection routes a fresh approved
send through Arch once. Interrupt an in-flight submission, restart the
coordinator, replay stale records and restore the primary. Require zero
automatic resubmissions. Disconnect USB and then both radios. Verify
offline status, continued human and DOT chat and clean adapter removal.
Repeat with internet access unavailable.

### M20 — Validate DOT isolation and release readiness

**G20 passes when** G15 and G19 pass, legacy and room DOT fixtures remain
green and one authorized, human-confirmed DOT request produces exactly
one radio submission. Require zero submissions from forged labels, radio
commands, history, self-echo, duplicate approvals, changed destinations,
revoked accounts and stalled DOTs. Verify bounded queues, clean JSON Lines
and no secrets or message bodies in logs. Document install and rollback
before enabling the optional integration.

## Evidence required for closure

For each gate record the revision, OS, architecture, Python and Ergo versions
where applicable, commands, expected and observed outcomes, failures and
skips. Separate simulations, CI and physical runs in the
[validation record](docs/validation.md). Use synthetic fixtures and redact
host identifiers and secrets. A skipped required check leaves the gate open.
