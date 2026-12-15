"""Record a demo take straight from the Android device with ADB, without the user.

The agent that drives the device with ADB starts the recording itself before the first
action and stops it after the result of the case is on screen:

    record_demo.py start [--serial <device>] [--name <name>] [--project <ticket>]
    record_demo.py stop  [--serial <device>] [--project <ticket>]
    record_demo.py discard [--serial <device>]

`start` launches `adb shell screenrecord` in the background and returns once the device
is recording. `stop` ends it with SIGINT (so the MP4 is finalized), pulls the take into
the work folder of the demo (the same one `demo_workspace.py` creates, as
`<name>-ORIGINAL.mp4`) and deletes it from the device. A take that was not collected
(it hit the time limit, or its pull failed) blocks the next `start` until `stop` collects
it or `discard` deletes it, so no take is left behind on the device. Both print JSON on stdout and
their progress on stderr. When the device's `screenrecord` accepts `--time-limit 0` the
take has no limit; on older builds it stops on its own at 180 s, `stop` reports it with
`"hit_time_limit": true` and a longer demo goes in one take per case.

adb comes from `$ADB`, the PATH or the Android SDK; `ensure_tools.py --record` installs it.

Exit codes: 0 done, 1 no adb or no device, 2 an adb command failed, 64 invalid arguments.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import android_sdk
from constants import (
    RECORDING_BIT_RATE,
    RECORDING_NO_LIMIT_HELP_MARK,
    RECORDING_REMOTE_DIR,
    RECORDING_REMOTE_PREFIX,
    RECORDING_START_TIMEOUT_SECONDS,
    RECORDING_STATE_DIR_NAME,
    RECORDING_STOP_TIMEOUT_SECONDS,
    RECORDING_TIME_LIMIT_SECONDS,
)
from demo_workspace import create_workspace, safe_name, workspace_parent
from terminal_style import StepPrinter

EXIT_NO_DEVICE = 1
EXIT_ADB_FAILED = 2
EXIT_USAGE = 64
POLL_SECONDS = 0.2
# The SIGINT that makes screenrecord write the end of the MP4; `kill` covers devices
# whose toybox has no pkill.
STOP_COMMAND = "pkill -INT screenrecord || kill -INT $(pidof screenrecord)"


class RecordingError(Exception):
    """A recording step failed; `exit_code` says whether a device or adb is to blame."""

    def __init__(self, message, exit_code=EXIT_ADB_FAILED):
        super().__init__(message)
        self.exit_code = exit_code


def find_adb():
    """The adb to use (see android_sdk.find_adb), or a clear error when it is missing."""
    found = android_sdk.find_adb()
    if not found:
        raise RecordingError("adb is not installed: run ensure_tools.py --record (it installs the "
                             "Android SDK platform-tools) or set ADB to its path", EXIT_NO_DEVICE)
    return found


class Adb:
    """Thin runner of adb commands against one device."""

    def __init__(self, executable, serial=None):
        self.executable = executable
        self.serial = serial

    def command(self, *arguments):
        prefix = [self.executable] + (["-s", self.serial] if self.serial else [])
        return prefix + list(arguments)

    def run(self, *arguments, check=True):
        command = self.command(*arguments)
        try:
            completed = subprocess.run(command, capture_output=True, text=True,
                                       encoding="utf-8", errors="replace")
        except OSError as error:
            raise RecordingError(f"cannot run {self.executable}: {error}", EXIT_NO_DEVICE) from error
        if check and completed.returncode != 0:
            detail = (completed.stderr or completed.stdout).strip()[:300]
            raise RecordingError(f"`adb {' '.join(arguments)}` failed on {self.serial} "
                                 f"(exit {completed.returncode}): {detail}")
        return completed


def connected_devices(adb):
    """Serials of the devices ready for commands, from `adb devices`."""
    output = adb.run("devices").stdout
    return [line.split()[0] for line in output.splitlines()[1:]
            if len(line.split()) >= 2 and line.split()[1] == "device"]


def choose_device(adb, serial=None):
    devices = connected_devices(adb)
    if serial:
        if serial not in devices:
            raise RecordingError(f"device {serial} is not connected (connected: "
                                 f"{', '.join(devices) or 'none'})", EXIT_NO_DEVICE)
        return serial
    if len(devices) == 1:
        return devices[0]
    if not devices:
        raise RecordingError("no Android device or emulator is connected: start the emulator or "
                             "plug the phone in with USB debugging on", EXIT_NO_DEVICE)
    raise RecordingError(f"several devices are connected ({', '.join(devices)}): pass --serial",
                         EXIT_NO_DEVICE)


def recorder_running(adb):
    return bool(adb.run("shell", "pidof", "screenrecord", check=False).stdout.strip())


def supported_time_limit(adb):
    """0 (no limit) when the device's screenrecord accepts it, else its 180 s maximum."""
    completed = adb.run("shell", "screenrecord", "--help", check=False)
    help_text = completed.stdout + completed.stderr
    return 0 if RECORDING_NO_LIMIT_HELP_MARK in help_text else RECORDING_TIME_LIMIT_SECONDS


def wait_until(condition, timeout, clock=time.monotonic, sleep=time.sleep):
    deadline = clock() + timeout
    while clock() < deadline:
        if condition():
            return True
        sleep(POLL_SECONDS)
    return condition()


def state_dir(parent=None):
    return Path(parent or workspace_parent()) / RECORDING_STATE_DIR_NAME


def state_file(serial, parent=None):
    return state_dir(parent) / f"{safe_name(re.sub(r'[^A-Za-z0-9._-]', '-', serial))}.json"


def detached_process_options():
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
    return {"start_new_session": True}


def start_recording(adb, name=None, parent=None, printer=None, now=time.time, project=None):
    """Start `screenrecord` on the device and return the state of the take."""
    printer = printer or StepPrinter(2, stream=sys.stderr)
    state_path = state_file(adb.serial, parent)
    if state_path.is_file():
        # A take that hit the time limit, or whose pull failed, is still on the device: a new
        # start would overwrite its state and leave it there with no way to collect it.
        pending = json.loads(state_path.read_text(encoding="utf-8"))
        raise RecordingError(f"{adb.serial} has a pending take ({pending.get('remote_path')}, "
                             f"\"{pending.get('name')}\"): collect it with `record_demo.py stop "
                             f"--serial {adb.serial}` or delete it with `record_demo.py discard "
                             f"--serial {adb.serial}` before starting another")
    if recorder_running(adb):
        raise RecordingError(f"{adb.serial} is already recording: stop that take first with "
                             f"`record_demo.py stop --serial {adb.serial}`")
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now()))
    take_name = safe_name(name) if name else f"demo-{stamp}"
    remote_path = f"{RECORDING_REMOTE_DIR}/{RECORDING_REMOTE_PREFIX}{stamp}.mp4"
    time_limit = supported_time_limit(adb)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    log_path = state_path.with_suffix(".log")
    printer.step(1, f"Grabando la pantalla de {adb.serial}")
    with open(log_path, "w", encoding="utf-8") as log:
        process = subprocess.Popen(
            adb.command("shell", "screenrecord", "--time-limit", str(time_limit),
                        "--bit-rate", str(RECORDING_BIT_RATE), remote_path),
            stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            **detached_process_options())
    started = wait_until(lambda: recorder_running(adb) or process.poll() is not None,
                         RECORDING_START_TIMEOUT_SECONDS)
    if not started or not recorder_running(adb):
        process.kill()
        detail = log_path.read_text(encoding="utf-8", errors="replace").strip()[:300]
        raise RecordingError(f"screenrecord did not start on {adb.serial}: {detail or 'no output'}")
    state = {"serial": adb.serial, "name": take_name, "remote_path": remote_path,
             "started_at": now(), "time_limit_seconds": time_limit}
    if project is not None:
        state["project"] = project
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    limit_text = "sin límite de tiempo" if time_limit == 0 else f"se corta sola a los {time_limit} s"
    printer.status("done", f"grabando en {remote_path} ({limit_text})")
    return state


def stop_recording(adb, parent=None, printer=None, now=time.time, project=None):
    """Stop the take of the device, pull it into its work folder and delete it from the device."""
    printer = printer or StepPrinter(3, stream=sys.stderr)
    state_path = state_file(adb.serial, parent)
    if not state_path.is_file():
        raise RecordingError(f"there is no take started with record_demo.py on {adb.serial}",
                             EXIT_NO_DEVICE)
    state = json.loads(state_path.read_text(encoding="utf-8"))
    elapsed = now() - state["started_at"]
    printer.step(1, "Cortando la grabación")
    was_running = recorder_running(adb)
    if was_running:
        adb.run("shell", STOP_COMMAND, check=False)
        if not wait_until(lambda: not recorder_running(adb), RECORDING_STOP_TIMEOUT_SECONDS):
            raise RecordingError(f"screenrecord did not stop on {adb.serial} after "
                                 f"{RECORDING_STOP_TIMEOUT_SECONDS} s")
        printer.status("done", f"grabación cortada a los {elapsed:.1f} s")
    else:
        printer.status("warning", "screenrecord ya había terminado antes de cortarla "
                                  f"(límite: {state['time_limit_seconds'] or 'ninguno'} s)")
    printer.step(2, "Copiando la toma a la carpeta de la demo")
    staging = state_dir(parent) / f"{state['name']}.mp4"
    adb.run("pull", state["remote_path"], str(staging))
    try:
        workspace = create_workspace(staging, parent, project=project or state.get("project"))
    finally:
        staging.unlink(missing_ok=True)
    printer.status("done", workspace["stages"]["ORIGINAL"])
    printer.step(3, "Borrando la toma del dispositivo")
    adb.run("shell", "rm", "-f", state["remote_path"])
    state_path.unlink()
    state_path.with_suffix(".log").unlink(missing_ok=True)
    printer.status("done", state["remote_path"])
    limit = state["time_limit_seconds"]
    hit_limit = not was_running and limit > 0 and elapsed >= limit - 1
    return {**workspace, "serial": adb.serial, "elapsed_seconds": round(elapsed, 1),
            "hit_time_limit": hit_limit}


def discard_recording(adb, parent=None, printer=None):
    """Stop the pending take of the device, if it still records, and delete it unsaved."""
    printer = printer or StepPrinter(1, stream=sys.stderr)
    state_path = state_file(adb.serial, parent)
    if not state_path.is_file():
        raise RecordingError(f"there is no take started with record_demo.py on {adb.serial}",
                             EXIT_NO_DEVICE)
    state = json.loads(state_path.read_text(encoding="utf-8"))
    printer.step(1, "Descartando la toma pendiente")
    if recorder_running(adb):
        adb.run("shell", STOP_COMMAND, check=False)
        if not wait_until(lambda: not recorder_running(adb), RECORDING_STOP_TIMEOUT_SECONDS):
            raise RecordingError(f"screenrecord did not stop on {adb.serial} after "
                                 f"{RECORDING_STOP_TIMEOUT_SECONDS} s")
    adb.run("shell", "rm", "-f", state["remote_path"])
    state_path.unlink()
    state_path.with_suffix(".log").unlink(missing_ok=True)
    printer.status("done", f"borrada {state['remote_path']}")
    return {"serial": adb.serial, "discarded": state["remote_path"], "name": state["name"]}


class UsageParser(argparse.ArgumentParser):
    """argparse with exit code 64 for invalid arguments, apart from adb failures (2)."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(EXIT_USAGE, f"{self.prog}: error: {message}\n")


def main(argv=None):
    parser = UsageParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("start", "stop", "discard"),
                        help="start the take, stop and save it, or discard a pending one")
    parser.add_argument("--serial", help="device to record (adb devices); required with several")
    parser.add_argument("--name", help="name of the demo folder (start only); default demo-<date>")
    parser.add_argument("--project", help="project or ticket for start or stop")
    args = parser.parse_args(argv)
    printer = StepPrinter({"start": 2, "stop": 3, "discard": 1}[args.action], stream=sys.stderr)
    printer.banner(f"Grabación de demo Android · {args.action}")
    try:
        adb = Adb(find_adb())
        adb.serial = choose_device(adb, args.serial)
        if args.action == "start":
            result = start_recording(adb, args.name, printer=printer, project=args.project)
            printer.step(2, "Lista para la primera acción")
            printer.status("done", f"al terminar el caso: record_demo.py stop --serial {adb.serial}")
        elif args.action == "stop":
            result = stop_recording(adb, printer=printer, project=args.project)
        else:
            result = discard_recording(adb, printer=printer)
    except (RecordingError, OSError, ValueError) as error:
        exit_code = getattr(error, "exit_code", EXIT_ADB_FAILED)
        printer.summary(False, f"record_demo {args.action} failed: {error}")
        return exit_code
    printer.summary(True, {"start": "grabación en curso", "stop": "toma guardada",
                           "discard": "toma descartada"}[args.action])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
