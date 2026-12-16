"""grayline: low-band WSPR around sunrise or sunset.

Waits for the next window (one hour before to one hour after), turns the
radio on, sets up 80/40/30/20 for WSPR, and runs WSJT-X. At the end it closes
WSJT-X, puts the radio's settings back, and turns the radio off. It handles
one window, then exits.

    grayline            receive only; stops if the radio ever transmits
    grayline tx         transmitting allowed -- only while you are at the
                        station or controlling it remotely (47 CFR 97.109)
    grayline takeover   go ahead even if the radio is already on
    grayline test       start right now and run for 5 minutes, receive only
    grayline times      just show the coming windows
    grayline restore    put settings back after a crash or power failure

Words can be combined, e.g. "grayline tx takeover".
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
WORDS = {"tx", "takeover", "test", "times", "restore"}
POLL_SECONDS = 5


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


def wsjtx_problem():
    """Why WSJT-X can't be started for us, or None if it can."""
    if not WSJTX.exists():
        return f"WSJT-X was not found at {WSJTX}"
    if wsjtx_running():
        return "WSJT-X is already running -- close it first"
    try:
        lines = WSJTX_INI.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return f"Could not read {WSJTX_INI}"
    for wanted, name in (("Mode=WSPR", "WSPR mode"), ("BandHopping=true", "band hopping on"),
                         (f"GrayLineDuration={GRAY_TIME_MINUTES}", f"Gray time of {GRAY_TIME_MINUTES} min")):
        if wanted not in lines:
            return f'The "{WSJTX_NAME}" copy of WSJT-X needs {name}. Start it with: wsjtx --rig-name {WSJTX_NAME}'
    return None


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


def watch(process, end: datetime, transmit: bool):
    """Return when the window ends, or when something goes wrong."""
    silent = 0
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
            if not transmit and not status.startswith("TX0"):
                log('TRANSMITTING in receive-only mode -- stopping. Turn off "Enable Tx" in WSJT-X')
                return
        time.sleep(POLL_SECONDS)
    log("End of the window")


def operate(end: datetime, transmit: bool, takeover: bool) -> int:
    if r.is_rig_on() and not takeover:
        log('The radio is already on, so someone may be using it. Nothing done. '
            'Use "grayline takeover" to go ahead anyway')
        return 1
    problem = wsjtx_problem()
    if problem:
        log(problem)
        return 1
    log("Turning the radio on")
    if not r.power_on():
        log("The radio did not turn on -- check the 12V supply and USB cable")
        return 1
    saved, process, started = {"start": None, "bands": {}}, None, False
    try:
        if set_up_bands(saved):
            log(f"Starting WSJT-X ({'transmit allowed' if transmit else 'receive only'}) until {local(end)}")
            process = subprocess.Popen([str(WSJTX), "--rig-name", WSJTX_NAME])
            started = True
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
    if words - WORDS or {"test", "tx"} <= words:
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
    problem = wsjtx_problem()       # find out now, not at 5 in the morning
    if problem:
        log(problem)
        return 1

    if "test" in words:
        return operate(datetime.now(timezone.utc) + timedelta(minutes=5), False, "takeover" in words)

    name, start, event, end = suntimes.next_windows(datetime.now(timezone.utc), grid)[0]
    log(f"{location}: {name} is {local(event)}; window {local(start)} to {local(end)}")
    keep_awake(True)
    try:
        if datetime.now(timezone.utc) < start:
            log("Waiting. Ctrl+C to cancel")
        while datetime.now(timezone.utc) < start:
            time.sleep(min(30, max(0.1, (start - datetime.now(timezone.utc)).total_seconds())))
        return operate(end, "tx" in words, "takeover" in words)
    except KeyboardInterrupt:
        log("Cancelled")
        return 1
    finally:
        keep_awake(False)


if __name__ == "__main__":
    sys.exit(run())
