"""Minimal runner so the engine tests work without pytest installed."""
import os, sys, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import tests.test_scheduler as t

failed = 0
for name in sorted(n for n in dir(t) if n.startswith("test_")):
    try:
        getattr(t, name)()
        print("PASS", name)
    except Exception:
        failed += 1
        print("FAIL", name)
        traceback.print_exc()
print(f"\n{'FAILED' if failed else 'ALL PASSED'} ({failed} failing)")
sys.exit(1 if failed else 0)
