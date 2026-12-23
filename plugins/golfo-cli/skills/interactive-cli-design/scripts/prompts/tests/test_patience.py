"""Con la CPU ocupada, el auditor espera a que el CLI redibuje en vez de mirar la pantalla antes de tiempo."""
import os
from pathlib import Path
import select
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "tools/cli-audit"))
from patience import pause_for

BUSY_PROCESSES = 4
PAUSE_SECONDS = 0.2
# Solo, el redibujo entra en la pausa. Con el núcleo repartido entre cinco procesos tarda unos 0,5 s.
REDRAW = ("import sys, time\nprint('listo', flush=True)\nfor _ in sys.stdin:\n    end = time.process_time() + 0.1\n"
          "    while time.process_time() < end: pass\n    print('redibujado', flush=True)")


@unittest.skipUnless(hasattr(os, "sched_setaffinity") and Path("/proc/self/schedstat").exists(), "solo Linux mide la espera de CPU")
class PatienceTest(unittest.TestCase):
    def test_waits_for_a_redraw_that_is_queued_for_the_cpu(self):
        core = {min(os.sched_getaffinity(0))}
        pin = lambda: os.sched_setaffinity(0, core)  # noqa: E731
        program = subprocess.Popen([sys.executable, "-c", REDRAW], stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0, preexec_fn=pin)
        busy = []
        try:
            self.assertEqual(program.stdout.readline(), b"listo\n")
            busy += [subprocess.Popen([sys.executable, "-c", "while True: pass"], preexec_fn=pin) for _ in range(BUSY_PROCESSES)]
            program.stdin.write(b"\n")
            pause_for(program.pid, PAUSE_SECONDS)
            self.assertTrue(select.select([program.stdout], [], [], 0)[0], "la pausa terminó antes que el redibujo")
        finally:
            for process in (program, *busy):
                process.kill()
                process.wait()
            program.stdin.close()
            program.stdout.close()


if __name__ == "__main__":
    unittest.main()
