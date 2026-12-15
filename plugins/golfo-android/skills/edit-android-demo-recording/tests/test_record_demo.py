"""record_demo.py against a stand-in adb executable that behaves like one device.

Only the adb binary is replaced (through the `ADB` variable the script honors): the
script runs as a real process, starts a real background recorder and pulls a real file.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from constants import RECORDING_STATE_DIR_NAME, WORKSPACE_DIR_ENVIRONMENT  # noqa: E402
import record_demo  # noqa: E402

# A device in a folder: `sdcard/` is its storage, `recorder.pid` exists while it records.
FAKE_ADB = textwrap.dedent('''
    import os, shutil, sys, time
    from pathlib import Path

    device = Path(os.environ["FAKE_DEVICE_DIR"])
    arguments = sys.argv[1:]
    if arguments[:1] == ["-s"]:
        arguments = arguments[2:]
    (device / "calls.log").open("a").write(" ".join(arguments) + "\\n")
    if arguments == ["devices"]:
        print("List of devices attached")
        for serial in filter(None, os.environ.get("FAKE_DEVICES", "").split(",")):
            print(f"{serial}\\tdevice")
        print("offline-1\\toffline")
        sys.exit(0)
    pid_file, stop_file = device / "recorder.pid", device / "stop"
    if arguments[:2] == ["shell", "screenrecord"] and "--help" in arguments:
        print(os.environ.get("FAKE_HELP", "Set to 0 to remove the time limit."))
        sys.exit(0)
    if arguments[:2] == ["shell", "screenrecord"]:
        limit = int(arguments[arguments.index("--time-limit") + 1])
        remote = arguments[-1]
        pid_file.write_text("4242")
        started = time.monotonic()
        while not stop_file.exists() and not (limit and time.monotonic() - started >= limit):
            time.sleep(0.02)
        target = device / "sdcard" / Path(remote).name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(b"mp4 take")
        stop_file.unlink(missing_ok=True)
        pid_file.unlink()
        sys.exit(0)
    if arguments == ["shell", "pidof", "screenrecord"]:
        if pid_file.exists():
            print("4242")
            sys.exit(0)
        sys.exit(1)
    if arguments[:1] == ["shell"] and "pkill -INT screenrecord" in arguments[1]:
        if not pid_file.exists():
            sys.exit(1)
        stop_file.write_text("")
        sys.exit(0)
    if arguments[:1] == ["pull"]:
        shutil.copy(device / "sdcard" / Path(arguments[1]).name, arguments[2])
        sys.exit(0)
    if arguments[:3] == ["shell", "rm", "-f"]:
        (device / "sdcard" / Path(arguments[3]).name).unlink(missing_ok=True)
        sys.exit(0)
    print(f"unexpected adb call: {arguments}", file=sys.stderr)
    sys.exit(3)
''')


@unittest.skipIf(sys.platform == "win32", "the stand-in adb is a POSIX shell shim")
class RecordDemoTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.device = root / "device"
        self.device.mkdir()
        self.parent = root / "Demos Android"
        fake_script = root / "fake_adb.py"
        fake_script.write_text(FAKE_ADB)
        self.adb = root / "adb"
        self.adb.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake_script}" "$@"\n')
        self.adb.chmod(0o755)
        self.environment = {**os.environ, "ADB": str(self.adb), "FAKE_DEVICE_DIR": str(self.device),
                            "FAKE_DEVICES": "emulator-5554", WORKSPACE_DIR_ENVIRONMENT: str(self.parent),
                            "NO_COLOR": "1"}

    def tearDown(self):
        subprocess.run([str(self.adb), "shell", "pkill -INT screenrecord"], env=self.environment,
                       capture_output=True)
        time.sleep(0.1)
        self.directory.cleanup()

    def run_script(self, *arguments, **environment):
        return subprocess.run([sys.executable, str(SCRIPTS / "record_demo.py"), *arguments],
                              capture_output=True, text=True,
                              env={**self.environment, **environment}, timeout=60)

    def calls(self):
        return (self.device / "calls.log").read_text().splitlines()

    def test_project_from_start_or_stop(self):
        for action in ("start", "stop"):
            options = ["--project", "APP-384"]
            started = self.run_script("start", "--name", action, *(options if action == "start" else []))
            self.assertEqual(started.returncode, 0, started.stderr)
            stopped = self.run_script("stop", *(options if action == "stop" else []))
            self.assertEqual(stopped.returncode, 0, stopped.stderr)
            result = json.loads(stopped.stdout)
            original = Path(result["stages"]["ORIGINAL"])
            self.assertEqual(original.parent, self.parent / "APP-384" / action / "stages")
            self.assertEqual(original.read_bytes(), b"mp4 take")

    def test_records_a_take_into_its_work_folder_and_cleans_the_device(self):
        started = self.run_script("start", "--name", "pago: tarjeta")
        self.assertEqual(started.returncode, 0, started.stderr)
        start_state = json.loads(started.stdout)
        self.assertEqual(start_state["time_limit_seconds"], 0)
        self.assertTrue((self.device / "recorder.pid").exists())
        self.assertIn("grabación en curso", started.stderr)

        stopped = self.run_script("stop")
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        result = json.loads(stopped.stdout)
        original = Path(result["stages"]["ORIGINAL"])
        self.assertEqual(original, self.parent / "pago- tarjeta" / "pago- tarjeta-ORIGINAL.mp4")
        self.assertEqual(original.read_bytes(), b"mp4 take")
        self.assertFalse(result["hit_time_limit"])
        self.assertEqual(list((self.device / "sdcard").iterdir()), [])
        self.assertEqual(list((self.parent / RECORDING_STATE_DIR_NAME).iterdir()), [])
        self.assertTrue(any(call.startswith("shell screenrecord --time-limit 0 --bit-rate")
                            for call in self.calls()))

    def test_old_screenrecord_gets_its_maximum_and_reports_a_take_cut_by_it(self):
        started = self.run_script("start", FAKE_HELP="Default is 180.")
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertEqual(json.loads(started.stdout)["time_limit_seconds"], 180)
        state_path = self.parent / RECORDING_STATE_DIR_NAME / "emulator-5554.json"
        state = json.loads(state_path.read_text())
        # The recorder ends on its own when it reaches the limit: emulate the elapsed time.
        (self.device / "stop").write_text("")
        deadline = time.monotonic() + 10
        while (self.device / "recorder.pid").exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        state["started_at"] -= 200
        state_path.write_text(json.dumps(state))
        stopped = self.run_script("stop")
        self.assertEqual(stopped.returncode, 0, stopped.stderr)
        self.assertTrue(json.loads(stopped.stdout)["hit_time_limit"])
        self.assertIn("ya había terminado", stopped.stderr)

    def test_a_pending_take_blocks_start_until_it_is_collected_or_discarded(self):
        self.assertEqual(self.run_script("start", "--name", "primera").returncode, 0)
        # The recorder ends on its own (time limit) before anyone calls stop.
        (self.device / "stop").write_text("")
        deadline = time.monotonic() + 10
        while (self.device / "recorder.pid").exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        blocked = self.run_script("start", "--name", "segunda")
        self.assertEqual(blocked.returncode, record_demo.EXIT_ADB_FAILED)
        self.assertIn("pending take", blocked.stderr)
        self.assertIn("discard", blocked.stderr)
        collected = self.run_script("stop")
        self.assertEqual(collected.returncode, 0, collected.stderr)
        self.assertEqual(Path(json.loads(collected.stdout)["stages"]["ORIGINAL"]).read_bytes(), b"mp4 take")

        self.assertEqual(self.run_script("start", "--name", "tercera").returncode, 0)
        discarded = self.run_script("discard")
        self.assertEqual(discarded.returncode, 0, discarded.stderr)
        self.assertFalse((self.device / "recorder.pid").exists())
        self.assertEqual(list((self.device / "sdcard").iterdir()), [])
        self.assertFalse((self.parent / "tercera").exists())
        self.assertEqual(self.run_script("start", "--name", "cuarta").returncode, 0)

    def test_refuses_a_second_take_while_the_device_records(self):
        self.assertEqual(self.run_script("start").returncode, 0)
        second = self.run_script("start")
        self.assertEqual(second.returncode, record_demo.EXIT_ADB_FAILED)
        self.assertIn("pending take", second.stderr)
        # A recording started outside record_demo.py (no state of ours) is not overwritten either.
        state_dir = self.parent / RECORDING_STATE_DIR_NAME
        for path in state_dir.iterdir():
            path.unlink()
        foreign = self.run_script("start")
        self.assertEqual(foreign.returncode, record_demo.EXIT_ADB_FAILED)
        self.assertIn("already recording", foreign.stderr)

    def test_device_errors_name_the_problem_and_exit_with_one(self):
        nothing = self.run_script("start", FAKE_DEVICES="")
        self.assertEqual(nothing.returncode, record_demo.EXIT_NO_DEVICE)
        self.assertIn("no Android device", nothing.stderr)
        several = self.run_script("start", FAKE_DEVICES="emulator-5554,R58M")
        self.assertEqual(several.returncode, record_demo.EXIT_NO_DEVICE)
        self.assertIn("pass --serial", several.stderr)
        unknown = self.run_script("start", "--serial", "offline-1")
        self.assertEqual(unknown.returncode, record_demo.EXIT_NO_DEVICE)
        without_take = self.run_script("stop")
        self.assertEqual(without_take.returncode, record_demo.EXIT_NO_DEVICE)
        self.assertIn("no take started", without_take.stderr)

    def test_invalid_arguments_exit_with_usage_code(self):
        self.assertEqual(self.run_script("pause").returncode, record_demo.EXIT_USAGE)


if __name__ == "__main__":
    unittest.main()
