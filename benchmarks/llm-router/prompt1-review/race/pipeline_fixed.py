import threading
import json
import sys
from concurrent.futures import ThreadPoolExecutor


class Stats:
    def __init__(self):
        self._lock = threading.Lock()
        self.processed = 0
        self.bytes = 0

    def record(self, size):
        with self._lock:
            self.processed += 1
            self.bytes += size


def process(path, stats):
    with open(path, "rb") as f:
        data = f.read()
    stats.record(len(data))
    return len(data)


def run(paths):
    stats = Stats()
    with ThreadPoolExecutor(max_workers=32) as pool:
        results = list(pool.map(lambda p: process(p, stats), paths))
    return stats, results


if __name__ == "__main__":
    paths = sys.argv[1:]
    stats, results = run(paths)
    print(json.dumps({
        "processed": stats.processed,
        "bytes": stats.bytes,
        "files": len(results),
    }))
