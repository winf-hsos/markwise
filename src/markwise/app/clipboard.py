"""A picture on the Windows clipboard, for the charts of the results: the browser engine of the app may refuse to
put one there itself. The picture goes on as PNG (which Office pastes with its transparency and sharpness) and as a
device-independent bitmap for programs that know nothing else."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

import cv2
import numpy as np

CF_DIB = 8
GMEM_MOVEABLE = 0x0002


class ClipboardError(RuntimeError):
    pass


def _bitmap(png: bytes) -> bytes:
    """A 24-bit bottom-up DIB (header and pixels) of the PNG, on white where it is transparent."""
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ClipboardError("not a picture")
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.shape[2] == 4:
        alpha = img[:, :, 3:4].astype(np.float32) / 255
        img = (img[:, :, :3].astype(np.float32) * alpha + 255 * (1 - alpha)).astype(np.uint8)
    h, w = img.shape[:2]
    stride = (w * 3 + 3) & ~3
    rows = np.zeros((h, stride), np.uint8)
    rows[:, : w * 3] = img.reshape(h, w * 3)
    header = np.array([40, w, h], np.int32).tobytes() + np.array([1, 24], np.uint16).tobytes() + \
        np.array([0, stride * h, 2835, 2835, 0, 0], np.uint32).tobytes()
    return header + rows[::-1].tobytes()


def copy_png(png: bytes) -> None:
    if sys.platform != "win32":
        raise ClipboardError("only on Windows")
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    user32.SetClipboardData.restype = wintypes.HANDLE
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user32.OpenClipboard.argtypes = [wintypes.HWND]

    def handle(data: bytes):
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not h:
            raise ClipboardError("no memory")
        ctypes.memmove(kernel32.GlobalLock(h), data, len(data))
        kernel32.GlobalUnlock(h)
        return h

    items = [(user32.RegisterClipboardFormatW("PNG"), png), (CF_DIB, _bitmap(png))]
    if not user32.OpenClipboard(None):
        raise ClipboardError("the clipboard is in use")
    try:
        user32.EmptyClipboard()
        for fmt, data in items:
            h = handle(data)
            if not user32.SetClipboardData(fmt, h):  # the clipboard owns what it took, not what it refused
                kernel32.GlobalFree(h)
                raise ClipboardError("the clipboard refused the picture")
    finally:
        user32.CloseClipboard()
