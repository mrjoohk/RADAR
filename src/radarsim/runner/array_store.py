"""UF-09-07 allocate_array_store: large product arrays allocated once as np.memmap in
output_dir/.partial; finalize() only renames (no copy)."""
from __future__ import annotations

import gc
import os
import shutil
from pathlib import Path

import numpy as np

from ..errors import ProductError


class ArrayStore:
    def __init__(self, output_dir: Path | str) -> None:
        self.output_dir = Path(output_dir)
        self.partial_dir = self.output_dir / ".partial"
        self._arrays: dict[str, np.memmap] = {}
        self._paths: dict[str, Path] = {}
        self._final: dict[str, Path] = {}

    def allocate(self, name: str, shape: tuple, dtype) -> np.memmap:
        return self.allocate_many([(name, shape, dtype)])[name]

    def allocate_many(self, specs: list) -> dict:
        need = 0
        for name, shape, dtype in specs:
            if name in self._arrays or name in self._final:
                raise ProductError("duplicate array name", str(self.partial_dir / f"{name}.npy"))
            need += int(np.prod(shape)) * np.dtype(dtype).itemsize + 4096
        self.partial_dir.mkdir(parents=True, exist_ok=True)
        free = shutil.disk_usage(self.partial_dir).free
        if free < need * 1.1:
            raise ProductError(f"insufficient disk: need {need} B, free {free} B", str(self.output_dir))
        out = {}
        for name, shape, dtype in specs:
            path = self.partial_dir / f"{name}.npy"
            mm = np.lib.format.open_memmap(path, mode="w+", dtype=np.dtype(dtype), shape=tuple(int(s) for s in shape))
            self._arrays[name] = mm
            self._paths[name] = path
            out[name] = mm
        return out

    def __contains__(self, name: str) -> bool:
        return name in self._arrays

    def get(self, name: str) -> np.memmap:
        return self._arrays[name]

    def path(self, name: str) -> Path:
        return self._paths[name]

    def names(self) -> list:
        return list(self._arrays)

    def flush(self, name: str) -> None:
        self._arrays[name].flush()

    def finalize(self, name: str, final_path: Path | None = None) -> Path:
        """Flush, release this store's mapping and rename .partial/<name>.npy (no copy).

        On Windows a file cannot be renamed while any memmap view of it is alive; callers must
        drop their views first (run_scenario passes shape-only stubs to write_products)."""
        mm = self._arrays.pop(name)
        mm.flush()
        src = self._paths.pop(name)
        del mm
        gc.collect()
        dst = Path(final_path) if final_path else self.output_dir / f"{name}.npy"
        if dst.exists():
            self._arrays[name] = np.load(src, mmap_mode="r+")
            self._paths[name] = src
            raise ProductError("output exists", str(dst))
        try:
            os.replace(src, dst)
        except PermissionError as exc:
            self._arrays[name] = np.load(src, mmap_mode="r+")
            self._paths[name] = src
            raise ProductError(f"array {name!r} is still memory-mapped elsewhere; release views before "
                               f"finalize ({exc})", str(src)) from exc
        self._final[name] = dst
        return dst

    def restore(self, name: str) -> None:
        """Move a finalized array back to .partial (used when metadata validation fails)."""
        dst = self._final.pop(name)
        src = self.partial_dir / f"{name}.npy"
        os.replace(dst, src)
        self._paths[name] = src
        self._arrays[name] = np.load(src, mmap_mode="r+")

    def discard_all(self) -> None:
        for name in list(self._arrays):
            mm = self._arrays.pop(name)
            try:
                mm._mmap.close()  # release the Windows file handle
            except Exception:
                pass
            del mm
            p = self._paths.pop(name)
            gc.collect()
            try:
                p.unlink()
            except OSError:
                pass  # still mapped by a live view (Windows); removed with the output dir cleanup
        try:
            self.partial_dir.rmdir()
        except OSError:
            pass


def allocate_array_store(output_dir: Path | str, specs: list) -> ArrayStore:
    st = ArrayStore(output_dir)
    st.allocate_many(specs)
    return st
