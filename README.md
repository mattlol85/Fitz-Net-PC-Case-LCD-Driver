# FitzLCD

A desktop app for driving PC-case USB LCD panels with your own content — images,
GIFs, video and live system stats — without the vendor's software.

Built for the **Jonsbo DS916** ("Jungle Leopard") 9.16" 1920×462 panel
(USB `33C3:7788`), on a pluggable driver architecture so other panels can be
added without touching anything above the driver layer.

![FitzLCD main window](docs/screenshots/main-window.png)

## What it does

- **Autodetects** the panel by USB VID:PID and confirms it with the device's own
  `getDeviceInfo` handshake — no port to configure by hand.
- **Any orientation.** Mount the panel at 0°, 90°, 180° or 270°; scenes are
  composed in what you actually see and the output transform follows.
- **Composes scenes** from a stack of layers: media (image / GIF / video), text
  with live `{cpu.load:.0f}` style metric tokens, bar gauges, ring gauges,
  sparklines, a clock, solid/gradient fills, and a spark mark. Rings and the
  spark can animate: sweep in, glide to new readings, flash the slice a rise
  added, pulse past the warn line, and quicken while Claude Code is working.
  Bars can sweep in and glide too, easing up and down between readings while
  the number beside them stays exact.
- **Nine built-in scenes** including a monospace terminal readout, flipped
  through by hand or on a timer.
- **Live system data** from psutil and NVML: CPU, memory, disk, network, and GPU
  load / temperature / VRAM / power.
- **Runs in the tray** with optional start-with-Windows, so the panel stays live
  when the window is closed.
- **Works without hardware** via a built-in virtual panel, so you can develop,
  debug and screenshot the whole app with nothing plugged in.

## Scenes at a glance

Landscape (1920×462):

![Built-in scenes, landscape](docs/screenshots/scenes-landscape.png)

The same scenes with the panel mounted on its side (462×1920):

![Built-in scenes, portrait](docs/screenshots/scenes-portrait.png)

| Scene | What it shows |
|---|---|
| **Rig Stats** | CPU and GPU headline figures, gauges, memory, clock |
| **Terminal** | A monospace console readout of every metric |
| **Vitals** | Four labelled bars: CPU, GPU, RAM, VRAM |
| **Pulse** | Full-bleed CPU and GPU history graphs |
| **Network** | Up/down throughput with rolling graphs |
| **Clock** | Big centred time and date |
| **Wallpaper** | Your image, GIF or video with a clock over it |
| **CS2 HUD** | Live Counter-Strike 2 match state via Game State Integration |
| **Agent Usage** | Claude, Codex and Antigravity five-hour and weekly limit rings (plus a small wheel for Antigravity's Claude/GPT quota), with marks that spin faster while an agent works |
| **Claude Usage** | Claude Code session and weekly limit rings, tokens and cost, in Claude's own colours |
| **WoW Forever** | World of Warcraft: Forever: the live zone map with your party's dots, XP, gold and session stats |

## Installing

Grab the latest [release](https://github.com/mattlol85/Fitz-Net-PC-Case-LCD-Driver/releases/latest):

- **`FitzLCD-<version>-Setup.exe`** — classic installer. Pick an install
  folder (defaults to `%LocalAppData%\Programs\FitzLCD`, no admin needed),
  get Start Menu shortcuts and a proper uninstaller in
  "Add or remove programs".
- **`FitzLCD-<version>-windows.zip`** — portable build. Unzip anywhere and run
  `FitzLCD.exe`.

Either way the app updates itself afterwards — see [Updating](#updating).

## Quick start

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m fitzlcd
```

Useful flags:

```powershell
python -m fitzlcd --list-panels           # what can I see?
python -m fitzlcd --panel virtual         # run with no hardware attached
python -m fitzlcd --headless --scene Clock  # no GUI
```

## Scenes

Scenes are JSON in `%APPDATA%\FitzLCD\scenes\`, editable in the GUI or by hand:

```json
{
  "name": "Rig Stats",
  "fps": 10,
  "background": "#05060f",
  "layers": [
    { "type": "media", "source": "C:/media/loop.gif", "fit": "cover", "pan": 0.5 },
    { "type": "text", "text": "CPU {cpu.load:.0f}%", "size": 92,
      "pos": ["3%", "20%"], "color": "#ffcc00" },
    { "type": "gauge", "metric": "gpu.temp", "rect": ["3%", "50%", "42%", 26],
      "maximum": 100 },
    { "type": "clock", "pos": ["-3%", "12%"], "anchor": "top-right", "align": "right" }
  ]
}
```

Layers draw bottom-up: the first entry is the backdrop.

### Positioning that survives rotation

Every coordinate is a *length*, and the forms can be mixed freely:

| Value | Meaning |
|---|---|
| `40` | 40 px from the left/top edge |
| `-40` | 40 px in from the right/bottom edge |
| `"50%"` | half way across that axis |
| `"-10%"` | 10% in from the far edge |
| `"center"` | centred on that axis |

`anchor` picks which corner a layer measures from — `top-left` (default),
`top-right`, `bottom-center`, `middle-center` and the rest. Anchor a layer to the
edge it should hug and give it percentages, and it lands in the same visual place
whichever way the panel is turned.

Font sizes stay in pixels on purpose: the panel is one physical device being
rotated, so a 92 px glyph is the same physical size either way. Text also shrinks
itself when a line would not fit (`"fit": false` turns that off).

When an arrangement genuinely cannot work both ways — a wide terminal readout
will not fit a 462 px column at a readable size — tag the alternatives with
`"orientation": "landscape"` or `"portrait"` and only the matching one is drawn.
That is how the Terminal, Rig Stats and Vitals scenes carry two layouts in one
file.

### Flipping through scenes

Click a scene in the gallery (or use the arrow keys, or the tray menu's **Show
scene**), and **Change scene automatically** advances on a timer. Set it to
**Off** to leave the panel on one scene. Right-click a scene to rename,
duplicate or delete it; **Customize** (or double-click) opens the editor, where
every change saves immediately and **Ctrl+Z** undoes it.

### 12- or 24-hour clocks

**Use 12-hour time** in Settings switches every clock in the app between
`13:30:00` and `1:30:00 PM`, live — no restart. It drives the `{time.now}`
metric and every `clock` layer whose **Format** box is blank.

Blank means "follow this setting". Typing an explicit strftime pattern into a
clock layer — `%H:%M`, `%I:%M %p`, `%A` — is a deliberate per-scene choice and
overrides the preference, so a scene that wants one particular format keeps it
whichever way the toggle is set. The setting persists as `clock_24_hour` in
`config.json`.

### Metric tokens

`cpu.load` `cpu.freq` `cpu.cores` · `mem.used_pct` `mem.used_gb` `mem.total_gb` ·
`gpu.load` `gpu.temp` `gpu.vram_pct` `gpu.vram_used_gb` `gpu.power` `gpu.name` ·
`net.up` `net.down` `disk.used_pct` · `time.now` `time.date` `time.uptime`

A metric with no value renders as `—` rather than failing the frame. CPU
temperature is not exposed by psutil on Windows, so `cpu.temp` needs the optional
LibreHardwareMonitor provider (not enabled by default — it wants admin rights).

#### Claude Code usage

Two separate sources, and the difference matters:

`claude.today.tokens` `claude.today.cost_usd` `claude.today.messages`
`claude.today.sessions` `claude.week.*` `claude.total.*` `claude.model` are added
up from the transcripts Claude Code writes under `~/.claude/projects`. They cover
**this machine only**, and `cost_usd` is a notional list-price estimate — most
Claude Code usage is billed against a subscription, not per token.

`claude.limits.session.pct` and `claude.limits.week.pct` (plus `.resets_in`,
`.resets_text`, and `claude.limits.week_sonnet.pct` / `week_opus.pct`) are the
real server-side utilisation percentages — the same numbers `/usage` shows —
fetched from the endpoint `/usage` itself queries, using the OAuth token Claude
Code already stores locally. Fetching them is a metadata call and costs no tokens.

This works whether you use Claude Code in a terminal or in the Claude desktop
app. That stored token expires after a few hours, and the desktop app signs in
separately without renewing it, so FitzLCD then runs `claude -p /usage` once in
the background (no model call, no tokens) to let Claude Code renew its own
sign-in. It uses the installed CLI, or the copy bundled with the desktop app. If
you have only ever signed in to the desktop app, sign the CLI in once
(`claude auth login`).

That endpoint is **undocumented and throttles hard**, so the provider polls every
5 minutes (never below 3), caches to disk across restarts, and backs off on 429.
Disable it with `claude_limits_enabled: false` in `config.json`. When it cannot
get a reading, `claude.limits.status_text` explains why (`NOT SIGNED IN`,
`RATE LIMITED`, `STALE`, `OFFLINE`) and the percentages stay absent rather than
showing a misleading zero.

#### Codex and Antigravity

`codex.limits.session.pct` / `week.pct` come from the `rate_limits` Codex writes
into its session files under `~/.codex/sessions` (or `CODEX_HOME`), so they are
only as fresh as your last Codex turn on this machine.

`antigravity.limits.gemini.*` and `antigravity.limits.other.*` (Claude and GPT
models) come from Antigravity's local hub on `127.0.0.1`, so Antigravity has to
be running; the last reading is kept until its window resets.

Both have `.session` (five-hour) and `.week` windows with `.pct`, `.resets_in`
and `.resets_text`, plus `<agent>.limits.status_text` and `<agent>.active`. Both
formats are undocumented; a value that cannot be read is left out.

#### World of Warcraft: Forever

WoW addons cannot open a socket or write a file while the game runs, so there is
no API to push live data out. The small **FitzLCD addon** draws a thin strip of
coloured cells (3 px tall) in the game's top-left corner instead, and the app
reads those pixels off the screen ten times a second. Install it from
**Settings > Integrations > WoW: Forever**, then `/reload` in game.

* The game must be windowed or *Windowed (Fullscreen)*, with its top-left corner
  visible. `/fitzlcd off` hides the strip, `/fitzlcd on` brings it back.
* The map art is the game's own: the addon names the zone's map tiles and the app
  reads them from your local install, caching one PNG per zone under
  `%APPDATA%\FitzLCD\wow\maps`. Until a zone's art is ready a grid is drawn.
* Health is secret to addons in combat, and the game hides positions inside
  dungeons. Those show as `—` or a note on the map, never a made-up value.
* When the game closes, the last map and party stay up with a "last seen" line.

`wow.zone` `wow.subzone` `wow.coords_text` `wow.player.level` `wow.player.class`
`wow.player.health_pct` `wow.xp.pct` `wow.xp.rested_pct` `wow.gold_text`
`wow.session.played_text` `wow.session.xp_per_hour` `wow.durability.pct`
`wow.bags.free` `wow.target.text` `wow.status_text` `wow.last_seen_text`, plus
the `wow_map` and `wow_party` layers. Nothing reads game memory or sends input.

### Fit modes

The panel is 4.16:1 and nearly all source media is 16:9, so `fit` matters:
`cover` (fill and crop), `contain` (letterbox), `stretch`, `tile`, `none`. Use
`pan` / `pan_x` (0.0–1.0) to choose which part of the source survives the crop.

## Development

The IntelliJ project ships with run configurations for everything:

| Configuration | What it does |
|---|---|
| `App: FitzLCD` | Run against the real panel |
| `App: FitzLCD (virtual panel)` | **Run/debug with no hardware** |
| `App: FitzLCD (headless)` | No GUI |
| `App: FitzLCD (virtual, portrait)` | Same, mounted at 90° |
| `Probe: detect` / `info` / `push image` / `bench` / `brightness` | Talk to the panel directly |
| `Tests: all` | pytest |
| `Lint: ruff` / `Format: black` | Style |
| `UI: screenshot` / `UI: screenshot (portrait)` | Render the real window offscreen to a PNG |
| `Scenes: contact sheet` | Every scene at every orientation, in one image |
| `Check: all` / `Check: all (fix)` | Format check + lint + tests in one process |
| `Build: PyInstaller` | Standalone build into `dist/FitzLCD/` |

All are ordinary Python configurations, so the Debug button gives you breakpoints
in the render loop, the engine thread and the serial driver.

```powershell
.\.venv\Scripts\python.exe tools/check.py         # everything
.\.venv\Scripts\python.exe tools/ui_shot.py       # screenshot the GUI
.\.venv\Scripts\python.exe tools/scene_sheet.py   # every scene, every orientation
```

`tools/scene_sheet.py` is the fastest way to see whether a layout change holds up:
it renders the whole library at 0/90/180/270° into one contact sheet, with no
hardware involved.

### Releases

Every push and PR to `main`/`master` runs lint + tests via
[`python-build.yaml`](.github/workflows/python-build.yaml). Cutting a release is
manual: run the [`Publish Release`](.github/workflows/publish.yml) workflow from
the Actions tab, pick `major` / `minor` / `patch`, and it bumps the version in
`pyproject.toml` **and `src/fitzlcd/__init__.py`**, tags it, builds the
PyInstaller EXE from that tag, and attaches two artifacts to a new GitHub
Release: the portable `FitzLCD-<version>-windows.zip` and the classic
`FitzLCD-<version>-Setup.exe` installer built from
[`packaging/installer.iss`](packaging/installer.iss) via Inno Setup.

The bump happens *before* the build on purpose: `__version__` is baked into the
binary and is what the in-app updater compares against the latest release. Build
first and you ship a binary that thinks it's the previous version and offers
itself an endless update.

## Updating

The packaged build updates itself, whether it was set up with the installer or
unzipped by hand — the update always downloads the portable zip and swaps
files in place inside whatever folder `FitzLCD.exe` is already running from,
no reinstall required. It asks GitHub for the latest release about
eight seconds after start-up and once a day after that; when there's a newer
one, the tray pops a notification and the button in **Settings → About
FitzLCD** turns into **Update to v1.2.0**. Click it, confirm, and FitzLCD downloads the release,
verifies it, closes, swaps itself over and starts again — a few seconds, no zip
to handle.

The swap is done by a small batch file rather than by FitzLCD itself: the build
is one-dir, so the running `FitzLCD.exe` and everything under `_internal` are
locked by Windows for as long as the app is alive. The helper waits for the
process to exit, mirrors the new build over the install directory, relaunches,
and deletes itself. If it ever goes wrong it leaves `apply.log` in
`%APPDATA%\FitzLCD\updates\`.

Two things to know:

- **Running from source?** None of this applies — the button is hidden and no
  check is made. Update with `git pull` instead.
- **Installed under `Program Files`?** The installer defaults to a per-user,
  no-admin location (`%LocalAppData%\Programs\FitzLCD`) precisely so this
  doesn't come up, but if you picked `Program Files` during setup — or moved
  the app there afterwards — FitzLCD won't try to update itself somewhere it
  can't write without elevation. It offers the release page instead.

Set `"update_check_enabled": false` in `%APPDATA%\FitzLCD\config.json` to stop
the automatic checks; the button still works on demand.

## Architecture

```
sources/          media decoding, system metrics
render/           scene model, compositor, layers, geometry, JPEG encode
render/geometry   percentage/anchor length resolution
engine.py         paced render loop, dirty-frame skip, reconnect watchdog
panels/           Panel interface, registry, DS916 serial driver, virtual panel
scenes_builtin.py the seeded scene library
ui/               home (preview + scene gallery), Customize editor, Settings, tray
```

Orientation is one number in two places: `PanelCaps.rotated(degrees)` swaps the
frame geometry and folds the mounting angle into the panel's own scan-out
transform (rotations about the same centre simply add), and the engine composes
at the rotated size. Whatever the mounting, the bytes reaching the panel are
always its native 462×1920 buffer.

Layers declare their own editable fields, so the inspector is generated rather
than hand-written — a new layer type needs no UI code. Optional metadata makes
it friendlier: a `display_name`, `summary` and `icon` on the class, and on each
`Field` a `section` (content / layout / appearance), `advanced=True` to tuck it
away, or the kinds `metric` and `font` for a picker instead of a text box.

## Working with this panel safely

Two things about the DS916 firmware are worth knowing before you experiment; both
are documented in full in [the protocol spec](docs/Jonsbo_DS916_Protocol_Spec.md#8-findings-from-building-fitzlcd-2026-08-21):

- **Do not free-run frames at it.** The USB link happily accepts ~350 fps, but
  the panel does not render anywhere near that. Flooding it wedges the firmware
  until you physically power-cycle it — at which point even opening the port
  blocks forever. This driver paces frames and drops rather than queues.
- **Only one process can hold the port.** Close the vendor app (and the probe
  CLI) before running FitzLCD. Use `--panel virtual` to develop alongside them.

The OTA firmware command is deliberately not implemented.

## Licence

Personal project; no licence granted yet.
