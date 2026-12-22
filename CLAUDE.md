# CLAUDE.md – radiocontrol

Personal CLI that drives Yaesu rigs by sending CAT commands over `rigctld`'s TCP socket
(localhost:4532): an FTDX10 and an FT-710 at two locations (`CapeCod` → COM7,
`Charlotte` → COM5). The two are mostly CAT-compatible, but not entirely (see Backlog → Debug). Single maintainer; the project sits idle for
weeks or months at a time, so **re-orient before diving in**.

**[README.md](README.md) is the detailed reference.** It covers both installs, PATH
precedence, debugging, the RigctlDaemon task, and the full version history. This file is
the short version plus where things stand right now.

## Where things stand (updated 2026-12-18)

- **Released version: v0.4.2** (2026-12-16), on `main`. Tested on the FTDX10: `rigon`/`rigoff`, the
  `Scott`/`NoScott` rework, the 300Hz roofing filter, and `getfrequency()` with the rig off.
  Details are in the README History.
- **On `Development`, unreleased:** the WSPR toolbox for `grayline`: `wsprband()`, `go_to_band()`,
  `save_band()`, `restore_band()`. Tested on the FTDX10 2026-12-16: 80/40/30/20 set up, confirmed and
  restored exactly. `getmode()` no longer reads a `rigctld` error as a mode. Plus `grayline` itself
  (feature 9), including `grayline hour [tune]`, used for the 2026-12-18 night experiment.
- **Python setup is healthy:** all commands run from pipx only, and `.venv` is on Python 3.14.
- **Open item:** the `BAND_PLAN` default frequencies in `radiocontrol.py` are reasonable
  picks but have never been checked against the operator's preferences (see the comment
  above the table).

### Next step

Try band-hop and the aliases on the rig (features 1 and 2: built, simulated only): CW↔SSB hops, then
check keyer, VFO-B mode and power. Then release v0.5.0 (grayline has run three full windows; see feature 9).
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
   CW↔SSB hops. **Built 2026-12-18 with feature 2; 42 simulated tests pass; not yet tried on the rig.**
   Prompt wording unchanged on purpose. Ctrl+C at the prompt still just bails (operator's choice).
2. **Frequency-style band aliases.** `t7`→40m, `t14`→20m, `t18`→17m, `t21`→15m,
   `t25`→12m, `t28`→10m, each with `c` and `s` forms (12 new commands). On purpose, there are
   **no** aliases for 160m, 80m or 30m, so `t10c` always means 10 meters. Aliases live in one
   table next to `BAND_PLAN`, and the functions are generated from it rather than hand-written.
   Each still needs a `[project.scripts]` line. The band-hop prompt (feature 1) accepts aliases too.
3. `Scott` at 5W: done in v0.4.2.
4. 300Hz roofing filter in `setCW`: done in v0.4.2 (FTDX10 only; the FT-710 has no `RF` command).
5. **Split with a number.** Create a split with VFO-B offset by the given number (fixed-point?), with
   a wide filter on VFO-B. Open: confirm the number means kHz up (`split 1.5` = +1.5 kHz), and
   whether CAT allows a separate filter width for VFO-B.
6. **FT8 mode setup command.** Desired settings are already in the "FT8 Settings" comment in
   `radiocontrol.py`; the CAT codes still need looking up.
7. **Route radio audio to the PC headphones.** Try Windows' "Listen to this device" on the rig's
   USB audio first; it may need no code.
8. **Investigate a PC-to-PC audio channel** for operating remotely.
9. **`grayline`: low-band WSPR at sunrise/sunset.** Built 2026-12-16 (`src/grayline.py`, `src/suntimes.py`);
   usage is at the top of `grayline.py`. `grayline test` on the real radio 2026-12-16: setup, hopping,
   restore and power-off all worked, but **WSJT-X decoded nothing** on 20m or 80m.
   - **Resolved: no decodes.** That test was just too short (2 periods). The night runs of 2026-12-17/18
     through the same WSJT-X copy and `wsprband` settings decoded 120 spots in 2 hours. To run this copy by hand:
     `C:\WSJT\wsjtx\bin\wsjtx.exe --rig-name WSPR_Grayline` (it does not set the rig's mode or filters).
   - **Antenna tuner: not a problem on receive.** It needs a carrier to switch bands and can't be bypassed, but an
     operator A/B test 2026-12-17 (everyday WSJT-X, hopping 80/40/30/20) found 24 decodes with it tuned
     (01:16-01:38 UTC) vs 25 without (01:40-02:04), with common stations within 2-3 dB. So receive-only
     hopping needs no tuning. The "with" run used WSJT-X's Tune on band change (Enable Tx on, Tx percentage
     0: Tune carriers only, no WSPR transmissions, which also means operator present). Tuning changed the
     signal amplitude, not the SNR. Caveat: on quiet bands with preamps off, mismatch loss could push band
     noise below the receiver's own floor and then SNR would suffer. That earlier evening's run
     (23:38-00:02 UTC) decoded only on 20m; cause unknown.
   - Handles one window (1h each side of sunrise or sunset), then shuts everything down and exits.
   - **Night experiment, done 2026-12-18 UTC:** `grayline hour tune` 02:08-03:06 (Tune on each band change)
     then `grayline hour` 03:10-04:08 (no tuning; tuner left on 80m), 30 periods each. Result: **skipping
     tuning costs nothing measurable, so no AMP1.** Decodes per period tuned/untuned: 80m 3.1/2.9,
     40m 3.6/3.5, 30m 1.0/0.9, 20m 0.0/0.6. Median SNR change for stations heard in both hours: 80m -1 dB
     (8 stations), 40m 0 dB (5). 80m was matched in both hours, so it is the control: its -1 dB (and one
     steady station moving 5 dB) is band drift. 30m/20m had no common stations; their rates point away
     from the tuner. Caveats: one night, tuned hour always first; the logs can't show whether Tune fired.
     To be sure, repeat with the untuned hour first.
   - Checks before starting, all reported at once: WSPR mode, hopping on, Gray time 120, all four bands
     ticked in the Sunrise/Day/Sunset/Night schedule rows (and Tune row + Tx percentage 0 for `tune`);
     for `test`/`hour`, also that the radio is off (or `takeover`) and no WSJT-X is open. WSJT-X saves
     settings only on closing.
   - Window runs: the operator can use the radio and any WSJT-X while `grayline` waits. When the window
     opens it waits up to 15 min (`GRACE_MINUTES`) for the radio to be off and WSJT-X closed, then skips
     the window.
   - Leaves the radio alone if it is already on (after the 15-min grace for window runs), unless told `takeover`.
   - Receive-only by default, enforced by polling the rig's TX status every 5s. `grayline tx` is for
     when the operator is present: 47 CFR 97.203(d) allows unattended beacons only from 28.2 MHz up.
   - Runs a separate copy of WSJT-X, `--rig-name WSPR_Grayline`, with its own settings file in
     `%LOCALAPPDATA%\WSJT-X - WSPR_Grayline\`. Gray time there must be 120 (total minutes, not each side).
     Its "Tune" boxes only transmit when Enable Tx is on.
   - Restore bands in REVERSE order: power is shared by all bands.
   - 80/40/30/20 all load on the low-band antenna (80m, 40m and random-length dipole elements on one feed);
     20-10 normally uses a different one.
   - **First full windows (receive-only):** sunsets 2026-12-18 and -19, sunrise 2026-12-20. Tuner: 40m on
     the sunrise run (VNA-checked). Evenings believed 80m (Fri) and 40m (Sat), but uncertain: stations heard
     both evenings show no tuner signature (Sat - Fri median SNR: 40m 0 dB over 33 stations, 80m +2.5,
     and the reference bands 30m/20m about +3). So either the setting didn't change or it doesn't matter on
     receive. Curiosity only; VNA-check before a run if it ever matters. All runs used the same antenna:
     80m, 40m and random-length dipole elements sharing one feed point. Saturday sunrise was lost: the USB link to the rig dropped
     at 07:44 and the program hung. Not yet investigated: `watch()` should stop after 30s of no answer.
     Findings (small samples, 2-6 periods per band per 20 min): no band peaks right at sunset/sunrise; bands
     change over instead. Best km/W near the events: 20m (both sunsets; also a 200 mW England spot right at
     sunrise). 40m has the volume; after sunset its median distance doubles (570 to 1,160 km); at sunrise
     its decodes jump ~60% but come from closer in. 80m is best before sunrise and fades after; 30m picks
     up after sunrise. Operator's reading: 20m around sunset, 40m around sunrise; 30m is underused.
   - `grayline midnight`: 30 periods from local midnight (sets up at 23:58). Uses the Night schedule row.
   - Open question: shorten windows to ±30 min? The data says the useful changes run to ±60, so not yet.
     Changing it means changing `margin` in `suntimes.next_windows` AND Gray time in that WSJT-X copy.
   - Still wanted: a WSPR plan with graphical output.
10. **160m: get the antennas to load (station experiment, not code).** `t160c`/`t160s` already exist
    (30W cap; `ft` tunes at 5W). The 80/40/random-length dipole is very short on 160m. Idea to try: tie
    both feedline conductors together and feed against ground/radials ("Marconi T", dipole as top hat).
    Needs a remote relay board to switch between normal and T feed. Safety habit while experimenting:
    check SWR after the 5W tune before going to 30W; above ~2:1, stay at 5W. Verify the FTDX10's
    high-SWR protection in its manual rather than relying on the 30W cap.
11. **6m: `t6c`/`t6s` with `t50c`/`t50s` aliases.** Add 6m to `BAND_PLAN` and `BAND_MAX_POWER`.
    Needs from the operator: CW and SSB default frequencies, power cap, which antenna.

## Layout

- `src/radiocontrol.py`: every command, written as a plain function (power `p5`…`pmax`, `setCW`/`setSSB`,
  `ft` full tune, the `t<band>c`/`t<band>s` band/mode family driven by `BAND_PLAN` and
  `BAND_MAX_POWER`, `CapeCod`/`Charlotte`, `setdebug`/`unsetdebug`).
- `src/panwidget.py`: standalone console widget for panadapter power (`SS04`).
- `src/grayline.py`, `src/suntimes.py`: low-band WSPR program and its sunrise/sunset times.
- `pyproject.toml`: version plus `[project.scripts]`. **Every new command needs an entry
  here.** Keep the `[build-system]`/`[tool.setuptools]` tables (src layout; each new module must be added to `py-modules`).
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
