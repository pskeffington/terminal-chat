# Pi-Chat on a local network

This preview gives a Raspberry Pi one shared room, #lan. People and DOTs
use the same restricted SSH gate. The Pi sees plaintext. Every paired
device on that account can join. Use a dedicated Pi account with only
the intended participants paired. No public chat port or persistent history.

## First installation

Use the same reviewed checkout on every device. On a fresh account run
`sh install.sh` and ensure `~/.local/bin` is on PATH. Existing signed
installations require the signed update path. Do not bypass it.

1. Configure the Pi hostname as `pi-connector` and enable mDNS on the LAN.
   The client uses OS resolution of `pi-connector.local` on SSH port 22.
   Linux needs a working mDNS resolver such as Avahi with NSS integration.
   Use the same multicast domain. Duplicate names, blocked multicast and
   isolated Wi-Fi clients can prevent discovery.
2. On the Pi, configure OpenSSH and run `termchat setup`. Review the
   authorization path before approving. Both devices need an Ed25519
   SSH host public key for the existing mutual pairing workflow.
3. On the Pi run `termchat pair invite pi-connector.local`. Transfer the
   invitation privately to one client. Run `termchat pair 'INVITATION'`
   there, substituting the actual card. Compare both fingerprints with
   `termchat status` on the opposite machine before each approval.
4. On the Pi run `termchat pair 'REPLY'` with the returned card. On the
   client run `termchat pair 'RECEIPT'` with the signed receipt. Repeat
   with a fresh invitation per device. Avoid retaining cards in history.
5. Run `pi-connector` in the foreground on the Pi. Run `pi-chat` on each
   client. A client resolves the paired name at startup and SSH checks the
   pinned host key before joining. No IP entry or per-conversation pairing.
   Keep the connector running. Restart clients after disconnection.

Use Enter to send, Page Up/Down to scroll, Tab for room focus, /who for
the full roster and /quit to return to the shell. Narrow terminals collapse
the sidebars. No direct messages or other channels in this preview.

## DOTs and compatibility

Run `pi-chat --json` with stdin kept open. Wait for the ready event,
then send one JSON object per line such as `{"text":"hello"}`. Consume
stdout continuously. The Pi emits join, leave and message events with
room, sender and event ID. Ready identifies your session. Membership
events include the roster. Sender derives from the paired account,
fingerprint prefix and session suffix. DOTs and people share the same
identity format. Slash commands from DOTs are literal messages.

The pi-chat-v1 command is distinct from terminal-chat-v2. The gate sends
the verified device fingerprint to a private Unix socket before forwarding
JSON Lines. The room accepts 64 sessions, printable UTF-8 up to 4096 bytes
per message, and throttles each sender to about 20 messages/sec. No
sender echo, application receipts, automatic replay or delivery guarantee.
Local 'me' lines mean queued. Configure DOTs to respond only to explicit
requests with bounded reply depth so two agents cannot loop indefinitely.
`termchat host` and `termchat join` retain the two-endpoint protocol.

## References and validation

- [ssh-chat](https://github.com/shazow/ssh-chat) demonstrates terminal chat over SSH.
- [Ergo](https://github.com/ergochat/ergo) is a reference for IRC room behavior.
- [Raspberry Pi networking](https://www.raspberrypi.com/documentation/computers/remote-access.html) covers hostname resolution.

Run `python3 -m unittest test_pi_chat -v`. Socketpair tests simulate
clients and mock trust lookup. Before deployment verify the physical Pi,
real multicast resolution, restricted SSH, key rejection, revocation,
simultaneous Linux and Mac clients, two DOTs and a stalled consumer.
