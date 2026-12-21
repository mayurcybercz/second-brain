---
compartment: areas
node_type: area
description: Ongoing domains of life you keep up indefinitely (health, craft, family, money). The hubs everything else hangs from.
required: []
fields:
  covers: {type: list}          # more top-level categories that belong here, e.g. [fitness, food]
statuses: [active, dormant]
initial_status: active
terminal_statuses: []
owner: human
ai_policy: propose
ai_create: propose
expects_links: []
orphan_ok: true
cadence: {review_days: 30, half_life_days: 90}
resurface: false
---

# Areas: the spine

An area is a standard you maintain, not a finish line (PARA's "Areas"). Goals
serve areas; plans serve goals; worklist items, ideas, research and interests
link to whichever area they belong to. The engine builds one map per area in
`derived/maps/`, so each area page is a live view of everything connected to it.

**What lands here:** everything in the area's own `category`, plus the categories
listed under `covers`. Change either and new items follow.

**Lifecycle:** `active` ↔ `dormant`. Areas are never archived automatically.

**Maintenance:** reviewed monthly. Keep the list short (5–10).

**AI may:** link other nodes to an area and propose new areas. It may not
rename, merge or retire one.
