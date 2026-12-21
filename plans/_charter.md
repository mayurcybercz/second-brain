---
compartment: plans
node_type: plan
description: Finite efforts with an end state (PARA "Projects"). Each serves a goal or an area.
required: []
fields:
  deadline: {type: date}
  next_action: {type: str}
statuses: [draft, active, on_hold, done, abandoned]
initial_status: active
terminal_statuses: [done, abandoned]
transitions:
  draft: [active, abandoned]
  active: [on_hold, done, abandoned]
  on_hold: [active, abandoned]
owner: human
ai_policy: propose
ai_create: propose
expects_links:
  - {rel: serves, to_type: [goal, area], severity: warning}
cadence: {review_days: 7, stale_days: 14, half_life_days: 21}
archive: {after_terminal_days: 30, auto: false}
resurface: false
---

# Plans

A plan has a finish line and a `next_action`: the single visible step that
moves it forward (GTD). An active plan with no next action is a plan nobody is
working on.

**Lifecycle:** `draft` → `active` ↔ `on_hold` → `done` | `abandoned`.

**Maintenance:** plans past their `deadline` are flagged overdue; active plans
untouched for 14 days are flagged stale. Finished plans are offered for
archiving after 30 days.

**AI may:** suggest next actions, link plans to goals and worklists, and point
out plans with no next action. Changes to wording, deadline or status are
proposals you approve.
