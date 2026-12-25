from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from jianxia.render.light_fx import prepare_assets
from jianxia.video.reframe_service import _load_cascade


def test_light_fx_assets_write_on_chinese_path(tmp_path: Path):
    work = tmp_path / "剑侠AI卡点工具" / "fx_assets"
    work.mkdir(parents=True)
    assets = prepare_assets(
        work_dir=work, width=180, height=320, fps=30,
        mode="full", intensity=35, direction="auto", lut="cinema",
    )
    ambient = Path(assets["ambient"])
    mask = Path(assets["ring_mask"])
    sweep = Path(assets["sweep"]["path"])
    assert ambient.is_file() and ambient.stat().st_size > 32
    assert mask.is_file() and mask.stat().st_size > 32
    assert sweep.is_file() and sweep.stat().st_size > 32
    decoded = cv2.imdecode(np.fromfile(ambient, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    assert decoded is not None and decoded.shape[0] == 320 and decoded.shape[1] == 180


def test_cascade_loads_when_install_path_is_chinese():
    xml = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    if not xml.is_file():
        pytest.skip("haar cascade unavailable")
    classifier = _load_cascade(xml)
    assert not classifier.empty()
