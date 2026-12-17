# limit.py
import subprocess
import sys

seconds = float(sys.argv[1])
try:
    done = subprocess.run(sys.argv[2:], capture_output=True, text=True, timeout=seconds)
except subprocess.TimeoutExpired:
    print(f"timeout after {seconds:.0f}s")
    sys.exit(124)
sys.stdout.write(done.stdout)
sys.stderr.write(done.stderr[-2000:])
sys.exit(done.returncode)
