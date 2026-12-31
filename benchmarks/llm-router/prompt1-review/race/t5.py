
import sys, threading
sys.setswitchinterval(float(sys.argv[5]))
sys.path.insert(0, sys.argv[1])
import importlib.util
spec = importlib.util.spec_from_file_location("p", sys.argv[2])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
t, n = int(sys.argv[3]), int(sys.argv[4])
def once():
    s = m.Stats()
    b = threading.Barrier(t)
    def w():
        b.wait()
        for _ in range(n):
            s.record(1)
    ts=[threading.Thread(target=w) for _ in range(t)]
    [x.start() for x in ts]; [x.join() for x in ts]
    return s.processed
counts=[once() for _ in range(int(sys.argv[6]))]
print("threads=%d per=%d switch=%s trials=%d" % (t,n,sys.argv[5],int(sys.argv[6])))
print("counts:", counts)
print("min=%d max=%d expected=%d" % (min(counts), max(counts), t*n))
