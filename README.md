# radiocontrol

A small CLI for sending rig-control commands (via `rigctld`'s TCP socket) to
drive radio settings — power levels, CW profile, break-in behavior, PC
keying, frequency, and a per-location `LOCATION` environment variable
(`CapeCod` / `Charlotte`).

All the actual commands live as plain functions in [src/radiocontrol.py](src/radiocontrol.py)
and are exposed as console scripts via `[project.scripts]` in
[pyproject.toml](pyproject.toml) (`p5`, `p20`, `p40`, `p60`, `p80`, `p100`,
`pmax`, `rigon`, `rigoff`, `Scott`, `NoScott`, `PCOff`, `PCON`, `CapeCod`, `Charlotte`, `setCW`,
`ft`, `test`), plus a `t<band>c`/`t<band>s` family for band/mode changes
(`t160c`/`t160s` through `t10c`/`t10s`, and `t30c` with no `t30s` since 30m
has no phone allocation). Each `t<band>c`/`t<band>s` command sets the band,
mode, and frequency, caps power for that band (`pmax`), and runs `ft` (Full
Tune) so the antenna gets tuned as part of the band change — declining to
key the paddle and just pressing Enter leaves the rig on the new band/mode
without actually transmitting.

This file exists so that after this project sits untouched for weeks or
months, picking it back up doesn't require re-deriving any of this from
scratch.

## The two environments

There are deliberately **two separate installs** of this package on this
machine, for two different purposes. Don't merge them — keeping them apart
is what makes both the debugger and the command line behave predictably.

| | Dev / debug | "Real world" / daily use |
|---|---|---|
| Tool | `.venv` (project-local virtualenv) | [pipx](https://pipx.pypa.io/) |
| Install type | editable (`pip install -e .`) | frozen copy, rebuilt on demand |
| Reflects source edits | immediately | only after you reinstall |
| How commands are run | through VS Code's debugger, using the venv interpreter directly | via `.exe` shims in `C:\Users\MarkS\.local\bin`, on PATH |
| Purpose | setting breakpoints, stepping through code | actually operating the radio from a plain command prompt |

### Dev environment (`.venv`)

- Location: `.venv\Scripts\python.exe` (Python 3.14, the one in `C:\Python314`).
- Installed editable: `.venv\Scripts\python.exe -m pip install -e .`
- This requires the `[build-system]` / `[tool.setuptools]` tables in
  `pyproject.toml` — without them, `pip install -e .` silently degrades or
  installs to the wrong place. If `pip install -e .` in a fresh venv ever
  complains about not being able to find the package, check those tables are
  still intact first.
- **`.venv\Scripts` is intentionally NOT on PATH.** It was for a while
  during setup, but that made it shadow the pipx-installed "real world"
  commands of the same name. VS Code doesn't need it on PATH — its debug
  configs invoke `.venv`'s interpreter directly.

### Debugging in VS Code

Interpreter is pinned via `.vscode/settings.json`
(`python.defaultInterpreterPath` → `.venv\Scripts\python.exe`), so VS Code
should pick it automatically. If it doesn't, reload the window or reselect
it via `Ctrl+Shift+P` → "Python: Select Interpreter".

Two debug configs exist in `.vscode/launch.json`:

- **"Python: Debug entry point"** — the one you actually want most of the
  time. Set a breakpoint in whichever function you're interested in (e.g.
  `setCW()`), hit F5, pick this config, and when prompted type the function
  name (e.g. `setCW`). This runs `scripts/debug_entry.py`, which does:
  ```python
  import radiocontrol
  getattr(radiocontrol, name)()
  ```
  so the debugger is genuinely calling that function under `.venv`'s
  interpreter, with breakpoints live.

- **"Python: Debug radiocontrol module"** — runs `python -m radiocontrol`,
  which only executes the file's top-level code (constant definitions, etc.)
  and exits. **It does not call any function**, since there's no
  `if __name__ == "__main__":` dispatcher — so a breakpoint inside any
  function will never be hit with this config. It's only useful for a
  breakpoint on a top-level statement. This is expected behavior, not a bug
  — don't waste time re-diagnosing it later.

### "Real world" / production install (pipx)

Installed once via:
```
py -m pipx install . --backend pip
```
(`--backend pip` because pipx's default `uv` backend was outdated on this
machine at install time; if that's since been fixed, plain `pipx install .`
should work too.)

This builds a real wheel from `pyproject.toml`, puts it in its own isolated
venv under `pipx`'s managed venvs directory, and symlinks the resulting
`.exe`s into `C:\Users\MarkS\.local\bin`, which **is** on PATH (ahead of
everything else that matters). This is what actually runs when you type
`p5`, `setCW`, `CapeCod`, etc. from a plain command prompt.

**This copy is frozen at whatever `src/radiocontrol.py` looked like at
install time.** Editing the source does nothing to it. To pick up code
changes:
```
py -m pipx install --force .
```
run from the project root. Do this after making any change you want
available outside VS Code.

## Windows PATH notes (in case this ever looks broken again)

- Windows builds a new process's PATH as **System PATH, then User PATH**,
  in that order. `C:\Python314\` (a plain global Python install) is on the
  *System* PATH. `.local\bin` (pipx's shims) and other per-user paths are
  on the *User* PATH, so they only win when nothing earlier already
  provides a same-named file.
- **Don't `pip install` (or `pip install -e`) this package into any global
  interpreter** (`C:\Python314`, any other standalone Python, or with
  `--user`). This has happened by
  accident more than once and each time produced a stale, silently-wrong
  copy that shadowed the real one depending on PATH order and terminal
  session. The only two installs that should ever exist are the `.venv`
  editable one and the pipx one.
- If commands ever seem to run "the wrong version" (old behavior, missing
  a function you just added), the first thing to check is
  `where <command-name>` in a **freshly opened** terminal (PATH changes made
  via `[Environment]::SetEnvironmentVariable` don't affect already-open
  terminal sessions) — see which `.exe` answers and trace it back to which
  install produced it.

## How to clean up the Python setup (last done December 15, 2026)

**The short version:** when you type a command like `Scott`, Windows looks
through a list of folders (the PATH) and runs the first `Scott.exe` it finds.
If an old copy sits in an earlier folder, you get the old copy, with no
warning. The cleanup removes the extra copies so only the right one is left.

**What was wrong**

1. There were three copies of `Scott`, `p5`, `PCON` and several others. Two
   were left over from installing this project directly into the main Python
   3.14, months earlier. One of those was first in line.
2. VS Code debugging was broken. The project's private Python (`.venv`)
   borrows from a Python installed on the PC. It was borrowing from 3.13,
   which was uninstalled on November 15, 2026.

**How to check.** Open a new PowerShell window and type:

```
where.exe Scott
```

The `.exe` matters, because plain `where` means something else in PowerShell.
You should see exactly one line, ending in `.local\bin\Scott.exe`. More than
one line means an extra copy is back.

**How to fix it**

1. **Remove the extra copies.** Open PowerShell with "Run as administrator"
   (the `C:\Python314` folder is protected), then run these. The first moves
   out of the project folder so Python doesn't get confused by the source code:
   ```
   cd $env:TEMP
   py -m pip uninstall radiocontrol
   ```
   Repeat the second line until it says radiocontrol is not installed. Each
   run removes only one copy. This removes *this project* from Python, **not
   Python itself**. Never uninstall Python 3.14: everything here depends on it.
2. **Rebuild the private Python for VS Code.** In a normal PowerShell window,
   from the project folder. The first line keeps the old one as a spare:
   ```
   Rename-Item .venv .venv-old
   py -3.14 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -e .
   ```
   Delete `.venv-old` once debugging works.
3. **Refresh the everyday commands**, also from the project folder:
   ```
   py -m pipx install --force .
   ```
4. **Check again** with `where.exe Scott`.

**If you ever uninstall or upgrade Python 3.14,** the everyday commands and
VS Code debugging can both stop working. Install the new Python, then do
steps 2 and 3 with its version number. If `py -m pipx` says there is no module
named pipx, install pipx for the new Python first.

## Known quirks

- `pyproject.toml` declares `CapeCod` and `Charlotte` entry points; they set
  `LOCATION_VAR` (`CAPECOD`/`CHARLOTTE`) and `RIG_COM` (`COM7`/`COM5` — the
  serial port for that location's radio) as Windows user environment
  variables via `set_user_env_var()` in `radiocontrol.py` (registry write +
  `WM_SETTINGCHANGE` broadcast, so new processes see it without a
  logoff/logon). `get_user_env_var()` reads straight from the registry
  rather than `os.environ`, since `os.environ` would only reflect the value
  at the time the *current* process started.

- **`rigctld` runs persistently via a Task Scheduler entry named
  `RigctlDaemon`** (Action: `rigctld.exe` with Arguments
  `-r %RIG_COM% %RIG_DAEMON_ARGS%`, Principal `MarkS`, LogonType `Password`
  — a full logon, so it *does* load the user profile/registry and sees
  `RIG_COM` correctly; this isn't a SYSTEM-context task). `RIG_DAEMON_ARGS`
  (e.g. `-m 1042 -s 38400` — model + baud) is a separate environment
  variable you set by hand (System or User scope both work for this
  particular task), not something any code here writes.
  - If this variable is ever missing/unset, hamlib silently defaults
    `rigctld` to **model 1, the Dummy backend** — it still opens its TCP
    port and accepts connections fine (so a plain socket/TCP test looks
    totally healthy), it just never talks to real hardware, so any command
    expecting an actual CAT reply hangs forever. A hang with working TCP
    connectivity but no reply is the signature of this exact failure mode.
  - A **trailing space in the variable's name** (not its value) is
    invisible in the System Properties GUI and causes exactly this same
    silent failure — if `RIG_DAEMON_ARGS` looks right but isn't being
    picked up, check for stray whitespace in the name itself.
  - `rigctld` reads these variables once, at the moment Task Scheduler
    launches it. Changing `RIG_COM`/`RIG_DAEMON_ARGS` afterward (including
    via `CapeCod()`/`Charlotte()`) does **not** affect the already-running
    process — kill it and let the task relaunch it (or a reboot) for a
    changed value to actually take effect.

## History

Versions follow [SemVer](https://semver.org/) (`MAJOR.MINOR.PATCH`), tracked
in `pyproject.toml`'s `[project] version`, with a git tag (`vX.Y.Z`) marking
each point this project was archived. `git tag` lists all of them;
`git log v0.1.0..v0.2.0` shows exactly what changed between two.

- **v0.1.0** (untagged, historical; noted as `260824_1` before tagging
  started) — Fixed a bug in command formatting when sending via TCP socket
  (added `\n`). Rewrote command sending to go over the TCP socket instead of
  shelling out via the system. Added `setCW()` for a baseline CW operating
  profile. Minor tweaks to `Scott()`. Added `test()` as a placeholder for
  exercising the `pip install -e .` / entry-point setup.
- **v0.2.0** — Diagnosed and fixed a broken editable install (package had
  drifted into a stale, non-editable global copy); added `[build-system]`
  config; fixed a module-name typo in `launch.json`; added the
  `scripts/debug_entry.py` debug launcher; added `CapeCod()` / `Charlotte()`
  and the `LOCATION_VAR` env var helpers; set up the pipx production install
  described above; fixed a `setcwfrequency`/`setCWfrequency` case-mismatch
  bug in `setCW()`; reworked debug output to persist across separate
  command-line invocations via `checkdebug()` / `setdebug()` / `unsetdebug()`
  (registry-backed, replacing the old in-memory `DEBUG` global); added
  `ft()` for a basic full-tune sequence; adopted SemVer + git tags for
  versioning.
- **v0.3.0** — Added `panwidget`, a standalone console widget for the
  FTDX10/FT-710 panadapter power (`SS04`) level: reads it once, tracks it
  locally, sends absolute set commands on `+`/`-`, and resyncs on regaining
  window focus. Anchors its window to the upper-right of the screen on
  launch, but detects ConPTY-hosted terminals (VS Code integrated terminal,
  Windows Terminal) and skips that positioning there rather than corrupting
  the display. Added as its own module + entry point alongside
  `radiocontrol`, plus a VS Code debug config that runs it in an external
  terminal so the window-positioning code has a real console to work with.
- **v0.3.1** — Rewrote `ft()` (Full Tune) to be mode-agnostic instead of
  CW-only: it now reads the rig's current mode and power before touching
  anything (`getmode()` / `getpower()`, new alongside matching `setmode()` /
  `setpower()`), forces CW-U and low power for the actual tune, then restores
  exactly what was there on entry rather than hard-coding a return to 100W.
  Also force-selects VFO-A as primary on both entry and exit (a rig behavior
  that had previously caused confusion mid-operation when it silently ended
  up on VFO-B), and, discovered during live testing, reordered the entry
  sequence so the mode is forced to CW *before* the CW-gated `KR`/`BI`/`ST`
  writes — this rig silently no-ops those writes unless it's already in CW
  mode. Sets up `ft()` as a solid foundation for the upcoming band/mode
  `t<band><mode>()` command family (replacing `setCW()`'s buggy
  `setCWfrequency()` band-boundary logic), which depends on `ft()` working
  correctly from any starting mode.
- **v0.4.0** — Added the `t<band>c`/`t<band>s` command family (`t160c`/
  `t160s` through `t10c`/`t10s`, plus `t30c` with no `t30s`), driven by a new
  `BAND_PLAN` table of standard US amateur CW/SSB sub-band edges and default
  frequencies, replacing `setCWfrequency()`'s buggy hardcoded ranges
  entirely. `setCW()` is repurposed as a reusable CW settings bundle (no
  longer touches frequency); a new `setSSB()` is its SSB corollary, picking
  the correct sideband per band. Each `t<band>c`/`t<band>s` command also
  sets the panadapter span (5kHz CW / 20kHz SSB), caps power for the band via
  a new `pmax()` (also directly callable) driven by a `BAND_MAX_POWER` table
  reflecting house RFI sensitivities that vary by band, and — after several
  days of live use showed the operator wanting to tune essentially every
  time anyway — runs `ft()` at the end, so a band change leaves the rig
  tune-ready; declining to key the paddle and pressing Enter still leaves
  the rig correctly on the new band/mode/power.
  Also fixed, via live testing: `ft()`'s closing `AB;` (VFOB=VFOA) turns out
  to copy mode as well as frequency, so it now fires *after* restoring
  VFO-A's original mode rather than before, or VFO-B ended up stuck in the
  CW-U tuning mode; VFO-A-primary selection (`VS0;`) moved out of `ft()`'s
  entry sequence and into `setCW()`/`setSSB()` instead, since establishing
  which VFO is primary belongs with establishing the mode, not with the
  general-purpose tuning routine (`ft()` keeps its exit-side `VS0;` as a
  safety net for standalone calls).
  Separately, while chasing an intermittent hang traced to COM-port/rig
  power interruptions: sockets now get an explicit `close_socket()` via
  `atexit` (previously relied entirely on OS cleanup at process exit) and a
  5-second timeout, so a dropped connection now fails with an actionable
  message instead of hanging `recv()` forever; `getfrequency()` and
  `getpower()` also now handle malformed/empty rig responses by returning
  `None` instead of raising `ValueError`.
- **v0.4.1** — Fixed a real bug in `tuneBand()`: `setCW()`/`setSSB()` ran
  *before* `setBandModeFrequency()`, so their panadapter-cursor-centering
  commands centered on the stale pre-change frequency instead of the new
  one; frequency is now set first. Also fixed the `SS05` (panadapter span)
  commands, which had one extra zero (`SS05200000;`/`SS05400000;` instead
  of the spec's fixed 7-digit `SS0520000;`/`SS0540000;` format) — caught by
  cross-checking against the operator's FTDX10 CAT Operation Reference
  Manual directly. Added panadapter cursor-centering and cursor-scroll-mode
  commands to `setCW()`/`setSSB()` (`SS06` sub-command): per the CAT spec's
  `(L)/(N)/(S)` depth suffix, which sizes the spectrum-scope area rather
  than the waterfall itself, `(S)` gives the *largest* waterfall depth —
  confirmed by hands-on experimentation, not just spec-reading. `CapeCod()`/
  `Charlotte()` now also persist a `RIG_COM` env var (COM7/COM5) consumed by
  the `rigctld` boot task to pick the right serial port per location. Minor
  comment accuracy fixes (`pmax` added to the command summary docstring;
  `setCW()`'s header comment corrected from a stale `MONITOR = 15` to the
  actual `MONITOR = 10`).
- **v0.4.2** — Added `rigon` / `rigoff`, which turn the radio on and off
  through `rigctld` and confirm the result (the 12V supply must already be on;
  waking takes 6-9 seconds). `rigoff` drops to 5W first. They replace the old
  standalone scripts. Fixed `Scott()` doing nothing useful from an SSB band: it
  never selected CW, and the rig ignores `BI`/`KR` outside CW. It now starts
  from `setCW()`, then applies its own settings plus 5W; `NoScott()` is now
  `setCW()` + `pmax()`. `setCW()` selects the optional 300Hz roofing filter
  (`RF05`) instead of 500Hz. `getfrequency()` no longer reads a `rigctld` error
  (`RPRT -20`, rig off) as 20 Hz. Repaired the Python setup (two stray global
  installs, and a `.venv` whose Python had been uninstalled) and documented how.
