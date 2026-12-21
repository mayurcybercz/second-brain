---
compartment: inbox
node_type: capture
raw: true
description: Raw captures. Anything goes in, fast. The words are never edited after capture.
required: []
fields:
  channel: {type: str}
  processed_into: {type: list}
  whole: {type: bool}
  kind: {type: str}
  labels: {type: list}
  source: {type: str}
statuses: [new, processed, discarded]
initial_status: new
terminal_statuses: [processed, discarded]
owner: human
ai_policy: edit
ai_create: allow
expects_links: []
orphan_ok: true
cadence: {half_life_days: 7}
archive: {after_terminal_days: 14, auto: true}
resurface: false
---

# Inbox

The capture point: `./brain add "text"`, a markdown file dropped here or at the
top of the brain, or anything an agent writes here. Capture has no rules except
speed.

**Filing is automatic.** Each capture is split into items, classified (kind,
category, tags), checked against existing items (is it an update?) and put in
its place, at once with `./brain add`, or on the next `organize`, `watch` or
cycle. The capture is then marked `processed` with `processed_into: [ids]`. It
is never edited or deleted: it is the provenance for whatever it became.

**Whole captures.** A capture with `whole: true` becomes one node in your exact
words, never split into items or read as an update: use it for imports and long
documents. Add `kind: philosophy` (any compartment's type) to choose where it
goes; `labels:` become tags and `source:` is kept on the node.

**Self-maintenance (automatic):**
- The body's fingerprint is recorded on first sight; any later edit is flagged.
- Captures that look like instructions to an AI, or whose text was edited,
  are held (`held:` says why) until you look.
- Anything still waiting after 3 days is flagged.
- Processed captures move to `archive/inbox/` after 14 days.
