import importlib.util
import os
import sys
import tempfile


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    if len(sys.argv) != 4:
        print("usage: stress.py <module.py> <rounds> <files>")
        return 2
    path, rounds, nfiles = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])

    # Make the GIL hand off often, so the tiny window inside
    # `self.processed += 1` is hit by a switch more often.
    sys.setswitchinterval(1e-4)

    mod = load_module("candidate", path)
    tmp = tempfile.mkdtemp()
    paths = [os.path.join(tmp, f"f{i}.bin") for i in range(nfiles)]
    for p in paths:
        with open(p, "wb") as f:
            f.write(b"x" * 256)

    failures = 0
    total = 0
    for _ in range(rounds):
        stats, results = mod.run(paths)
        total += 1
        if stats.processed != len(results) or stats.bytes != sum(os.path.getsize(p) for p in paths):
            failures += 1
            print(f"  MISMATCH: processed={stats.processed} results={len(results)} "
                  f"bytes={stats.bytes} expected_bytes={sum(os.path.getsize(p) for p in paths)}")
    print(f"{path}: {failures}/{total} runs inconsistent")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())