# Terminal Chat roadmap

The product is a full-screen, keyboard-driven chat room inside the terminal.
Run `termchat` from Bash on either machine. Stay in that terminal until
you leave the room and return to the same shell. IRC is the interaction
model. Keep OpenSSH and the existing DOT interface.

## Pi-Chat preview

[Pi-Chat](PI_CHAT.md) is the primary shared-room path. One foreground
Pi connector serves #lan through the paired SSH gate. Clients look up
pi-connector.local using OS mDNS. Preserve JSON Lines and legacy two-peer
commands. Validate this path before expanding room scope.

The milestones below are acceptance targets. Remaining work includes
guided first pairing, human and DOT role labels, agent reply budgets,
cross-device tests and signed upgrades. Desktop-first launch is retired.

## M11 — Make the terminal the default

- Route interactive no-argument startup in endpoint.py to a standard-library
  curses view. Keep painting and keyboard handling separate from transport.
  Preserve explicit host, join, legacy CLI and headless JSON Lines commands.
  With no TTY, show command help on stderr instead of starting a screen.
- Provide pairing, fingerprint confirmation, trusted-device selection,
  host and join from the keyboard. Reuse the restricted SSH gate and registry.
  Keep one-action startup for paired devices. Launchers may open a terminal.
  Remove Tk from the required install, launch and autostart paths. Retire
  the desktop UI after equivalent workflows pass. No browser or GUI fallback.
- Test with a pseudo-terminal without a display server or Tk. Verify normal
  exit, Ctrl-C, failed connection and unexpected disconnect restore terminal
  settings, cursor and shell prompt. Keep JSON stdout free of screen output.

## M12 — Build the room screen

- Show the room name, connection state and local identity across the top.
  Use the center for a scrolling transcript with timestamps, nicknames and
  distinct human, DOT and system labels. Show participants at the right.
  Collapse the roster behind `/who` at 80×24.
- Keep a persistent editable prompt at the bottom. Incoming messages and
  resizes must preserve drafts, cursor position and scrollback position.
  Support Page Up/Down, unread counts, Enter to send, /help and /quit.
  Bound history in memory. Render untrusted text and names safely.
- Verify two paired machines can swap roles. Exercise long Unicode lines,
  escape sequences, rapid traffic, small windows and interrupted typing.

## M13 — Bring multiple DOTs and humans into one room

- Start with one shared room per host. Add a host-side broker over private
  Unix sockets and restricted SSH sessions. Keep the existing two-peer
  protocol interoperable. Specify and version any new room events before
  implementation. Do not add a public listener or require an IRC server.
- Assign identities from authenticated sessions. Authorize room membership,
  announce joins and departures, and implement /join, /leave and /who.
  A nickname or room name grants no access. Isolate slow participants with
  bounded queues. Document ordering, disconnects and delivery semantics.
- Let independent DOT processes participate through headless JSON Lines.
  Include sender, room and message ID in versioned room events. Treat DOT
  output as chat text. Never execute it as shell or local slash commands.
  Suppress self-echo triggers and rate-limit automated replies.
- Demonstrate one human and two DOTs in the same room. Address DOT A,
  observe its reply to DOT B and B's response in the transcript. Verify
  attribution, no reply loop, no automatic replay and continued chat after
  one DOT exits. Test rejected membership and a stalled consumer.

## M14 — Validate deployment on either end

Run existing regression checks plus display-free install, upgrade, pairing,
room and uninstall tests. Verify Linux and Apple Silicon macOS over real
SSH in both directions, then Raspberry Pi OS ARM64 over a terminal-only
session. Record simulated, CI and physical results separately. Update
installation docs and release packaging before promoting the terminal build.
