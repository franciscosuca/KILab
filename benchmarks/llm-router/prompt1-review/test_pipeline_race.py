"""Race regression test for the Stats.record read-modify-write bug.

original.py: Stats.record does an unlocked += on two fields. With many threads,
some updates are lost, so processed/bytes come out lower than the real count.
fixed.py: Stats.record holds a lock. All records must be counted.

The switch interval is lowered so the race is easy to hit. It is restored after
each test.
"""

import importlib.util
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
N = 3000
PER_FILE = 100
ROUNDS = 10


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def paths(tmp_path):
    out = []
    for i in range(N):
        p = tmp_path / f"f{i:05d}.bin"
        p.write_bytes(b"x" * PER_FILE)
        out.append(str(p))
    return out


@pytest.fixture
def fast_switch():
    old = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)
    yield
    sys.setswitchinterval(old)


def test_fixed_counts_every_record(paths, fast_switch):
    fixed = load("fixed")
    for _ in range(ROUNDS):
        stats, results = fixed.run(paths)
        assert len(results) == N
        assert stats.processed == N
        assert stats.bytes == N * PER_FILE


def test_original_loses_records(paths, fast_switch):
    original = load("original")
    lost = []
    for _ in range(ROUNDS):
        stats, results = original.run(paths)
        assert len(results) == N  # results list is never short; only the stats are
        lost.append(N - stats.processed)
        if stats.processed < N:
            break
    assert any(x > 0 for x in lost), f"no undercount seen in {ROUNDS} rounds: {lost}"
