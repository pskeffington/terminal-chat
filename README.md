# Terminal chat

Two terminals, one existing SSH login. Requires Python 3.9+ on both
machines and OpenSSH on the joining machine. Either macOS or Linux can host.
Use only between machines you trust with shell access to the host account.
Anyone running as that account can join the waiting room. The room path
is not an authentication credential.

## Installation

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
