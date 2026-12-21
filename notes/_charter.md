---
compartment: notes
node_type: note
description: Facts, reference and everything that is worth keeping but is not a task, idea or plan.
required: []
fields: {}
statuses: [active, outdated]
initial_status: active
terminal_statuses: [outdated]
owner: human
ai_policy: propose
ai_create: allow
expects_links: []
orphan_ok: true
cadence: {half_life_days: 90}
archive: {after_terminal_days: 90, auto: false}
resurface: false
---

# Notes

The catch-all shelf (PARA's "Resources"): facts, reference, meeting notes,
how-tos, anything worth keeping that has no better home. When the classifier
is unsure what something is, it lands here, in its best-guess category, and is
listed in `derived/filed.md` for a quick check.

**Lifecycle:** `active` → `outdated` (kept, but no longer true).

**AI may:** file your captures here and label them. Rewriting a note's text
needs your approval.
