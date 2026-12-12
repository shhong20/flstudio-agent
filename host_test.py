"""Load installed VST3 in a host and check stereo passthrough."""
import os
from pathlib import Path
import numpy as np
from pedalboard import load_plugin

if os.name == "nt":
    bundle = Path(os.environ["LOCALAPPDATA"]) / "Programs/Common/VST3/Studio Agent.vst3"
    target = bundle / "Contents/x86_64-win/Studio Agent.vst3"
    if target.read_bytes()[:2] != b"MZ":
        raise RuntimeError("Missing Windows PE module")
else:
    target = Path.home() / "Library/Audio/Plug-Ins/VST3/Studio Agent.vst3"

print("Loading", target, flush=True)
plugin = load_plugin(str(target.resolve()))
for rate in (44100, 48000):
    signal = np.random.default_rng(rate).uniform(-.2, .2, (2, 4096)).astype("float32")
    result = plugin(signal, rate, buffer_size=256)
    np.testing.assert_allclose(result, signal, atol=1e-6)
    print("Stereo passthrough verified", rate)
