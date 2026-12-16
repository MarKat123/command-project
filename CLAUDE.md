# CLAUDE.md – radiocontrol

Personal CLI that drives Yaesu rigs by sending CAT commands over `rigctld`'s TCP socket
(localhost:4532): an FTDX10 and an FT-710 at two locations (`CapeCod` → COM7,
`Charlotte` → COM5). The two are mostly CAT-compatible, but not entirely (see Backlog → Debug). Single maintainer; the project sits idle for
weeks or months at a time, so **re-orient before diving in**.

**[README.md](README.md) is the detailed reference.** It covers both installs, PATH
precedence, debugging, the RigctlDaemon task, and the full version history. This file is
the short version plus where things stand right now.

## Where things stand (updated 2026-12-15)

- **Released version: v0.4.1**, on `main` (PR #4, merged 2026-11-30).
- **On `Development`, not yet released (planned v0.4.2):** `Scott()` now calls `setCW()` first, then
  applies only its differences, including 5W. This fixes it doing nothing useful from an SSB band
  (the rig ignores `BI`/`KR` outside CW). `NoScott()` is now `setCW()` + `pmax()`. Both therefore
  reset VFO-A selection, pitch, filters and panadapter span/cursor (accepted). `Scott` confirmed
  working by the operator 2026-12-15; `NoScott` has only had a dry run with a fake rig.
- **Also unreleased:** `setCW()` selects the 300Hz roofing filter (`RF05`), and new `rigon`/`rigoff`
  commands. Both confirmed on the FTDX10 2026-12-16. `rigoff` sets 5W first, so the rig comes back up at 5W.
  `getfrequency()` now returns None, not 20 Hz, when the rig is off (`RPRT -20`).
- **Python setup repaired 2026-12-15.** All 36 commands run from pipx only, with the current
  `Development` code. `.venv` is on Python 3.14. Plain-language steps are in the README ("How to clean
  up the Python setup"). Left to do: confirm F5 debugging in VS Code, then delete `.venv-old`.
- **Open item:** the `BAND_PLAN` default frequencies in `radiocontrol.py` are reasonable
  picks but have never been checked against the operator's preferences (see the comment
  above the table).

### Next step

Finish testing on the rig (`NoScott`, `t40c` then `t40s`) and release. Then build `grayline`
(feature 9), starting with `wsprband`. Band-hop (feature 1) and aliases (feature 2) are also ready to build.
New work starts on `Development`. Before merging to `main`, check `gh pr list`: an old PR from `Development` may already be open (PR #4 sat open
for seven weeks).

## Backlog

### Loose ends
- Review the `BAND_PLAN` default frequencies against the operator's actual preferences.

### Debug
- **FT-710 panadapter cursor-centering is different.** The `SS06` cursor-centering /
  cursor-scroll steps in `setCW()`/`setSSB()` (added in v0.4.1, tuned on the FTDX10) don't leave
  the FT-710's panadapter in cursor mode at mid-band the way they do on the FTDX10. Needs a
  hands-on session with the FT-710 (Cape Cod) and its CAT manual. Compare what `SS06` accepts or
  how it behaves; the fix may need a per-radio branch keyed off `LOCATION_VAR`.

### Features
1. **Band-hop from the tune prompt.** While `ft()` waits at its tune prompt, typing another
   `t<band>c`/`t<band>s` command abandons the current tune and goes straight into the new band.
   The old return path is skipped. Plain Enter behaves as today; unrecognized input gets the
   prompt again. Done as a loop in `tuneBand()`, not nested calls, so nothing builds up however
   many times you hop. Needs live testing of the abandoned exit path: VFOB mode, keyer state,
   CW↔SSB hops.
2. **Frequency-style band aliases.** `t7`→40m, `t14`→20m, `t18`→17m, `t21`→15m,
   `t25`→12m, `t28`→10m, each with `c` and `s` forms (12 new commands). On purpose, there are
   **no** aliases for 160m, 80m or 30m, so `t10c` always means 10 meters. Aliases live in one
   table next to `BAND_PLAN`, and the functions are generated from it rather than hand-written.
   Each still needs a `[project.scripts]` line. The band-hop prompt (feature 1) accepts aliases too.
3. **`Scott` sets power to 5W.** Done, unreleased (see Where things stand).
4. **`setCW` uses the 300Hz roofing filter.** Done, unreleased (`RF05`; the rig reads back `RF0A`).
   FTDX10 only; the FT-710's CAT manual has no `RF` command. DSP width is still 350Hz.
   Also test `t40c` then `t40s`: `setSSB()` never sets a roofing filter, so check it goes back to 3kHz.
5. **Split with a number.** Create a split with VFO-B offset by the given number (fixed-point?), with
   a wide filter on VFO-B. Open: confirm the number means kHz up (`split 1.5` = +1.5 kHz), and
   whether CAT allows a separate filter width for VFO-B.
6. **FT8 mode setup command.** Desired settings are already in the "FT8 Settings" comment in
   `radiocontrol.py`; the CAT codes still need looking up.
7. **Route radio audio to the PC headphones.** Try Windows' "Listen to this device" on the rig's
   USB audio first; it may need no code.
8. **Investigate a PC-to-PC audio channel** for operating remotely.
9. **`grayline`: low-band WSPR at sunrise/sunset.** First of a set of programs separate from
   `radiocontrol.py` that use it as a toolbox. Design discussed 2026-12-15, nothing built:
   - Runs any time and waits. Window: one hour before to one hour after sunrise and sunset,
     calculated offline from `LOCATION_VAR`. If already in the window, start at once. Keep the PC awake.
   - Start: radio on, poll until it answers (give up if it never does), save each band's settings,
     set up 80/40/30/20, read settings back, start WSJT-X in WSPR mode.
   - End: close WSJT-X, restore settings, 5W, radio off.
   - WSJT-X does the band hopping (option B), not our program. It already uses `rigctld`
     (Hamlib NET rigctl); hopping is currently off there. Use a separate WSJT-X configuration.
   - All four bands load on the low-band antenna; 20-10 normally uses a different one.
   - **Receive-only by default; `grayline tx` to transmit.** 47 CFR 97.203(d) allows unattended
     (automatic control) beacons only from 28.2 MHz up, so 80-20 needs a control operator at the
     control point (97.109). Open: how to enforce this in WSJT-X.
   - Power: use `power_on()`/`power_off()` (done, return True/False). One `\set_powerstat 1` is enough,
     taking about 6-9s. The 12V supply must be on and USB connected, or nothing can wake the rig.
   - Settings per band: DATA-U `MD0C`, roofing 3kHz `RF02`, attenuator `RA0n` (0/6/12/18dB), IPO
     `PA00`, AGC off `GT00`, 5W `PC005`. The rig keeps attenuator, IPO, roofing filter and AGC
     separately per band. Open: attenuator value for each band.
   - Still wanted: a WSPR plan with graphical output.

## Layout

- `src/radiocontrol.py`: every command, written as a plain function (power `p5`…`pmax`, `setCW`/`setSSB`,
  `ft` full tune, the `t<band>c`/`t<band>s` band/mode family driven by `BAND_PLAN` and
  `BAND_MAX_POWER`, `CapeCod`/`Charlotte`, `setdebug`/`unsetdebug`).
- `src/panwidget.py`: standalone console widget for panadapter power (`SS04`).
- `pyproject.toml`: version plus `[project.scripts]`. **Every new command needs an entry
  here.** Keep the `[build-system]`/`[tool.setuptools]` tables (src layout, two modules).
- `scripts/debug_entry.py`: VS Code launcher that calls one named function.
- `docs/radiocontrol_ft_rewrite_spec.pdf`: spec for the v0.3.1 `ft()` rewrite.
- `src/ClaudSocketHandling`: a gitignored scratch file from an old socket experiment. Not used.

## Rules that bite

- **Exactly two installs:** the editable `.venv` copy (for debugging) and the frozen pipx copy
  (what runs at the prompt). **Never `pip install` into a global Python.** After a code or
  entry-point change, run `py -m pipx install --force .` or the command line keeps running the old code.
- **Debugging:** use the "Python: Debug entry point" config. "Debug radiocontrol module"
  never calls any function, so breakpoints inside functions are never hit. That is expected.
- **Every command runs as its own process.** That's why state that has to survive between commands
  (`DEBUG`, `LOCATION_VAR`, `RIG_COM`) lives in the user's registry env vars, not in memory.
- **rigctld runs from the `RigctlDaemon` scheduled task:** `-r %RIG_COM% %RIG_DAEMON_ARGS%`.
  If TCP connects but CAT commands hang, suspect `RIG_DAEMON_ARGS` first: it's unset, or its *name*
  has a trailing space, either of which silently falls back to the Dummy backend. The task reads the
  env vars only once, at launch, so restart it after `CapeCod`/`Charlotte` changes `RIG_COM`.
- **Rig quirks learned the hard way** (verify against the FTDX10 CAT manual, not memory):
  CW-only writes (`KR`/`BI`/`ST`) do nothing unless the rig is already in CW mode;
  `AB;` copies the mode as well as the frequency; `SS05` span values are exactly 7 digits;
  set the frequency *before* `setCW`/`setSSB` so the cursor centers on the new frequency.

## Workflow

- `Development` is the long-lived work branch; `main` is stable and only changes by PR merges from `Development`.
- Release: bump `pyproject.toml` version, add a README History bullet, commit both together,
  `git tag -a vX.Y.Z -m "..."`, then push the branch **and** the tag (`git push origin vX.Y.Z`).
- Test against the real rig. Several of the bugs above only showed up in live use.
