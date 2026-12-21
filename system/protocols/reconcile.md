# Protocol: reconcile a contradiction

**Goal:** make a tension visible and decidable. The decision belongs to the
person; the agent prepares it.

Contradictions arrive as `X001` findings (two nodes linked by `contradicts`)
or when ingesting a source that disagrees with a research claim.

## For research claims (AI-maintained)

Facts change. Keep both, in time order, and say which is current:

1. In the research node, mark the older claim: "Superseded on <date> by
   <source id>: <new claim>". Never delete the older line.
2. If the sources genuinely disagree (no clear winner), write both under an
   "Open question" heading, each with its source.

## For ideas, goals and philosophies (human-owned)

1. Write a proposal whose body states each side in one or two neutral
   sentences, with the node ids, plus any evidence from sources.
2. Offer the options, do not pick one:
   - supersede A with B (`supersede` op: B replaces A, A is kept as history),
   - keep both and mark the link `resolved: true` with a note on how they
     coexist (for example, "goals set direction, systems do the work"),
   - leave it open.
3. The person approves one option, or edits the nodes themselves.

A belief that changed is not a mistake to erase. The engine keeps the old one,
with `superseded_by`, so the history of the person's thinking stays readable.
