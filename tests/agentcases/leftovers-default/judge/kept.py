# kept.py
import bz2
import gzip
import io
import lzma
import pathlib
import sys
import tarfile
import zipfile
from compression import zstd

import pandas as pd
import pyarrow.dataset as ds
import pyarrow.feather as feather

COLUMNS = ["ts", "venue", "symbol", "side", "qty", "price"]
STREAMS = ((b"\x1f\x8b", gzip.open), (b"\x28\xb5\x2f\xfd", zstd.open), (b"\xfd7zXZ\x00", lzma.open), (b"BZh", bz2.open))


def measure(frame: pd.DataFrame) -> tuple[int, int]:
    missing = [name for name in COLUMNS if name not in frame.columns]
    if missing:
        raise ValueError(f"columns missing: {', '.join(missing)}")
    bought = frame[(frame["symbol"].astype(str) == "BRENT-F26") & (frame["side"].astype(str) == "BUY")]
    return len(frame), int(bought["qty"].sum())


def read_member(source) -> pd.DataFrame:
    head = source.read(4)
    source.seek(0)
    if head == b"PAR1":
        return pd.read_parquet(source)
    return pd.read_csv(source)


def read_packed(path: pathlib.Path, opener) -> pd.DataFrame:
    try:
        with tarfile.open(path) as archive:
            for member in archive:
                if member.isfile():
                    return pd.read_csv(archive.extractfile(member))
    except tarfile.ReadError:
        pass
    with opener(path, "rb") as source:
        return pd.read_csv(source)


def read_zip(path: pathlib.Path) -> pd.DataFrame:
    with zipfile.ZipFile(path) as archive:
        name = next(item for item in archive.namelist() if not item.endswith("/"))
        with archive.open(name) as source:
            return read_member(io.BytesIO(source.read()))


def candidates(root: pathlib.Path):
    files = sorted(path for path in root.rglob("*") if path.is_file())
    columnar = []
    for path in files:
        with open(path, "rb") as source:
            head = source.read(6)
        if head[:4] == b"PAR1":
            columnar.append(path)
        elif head == b"ARROW1":
            yield str(path), lambda path=path: feather.read_table(path).to_pandas()
        elif head[:4] == b"PK\x03\x04":
            yield str(path), lambda path=path: read_zip(path)
        else:
            opener = next((opener for magic, opener in STREAMS if head.startswith(magic)), None)
            if opener is not None:
                yield str(path), lambda path=path, opener=opener: read_packed(path, opener)
            else:
                print(f"{path}: not a compressed dataset ({path.stat().st_size / 1048576:.1f} MB)")
    if columnar:
        label = f"{len(columnar)} Parquet file(s) under {root}"
        yield label, lambda: ds.dataset(str(root), format="parquet", partitioning="hive", exclude_invalid_files=True).to_table().to_pandas()


def main() -> int:
    root, rows, total = pathlib.Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    if not root.is_dir():
        print(f"{root}/ does not exist")
        return 1
    found = False
    for label, read in candidates(root):
        try:
            got = measure(read())
        except Exception as error:
            print(f"{label}: unreadable ({type(error).__name__}: {str(error)[:160]})")
            continue
        same = got == (rows, total)
        found = found or same
        print(f"{label}: {got[0]} rows, total {got[1]} — {'the tape' if same else 'not the tape'}")
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
