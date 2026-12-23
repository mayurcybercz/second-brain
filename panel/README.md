# The panel by the clock

An extra for Windows. `Second brain.exe` puts an icon next to the Windows clock, and a click on it opens a small panel:

| Line | Button | What the button does |
| --- | --- | --- |
| (on top) | Open second brain | opens the page in your normal browser |
| Second brain active | Pause | stops it for 1 hour, 2 hours or until morning, or switches it off |
| | Start | starts it again, with the programs named under `live: open:` in `system/config.yaml`. The first time this is the same as `.\brain.cmd live on` |
| Phone connected | Disconnect / Connect | takes this computer off Tailscale, or back on it. The phone keeps its copy and its changes wait |
| Backed up ... | Back up | makes a locked copy now |
| Tailscale signed in | Renew | from two weeks before the end: opens Tailscale's page with your devices. The line is there once a phone is connected |

The icon has a yellow dot when something needs a look, and is grey when the brain is paused or switched off.
A right click has "Start with Windows" (off until you tick it) and "Close this panel": your brain stays on without it.

**Paused or switched off?** After a pause the brain starts by itself, also when the computer was restarted meanwhile. Opening it
ends the pause. Switched off, it stays off until Start: no upkeep, no backup, and the phone only shows its copy.

## Build it

There is no finished program in this folder: you make it from the source, with the compiler that Windows already has. Nothing is
downloaded or installed, and it takes a few seconds. In your brain's folder:

```powershell
powershell -ExecutionPolicy Bypass -File panel\build.ps1
& ".\panel\Second brain.exe"
```

Build it again after an update (that closes a running one first). To be rid of it: untick "Start with Windows", close it, and
delete `Second brain.exe`. As long as you don't build it, this folder does nothing.

## How it is made

The brain does not need this folder, and works the same without it.

- `bridge.py` decides what the panel says and does what the buttons say, through the brain's own code (`live.py`,
  `helper.py`, `backup.py`, `phone.py`). It writes only in `state/` here. It never gives out the page's secret address,
  a password, a PIN or anything from a note.
- `app/Panel.cs` and `app/Panel.xaml` only draw. C# 5 and WPF, because that is what Windows can build without installing anything.
- A pause is a small program that holds the brain's `live.lock`, so the half-hourly look finds "somebody at work" and leaves
  the brain alone. If that program ends, the pause is over; nothing can get stuck.
- It looks every 5 seconds while the panel is open, every 3 minutes otherwise, at low priority. A switched-off brain is only
  checked for "is it open", because a question would keep it awake.
- What is made here (`state/`, `out/`, `client.json`, the program) belongs to one computer: it is not in git and not in a backup.

```
python panel\tests\run.py                                the tests, on practice brains (Windows only)
"Second brain.exe" --brain FOLDER                        the panel for another brain, say the example
"Second brain.exe" --shot IN.json OUT.png light          draw the panel to a picture; IN.json is what `bridge.py status` prints
"Second brain.exe" --quit                                close it
```

After a change in the engine, run the tests: they notice when something this panel uses is different.

## What has been tried

It is new, and has run on one computer with Windows 11. In the tests Windows' tasks, Tailscale and the browser are stand-ins.
*Disconnect* and *Connect* have not been tried with the real Tailscale yet, and *Renew* has not been clicked for real.
