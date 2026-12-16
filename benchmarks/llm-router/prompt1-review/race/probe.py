
import sys, threading
si = float(sys.argv[1]); sys.setswitchinterval(si)
n = int(sys.argv[2]); t = int(sys.argv[3]); trials = int(sys.argv[4])
counter = 0
def worker(k):
    global counter
    for _ in range(n):
        counter += 1
counts = []
for _ in range(trials):
    counter = 0
    ts = [threading.Thread(target=worker, args=(i,)) for i in range(t)]
    for x in ts: x.start()
    for x in ts: x.join()
    counts.append(counter)
print("threads=%d per=%d switch=%s trials=%d counts=%s min=%d max=%d expected=%d" % (
    t, n, si, trials, counts[:8], min(counts), max(counts), t*n))
