"""Download Beat This and Demucs checkpoints into resources/models.

The source repository does not ship model weights. The first run, or this script,
downloads them from the upstream publishers and verifies the published checksums.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "services" / "engine"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

from jianxia.core.model_fetch import ensure_models  # noqa: E402


def main() -> int:
    try:
        ready = ensure_models(ROOT / "resources" / "models")
    except Exception as exc:  # noqa: BLE001
        print(f"[error] {exc}", file=sys.stderr)
        return 1
    for name, path in ready.items():
        print(f"[ok] {name}: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
