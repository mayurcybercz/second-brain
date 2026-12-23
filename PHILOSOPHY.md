# Philosophy: why it is built this way

One sentence holds the rest together: **the machine does the bookkeeping, you do the
thinking.** Everything below follows from taking both halves seriously. Who had these ideas first, and what the
research says, is told in [docs/RESEARCH.md](docs/RESEARCH.md).

## 1. A second brain dies of upkeep, not of too few ideas

Most people who start a notebook, a wiki or a vault stop, and rarely because they ran out
of things to write. Filing, linking, tidying and reviewing grow with every note, until the
system costs more than it gives. Andrej Karpathy put it plainly: people abandon wikis because
"the maintenance burden grows faster than the value" ([LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)).

So upkeep is the engine's job. Anything you add files itself, labels itself, and moves along
what it is about. Links survive renames. Finished things are swept up. You never file by hand
unless you want to.

## 2. It has to be trusted to be part of your mind

Andy Clark and David Chalmers argued that a notebook can be part of someone's memory, if it is
always at hand and they trust what it says
([The Extended Mind, 1998](https://doi.org/10.1093/analys/58.1.7)). David Allen built a method on the same
need: get what holds your attention out of your head and into a system you trust
([Getting Things Done](https://gettingthingsdone.com/what-is-gtd/)). An experiment points the same way:
unfinished goals kept intruding on people's thoughts, and making a specific plan for them
was enough to stop it ([Masicampo and Baumeister, 2011](https://doi.org/10.1037/a0024192)).

Trust is earned by rules a machine cannot quietly break:

- Your words are kept exactly as you typed them. Filing moves them, it never rewrites them.
- Nothing is deleted. Finished things are archived, replaced things keep their history.
- Every change, whoever made it, is logged and can be undone.
- When the brain is unsure, it says so and asks. It does not guess in silence.

## 3. Files outlive apps

"File over app": if you want something to last, it has to be a file you control, in a format
that is easy to read ([Steph Ango, 2023](https://stephango.com/file-over-app)). Your brain is a folder of
plain text. The page, the engine and any AI are visitors. If all of them were gone tomorrow, you
could still read everything with the simplest editor on any computer.

## 4. Three layers, three rules

What you put in, what it became, and what is only a view of it must not be mixed up.

| Layer | Rule |
| --- | --- |
| **What you gave it** (`inbox/`, `sources/`) | never changed again |
| **Your notes** | grow and change, with their history |
| **Overviews** (`derived/`) | rebuilt every time, never edited |

Karpathy's wiki uses the same split: raw sources the AI may read but not modify, pages made from
them, and a file with the rules. It means any mistake can be traced back to the words it came from.

## 5. Connections are what make it think back

Niklas Luhmann called his box of linked paper slips a partner in communication: it can only be one
if the two can surprise each other
([Communicating with Slip Boxes](https://luhmann.surge.sh/communicating-with-slip-boxes)). Vannevar Bush imagined
the same in 1945: trails between items, the way a mind moves by association
([As We May Think](https://www.w3.org/History/1945/vbush/vbush.shtml)). Storage alone never surprises you.

So links carry a meaning (*serves*, *supports*, *contradicts*), the mind map shows them, and the
weekly review brings back things you had forgotten. Two beliefs that contradict each other are put side
by side, and the brain does not pick a winner. That is yours to do.

## 6. Fast things and slow things live apart

A grocery list lives for an hour, a belief for years. Stewart Brand describes how lasting systems are
made of layers with different speeds: "Fast learns, slow remembers. Fast proposes, slow
disposes." ([Pace Layering, 2018](https://jods.mitpress.mit.edu/pub/issue3-brand)).

That gives the brain exactly two speeds. **Day pages are temporary**: they hold today's tasks, habits
and passing remarks, and archive themselves. **Everything else is permanent.** What happens on a day page
never changes how your permanent notes are filed, unless you mark a line with `#keep`.

## 7. The AI proposes, a gate decides, you approve

An AI is good at noticing and tireless at tidying. It is also sometimes wrong, and always
convincing. Handing it your thinking has a price: in one small study (54 people, not yet peer reviewed), those
who wrote essays with an AI assistant showed the weakest brain connectivity of three groups
([Kosmyna et al., 2025](https://arxiv.org/abs/2506.08872)); in a survey of 319 knowledge workers, more confidence in the AI
went with less critical thinking ([Lee et al., 2025](https://doi.org/10.1145/3706598.3713778)). Neither proves that AI makes anyone
less able. Both are reason enough to be careful about which half it gets.

- **Yours:** goals, plans, ideas, beliefs. An AI may only suggest a change, and it waits until you say yes.
- **The AI's:** labels, links, spelling, looking things up.
- **The gate:** plain code that checks every suggestion against the rules. No AI is asked to check itself.
- Without any AI the brain still works. Built-in rules sort what you add.

## 8. What you read is never an order

A web page you save could contain a sentence written for your AI instead of for you. Persistent memory makes that worse: one
planted note can steer an assistant long after ([Dash et al., 2026](https://arxiv.org/abs/2606.04329)). Simon Willison names
the combination to avoid: private data, untrusted content, and a way to send things out
([The lethal trifecta](https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/)).

So text in your notes is data. The AI that files and answers has no tools, no files and no way out: it
returns labels or an answer, and the engine checks them. Text that looks like an order to an AI is held
back until you have seen it.

## 9. What is private stays with you

Private notes, day pages, and anything that looks like money, health or a password never go to an AI on
somebody else's computer. A model on your own machine can read them, if you install one. What could not be checked
is not sent. When you say a note is private, or is not, you are right.

Pictures never go to an AI at all. But the pictures of a private note do show on the page, without the PIN: only its words
are covered. A photo of a document can be read by whoever looks at your screen, so keep it off the page, or change that
in one line (`holds` in `system/engine/brain/phone.py`).

Said just as plainly: the PIN covers the page, not the files. Whoever can open your folder can read it.
Use your computer's own disk encryption for that.

## 10. Habits: help without shame

- **It takes longer than you were told.** The typical time until something feels automatic was 59 to 66 days in one review,
  averages were 106 to 154, and people ranged from 4 to 335
  ([Singh et al., 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11641623/)). So 66 days is the earliest the brain asks whether a habit has settled, never a finish line.
- **One missed day hardly matters** ([Gardner, Lally and Wardle, 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3505409/)). The brain speaks up after two in a row. That
  number is a rule of thumb, not a finding.
- **A broken streak on display discourages people**, whatever they really did
  ([Silverman and Barasch, 2023](https://doi.org/10.1093/jcr/ucac029)). So every habit shows "12 of last 14". A streak shows only for the
  one you put a star on, and when it ends you see your best one, not a zero.
- **"When X, I will do Y" works.** Across 94 tests it had a medium-to-large effect on reaching goals
  ([Gollwitzer and Sheeran, 2006](https://doi.org/10.1016/S0065-2601(06)38002-1)). Each habit has room for a cue, and for the smallest version that still counts.

## 11. Less in view, better thinking

Saving something is not the same as knowing it; that is the
[collector's fallacy](https://zettelkasten.de/posts/collectors-fallacy/). And a full desk hurts machines too: across 18 language models, results became less
reliable as the text they had to read grew ([Chroma, 2025](https://research.trychroma.com/context-rot)).

So there is one short page about *now* that everything starts from, lists fold after eight, the weekly review is
prepared for you, and an old idea comes back now and then instead of sinking.

## 12. It should be a place you like to be

A tool you visit every day is also a room. The island follows the clock, a tree blossoms when a
habit is done, and it all rests when you look away. One button makes it hold still. None of that is needed for
the brain to work. It is there because you come back to places, not to databases.

---

*The mechanics come partly from research on memory for AI agents: an append-only record with periodic
reflection ([Generative Agents, 2023](https://arxiv.org/abs/2304.03442)), facts that end instead of being overwritten
([Zep, 2025](https://arxiv.org/abs/2501.13956)), and new notes that update old ones ([A-Mem, 2025](https://arxiv.org/abs/2502.12110)). How they are built in:
[ARCHITECTURE.md](ARCHITECTURE.md).*
