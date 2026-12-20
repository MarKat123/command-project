r"""grayline: low-band WSPR around sunrise or sunset.

Waits for the next window (one hour before to one hour after), turns the
radio on, sets up 80/40/30/20 for WSPR, and runs WSJT-X. At the end it closes
WSJT-X, puts the radio's settings back, and turns the radio off. It handles
one window, then exits. You can use the radio while it waits; when the window
opens it waits up to 15 minutes for you to turn the radio off and close WSJT-X.

    grayline            receive only; stops if the radio ever transmits
    grayline tx         transmitting allowed -- only while you are at the
                        station or controlling it remotely (47 CFR 97.109)
    grayline takeover   go ahead even if the radio is already on
    grayline test       start right now and run for 5 minutes, receive only
    grayline hour       start right now and run for exactly one hour (30 WSPR
                        periods), receive only
    grayline hour tune  the same, but WSJT-X may send its short Tune carrier on
                        each band change: click "Enable Tx" in WSJT-X once it
                        starts. Needs Tx percentage 0 there; stops if anything
                        longer than a Tune is sent. Be at the station or
                        controlling it remotely (47 CFR 97.109)
    grayline midnight   wait for local midnight and run exactly one hour (30
                        WSPR periods), receive only. Started between 00:00
                        and 01:00, it runs from then until 01:00
    grayline times      just show the coming windows
    grayline restore    put settings back after a crash or power failure

Words can be combined, e.g. "grayline tx takeover".
Logs are in %LOCALAPPDATA%\WSJT-X - WSPR_Grayline\ (ALL_WSPR.TXT, WSPR_history.txt).
Ctrl+C stops early and still puts everything back.
"""
import ctypes
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import radiocontrol as r
import suntimes

WSJTX = Path(r"C:\WSJT\wsjtx\bin\wsjtx.exe")
# Started with --rig-name, WSJT-X runs as a separate copy with its own settings
# file, so the everyday (FT8) setup is never touched. (--config would be riskier:
# if the configuration is missing, WSJT-X silently uses the everyday one.)
WSJTX_NAME = "WSPR_Grayline"
WSJTX_INI = (Path(os.environ.get("LOCALAPPDATA", "")) / f"WSJT-X - {WSJTX_NAME}"
             / f"WSJT-X - {WSJTX_NAME}.ini")
# WSJT-X counts this many minutes TOTAL, centered on sunrise/sunset, so 120
# matches our one hour each side. Outside it, it uses its Day and Night bands.
GRAY_TIME_MINUTES = 120
SAVED_FILE = Path(os.environ.get("LOCALAPPDATA", "")) / "radiocontrol" / "grayline_saved.json"
WORDS = {"tx", "tune", "takeover", "test", "hour", "midnight", "times", "restore"}
# WSJT-X's band-hopping schedule rows, and the bands we expect ticked in them
SCHEDULE_ROWS = {1: "Sunrise grayline", 2: "Day", 3: "Sunset grayline", 4: "Night", 5: "Tune"}
WSJTX_BAND_ORDER = ["2190m", "630m", "560m", "160m", "80m", "60m", "40m", "30m", "20m",
                    "17m", "15m", "12m", "10m", "6m", "4m", "2m"]
LONGEST_TUNE_SECONDS = 30       # a Tune carrier is under 10s; a WSPR transmission is 110s
POLL_SECONDS = 5
GRACE_MINUTES = 15              # at a window's start, how long to wait for a busy radio/WSJT-X
RECHECK_SECONDS = 30


def log(message: str):
    print(f"{datetime.now():%a %H:%M:%S}  {message}", flush=True)


def local(when: datetime) -> str:
    return f"{when.astimezone():%a %b %d %H:%M}"


def keep_awake(on: bool):
    """Ask Windows not to sleep while we wait. The screen may still turn off."""
    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    ctypes.windll.kernel32.SetThreadExecutionState(
        ctypes.c_uint(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0)))


# --- WSJT-X ----------------------------------------------------------------

def wsjtx_running() -> bool:
    result = subprocess.run(["tasklist", "/FI", "IMAGENAME eq wsjtx.exe", "/NH"],
                            capture_output=True, text=True)
    return "wsjtx.exe" in result.stdout.lower()


def schedule_bands(lines, row: int) -> set:
    r"""Bands ticked in one row of WSJT-X's band-hopping schedule. Each row is
    stored as a Qt bit array, written with Qt's escapes, e.g.
    phases\1\bands=@Variant(\0\0\0\r\0\0\0 \xd0\x1\0\0)"""
    prefix = f"phases\\{row}\\bands=@Variant("
    text = next((line[len(prefix):-1] for line in lines if line.startswith(prefix)), "")
    data, i = bytearray(), 0
    escapes = {"0": 0, "a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, "\\": 92, '"': 34}
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            if text[i + 1] == "x":
                j = i + 2
                while j < len(text) and j < i + 4 and text[j] in "0123456789abcdefABCDEF":
                    j += 1
                data.append(int(text[i + 2:j], 16)); i = j
                continue
            data.append(escapes.get(text[i + 1], ord(text[i + 1]))); i += 2
            continue
        data.append(ord(text[i]) & 0xFF); i += 1
    bits = data[8:]                 # after the type (4 bytes) and bit count (4 bytes)
    return {band for n, band in enumerate(WSJTX_BAND_ORDER)
            if n // 8 < len(bits) and bits[n // 8] >> (n % 8) & 1}


def wsjtx_problems(tune: bool = False, check_running: bool = True) -> list:
    """Everything that stops WSJT-X being started for us (empty if nothing
    does), so they can all be fixed in one go. check_running=False skips
    "is a WSJT-X open?", for when the start is hours away."""
    problems = []
    if not WSJTX.exists():
        problems.append(f"WSJT-X was not found at {WSJTX}")
    if check_running and wsjtx_running():
        problems.append("WSJT-X is already running -- close it first (it saves its settings on closing)")
    try:
        lines = WSJTX_INI.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return problems + [f"Could not read {WSJTX_INI}"]
    for wanted, name in (("Mode=WSPR", "WSPR mode"), ("BandHopping=true", "band hopping on"),
                         (f"GrayLineDuration={GRAY_TIME_MINUTES}", f"Gray time of {GRAY_TIME_MINUTES} min")):
        if wanted not in lines:
            problems.append(f"Needs {name}")
    wanted = set(r.WSPR_BANDS)
    for row in (1, 2, 3, 4, 5) if tune else (1, 2, 3, 4):
        missing = wanted - schedule_bands(lines, row)
        if missing:
            problems.append(f'Schedule: tick {", ".join(sorted(missing, key=lambda b: -int(b[:-1])))} '
                            f'in the "{SCHEDULE_ROWS[row]}" row')
    if tune and "PctTx=0" not in lines:
        problems.append("Set Tx percentage to 0, so it sends Tune carriers but no WSPR transmissions")
    return problems


def report(problems: list, waiting: bool = False) -> bool:
    """Log every problem at once; True if there were any."""
    if problems:
        log("Can't start yet. Fix all of these" + (":" if waiting else ", then try again:"))
        for p in problems:
            print(f"    - {p}")
        if any(not p.startswith(("The radio", "WSJT-X is already running")) for p in problems):
            print(f'  WSJT-X settings: start it with  {WSJTX} --rig-name {WSJTX_NAME}'
              "  and close it afterward so it saves them.")
    return bool(problems)


def radio_on_problem(takeover: bool) -> list:
    if r.is_rig_on() and not takeover:
        return ['The radio is already on, so someone may be using it. Turn it off with "rigoff", '
                'or add "takeover" to use it as it is']
    return []


def close_wsjtx(process):
    """Ask it to close normally, so it saves its settings; force it only if
    it won't."""
    if process is None or process.poll() is not None:
        return
    log("Closing WSJT-X")
    for command in (["taskkill", "/PID", str(process.pid)],
                    ["taskkill", "/F", "/T", "/PID", str(process.pid)]):
        subprocess.run(command, capture_output=True)
        try:
            process.wait(20)
            return
        except subprocess.TimeoutExpired:
            log("WSJT-X did not close; forcing it")


# --- Radio -----------------------------------------------------------------

def store(saved: dict):
    """Keep the settings on disk too, in case the program or PC dies mid-run."""
    SAVED_FILE.parent.mkdir(parents=True, exist_ok=True)
    SAVED_FILE.write_text(json.dumps(saved, indent=1))


def set_up_bands(saved: dict) -> bool:
    saved["start"] = r.save_band()
    if saved["start"] is None:
        return False
    store(saved)
    for band in r.WSPR_BANDS:
        settings = r.save_band() if r.go_to_band(band) else None
        if settings is None:
            log(f"{band}: could not save its settings")
            return False
        saved["bands"][band] = settings
        store(saved)
        if not r.wsprband(band):
            log(f"{band}: WSPR setup failed")
            return False
        log(f"{band}: ready")
    return True


def restore_bands(saved: dict) -> bool:
    """Undo set_up_bands(), in reverse order (some settings are shared by all
    bands). Keeps the file if anything could not be put back."""
    if saved.get("start") is None:
        return True             # nothing was changed
    ok = True
    r.send_rig("W ST0; 0")      # WSJT-X may leave split on
    for band in reversed(list(saved["bands"])):
        ok = r.go_to_band(band) and r.restore_band(saved["bands"][band]) and ok
    ok = r.restore_band(saved["start"]) and ok
    if ok:
        SAVED_FILE.unlink(missing_ok=True)
        log("Radio settings restored")
    else:
        log('Some settings were NOT restored. Run "grayline restore" to try again')
    return ok


def watch(process, end: datetime, transmit: str):
    """Return when the run ends, or when something goes wrong. transmit is
    "no", "tune" (short Tune carriers only) or "yes"."""
    silent = sending = 0
    while datetime.now(timezone.utc) < end:
        if process.poll() is not None:
            log("WSJT-X was closed")
            return
        status = r.send_rig("W TX; 4")
        if status is None or not status.startswith("TX"):
            silent += 1
            if silent >= 6:
                log("The radio stopped answering")
                return
        else:
            silent = 0
            sending = 0 if status.startswith("TX0") else sending + 1
            if transmit == "no" and sending:
                log('TRANSMITTING in receive-only mode -- stopping. Turn off "Enable Tx" in WSJT-X')
                return
            if transmit == "tune" and sending * POLL_SECONDS > LONGEST_TUNE_SECONDS:
                log("Transmitted for longer than a Tune -- stopping. Check Tx percentage is 0 in WSJT-X")
                return
        time.sleep(POLL_SECONDS)
    log("End of the run")


def operate(end, transmit: str, takeover: bool, minutes: int = 0) -> int:
    """Run one session. With minutes, it lasts that long from the first full
    WSPR period after WSJT-X starts (WSPR periods begin on even minutes);
    otherwise it ends at end."""
    if report(radio_on_problem(takeover) + wsjtx_problems(transmit == "tune")):
        return 1
    log("Turning the radio on")
    if not r.power_on():
        log("The radio did not turn on -- check the 12V supply and USB cable")
        return 1
    saved, process, started = {"start": None, "bands": {}}, None, False
    try:
        if set_up_bands(saved):
            process = subprocess.Popen([str(WSJTX), "--rig-name", WSJTX_NAME])
            started = True
            if minutes:
                # the next even minute at least 20s away, giving WSJT-X time to start
                first = (datetime.now(timezone.utc) + timedelta(seconds=20)).replace(second=0, microsecond=0)
                first += timedelta(minutes=2 - first.minute % 2)
                end = first + timedelta(minutes=minutes, seconds=10)
                log(f"First full WSPR period starts {first.astimezone():%H:%M:%S}")
            mode = {"no": "receive only", "tune": 'Tune carriers allowed -- click "Enable Tx" now',
                    "yes": "transmit allowed"}[transmit]
            log(f"WSJT-X started ({mode}); running until {end.astimezone():%H:%M:%S}")
            watch(process, end, transmit)
    except KeyboardInterrupt:
        log("Stopped by Ctrl+C")
    finally:
        signal.signal(signal.SIGINT, signal.SIG_IGN)    # don't interrupt the cleanup
        close_wsjtx(process)
        restored = restore_bands(saved)
        off = r.power_off()
        log("Radio is off" if off else "Could not confirm the radio is off")
    return 0 if started and restored and off else 1


def wait_until_free(tune: bool, takeover: bool, end: datetime) -> bool:
    """At the start of a window, give the operator up to GRACE_MINUTES to turn
    the radio off and close WSJT-X (or fix settings) rather than giving up on
    the whole window. Reports again only when the list of problems changes."""
    give_up = min(datetime.now(timezone.utc) + timedelta(minutes=GRACE_MINUTES), end)
    shown = None
    while True:
        problems = radio_on_problem(takeover) + wsjtx_problems(tune)
        if not problems:
            if shown is not None:
                log("All clear -- starting")
            return True
        if datetime.now(timezone.utc) >= give_up:
            log(f"Still not clear after {GRACE_MINUTES} minutes -- skipping this window")
            return False
        if problems != shown:
            report(problems, waiting=True)
            log(f"The window has opened. Will start as soon as these are fixed; "
                f"giving up at {local(give_up)}")
            shown = problems
        time.sleep(RECHECK_SECONDS)


def restore_after_crash() -> int:
    if not SAVED_FILE.exists():
        log("Nothing to restore")
        return 0
    if not r.power_on():
        log("The radio did not turn on")
        return 1
    return 0 if restore_bands(json.loads(SAVED_FILE.read_text())) else 1


# --- Main ------------------------------------------------------------------

def run() -> int:
    words = {w.lower() for w in sys.argv[1:]}
    if (words - WORDS or len(words & {"test", "hour", "midnight"}) > 1 or {"tx", "tune"} <= words
            or ("tune" in words and not words & {"test", "hour", "midnight"})):
        print(__doc__)
        return 2
    if "restore" in words:
        return restore_after_crash()

    location = r.get_user_env_var("LOCATION_VAR")
    grid = suntimes.GRID_SQUARES.get(location)
    if grid is None:
        log(f"Don't know the grid square for location {location}. Run CapeCod or Charlotte first")
        return 1
    if "times" in words:
        print(f"Grayline windows for {location} ({grid}), local time:")
        for name, start, event, end in suntimes.next_windows(datetime.now(timezone.utc), grid, 6):
            print(f"  {name:8}{local(event)}   window {start.astimezone():%H:%M} - {end.astimezone():%H:%M}")
        return 0
    if SAVED_FILE.exists():
        log('The last run did not finish cleanly. Run "grayline restore" first')
        return 1
    transmit = "tune" if "tune" in words else "yes" if "tx" in words else "no"
    immediate = bool(words & {"test", "hour"})
    # find out about settings now, not at 5 in the morning. Whether the radio is on
    # or a WSJT-X is open only matters when starting now: you may be operating
    # until the window opens.
    if report((radio_on_problem("takeover" in words) if immediate else [])
              + wsjtx_problems(transmit == "tune", check_running=immediate)):
        return 1

    if immediate:
        minutes = 60 if "hour" in words else 5
        keep_awake(True)
        try:
            return operate(None, transmit, "takeover" in words, minutes)
        finally:
            keep_awake(False)

    minutes = 0
    if "midnight" in words:
        # 30 WSPR periods from local midnight. Set up 2 minutes early so WSJT-X
        # is listening for the 00:00 period. Started between 00:00 and 01:00,
        # it runs from now until 01:00.
        now = datetime.now().astimezone()
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if now >= midnight + timedelta(hours=1):
            midnight += timedelta(days=1)
        start = (midnight - timedelta(minutes=2)).astimezone(timezone.utc)
        end = (midnight + timedelta(hours=1, seconds=10)).astimezone(timezone.utc)
        minutes = 60 if datetime.now(timezone.utc) < start else 0
        log(f"Midnight run: {local(midnight)} to {local(end - timedelta(seconds=10))}")
    else:
        name, start, event, end = suntimes.next_windows(datetime.now(timezone.utc), grid)[0]
        log(f"{location}: {name} is {local(event)}; window {local(start)} to {local(end)}")
    keep_awake(True)
    try:
        if datetime.now(timezone.utc) < start:
            log(f"Waiting. You can use the radio until then: turn it off (rigoff) and close "
                f"WSJT-X by {local(start)}. Ctrl+C to cancel")
        while datetime.now(timezone.utc) < start:
            time.sleep(min(30, max(0.1, (start - datetime.now(timezone.utc)).total_seconds())))
        if not wait_until_free(transmit == "tune", "takeover" in words, end):
            return 1
        return operate(end, transmit, "takeover" in words, minutes)
    except KeyboardInterrupt:
        log("Cancelled")
        return 1
    finally:
        keep_awake(False)


if __name__ == "__main__":
    sys.exit(run())
