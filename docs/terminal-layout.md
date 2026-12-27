# Approved terminal chat layout

Status: user-approved visual target, 2026-12-27. This is a normative interface specification, not evidence of implementation.

```text
┌──────────────────────────────────────────────────────────────────────────────────────────────┐
│                              LTC — LAN Communicator                                          │
├──────────────────────────────────────────────────────────────────────────────────────────────┤
│ ● TLS CONNECTED                                                               4 users online │
├──────────────────────┬───────────────────────────────────────────────────┬───────────────────┤
│ CHANNELS             │ # general                                         │ ONLINE (4)        │
│ # general            │ 02:14 — Connected to LAN server                   │ ● Jack            │
│ # engineering        │ 02:15 [Jack] Server is operational.               │ ● Engineer        │
│ # research           │ 02:15 [Engineer] Receiving messages.              │ ● Research        │
│ # operations         │ 02:16 [Research] Connection verified.              │ ● Operator        │
│ ──────────────────── │ 02:17 — Operator joined general                   │                   │
│ DIRECT MESSAGES      │                                                   │                   │
│ + New message        │                                                   │                   │
├──────────────────────┴───────────────────────────────────────────────────┴───────────────────┤
│ ❯ Type a message or /command... ▌                                                             │
├──────────────────────────────────────────────────────────────────────────────────────────────┤
│ Tab: Navigate · Enter: Send                                                      Ctrl+C: Exit │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
```

## Layout contract

- Header: centered title, followed by connection status left and total online count right.
- Body: three columns, approximately 24% channel navigation, flexible central transcript, 19% online roster, with thin vertical separators.
- Left: CHANNELS, selected room highlighted, then divider, DIRECT MESSAGES and + New message.
- Center: active room title, scrollable chronological transcript, timestamps, colored sender names and muted system notices.
- Right: ONLINE (count), live presence markers and usernames.
- Bottom: full-width bordered composer with prompt glyph and cursor; footer with the exact keyboard hints shown.
- Reference window chrome uses red, amber and green dots; these belong to the host terminal, not a new desktop window.

## Palette

| Role | RGB hex |
|---|---|
| Background | #0b1015 |
| Separators / composer border | #34414c |
| Primary text | #dce4eb |
| Navigation text | #b9c5d1 |
| Muted labels / notices | #8296aa |
| Secondary header text | #9ca3af |
| Active room / connected / presence | #61e5a2 |
| Selected room background | #203b35 |
| Example sender accents | #65b5ff, #d8adff, #f1cf83 |

## Integration and acceptance

Preserve the existing Python 3.9+ standard-library architecture and SSH security model in AGENTS.md. The mockup's TLS CONNECTED label is illustrative: render SSH CONNECTED when SSH is the verified transport, and never claim TLS or connectivity without evidence. All names, rooms, messages, timestamps and counts above are synthetic fixtures, not hardcoded runtime data. Unsupported room or direct-message capabilities must not be presented as operational.

Implement in the invoking terminal, not legacy Tk interface.py. Preserve JSON Lines mode and existing protocol. Tab cycles focus; Enter sends in composer or activates the focused navigation item; Ctrl+C exits cleanly. Support scrollback, resize, narrow-terminal fallback, non-color selection cues and safe rendering of untrusted text. Use terminal capability detection and approximate colors when truecolor is unavailable.

Acceptance: pseudo-terminal snapshot matching the three-column reference at a normal desktop size; resize and keyboard tests; live state updates; no display dependency; terminal restoration on exit; existing regression suite passes. Record unsupported functionality and platform checks separately. No network listener or transport migration is authorized by this layout specification.
