
import sys
sys.setswitchinterval(0.000001)
sys.argv = [sys.argv[0]] + sys.argv[1:]
exec(open(sys.argv[1]).read())
