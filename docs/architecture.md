# Pi-hosted Terminal Chat

## Decision and boundaries

The target is a private LAN service. Each Mac, Linux host and Pi console
runs termchat as an outbound client. The server remains available when a
workstation disconnects. No SSH server, shell account, tunnel, pairing
exchange, external relay or model service is required for rooms.

| Component | Responsibility |
| --- | --- |
| Raspberry Pi OS ARM64 | Run a pinned Ergo release under systemd as a dedicated unprivileged user. Restart on failure and persist identity, channel policy and bounded history across boots. |
| Ergo | Terminate TLS, require SASL, authorize membership, route messages and provide history. Only this separately installed daemon listens on the network. |
| Python 3.9+ client | Use standard-library TLS and IRC framing. Negotiate capabilities, track room state and handle disconnects. Keep socket ownership outside the UI. |
| Interactive endpoint | Render the [approved layout](terminal-layout.md) from live state. Interpret commands only from local keyboard input. |
| DOT endpoint | Adapt the same room state to versioned JSON Lines over private pipes. No screen, shell or inbound network socket. |

Keep the existing [two-peer interface](protocol.md), host, join, headless
service and SSH trust registry isolated. Select rooms explicitly during
migration. A failed room connection must never start SSH or change SSH files.
Keep the current candidate usable until the release gate passes.

## Admission and lifecycle

1. Bind TCP 6697 to the Pi LAN address only. Allow approved client networks
   at the firewall, including equivalent IPv6 restrictions. Disable plaintext,
   public registration, public forwarding and unused listeners.
2. Provision separate revocable accounts for each human and DOT. Distribute
   the private CA through a trusted channel. Verify the certificate chain
   and configured DNS name before SASL. Keep credentials in protected local
   storage outside Git, arguments, transcripts and diagnostic logs.
3. Negotiate IRCv3 capabilities for account attribution, message IDs, time,
   echo and history. Verify the selected server's actual capabilities before
   enabling dependent features. Reject unauthenticated access. Use verified
   accounts for permissions and DOT routing. Nicknames are display labels.
4. Start with a restricted #general room. Apply explicit membership policies
   to #engineering, #operations, #alerts and #agents before opening them.
   Restrict alert publishing to approved senders. Recheck membership on
   reconnect and before history access. Support direct messages subject to
   recipient policy.
5. Bound line sizes, queues, scrollback and retry delays. Preserve observed
   order per connection. Disconnect stalled consumers independently. On
   outage show offline state, reject new sends, mark unresolved sends
   unconfirmed and reconnect with capped backoff. Never resend automatically.

## DOT compatibility and delivery

Keep terminal-chat/2 and its existing JSON events unchanged. Introduce an
opt-in room schema with fixtures before coding the adapter. Require a version,
event type, room or direct target, authenticated sender, message ID and
origin (live, historical or self) on message events. Emit room ready only
after authentication and confirmed membership. Reserve stdout for complete
JSON Lines and stderr for diagnostics. A server echo indicates server
acceptance only. Never synthesize the legacy peer-delivered receipt.

Accept text requests only for authorized targets. Reject framing controls,
raw IRC commands and malformed records. Treat slash-prefixed DOT text as
literal content. Never run received text. Suppress self, duplicate and
historical triggers. Bound automated reply rates and conversation depth.
If attribution or replay classification is ambiguous, suspend automated
replies and report the missing capability.

## Data and recovery

Proposed channel history limit is seven days, with a finite storage cap.
Keep direct-message persistence off by default. Separate authorized history
from operational logging. Restrict state file permissions, test expiry and
exclude message bodies and credentials from evidence. A Pi outage interrupts
all rooms. Restore the last compatible server binary, configuration and
protected state snapshot together, respecting expiry and revocations.
Verify membership and reconnect behavior before resuming DOT replies.

## Optional Meshtastic integration

Planned, disabled by default. The operator reports a LAN-connected
[RAK WisMesh Station](https://store.rakwireless.com/products/meshtastic-gateway-raspberry-pi-wismesh-station)
and a separate USB node on Arch. Verify both interfaces before enabling
the [radio gates](../ROADMAP.md#optional-meshtastic-track). Neither radio
is required for human or DOT room traffic.

| Process | Connection and ownership |
| --- | --- |
| Pi 5 coordinator | Own routing, deduplication and outbound authorization. Join Ergo as a dedicated service account. |
| WisMesh adapter on Pi 5 | Connect outbound to the station's existing meshtasticd [TCP API](https://python.meshtastic.org/tcp_interface.html). Confirm the configured port (default 4403), device identity and coexistence with current clients. Restrict API access to the trusted LAN coordinator. |
| USB adapter on Arch | Open the configured stable serial path exclusively and verify the expected node ID. Connect outbound to Ergo with a distinct TLS/SASL account. Release the device on stop. |

Isolate pinned [Meshtastic dependencies](https://python.meshtastic.org/)
in optional adapter environments. Keep the standard-library client intact.
Use private pipes locally and a restricted, history-disabled Ergo service
room between Arch and the coordinator. Only those two accounts may join.
No new listeners, SSH, MQTT dependency or radio reconfiguration. Suspend
the affected route if account attribution or device identity is uncertain.

### Receive and display

Both adapters may receive. Map approved local channel indexes on each
radio to a common logical channel and a restricted room such as #mesh.
Drop unmapped traffic and inbound private messages by default. Never
expose channel keys. Validate lengths and sanitize terminal controls.
Publish under the coordinator account with a distinct radio origin,
claimed node ID and gateway label. A radio name grants no LAN privileges.

Collapse repeated observations by logical channel, source node and packet
ID in a bounded, expiring cache. Keep per-receiver time, RSSI and SNR when
available. Flag conflicting payloads or missing identifiers for review
and exclude them from automation. Never rebroadcast received packets.
Apply room retention limits and omit payloads and device IDs from logs.

### Send and recovery

Only an explicit local send action may create a radio request. Show the
destination, channel and transmitting node before confirmation. Ordinary
room text, private chat, #alerts and DOT replies stay on the LAN. Check
the authenticated account, target allowlist, encoded byte limit and rate
budget before dispatch. Reject oversized messages without truncation.

Use versioned structured service records with a request ID, selected
adapter, live session ID, expiry and destination. Require fresh sessions
after reconnect. Accept only live coordinator requests for the current
session. Reject expired, duplicate or malformed records and bound queues.
Keep a bounded durable record of consumed IDs through expiry before radio
submission. Fail closed if state is unavailable.

Prefer WisMesh for transmission. Select healthy Arch for new requests
only when the primary is unavailable and the alternate channel mapping
is verified. Show the changed sender identity. Never retry an ambiguous
send on either node. Distinguish rejected, submitted, unconfirmed and
correlated destination acknowledgment where supported. IRC echo, local
submission and overheard broadcasts never prove recipient delivery.
Disable both adapters and revoke service accounts to roll back while
leaving rooms and the station's existing services operational.

### DOT boundary

Preserve G11 and G14 and the legacy JSON Lines contract. Keep DOTs out of
the service room. Offer radio observations only by opt-in through a
versioned event extension with explicit provenance. Suppress automatic
replies to all radio input. Permit a separately authorized DOT to request
a send only through a structured operation with human confirmation bound
to the exact request, destination and expiry. Recheck permissions at
dispatch. Text cannot authorize or execute commands.
