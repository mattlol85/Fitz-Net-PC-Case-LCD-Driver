# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

FitzLCD is a Windows desktop app (PySide6) that drives PC-case USB LCD panels
(built for the Jonsbo DS916, 1920×462) with user-composed scenes: media, live
system metrics, gauges, sparklines, a clock. It talks to the panel over a
custom serial protocol on its own thread, paced deliberately because flooding
the DS916 firmware wedges it until a physical power-cycle.

## Commands

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

.\.venv\Scripts\python.exe -m fitzlcd                      # run the GUI
.\.venv\Scripts\python.exe -m fitzlcd --panel virtual       # no hardware needed
.\.venv\Scripts\python.exe -m fitzlcd --headless --scene Clock
.\.venv\Scripts\python.exe -m fitzlcd --list-panels

.\.venv\Scripts\python.exe -m pytest -q                     # all tests
.\.venv\Scripts\python.exe -m pytest tests/test_render.py -q
.\.venv\Scripts\python.exe -m pytest tests/test_render.py::TestSomeClass::test_name -q

.\.venv\Scripts\python.exe -m ruff check .                  # lint (CI runs this repo-wide)
.\.venv\Scripts\python.exe -m black --check .                # format check
.\.venv\Scripts\python.exe -m black .                        # format

.\.venv\Scripts\python.exe tools/check.py                    # format check + lint + tests, one process
.\.venv\Scripts\python.exe tools/ui_shot.py                  # screenshot the real window offscreen
.\.venv\Scripts\python.exe tools/scene_sheet.py               # every scene x every orientation, one contact sheet
.\.venv\Scripts\python.exe -m PyInstaller packaging/fitzlcd.spec --noconfirm  # standalone build -> dist/FitzLCD/
```

`tools/scene_sheet.py` is the fastest way to check a layout change: it renders
the whole scene library at 0/90/180/270° with no hardware involved.

The IntelliJ project has run configurations mirroring all of the above (`App:
FitzLCD (virtual panel)`, `Check: all (fix)`, `Scenes: contact sheet`, etc.) —
prefer those names when telling a human what to click, since they're the
project's actual entry points.

`ruff check .` runs across the whole repo in CI (`.github/workflows/python-build.yaml`),
not just changed files — a pre-existing violation anywhere fails the build, so
run it repo-wide locally before pushing, not just on touched files.

## Architecture

```
sources/          media decoding, system metrics (psutil/NVML), CS2 GSI listener
render/           scene model, compositor, layers, geometry, JPEG encode
render/geometry   percentage/anchor length resolution
engine.py         paced render loop, dirty-frame skip, reconnect watchdog
panels/           Panel interface, registry, DS916 serial driver, virtual panel
scenes_builtin.py the seeded scene library
ui/               home (preview + scene gallery), Customize editor, Settings, tray
```

**Scenes are data, not code.** A scene is JSON (`Scene` in `render/scene.py`):
a background plus an ordered stack of layer dicts, drawn bottom-up. Users edit
them as JSON under `%APPDATA%\FitzLCD\scenes\`, or through the GUI's
Customize editor. The built-in library lives in `scenes_builtin.py` as Python
functions returning that same JSON shape, and is only seeded into
`%APPDATA%\FitzLCD\scenes\` when that directory is empty — adding a new
built-in scene there does **not** retroactively appear for existing installs;
it has to be dropped into the user's scenes folder directly (or the user
deletes their scenes dir to re-seed).

**Layers self-register.** Each layer type (`render/layers/*.py`) is a
dataclass decorated with `@layer_type("name")`, declaring its own `FIELDS`
(name, kind, default, choices). The inspector in the GUI is generated
from those `FIELDS` — a new layer type needs zero UI code, just the dataclass
and its `draw()`. Friendliness is declared on the layer too, never in UI tables:
`display_name`/`summary`/`icon` class vars, and per-`Field` `section`,
`advanced`, and the UI-only kinds `metric`/`font` (stored as plain strings, so
they never change scene JSON). Metric keys get human labels from
`sources/catalog.py`; an unknown key still works, shown raw. `is_dynamic`
marks a layer as needing per-frame redraw (metrics, clocks) versus static
content the compositor can cache.

**Motion is stateless first.** Animation is opt-in per layer (the `animation`
section; all off by default, so existing scenes render unchanged) and lives in
`render/motion.py`. Prefer a pure function of `ctx.time`. Only what must remember
the previous frame (an eased reading, an integrated spin angle) keeps state, on
the layer instance and never in `FIELDS`, so it stays out of scene JSON. Time
going backwards means the scene restarted, and state snaps rather than easing.
Gallery thumbnails sample `t = 1.1s`, so a start-up sweep must finish inside
that. An `animation` section missing from `ui/properties.py` `SECTIONS` hides
its fields in the inspector without any error.

**Metrics are a flat dotted namespace**, e.g. `cpu.load`, `gpu.temp`,
`claude.today.tokens`. `MetricProvider` subclasses in `sources/*.py` are
polled on one background thread by `StatsRegistry` (`sources/stats.py`) and
publish an immutable snapshot; a provider that can't read a value just omits
that key rather than erroring, and text layers render a missing metric as `—`
(`render/tokens.py`) rather than failing the frame. **Omitting beats guessing**
— never publish a zero to stand in for "unknown", or a ring will confidently
report 0% when it means "no idea". `StatsRegistry.with_defaults()` registers
the providers that need no configuration; ones that read `AppConfig` (CS2 GSI,
Claude limits) are added conditionally in `ui/app.py` *and* `__main__.py`
instead — remember both entry points.

**Two unrelated Claude sources, easily confused.** `sources/claude_usage.py`
adds up local transcripts (tokens/cost/messages, this machine only, cost is a
notional estimate). `sources/claude_limits.py` polls an **undocumented**
endpoint for the real server-side `/usage` percentages. For the latter: the
`User-Agent: claude-code/<version>` header is load-bearing — without it the
endpoint throttles permanently at any interval — and there is deliberately no
OAuth refresh flow of our own, because rotating the refresh token could invalidate
the user's real Claude Code login. An expired token is instead renewed by running
the CLI's `/usage` (`sources/claude_cli.py`); the desktop app never updates
`.credentials.json`, so without that the limits freeze for desktop-only use.

**WoW data arrives as pixels.** `sources/wow/` reads a strip the bundled addon
(`sources/wow/addon/FitzLCD/*.lua`) paints in the game's corner: addons have no
other way out. `protocol.py` and `Protocol.lua` are two halves of one wire format;
change both together and bump `VERSION`. `tests/test_wow_addon.py` runs the real
Lua under lupa and decodes it in Python to keep them honest. Forever lives in the
install's `_forever_` folder, product `wowf`, and its exe is plain `Wow.exe` (same
name as retail), so the capture ranks processes by folder, not name. Map art and the class icon come
from the local CASC storage (`casc.py`, read-only, `N`/`Z` BLTE only). The one
exception to "everything rides the strip" is the player portrait: the addon sends
the PlayerFrame portrait's screen rect (`pr`) and the provider copies that square
off the screen about once a second, tied to the character's name so an alt never
shows the wrong face. `Share.lua` broadcasts each member's *own* readable position
over addon messages as a fallback (`M_SHARED`); it can never reveal what the
sender's game hides. Forever keeps current HP/power secret even out of combat,
but a StatusBar still draws secrets, so `Strip.lua` paints two gauge rows under
the cells (`P_HP_GAUGE`/`P_POWER_GAUGE`) and `protocol.read_gauges` measures the
fill; a value read directly always wins over a gauge. Forever's
`Utils\WowVoiceProxy.exe` matches the exe pattern too, so `capture._rank` must
keep the windowed `Wow.exe` ahead of it. Never read game memory or send input.

**Orientation is one number, resolved in two places.**
`PanelCaps.rotated(degrees)` swaps the frame geometry for scene composition,
and the mounting angle is folded into the panel's own scan-out transform
(rotations about the same centre add) — the bytes reaching the panel are
always its native 462×1920 buffer regardless of mounting. Scenes stay correct
across orientations by using percentage/anchor positioning (see README
"Positioning that survives rotation") rather than fixed pixels, and by tagging
orientation-specific layer variants with `"orientation": "landscape"` /
`"portrait"` when one arrangement genuinely can't serve both (see the
`_terminal`, `_rig_stats`, `_vitals` scenes for the pattern — build a `wide`
list and a `tall` list, concatenate them with any orientation-agnostic
`shared` layers).

**Panels are pluggable.** `panels/base.py` defines the `Panel` interface;
`panels/registry.py` does USB VID:PID autodetection and dispatch. Adding
hardware support is one new driver module plus one `register()` call —
nothing above the driver layer changes. `panels/virtual.py` is a
software-only panel used for development/testing/CI with no hardware
attached (`--panel virtual`).

**The render loop never blocks the UI and never floods the panel.** `engine.py`
runs on its own thread, communicates through immutable snapshots/callbacks,
paces frames to `min(scene.fps, caps.max_fps)` and drops rather than queues.
This is a hardware constraint, not a style preference — see "Working with this
panel safely" in the README before changing anything in `engine.py` or
`panels/ds916/`.

## Defensive programming

This app runs unattended in a tray, on background threads, reading files and
network payloads that users or third parties control. An unhandled exception
here silently kills a thread (the panel freezes, metrics stop) or crashes
startup. When writing or changing code:

- **Every thread body, timer/slot callback and HTTP handler catches at its top
  level**, logs, and keeps going (see `engine._run`, `StatsRegistry._run`,
  `UpdateController.check_async`). A worker that can die before emitting its
  result signal also leaves "busy" flags stuck — emit in a `finally`/after the
  `except`.
- **Untrusted input is validated, not assumed.** JSON from disk or the network
  may be the wrong top-level type (`list`, `null`), have wrong field types, or
  be bad UTF-8: `isinstance`-check before `.get()`, catch `ValueError` (it
  covers `JSONDecodeError` and `UnicodeDecodeError`) rather than only
  `JSONDecodeError`, and wrap `int()`/`float()` on external values. Bound
  anything read from a socket (`Content-Length`).
- **Bad user data costs the item, not the app.** A corrupt scene is skipped
  (`SceneError`), a bad config value falls back to its default, a corrupt
  transcript line is skipped, a failing layer is skipped by the compositor.
  Convert low-level errors into the module's own error type at the boundary
  (`SceneError`, `MediaError`, `PanelError`, `UpdateError`).
- **Best-effort I/O never crashes the caller.** Settings saves, the CS2 staging
  cfg, caches and cleanup catch `OSError` and log a warning. Writes the user
  explicitly asked for (saving a scene, installing the CS2 cfg) still raise so
  the UI can tell them.
- **Teardown steps are isolated.** `close()`/`stop()` paths wrap each step so one
  failure can't skip the rest — especially `engine.stop()`, which parks the panel.
  Release resources you opened before raising on a half-initialised object.
- **Catch narrowly, except at boundaries.** Prefer specific exceptions inside
  logic; a bare `except Exception` is only for the boundaries above and needs a
  `# noqa: BLE001 - <why>` comment. Never `except:` and never swallow silently —
  log at least at `debug`. Pillow and PyAV raise odd types (`SyntaxError`,
  `DecompressionBombError`), so decoding boundaries catch `Exception`.
- **Omit, don't guess** still applies: on failure publish no metric, never a
  placeholder zero.
- Add a test for each new failure path (malformed file, wrong type, missing
  device) alongside the happy-path test.

## Releases

`.github/workflows/python-build.yaml` runs `ruff check .` + `pytest` on every
push/PR to `main`/`master`. `.github/workflows/publish.yml` is a manual
`workflow_dispatch` (pick `major`/`minor`/`patch`) that bumps the version in
`pyproject.toml` **and `src/fitzlcd/__init__.py`**, tags, builds the EXE via
`packaging/fitzlcd.spec` (PyInstaller, one-dir build), then produces two
release assets from that same `dist/FitzLCD/` output and attaches both to a
GitHub Release: `FitzLCD-<version>-windows.zip` (portable, unzip-and-run) and
`FitzLCD-<version>-Setup.exe` (classic installer, built by compiling
`packaging/installer.iss` with Inno Setup — `ISCC.exe packaging\installer.iss
/DMyAppVersion=<version>`).

**The installer's default install directory is load-bearing, not cosmetic.**
It installs per-user to `%LocalAppData%\Programs\FitzLCD` with
`PrivilegesRequired=lowest` (no UAC) specifically so the existing self-update
flow below keeps working unmodified — that flow assumes it can write to its
own install directory without elevating. The in-app auto-updater was
deliberately *not* changed to fetch/run the installer; it still only ever
looks for the `-windows.zip` asset (`updater._ASSET_RE`) and updates in place
regardless of whether the app was set up via the installer or unzipped by
hand. If you ever change the installer's default directory to somewhere that
needs admin (e.g. `Program Files`), the self-update path breaks for anyone
who accepts that default — see `updater.install_writable()`.

`src/fitzlcd/__init__.py.__version__` is the only version the running app can
see — there is no dist-info in the frozen build, so `importlib.metadata` raises
there. It is rewritten by `publish.yml`; don't edit it by hand. **Job order in
that workflow is version → build → release, and must stay that way**: the
version is baked into the binary and `updater.check()` compares it against the
latest release, so building before the bump ships an EXE that believes it is the
previous version and offers itself an endless update.

**Self-update never overwrites the app in-process.** The one-dir build means the
running `FitzLCD.exe` and every DLL under `_internal` are locked by Windows.
`updater.py` downloads the release zip, stages it under
`%APPDATA%\FitzLCD\updates\`, refuses anything that doesn't contain
`FitzLCD.exe` + `_internal/`, then writes a batch helper and launches it
detached; the helper waits on our PID, `robocopy /MIR`s the staged build over
the install directory, relaunches and deletes itself. The helper calls every
tool by absolute `System32` path — a Git-for-Windows `find`/`sort` on PATH would
otherwise shadow them and silently break the wait loop. Launch it with
`CREATE_NO_WINDOW`, never `DETACHED_PROCESS`: the two flags are mutually
exclusive and detaching leaves the helper without usable standard handles, which
wedges its piped `tasklist`. `ui/app.py` ends in `os._exit`, so nothing hooked
to `atexit` would ever run — the detached child is the whole mechanism.
