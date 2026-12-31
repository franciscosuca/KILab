
import sys, threading, statistics
sys.path.insert(0, sys.argv[1])
import importlib.util

mod_name = "pipeline"
spec = importlib.util.spec_from_file_location(mod_name, sys.argv[2])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

Threads = int(sys.argv[3]) if len(sys.argv) > 3 else 32
N = int(sys.argv[4]) if len(sys.argv) > 4 else 1000

def trial(t=Threads, n=N):
    s = m.Stats()
    def worker(k):
        for _ in range(n):
            s.record(1)
    ts = [threading.Thread(target=worker, args=(k,)) for k in range(t)]
    for x in ts: x.start()
    for x in ts: x.join()
    return s.processed

counts = [trial() for _ in range(10)]
print("threads=%d per_thread=%d trials=%d" % (Threads, N, len(counts)))
print("counts:", counts)
print("min:", min(counts), "max:", max(counts))
print("expected:", Threads*N)
