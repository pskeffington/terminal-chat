# Deployment contract

Codex owns M7–M10 on top of 551e470 (public 6edf500). Preserve v2,
OpenSSH and the existing Linux/macOS matrix. Validate install and recovery
in disposable homes, then pairing, access controls, UI and packaging in
separate commits. No deployment to production machines. Missing platform,
SSH or signing evidence blocks the release candidate.

## Installation and prerequisites

Use the signed Linux tarball, Apple Silicon DMG or ARM64 Debian package from
the [release page](https://github.com/pskeffington/terminal-chat/releases).
The version in this checkout is a candidate identifier. A Git commit or a
successful build alone does not establish release approval.

Validate the signed checksum list against an independently provisioned
OpenSSH allowed-signers file. Its entry must be `release ssh-ed25519 KEY`
with the real Ed25519 public blob from the release operator. Download the
artifact, SHA256SUMS and SHA256SUMS.sig together. For example, on Linux

```sh
ssh-keygen -Y verify -f /path/to/allowed_signers -I release -n terminal-chat-release -s SHA256SUMS.sig < SHA256SUMS
sha256sum --ignore-missing -c SHA256SUMS
```

Require successful verification and an OK entry for your exact file.
On macOS compare `shasum -a 256 FILE` to the authenticated list and check
the macOS publisher prompt. Never override Gatekeeper or desktop trust
warnings. Managed deployments can perform these checks before delivering
a verified installer. First-download verification still requires trusted
distribution or this independent operator step.

Open the platform launcher as your own user. Some desktops require marking
the verified .desktop file executable or allowing launch. Keep the entire
extracted directory together. For a terminal-only install run ./install.sh.
Do not pipe downloads to a shell. The script checks OS and CPU, Python 3.9+
and OpenSSH tools. GUI mode requires Tk. Package installation prompts before
using apt, pacman or the signed Python.org macOS installer. Optional QR
tools are qrencode and zbarimg. Apple package identity follows the
[Python Software Foundation signing information](https://www.python.org/downloads/).
There are no pip dependencies. The native launcher calls local Python.

Use an existing host Ed25519 key and system OpenSSH server on port 22.
Both hosts need a local account permitted by their respective SSH services.
Approving SSH installation or startup can expose existing accounts under
their existing policies. The application never changes router rules.
On Linux the startup prompt requests a start, without enabling boot startup.
Use Remote Login in macOS Sharing settings. No personal SSH key or login
password is exchanged during paired chats. See [security](security.md)
for unsupported policies and account boundaries.

## Command reference

| Command | Behavior |
|---|---|
| termchat | Open the desktop app |
| termchat install | Recheck and repair the current user installation |
| termchat setup | Inspect SSH policy and activate app-owned authorizations |
| termchat host | Wait for a trusted endpoint |
| termchat join [DEVICE] | Join by device fingerprint or use the sole peer |
| termchat pair invite ADDRESS | Create an invitation for this machine |
| termchat pair CARD ADDRESS | Import a card and confirm peer fingerprints |
| termchat pair discover | List optional untrusted mDNS hints |
| termchat devices | Show approved devices and fingerprints |
| termchat revoke DEVICE | Remove one device and synchronize the managed grant |
| termchat rotate --confirm | Retire the current identity and clear local trust |
| termchat status or termchat doctor | Show installation, SSH and trust readiness |
| termchat service login | Register desktop launch at login |
| termchat service headless /absolute/DOT | Run an approved executable against JSON stdin/stdout |
| termchat service off | Remove the managed user service |
| termchat update FILE.zip | Verify the adjacent .sig and activate a newer release |
| termchat update --rollback | Exchange active and previous versions |
| termchat uninstall | Remove managed grants, startup integration, versions and user launchers |
| termchat uninstall --purge-credentials | Also erase device identity, retired keys, registry, settings and release pin |

Use --json before host or join for automation. Device means the complete
SHA256 fingerprint printed by devices. Prefer the GUI for cards on shared
computers because command arguments may remain in shell history. After
approval use the same card import action to transfer the receipt. Only one
pairing is pending per device. Starting another replaces it. If the receipt
is lost, revoke the incomplete pairing before starting over.

## Services and recovery

Linux uses a systemd user unit. Raspberry Pi OS uses the same headless
mode. macOS uses a LaunchAgent in the logged-in user's GUI domain. These
services operate within the user's session. A Pi that must start before
login needs an administrator-provisioned user manager. No system-wide
linger or SSH boot setting is changed by the installer.

A headless handler must be an executable in a trusted non-symlink path,
owned by the user or root, with no group or world writable component.
The handler reads events from stdin and writes requests to stdout.
The supervisor starts a fresh host and handler for each session, with
a ten-second restart delay. It discards stderr and never persists chat.
Use only a trusted handler that does not log or execute incoming text.

Versions live under ~/.local/share/terminal-chat with current and previous
symlinks. Staging and health checks precede atomic activation. If launchers
were interrupted, rerun the same verified installer. Roll back from
Settings or the CLI. Updates require a release.pub pin installed by the
verified release. Source-only installations have no default signer.
Do not replace the pin with a key supplied by an update.

Disconnect active sessions before uninstalling. Keep credentials only if
you plan to reinstall. Revoke at the opposite endpoint too. The per-user
uninstaller intentionally leaves the OS package, copied macOS installer
and shared dependencies alone. Remove the Debian package in the package
manager or move ~/Applications/Terminal Chat.app to Trash separately.
Restore prior SSH service state through OS controls if appropriate.

## Release operator

The validate workflow builds and inspects packages on hosted machines.
Run python3 package.py locally for an unsigned development build. Linux
produces the tarball, Debian package, update ZIP and CycloneDX inventory.
On macOS the builder uses osacompile and hdiutil. Optional Developer ID
and keychain notary configuration enable codesign, notarytool and stapling.

The separate manual Signed release candidate workflow requires the
successful main push run ID and a protected terminal-chat-release environment.
Use an isolated trusted Apple Silicon runner labeled terminal-chat-release
with an operator-managed keychain and GitHub CLI. Configure environment
variables TC_RELEASE_PUBLIC_KEY (two-field OpenSSH key), TC_SIGNER (local
signer path), MAC_SIGN_IDENTITY, NOTARY_PROFILE, TC_APPROVERS (independent
allowed-signers file) and TC_DOSSIER (approved local document path).
Keep all credentials outside the checkout and artifacts.

The release controller signs an evidence-backed approval document with
ssh-keygen -Y sign using namespace terminal-chat-approval and identity
release-controller. The adjacent .sig must match the exact version, SHA,
validation run and decisions defined in release.py. Do not sign until a
human has reviewed the actual physical test reports and security findings.
The workflow verifies authorization before packaging, checks notarization,
signs each versioned file and SHA256SUMS in namespace terminal-chat-release,
then verifies every signature before publishing a GitHub prerelease.
