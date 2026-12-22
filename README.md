# Living second brain

A place for everything your head should not have to hold: ideas, plans, goals, habits, lists,
research, beliefs, the films you want to see. You write it down once. It finds its own place, gets
its own labels, and moves along when life does.

**[See it first: a guided day with a second brain](https://claude.ai/artifact/AST1BknTpeKeoaG6a3DZJ1)**, from morning to night in your
browser, with a sample brain to click around in. Nothing to install.

![Daily life: an island with a place for each list, beside today's tasks and habits](docs/daily-life.png)

- **Your notes are plain text files** in a folder you own. No account, no server, no database.
- **It keeps itself in order.** A small engine files, links, repairs and archives. It never deletes, and it never
  rewrites your words.
- **AI is optional** and off at first. It may suggest; you decide. Private notes stay on your computer.

| | |
| --- | --- |
| ![The Brain tab: seven areas of life side by side](docs/brain.png) | ![The mind map: a brain of threads with every note around it](docs/mind-map.png) |

Everything in these pictures is invented. You can walk around in that same example brain in two minutes.

## The idea, and where it comes from

People have tried to keep a second memory for centuries: John Locke with an index for his notebook (1685), Vannevar Bush with a
desk that joins things by trails (1945), Niklas Luhmann with some 90,000 linked paper slips, David Allen with a system you
can trust (2001), Tiago Forte with the book that made the name *second brain* widely known (2022). Most of these ask a lot of
upkeep, and upkeep is where people give up. So here one sentence holds everything together: **the machine does the bookkeeping,
you do the thinking.**

- **You must be able to trust it.** Your words stay as you typed them, nothing is deleted, every change can be undone.
- **Files outlive apps.** Everything is plain text that you can still read when this program is gone.
- **Links let it surprise you.** A drawer full of notes never answers back; connected notes do.
- **Fast and slow live apart.** Today's page passes by. What you believe does not get reordered by it.
- **An AI proposes, you decide.** Goals, plans, ideas and beliefs change only when you say yes.

The whole reasoning is in [PHILOSOPHY.md](PHILOSOPHY.md). The history, the studies behind it and what they warn about are in
[docs/RESEARCH.md](docs/RESEARCH.md), each with its source.

## Try it

You need [Python](https://www.python.org/downloads/) 3.10 or newer, and best also [Git](https://git-scm.com/downloads).

**Windows** (in PowerShell; every `./brain` further down is `.\brain.cmd` for you)

```powershell
git clone https://github.com/mayurcybercz/second-brain.git my-brain
cd my-brain
py -m pip install -r requirements.txt
.\brain.cmd example ..\example-brain
.\brain.cmd --root ..\example-brain ui
```

**macOS and Linux**

```bash
git clone https://github.com/mayurcybercz/second-brain.git my-brain
cd my-brain
python3 -m pip install -r requirements.txt     # if it refuses: python3 -m venv .venv && . .venv/bin/activate, then again
./brain example ../example-brain
./brain --root ../example-brain ui
```

The last line opens the example in your browser. Click around, tick things, add something: it is a
copy, and you can throw the folder away.

Every change is tested on Windows, macOS and Linux. In daily use it has only been on Windows so far.

## Start your own

```bash
./brain setup      # looks at what you have, and makes sure your notes cannot be uploaded by accident
./brain ui         # opens your own, still empty, brain
```

Press `A` and type the first thing on your mind. That is all there is to learn at first.

> **Your notes live in this folder.** The engine saves each change in git, on your computer only. Never push
> this folder to a public repository: it would publish your notes and their whole history. `./brain setup`
> switches `git push` off here for that reason.

A good first week: add whatever comes up, name three or four areas of your life
(`./brain new area "Health"`), and start one habit. Leave the rest.

## Just add things

On the page press `A`, or in a terminal:

```bash
./brain add "Call the bank about the card tomorrow"              # a task in To do, due tomorrow
./brain add "Yoga class every Tuesday and Thursday at 7pm"       # a schedule
./brain add "want to explore Inkscape plugins"                   # Tools to explore
./brain add "started building this project with inkscape"        # ticks it there, and starts a plan
./brain add "Pay the electricity bill today"                     # today's page, not a permanent list
./brain add "habit: meditate 10 min every morning after coffee"  # a habit, listed every day
./brain add "meditated"                                          # ticks it
./brain add "skipped gym, late meeting"                          # notes the skip, with your reason
```

What belongs in a list or note you already have goes in there: a film on your watchlist, "add milk to my groceries" on that
list. With an AI, a tip about ferns goes into your note about houseplants too; the page says so, and *Make it its own note*
takes it out again.

*Started*, *finished*, *dropped* and *for now* move the thing that is already there, instead of making a
second one. Too vague to be sure? It is filed as new, and you are asked with one click.

Put a word in front when you want to decide yourself: `idea: …`, `goal: …`, `note: …`, `habit: …`. And if something
lands in the wrong place, move it or change its labels: you are always right, and the brain learns from it.
More about this: [system/classify/README.md](system/classify/README.md).

## The page

| Tab | What it is for |
| --- | --- |
| **Daily life** | today, your habits, and an island with a place for to-dos, shopping, routines, films and scratch notes |
| **Brain** | every area of your life as a place, with its goals, plans, ideas and notes |
| **Mind map** | how everything hangs together; click an area to fly there |
| **Sync** | what the brain suggests, shown before and after: *Approve*, *Not now* or *No thanks* |

`A` adds, corrects and removes ("remove umbrella", "change the rent to 700"). `/` searches. Click a note to read it, *Edit* to change
it as it looks. The sun button chooses day or night, and *Calm* stops all movement.

A star in front of a habit gives it a tracker with five weeks and its streak. Everything saves at once, as long as you opened the page with
`./brain ui`: that starts a small helper on your computer, which stops by itself after you close the page.

## Day by day

`./brain ui` (or `./brain today`) closes yesterday, carries open tasks forward and opens today's page. Day pages are the only
temporary part: they are archived after 30 days. End a line with `#keep` to keep it for good.

Once a week, `./brain cycle weekly` prepares a short review: what moved, what waits, which habit needs help, and
a few old ideas brought back. To let the upkeep run by itself:

- **macOS, Linux** (`crontab -e`): `30 21 * * * cd ~/my-brain && ./brain cycle daily >> system/log/cron.log 2>&1`
- **Windows**: Task Scheduler, a daily task that starts `brain.cmd` in this folder with `cycle daily`

## AI

Off at first, and everything above works without it. There are two, and they do different jobs:

| | The AI on your computer | Claude |
| --- | --- | --- |
| Is | a model in [Ollama](https://ollama.com), free | [Claude Code](https://claude.com/claude-code), with your own Claude plan |
| May read | everything | only what has been checked and is not private |
| Good for | checking what is private, filing, answers about private things | better filing and better answers |

1. Install Ollama, then `ollama pull qwen3:8b` and `ollama pull nomic-embed-text` (about 6 GB; a graphics card with 8 GB makes it quick).
2. If you want Claude too: install Claude Code, then `claude auth login`.
3. Set `enabled: true` under `ai:` in `system/config.yaml`.

With only Claude, questions about your open notes are answered, but nothing new is filed by it: each new text is first
read by the AI on your computer, and **what could not be checked is not sent**. Then the built-in rules file it, as before.

Ask in the search box on the page, or with `./brain ask "what do I need for the bike trip?"`. Each fact names the note it
came from; if your notes don't say, it tells you so. Questions and answers are not kept.

To use another AI for filing, see [system/classify/README.md](system/classify/README.md). To let an AI agent work in the folder,
point it at [AGENTS.md](AGENTS.md).

## Private notes

Set *private* on a note, or end a line with `#private`. The page then asks for a PIN each time you open it, and no AI
outside your computer ever sees it. What looks like money, health or a password is marked by itself; one click undoes that.

The PIN covers the page, **not the files**. Anyone who can open this folder can read them. Use your computer's disk encryption
(BitLocker, FileVault, LUKS) for that.

## Phone

The same page as an app on an Android phone, over [Tailscale](https://tailscale.com): a private link between your own devices, free for personal use.
Nothing sits on a server.

1. Install Tailscale on the computer and the phone, with the same account.
2. On the computer: *Sync*, *Connect a phone*. Scan the picture with the phone and open the link in Chrome.
3. On the phone: *Install*. On the computer: choose a PIN for private notes.
4. If Daily life on the phone shows *Private notes on this phone*, type the PIN there once.

When the computer is off, the phone shows the last copy of your notes, today's tasks and your habits. What you add, tick or change
waits there and goes out when the computer is back. If a note was changed in both places, *Sync* shows both and you choose.
Asking, *remove …* and *change …* need the computer.

**Private notes** and day pages are in that copy too, but locked: your PIN opens one at a time, and what you change in them waits
locked. A note that holds a password never goes there. What you *add* waits unlocked until it is sent, also with `#private`.

How good is that lock? It stops whoever finds the phone. An expert who gets the data out of it can try every PIN of 4 digits in
seconds and of 8 in hours; 12 digits take years (our estimates). So take a longer one, and keep the phone's own screen lock on:
that counts more.

Reading private notes without the computer has been tried on a real phone; changing them so far only in tests, on a screen of a
phone's size.

Lost it? *Sync*, *Disconnect*, or `./brain phone --disconnect "NAME"`. A forgotten PIN: `./brain phone --new-pin`.

An iPhone can open the page in its browser, but nobody has tested it yet.

## Backups

Off until you choose a place. Copies are locked with your password (AES-256) before they leave your computer, and each one is
opened again to prove that it works.

1. In `system/config.yaml`, under `backup:`, set `folder:` to `google drive`, or to any folder: one that Dropbox or iCloud uploads, or a USB disk.
2. `./brain backup --set-password`. **Write it down.** Nobody can reset it.
3. `./brain backup`, or *Back up now* on the page. `./brain backup --check` opens the newest copy and compares it with your brain.

`HOW TO RESTORE.txt` beside the copies says how to get everything back on a new computer, even without this engine. It needs
`gpg`: Git for Windows brings it, macOS has `brew install gnupg`, and most Linux systems have it already.

## Updates

```bash
git pull
```

brings a newer engine and leaves your notes, categories and settings alone. If you changed the same line of a setting as
the update did, git shows you both.

## How it works, and why

- [PHILOSOPHY.md](PHILOSOPHY.md): the ideas behind it, with sources
- [docs/RESEARCH.md](docs/RESEARCH.md): where it comes from, who was first, and what the research says
- [ARCHITECTURE.md](ARCHITECTURE.md): how it exists, updates and repairs itself
- [CONSTITUTION.md](CONSTITUTION.md): the rules everyone follows, the engine and any AI included
- [DESIGN.md](DESIGN.md): how the page looks, and why
- [CONTRIBUTING.md](CONTRIBUTING.md): how to help

Watch it repair itself: `./brain demo ../practice` makes a brain full of deliberate mistakes, and
`./brain --root ../practice cycle weekly` mends them.

## All commands

| Command | What it does |
| --- | --- |
| `ui` | open the page |
| `add "…"`, `watch` | add anything; file whatever is dropped into the folder |
| `today`, `habits`, `status` | today's page; how habits stick; a one-screen summary |
| `find <words>`, `ask "…"` | search; answer a question from your notes |
| `new <kind> "title"` | make a note of a kind yourself |
| `classify "…"`, `organize`, `taxonomy` | preview a filing; file and label everything now; categories and tags |
| `cycle daily`, `cycle weekly`, `cycle monthly` | the upkeep. Its steps alone: `lint` (find), `repair` (fix), `index` (overviews), `apply` (proposals), `brief` (for agents) |
| `approve <id>`, `reject <id>` | decide a suggestion |
| `graph <id>`, `log` | what a note is linked to; recent events |
| `backup`, `phone` | locked copies; connected phones and the PIN |
| `setup`, `example <folder>`, `demo <folder>` | check this folder; an example brain; a broken one to mend |

`./brain <command> --help` shows the options of each.

## The folder

```
areas/ goals/ plans/ habits/ worklists/ schedules/              what you do
ideas/ research/ philosophies/ collections/ interests/ notes/   what you think and keep
days/                 one temporary page per day
inbox/ sources/       exactly what you put in; never changed
archive/              finished things; links to them still work
derived/              made by the engine: the page, now, today, habits, review, health
system/               settings, rules, history, and the engine itself
```

Each folder has a `_charter.md` that says what belongs there and what an AI may do in it. The engine reads those files, so a
new kind of note needs a folder and a charter, and no code.

## Licence

[MIT](LICENSE). The 3D island is drawn with [three.js](https://threejs.org), also MIT ([NOTICE](NOTICE)).
