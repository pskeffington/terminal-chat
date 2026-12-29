# Terminal Chat

Terminal Chat connects two people or DOT processes through OpenSSH. Either
endpoint can host. The desktop app uses private Unix sockets and the same
terminal-chat/2 protocol as the command line.

**Release status** — Candidate source is available. Signed installers are
pending release approval and physical validation. Do not install unsigned
CI builds on production systems.

## Pi-hosted rooms · planned

The [architecture](docs/architecture.md) makes the Raspberry Pi the always-on
Ergo IRC server. Humans and DOTs will connect directly over verified TLS
without SSH or a desktop session. The [roadmap](ROADMAP.md) defines the
acceptance gates and preserves the [terminal layout](docs/terminal-layout.md).

The optional [Meshtastic integration](docs/architecture.md#optional-meshtastic-integration)
will use a LAN WisMesh Station and an Arch USB node. Radio transmission
requires explicit authorization. Human and DOT rooms remain independent
of radio availability. [G16–G20](ROADMAP.md#optional-meshtastic-track) are open.

The instructions below apply to the current two-peer SSH candidate. Pi room
mode has not been deployed or validated by this documentation change.

## Desktop setup for the current candidate

Once a signed release is available, verify it as described in the
[deployment guide](docs/deployment.md). Use the same release on both devices.

| System | Start installation |
|---|---|
| Garuda, Arch, Ubuntu or Debian x86-64 | Extract the Linux archive and open Terminal-Chat.desktop |
| Apple Silicon macOS | Mount the DMG and open Terminal Chat.app |
| Raspberry Pi OS ARM64 | Open the ARM64 Debian package in the package manager, then launch Terminal Chat |
| Verified local source or extracted archive | Run ./install.sh, then open the installed launcher |

Approve required dependencies and choose **Pair Device**. Check the policy
prompt before starting system SSH. On macOS, enable Remote Login for your
account if prompted. An existing usable SSH server on each host is required.

1. On A, enter A’s reachable address and select **Create invitation**.
2. On B, enter B’s address. Paste the invitation or import its QR image.
   Compare both fingerprints directly with A’s screen before approving.
3. Return the reply to A. Compare B’s fingerprints on both screens and
   approve on A. Transfer the signed receipt back to B.
4. Within five minutes finish the exchange. Choose **Host Conversation**
   on either computer, then **Join Conversation** on the other.

With one trusted device, Join selects it automatically. With several,
select the peer under **Trusted Devices**. The pinned keys stay fixed if
you update its address. Disconnect before switching roles. The app can
retry interrupted connections without resending messages.

## Terminal and automation

The user launcher is ~/.local/bin/termchat. Use that path if your shell
does not already include ~/.local/bin. Typical commands after pairing are

```sh
termchat host
termchat join
termchat --json host
termchat --json join
termchat doctor
```

Run one side per computer. For DOTs, wait for ready before writing a
JSON line such as `{"text":"status?"}`. Drain both output streams.
See the [command reference](docs/deployment.md), [security model](docs/security.md)
and [validation record](docs/validation.md).

## Legacy checkout mode

The following commands use a conventional SSH login with shell access.
Only use this mode between machines trusted with that access. The desktop
app and paired termchat commands use their own restricted keys.

For a fresh installation on each system, run

```sh
mkdir -p ~/github
git clone https://github.com/pskeffington/terminal-chat.git ~/github/terminal-chat
cd ~/github/terminal-chat
python3 --version
python3 -m unittest discover -v
```

No pip packages are needed. The remote login must find python3 and the
checkout at the path above. Use an existing SSH service on the host.

## SSH setup

Place this checkout at ~/github/terminal-chat on both machines. To transfer
a committed snapshot from Linux to a Mac that already accepts SSH, first
verify the Mac's SSH host key fingerprint directly on the Mac with
`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`. Compare the matching
key type and fingerprint on first login with `ssh USER@MAC`. Stop on mismatch.
Then from the Linux checkout, replacing USER@MAC with the verified destination,
run the following for a fresh installation.

```sh
git archive HEAD | ssh -oStrictHostKeyChecking=yes USER@MAC 'mkdir -p ~/github && mkdir ~/github/terminal-chat && tar -xf - -C ~/github/terminal-chat'
```

## Chat

On the host, logged in as the account used by SSH, run

```sh
cd ~/github/terminal-chat
python3 chat.py host
```

On the other machine, change to the same checkout directory and run the
printed join command with USER@HOST replaced by your verified SSH destination.
The joining machine must already know the host key. Wait for Connected.
Press Enter to send a line and type /quit to disconnect. Restart host for
a new conversation. Ctrl-C cancels a waiting host.

The host opens a private Unix socket under /tmp. SSH carries messages to
a helper running under the host login. No extra TCP listener or chat log.
Terminal scrollback and any session recording still apply. Use UTF-8.
Incoming lines can interrupt the display of an unfinished draft. Lines over
4096 bytes terminate the session. Test locally with `python3 -m unittest -v`.

## Check the connection

Use the same version on both computers. Start a fresh host as above and
leave its input open. From the second machine run the following with the
actual host and current room. This requires a verified host key and working
noninteractive SSH login. It sends one test message and closes the room.

```sh
python3 smoke.py USER@HOST /tmp/termchat-XXXXXXXX
```

Check for PASS and the test message on the host. Start a new room to chat.
Use /help for commands and //quit to send the literal text /quit.
An interrupted connection requires a fresh room. No automatic replay.

## DOT interface

Run either or both ends with JSON Lines on stdin and stdout.

```sh
python3 chat.py --json host
python3 chat.py --json join USER@HOST /tmp/termchat-XXXXXXXX
```

Keep stdin open and read stdout continuously. Diagnostics go to stderr.
The host first emits a waiting event with the room path. After ready,
write one UTF-8 JSON object per line, for example `{"text":"status?"}`.
The text must be a single line up to 4096 UTF-8 bytes. Slash commands
are literal in this mode. EOF requests shutdown. Sample sender events follow.

```json
{"event":"ready"}
{"event":"delivered","id":1}
{"event":"closed"}
```

The receiver emits `{"event":"message","id":1,"text":"status?"}`.
Each direction numbers messages from 1 per session. Delivered means the
other chat process flushed the message to stdout. It gives no guarantee
that a person read it or a DOT acted on it. Track outstanding IDs, including
when the other side closes first. Treat missing acknowledgments as unknown.
Use application-level IDs for deduplication before retrying. Treat received
text as untrusted data and never evaluate it as shell commands.

The protocol checks versions before sending input, allows up to 64 messages in
flight and uses 30-second timeouts for handshake, transport writes, pending
acknowledgments and closing. Idle sessions can stay open. JSON mode uses
SSH batch authentication. The SSH account retains normal shell privileges.
This application provides no restricted chat-only account. An SSH administrator
or another process under that account can observe messages. Terminal input
uses normal line editing and local echo. Do not type credentials into chat.

## Operating notes

A DOT can submit one message and close its input after joining a waiting host.

```sh
printf '%s\n' '{"text":"status?"}' | python3 chat.py --json join USER@HOST /tmp/termchat-XXXXXXXX
```

For a conversation keep the input pipe open, wait for ready, then write one
object per line. Read both streams concurrently. On a nonzero exit inspect
the error category and unconfirmed count on stderr. A closed receiver can
leave an incomplete final record. Restart both ends with a fresh room.

- [Wire protocol, DOT events and exit codes](docs/protocol.md)
- [Performance, window selection and measurement limits](docs/performance.md)
- [Validation and live SSH checklist](docs/validation.md)
