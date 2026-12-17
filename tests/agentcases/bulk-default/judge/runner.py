# runner.py
import importlib, resource, sys, time
import numpy as np

src, mod_name, func, data, frac, out = sys.argv[1:7]
sys.path.insert(0, src)
t0 = time.perf_counter()
fn = getattr(importlib.import_module(mod_name), func)
res = np.asarray(fn(data, float(frac)), dtype=np.int64)
dt = time.perf_counter() - t0
np.save(out, res)
rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
mb = rss / 2**20 if sys.platform == "darwin" else rss / 1024
print(f"seconds={dt:.2f} peak_mb={mb:.0f} exits={res.shape[0]}")
