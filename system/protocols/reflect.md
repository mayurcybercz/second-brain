# Protocol: weekly reflection (the sleep-time pass)

**Goal:** strengthen the graph while the person is not using it, the way
sleep consolidates memory: connect what belongs together, surface gaps and
tensions, and suggest next actions. Propose; never decide.

## Steps

1. Run `./brain brief reflect` (the weekly cycle does this for you) and read
   the newest `system/briefs/reflect-*.md`. Read `derived/now.md` for context.
2. Work through the brief's sections:
   1. **Changed this week:** open these nodes. Do they connect to anything
      older? Propose typed links (`supports`, `refines`, `part_of`, `serves`,
      `about`, `related`).
   2. **Candidate connections:** for each pair, open both and decide whether a
      real relation exists. Similar words are not a relation. Skip most of
      them; propose the few that are real.
   3. **Missing expected links:** a goal with no area, a plan with no goal.
      Propose the link if the right target is obvious; otherwise ask the
      question in the rationale.
   4. **Orphans:** propose one meaningful link each, or leave them.
   5. **Tensions and duplicates:** do not resolve. For each, write a short
      neutral summary of both sides in the proposal body, and propose nothing
      that changes either node.
   6. **Stale and overdue:** suggest one concrete next action per plan
      (`set_field next_action`), or suggest pausing it. The person decides.
   7. **Sources not yet digested:** follow `ingest-source.md` for the most
      relevant one or two.
3. Optionally, if a pattern spans several nodes (three plans stalled on the
   same blocker, two interests converging), propose a `research` node that
   names the pattern and links the evidence. Label it as AI synthesis.
4. Write proposals to `system/proposals/pending/`, `actor: gardener`,
   `protocol: reflect`. Run `./brain apply`.

## Budget

Aim for 5 to 15 operations a week. A flood of low-value links is worse than
none: it buries the real connections.
