"""Builds what the Clips extension listens with: plugins/clips/ear/ear.wasm, and the weights of YAMNet beside it.

    python engines/ear/build.py                 # the program only
    python engines/ear/build.py yamnet.h5       # the weights too (pip install h5py numpy)

yamnet.h5 is https://storage.googleapis.com/audioset/yamnet.h5, by Google, under the Apache 2.0 licence.
"""
import gzip
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE.parents[1] / "plugins" / "clips" / "ear"
# In the order of KINDS in plugins/clips/ear.py: speech, 5 shouts, 5 laughs. Left out: a gasp, heard in any breath, and a baby that laughs, heard in one that cries.
KEPT = [0, 6, 7, 8, 9, 11, 13, 15, 16, 17, 18]
EPSILON = 1e-4


def weights(file):
    import h5py
    import numpy as np

    source, out = h5py.File(file), []

    def layer(kernel, bias):
        kernel = kernel.reshape(-1, kernel.shape[-1])
        scale = np.maximum(np.abs(kernel).max(0), 1e-12) / 127
        out.extend([scale.astype("<f4").tobytes(), bias.astype("<f4").tobytes(), np.round(kernel / scale).astype("i1").tobytes()])

    def filters(name, kernel, depth=False):
        weights, norm = source[f"{name}/{name}/{kernel}:0"][()], source[f"{name}/bn/{name}/bn"]
        weights = weights.squeeze(-1) if depth else weights
        size = 1 / np.sqrt(norm["moving_variance:0"][()] + EPSILON)
        layer(weights * size, norm["beta:0"][()] - norm["moving_mean:0"][()] * size)

    filters("layer1/conv", "kernel")
    for n in range(2, 15):
        filters(f"layer{n}/depthwise_conv", "depthwise_kernel", depth=True)
        filters(f"layer{n}/pointwise_conv", "kernel")
    logits = source["logits/logits"]
    layer(logits["kernel:0"][()][:, KEPT], logits["bias:0"][()][KEPT])
    (TARGET / "yamnet.bin.gz").write_bytes(gzip.compress(b"".join(out), 9, mtime=0))


subprocess.run(["cargo", "build", "--release", "--locked"], cwd=HERE, check=True)
shutil.copy2(HERE / "target" / "wasm32-unknown-unknown" / "release" / "dashhub_ear.wasm", TARGET / "ear.wasm")
if len(sys.argv) > 1:
    weights(sys.argv[1])
