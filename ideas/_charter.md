---
compartment: ideas
node_type: idea
description: Your own ideas, from a one-line seed to a developed concept. Human thinking; AI only connects.
required: []
fields: {}
statuses: [seed, sprouting, developed, parked, used, composted]
initial_status: seed
terminal_statuses: [used, composted]
owner: human
ai_policy: propose
ai_create: propose
expects_links: []
cadence: {half_life_days: 60}
archive: {after_terminal_days: 90, auto: false}
resurface: true
---

# Ideas

Ideas grow like a garden: `seed` → `sprouting` → `developed`, then either
`used` (it became a plan, a piece of work) or `composted` (it fed other ideas).
`parked` means "not now".

Titles work best as claims ("Second brains fail from upkeep, not capture"), so
the title alone says what the note argues (evergreen-note practice).

**Self-maintenance:** ideas never go stale, but forgotten ones come back. Each
week the engine resurfaces a few old ideas in `derived/weekly-review.md`, and
the reflection brief lists ideas that look related but are not linked.

**AI may:** propose links and point out tensions. It may never rewrite an idea
or write one in your name. This compartment is where your thinking stays yours.
