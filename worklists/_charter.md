---
compartment: worklists
node_type: worklist
description: Checklists of concrete tasks (errands, this week, a project's to-dos), written as markdown checkboxes.
required: []
fields: {}
statuses: [active, closed]
initial_status: active
terminal_statuses: [closed]
board: daily
owner: human
ai_policy: edit
ai_create: allow
expects_links: []
orphan_ok: true
sweep_done_after_days: 14
cadence: {review_days: 7, half_life_days: 14}
archive: {after_terminal_days: 30, auto: false}
resurface: false
---

# Worklists

Each worklist is one file of checkbox items:

```
- [ ] Book physio appointment due:2026-12-18
- [x] Renew passport done:2026-12-10
- [-] Old idea we dropped
```

`due:YYYY-MM-DD` (or the Obsidian Tasks `📅 YYYY-MM-DD`) sets a due date;
`[x]` is done, `[-]` is dropped. Link an item to a plan by writing `[[plan name]]`
in it.

**Self-maintenance (automatic):**
- A ticked item with no date gets `done:<today>` stamped on it.
- Items done or dropped more than 14 days ago move under a `## Done` heading at
  the bottom, so the list stays short without losing history.
- Overdue and soon-due items surface in `derived/now.md`.

**AI may:** add items, stamp and sweep, and tidy formatting directly. Removing
an item is always yours.
