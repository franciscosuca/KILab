import importlib.util
import os
import sys
import tempfile

# Make the interpreter switch threads more often so the read-modify-write
# race in Stats.record is easy to hit.
sys.setswitchinterval(1e-6)

variant = sys.argv[1]
spec = importlib.util.spec_from_file_location("variant", variant)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

N = 3000
PER_FILE = 100

with tempfile.TemporaryDirectory() as d:
    paths = []
    expected = 0
    for i in range(N):
        p = os.path.join(d, f"f{i:05d}.bin")
        with open(p, "wb") as f:
            f.write(b"x" * PER_FILE)
        paths.append(p)
        expected += PER_FILE

    stats, results = mod.run(paths)
    lost = N - stats.processed
    print(f"variant={os.path.basename(variant)} "
          f"results={len(results)} processed={stats.processed} "
          f"bytes={stats.bytes} expected_bytes={expected} lost={lost}")
    assert len(results) == N
    assert stats.processed == N, f"undercount: {lost} records lost"
    assert stats.bytes == expected, f"byte undercount: {expected - stats.bytes} bytes lost"
    print("PASS")