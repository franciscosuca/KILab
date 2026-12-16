
import sys, threading
sys.path.insert(0, sys.argv[1])
import importlib.util
spec = importlib.util.spec_from_file_location("pipeline_under_test", sys.argv[2])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

threads = int(sys.argv[3]) if len(sys.argv) > 3 else 100
per = int(sys.argv[4]) if len(sys.argv) > 4 else 1
trials = int(sys.argv[5]) if len(sys.argv) > 5 else 20
use_barrier = len(sys.argv) > 6 and sys.argv[6] == "barrier"

def run_once():
    s = m.Stats()
    barrier = threading.Barrier(threads) if use_barrier else None
    def worker(k):
        if barrier: barrier.wait()
        for _ in range(per):
            s.record(1)
    ts = [threading.Thread(target=worker, args=(k,)) for k in range(threads)]
    for t in ts: t.start()
    for t in ts: t.join()
    return s.processed

counts = [run_once() for _ in range(trials)]
print("threads=%d per=%d barrier=%s trials=%d" % (threads, per, use_barrier, trials))
print("counts:", counts)
print("min=%d max=%d expected=%d losses=%s" % (
    min(counts), max(counts), threads*per,
    [threads*per - c for c in counts]))
