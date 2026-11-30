# CLAUDE.md – radiocontrol

Personal CLI that drives Yaesu rigs by sending CAT commands over `rigctld`'s TCP socket
(localhost:4532): an FTDX10 and an FT-710 at two locations (`CapeCod` → COM7,
`Charlotte` → COM5). The two are mostly CAT-compatible, but not entirely (see Backlog → Debug). Single maintainer; the project sits idle for
weeks or months at a time, so **re-orient before diving in**.

**[README.md](README.md) is the detailed reference.** It covers both installs, PATH
precedence, debugging, the RigctlDaemon task, and the full version history. This file is
the short version plus where things stand right now.

## Where things stand (updated 2026-11-30)

- **Current version: v0.4.1** (tagged, pushed to `origin/Development`, last code work 2026-10-07).
- **`main` does not have v0.4.1 yet.** `origin/main` stops at v0.4.0 (PR #3). Still open: the
  v0.4.1 commit and the README commit that documents RigctlDaemon (`35db01f`).
- **Local `main` is stale** (at v0.3.0 / PR #2). Run `git pull` on `main` before merging into it.
- **Open item:** the `BAND_PLAN` default frequencies in `radiocontrol.py` are reasonable
  picks but have never been checked against the operator's preferences (see the comment
  above the table).

### Next step

Open a PR `Development` → `main` for v0.4.1 and merge it, then fast-forward local `main`.
After that, nothing is in flight. New work starts on `Development`.

## Backlog

### Loose ends
- Merge v0.4.1 `Development` → `main` (see Next step above).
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
