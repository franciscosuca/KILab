import os
import sys
import tempfile
import unittest

import pipeline

# Force the interpreter to switch threads often. The lost-update window in
# Stats.record is a few bytecodes, so a normal 5 ms switch interval rarely
# lands inside it. This makes the race reproduce reliably.
sys.setswitchinterval(1e-6)


FILES = 300
ROUNDS = 40
SIZE = 32 * 1024


def make_files():
    directory = tempfile.mkdtemp(prefix="race-")
    paths = []
    for i in range(FILES):
        path = os.path.join(directory, f"file-{i:04d}.bin")
        with open(path, "wb") as handle:
            handle.write(b"x" * SIZE)
        paths.append(path)
    return paths


class TestStats(unittest.TestCase):
    def test_stats_match_results_under_thread_race(self):
        paths = make_files()
        expected_bytes = FILES * SIZE
        shortfalls = []

        for _ in range(ROUNDS):
            stats, results = pipeline.run(paths)
            if stats.processed != len(results) or stats.bytes != expected_bytes:
                shortfalls.append(
                    (stats.processed, stats.bytes, len(results), expected_bytes)
                )

        if shortfalls:
            first = shortfalls[0]
            self.fail(
                f"{len(shortfalls)}/{ROUNDS} rounds lost updates; first: "
                f"processed={first[0]} bytes={first[1]} "
                f"files={first[2]} expected_bytes={first[3]}"
            )


if __name__ == "__main__":
    unittest.main()