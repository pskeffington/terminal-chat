# Terminal Chat roadmap

The [Pi architecture](docs/architecture.md) supersedes the SSH room broker
proposal. The current candidate still uses two-peer SSH and Tk. All gates
below are open. Each gate requires the preceding gate and recorded evidence.
Keep legacy regression checks throughout migration.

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

## Evidence required for closure

For each gate record the revision, OS, architecture, Python and Ergo versions
where applicable, commands, expected and observed outcomes, failures and
skips. Separate simulations, CI and physical runs in the
[validation record](docs/validation.md). Use synthetic fixtures and redact
host identifiers and secrets. A skipped required check leaves the gate open.
