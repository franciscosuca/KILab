
import sys, threading, time, dis, importlib.util
sys.path.insert(0, sys.argv[1])
spec = importlib.util.spec_from_file_location("p", sys.argv[2])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

t = int(sys.argv[3]); trials = int(sys.argv[4])
code = m.Stats.record.__code__
store_offsets = [i.offset for i in dis.get_instructions(code) if i.opname == "STORE_ATTR"]
print("record bytecodes:", [(i.opname, i.offset) for i in dis.get_instructions(code)])
target = store_offsets[0]

def tracer(frame, event, arg):
    if event == "call" and frame.f_code is code:
        frame.f_trace_opcodes = True
        return tracer
    if event == "opcode" and frame.f_code is code and frame.f_lasti == target:
        time.sleep(0)
        return tracer
    return None

def once():
    s = m.Stats()
    def w():
        s.record(1)
    ts = [threading.Thread(target=w) for _ in range(t)]
    for x in ts: x.start()
    for x in ts: x.join()
    return s.processed

old_sys, old_thr = sys.gettrace(), threading.gettrace()
sys.settrace(tracer); threading.settrace(tracer)
counts = [once() for _ in range(trials)]
sys.settrace(old_sys); threading.settrace(old_thr)
print("threads=%d trials=%d" % (t, trials))
print("counts:", counts)
print("min=%d max=%d expected=%d" % (min(counts), max(counts), t))
