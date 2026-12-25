"""Download and verify the neural checkpoints used by the local engine."""
from __future__ import annotations

import hashlib
import time
import urllib.request
from pathlib import Path

BEAT_THIS = {
    "name": "Beat This final0",
    "relative": Path("beat_this-final0.ckpt"),
    "url": "https://cloud.cp.jku.at/public.php/dav/files/7ik4RrBKTS273gp/final0.ckpt",
    "size": 81_058_141,
    "sha1": "e1506282faf66ca10e8ab50ee26bd542b7b9ff0a",
}
DEMUCS_HTDEMUCS = {
    "name": "Demucs htdemucs",
    "relative": Path("torchhub") / "checkpoints" / "955717e8-8726e21a.th",
    "url": "https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/955717e8-8726e21a.th",
    "size": 84_141_911,
    "sha256": "8726e21a993978c7ba086d3872e7608d7d5bfca646ca4aca459ffda844faa8b4",
}
CHUNK = 4 * 1024 * 1024


def _digest(path: Path, algorithm: str) -> str:
    hasher = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def _verified(path: Path, spec: dict) -> bool:
    if not path.is_file() or path.stat().st_size != spec["size"]:
        return False
    if "sha1" in spec:
        return _digest(path, "sha1") == spec["sha1"]
    return _digest(path, "sha256") == spec["sha256"]


def _download(spec: dict, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    if partial.exists():
        partial.unlink()
    print(f"Downloading {spec['name']} ({spec['size'] / 1024 / 1024:.1f} MiB)...")
    with partial.open("wb") as out:
        pos = 0
        while pos < spec["size"]:
            end = min(spec["size"] - 1, pos + CHUNK - 1)
            for attempt in range(5):
                try:
                    request = urllib.request.Request(
                        spec["url"],
                        headers={"Range": f"bytes={pos}-{end}", "User-Agent": "jianxia-setup/0.3.0"},
                    )
                    with urllib.request.urlopen(request, timeout=45) as response:
                        data = response.read()
                    if len(data) != end - pos + 1:
                        raise OSError(f"short range: {len(data)} != {end - pos + 1}")
                    out.write(data)
                    out.flush()
                    pos = end + 1
                    print(f"  {pos / spec['size'] * 100:5.1f}%  {pos}/{spec['size']}")
                    break
                except Exception as exc:  # noqa: BLE001
                    print(f"  retry {attempt + 1}/5: {exc}")
                    time.sleep(1.5 * (attempt + 1))
            else:
                raise RuntimeError(f"{spec['name']} download failed after retries")
    if not _verified(partial, spec):
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"{spec['name']} checksum mismatch")
    partial.replace(target)


def ensure_model(models_dir: Path, spec: dict) -> Path:
    target = models_dir / spec["relative"]
    if _verified(target, spec):
        return target
    _download(spec, target)
    return target


def ensure_models(models_dir: Path) -> dict[str, Path]:
    """Download any missing checkpoint. Safe to call on every startup."""
    models_dir.mkdir(parents=True, exist_ok=True)
    return {
        "beat_this": ensure_model(models_dir, BEAT_THIS),
        "demucs": ensure_model(models_dir, DEMUCS_HTDEMUCS),
    }
