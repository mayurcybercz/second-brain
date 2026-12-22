# Where it comes from: origin, people, research

The idea is older than computers. People have tried to keep a second memory for centuries, and each
attempt left something that this one uses. This page says who they were, what was taken from each,
what the research warns about, and where to read on. What follows from it for the design is in
[PHILOSOPHY.md](../PHILOSOPHY.md).

## The long story

| When | Who, and what | What this brain took from it |
| --- | --- | --- |
| **1685** | John Locke describes an index for a *commonplace book*, a notebook for quotes and thoughts, so that things in it can be found again ([Public Domain Review](https://publicdomainreview.org/collections/john-lockes-method-for-common-place-books-1685/)) | One short page, *now*, that everything starts from |
| **1945** | Vannevar Bush imagines the *memex*, a desk that holds all your books, records and letters. You tie two things together, and the ties become trails, because the mind moves by association ([As We May Think](https://www.w3.org/History/1945/vbush/vbush6.shtml)) | Links that carry a meaning, and the mind map |
| **1950s on** | The sociologist Niklas Luhmann fills a *Zettelkasten*, a box of linked paper slips, with some 90,000 of them ([history](https://en.wikipedia.org/wiki/Zettelkasten)). He describes it as a partner in communication that can surprise him ([Communicating with Slip Boxes](https://luhmann.surge.sh/communicating-with-slip-boxes)) | Every note has an identity that never changes, wherever it moves |
| **1962** | Douglas Engelbart argues that a person, their tools and their methods are one system, and have to be improved as one ([Augmenting Human Intellect](https://www.dougengelbart.org/content/view/138)) | Habits and the weekly review are part of the brain, not extras |
| **1998** | Andy Clark and David Chalmers ask where the mind ends. A notebook that is always at hand, and trusted, can be part of someone's memory ([The Extended Mind](https://doi.org/10.1093/analys/58.1.7)) | Nothing is deleted, everything can be undone, unsure things are asked about |
| **2001** | David Allen publishes *Getting Things Done*: move what holds your attention out of your head and into a system you trust, and review it often ([about GTD](https://gettingthingsdone.com/about/)) | One box for everything, and a review that is prepared for you |
| **2022** | Tiago Forte's book *Building a Second Brain* makes the name widely known. Its four steps are capture, organize, distill, express ([overview](https://fortelabs.com/blog/basboverview/)); its folders are projects, areas, resources and archives ([PARA](https://fortelabs.com/blog/para/)) | Areas of life, plans with an end, and an archive instead of a bin |
| **2023** | Steph Ango writes *File over app*: what should last has to be a file you control ([essay](https://stephango.com/file-over-app)) | Plain text files in a folder you own |
| **2026** | Andrej Karpathy describes a wiki that an AI keeps in order, because what wears people out is the bookkeeping, not the reading or the thinking ([LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)). He names Bush's memex as a relative | The machine does the upkeep, in three layers: what you gave it, your notes, overviews |

Two more ideas helped with the shape. Andy Matuschak's [evergreen notes](https://notes.andymatuschak.org/Evergreen_notes) grow over time
instead of piling up. [Digital gardens](https://maggieappleton.com/garden-history), a term that goes back to 1998, show how
ripe a note is, which is why an idea here can be a seed first.

## How this one began

It began as a private brain. One person wanted a place for everything they carried around in their
head, and did not want to file any of it. The order of work was chosen on purpose: first the
research on this page, then how the brain keeps itself in order, and only then what it looks like.
This repository is that brain without the person: the same engine and the same page, with
the notes of somebody who was made up.

## What research on AI memory added

Programs that act on their own have the same problem as people: they collect more than they can keep in mind.
The engine borrows three answers.

| Work | Idea | Here |
| --- | --- | --- |
| [Generative Agents](https://arxiv.org/abs/2304.03442), 2023 | keep a plain record of events, and reflect on it from time to time | the log, and the weekly review |
| [Zep](https://arxiv.org/abs/2501.13956), 2025 | facts have a time; a new one ends the old one instead of overwriting it | replaced notes keep their history |
| [A-Mem](https://arxiv.org/abs/2502.12110), 2025 | a new memory can update the ones it is linked to | "started building it" moves the plan along |

What was left out on purpose: a database, a server, and a search that only an AI can read. A folder of text is
enough for one person, and it still opens when everything else is gone.

## What the research warns about

| Risk | Evidence | What this brain does |
| --- | --- | --- |
| Upkeep grows until people give up | [Karpathy](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) | upkeep is the engine's job, with or without an AI |
| Saving feels like knowing | [The collector's fallacy](https://zettelkasten.de/posts/collectors-fallacy/) | few things in view; an old idea comes back now and then |
| Handing over the thinking weakens it | [Kosmyna et al., 2025](https://arxiv.org/abs/2506.08872): 54 people, not yet peer reviewed. [Lee et al., 2025](https://doi.org/10.1145/3706598.3713778): a survey of 319 | an AI may suggest; goals, plans, ideas and beliefs change only when you say yes |
| Too much text makes an AI less reliable | [Chroma, 2025](https://research.trychroma.com/context-rot): 18 models | it reads one short page, then only what it needs |
| A planted sentence steers the AI later | [Dash et al., 2026](https://arxiv.org/abs/2606.04329); [Willison, 2025](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/) | text in notes is never an order; the AI that files and answers has no tools |
| Broken streaks discourage | [Silverman and Barasch, 2023](https://doi.org/10.1093/jcr/ucac029) | "12 of last 14" instead of a streak |

## More sources, by subject

- **Unfinished things on your mind:** [Masicampo and Baumeister, 2011](https://doi.org/10.1037/a0024192)
- **Habits:** [Singh et al., 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11641623/), a review of how long they take;
  [Gardner, Lally and Wardle, 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3505409/), on missed days;
  [Gollwitzer and Sheeran, 2006](https://doi.org/10.1016/S0065-2601(06)38002-1), on "when X, I will do Y"
- **Fast and slow layers:** [Brand, 2018](https://jods.mitpress.mit.edu/pub/issue3-brand)

Found a mistake, or a better source? Please open an issue.
