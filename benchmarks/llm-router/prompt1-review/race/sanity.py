
import sys, threading, time
sys.setswitchinterval(float(sys.argv[1]))
counter = 0
def worker():
    global counter
    for _ in range(300000):
        tmp = counter      # read
        time.sleep(0)      # force a switch point between read and write
        counter = tmp + 1  # write
counts=[]
for _ in range(5):
    counter=0
    ts=[threading.Thread(target=worker) for _ in range(4)]
    for t in ts: t.start()
    for t in ts: t.join()
    counts.append(counter)
print("sanity switch", sys.argv[1], "counts", counts, "expected 1200000")
