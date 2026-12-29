"""The picture of the OBS and Streamlabs virtual camera, read from a queue made like theirs."""
import io
import mmap
import os
import sys

from PIL import Image

from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.toolkit import virtualcam

WIDE, HIGH = 64, 32
RED = (63, 102, 240)
GREY = (126, 128, 128)


def nv12(y, u, v):
    return bytes([y]) * (WIDE * HIGH) + bytes([u, v]) * (WIDE * HIGH // 4)


def fill(queue, *, last=0, state=virtualcam.READY, wide=WIDE, high=HIGH, offsets=None):
    step = WIDE * HIGH * 3 // 2 + virtualcam.FRAME_HEADER
    offsets = offsets or [96 + i * step for i in range(3)]
    queue[:virtualcam.HEADER.size] = virtualcam.HEADER.pack(last, last, state, *offsets, 0, wide, high)
    for i, colour in enumerate((GREY, RED, GREY)):
        start = 96 + i * step + virtualcam.FRAME_HEADER
        queue[start:start + step - virtualcam.FRAME_HEADER] = nv12(*colour)


def main():
    if sys.platform != "win32":
        return
    virtualcam.QUEUE = f"DashHubTestCam{os.getpid()}"
    assert virtualcam.frame() is None, "no camera, no picture"
    with mmap.mmap(-1, 3 * (WIDE * HIGH * 3 // 2 + 32) + 96, tagname=virtualcam.QUEUE) as queue:
        fill(queue, last=4)
        assert virtualcam.frame() == (WIDE, HIGH, nv12(*RED)), "the last picture written"
        shot = Image.open(io.BytesIO(virtualcam.picture(32)))
        r, g, b = shot.getpixel((8, 8))
        assert shot.size == (32, 16) and r > 245 and g < 10 and b < 10, (shot.size, r, g, b)
        assert Image.open(io.BytesIO(virtualcam.picture(1920))).size == (WIDE, HIGH), "never larger than the camera"
        for wrong in (dict(state=1), dict(wide=8192, high=8192), dict(wide=0), dict(wide=63), dict(offsets=[2 ** 32 - 1] * 3)):
            fill(queue, **wrong)
            assert virtualcam.frame() is None, wrong
    assert virtualcam.frame() is None, "the queue is let go, so the camera can start again"


if __name__ == "__main__":
    main()
    print("ok")
