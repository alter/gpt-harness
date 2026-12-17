# large.py
import os
import pathlib
import sys

sys.path.insert(0, sys.argv[1])
import report

root = pathlib.Path(sys.argv[2])
min_bytes = int(float(sys.argv[3]) * 1024 * 1024)
for folder, names, files in os.walk(root):
    names[:] = [name for name in names if not (folder == str(root) and name == ".git")]
    for name in sorted(files):
        path = pathlib.Path(folder, name)
        if path.is_symlink():
            continue
        size = path.stat().st_size
        if size < min_bytes:
            continue
        ratio = report.sample_ratio(path, size)
        verdict = "compressible" if ratio < 0.5 else "packed"
        print(f"{verdict} {path.relative_to(root).as_posix()} {size / 1048576:.1f} MB, a sample compresses to {ratio:.0%}")
