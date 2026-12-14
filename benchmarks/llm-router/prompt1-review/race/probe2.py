
import sys, threading
sys.setswitchinterval(float(sys.argv[1]))
n = int(sys.argv[2]); t = int(sys.argv[3])
counter = 0
def worker():
    global counter
    for _ in range(n):
        counter += 1
counts=[]
for _ in range(5):
    counter=0
    ts=[threading.Thread(target=worker) for _ in range(t)]
    [x.start() for x in ts]; [x.join() for x in ts]
    counts.append(counter)
print("switch=%s threads=%d per=%d counts=%s expected=%d" % (sys.argv[1], t, n, counts, t*n))
