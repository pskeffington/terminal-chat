# Security model

## Pairing

A five-minute invitation carries a random nonce, network address, OS user,
application public key and SSH host public key. Compare both full SHA256
fingerprints directly on the other machine or over a separate authenticated
channel. The reply binds the invitation digest and adds its own nonce.
Approval consumes the pending invitation under an exclusive lock. The
issuer signs the exact reply with OpenSSH in the terminal-chat-pair-v1
namespace. The respondent activates trust only after receipt verification.
Copying an invitation alone does not grant login. An approved issuer may
already accept the respondent before the latter imports the receipt.
Keep clocks synchronized. Discovery is opt-in and never modifies trust.

## Login boundary

Each installation generates a dedicated Ed25519 identity with ssh-keygen
inside a private directory. Only the public key is shared. The private key
is unencrypted for unattended operation and protected by OS permissions.
Use disk encryption and protect the account. The app key maps to the local
user account through a restricted authorized key. There is no separate
OS security principal. Administrators, malware or other processes with the
same UID can read credentials, invoke the bridge or observe messages.
Use an isolated OS account if that boundary is required.

Setup validates sshd -T and examines the system configuration. It refuses
conditional Match rules, unknown includes, unsafe environment forwarding,
enabled tunnels and incompatible policies. It requires an unused supported
authorization file. Only an app-created file with the recorded digest is
replaced or removed. If both authorized_keys2 and authorized_keys are in
use, ask the host administrator for a compatible account. Existing SSH
policies, keys and account passwords are never rewritten. Recheck setup
after any administrator policy change. Custom sshd invocations that bypass
the system configuration are outside this model.

The [OpenSSH authorized key restrictions](https://man.openbsd.org/sshd.8)
disable forwarding, PTYs and user rc files. A forced command accepts only
the fixed terminal-chat-v2 request and checks the registered device before
opening a private local Unix socket. It rechecks authorization during the
session. The client ignores personal SSH config, disables the identity agent,
password and keyboard-interactive modes, uses one application key and pins
the peer Ed25519 host key with strict checking. It creates no new public
listener. No discovery response or reconnect can replace a pin.

## Incident response

Disconnect and revoke a lost device on each peer. Rotation archives the
local key in protected storage and clears trust. Retired public keys must
also be revoked remotely. Purge only when backups are no longer needed.
A changed host key requires fresh independent verification and pairing.
Do not bypass a mismatch. The GUI retries only interrupted sessions without
outstanding sends, up to three times. Unconfirmed messages are never replayed.
Messages remain in bounded GUI scrollback during a session. The program
writes no transcript. OS terminal history, clipboard managers, screenshots,
SSH logs and external DOT behavior remain separate exposure surfaces.

## Release trust

The release pin and pairing keys serve separate purposes. The bootstrap
package must be authenticated independently before use. Updates verify
the signed ZIP before reading the allowlisted payload and reject equal
or older versions. Only explicit rollback activates a retained old version.
Signing credentials and operator approval material stay outside Git.
