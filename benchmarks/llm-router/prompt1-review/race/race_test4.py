
import sys, threading
si = float(sys.argv[6]) if len(sys.argv) > 6 else 0.000001
sys.setswitchinterval(si)
sys.path.insert(0, sys.argv[1])
import importlib.util
spec = importlib.util.spec_from_file_location("pipeline_under_test", sys.argv[2])
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

threads = int(sys.argv[3])
per = int(sys.argv[4])
trials = int(sys.argv[5])

def run_once():
    s = m.Stats()
    barrier = threading.Barrier(threads)
    def worker(k):
        barrier.wait()
        for _ in range(per):
            s.record(1)
    ts = [threading.Thread(target=worker, args=(k,)) for k in range(threads)]
    for t in ts: t.start()
    for t in ts: t.join()
    return s.processed

counts = [run_once() for _ in range(trials)]
print("threads=%d per=%d switch=%s trials=%d" % (threads, per, si, trials))
print("counts:", counts)
print("min=%d max=%d expected=%d" % (min(counts), max(counts), threads*per))
