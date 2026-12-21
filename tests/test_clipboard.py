"""The picture of a chart as a bitmap for the Windows clipboard; putting it there is checked by hand in the app."""

from __future__ import annotations

import cv2
import numpy as np

from markwise.app.clipboard import _bitmap


def test_a_png_becomes_a_bottom_up_bitmap_on_white():
    img = np.zeros((3, 5, 4), np.uint8)
    img[0, :, :3] = (255, 0, 0)  # the top row blue (BGR) and opaque
    img[0, :, 3] = 255  # the rest transparent, which goes white
    dib = _bitmap(cv2.imencode(".png", img)[1].tobytes())
    header = np.frombuffer(dib[:12], np.int32)
    assert list(header) == [40, 5, 3]
    stride = (5 * 3 + 3) & ~3
    rows = np.frombuffer(dib[40:], np.uint8).reshape(3, stride)
    assert list(rows[0, :3]) == [255, 255, 255]  # bottom-up: the first row stored is the bottom one, white
    assert list(rows[2, :3]) == [255, 0, 0]  # the top row, last
