
import sys, importlib.util
sys.path.insert(0, sys.argv[1])
spec = importlib.util.spec_from_file_location("p", sys.argv[2])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
paths = sys.argv[3].split(",")
bad = 0
for _ in range(int(sys.argv[4])):
    stats, results = m.run(paths)
    if stats.processed != len(results) or stats.bytes != sum(len(open(p,"rb").read()) for p in paths):
        bad += 1
        print("MISMATCH processed=%d results=%d bytes=%d expected=%d" % (
            stats.processed, len(results), stats.bytes,
            len(paths), sum(len(open(p,"rb").read()) for p in paths)))
print("mismatches:", bad, "of", int(sys.argv[4]), "runs")
