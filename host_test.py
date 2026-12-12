"""Load the packaged binary as a VST3 effect and check stereo passthrough."""
from pathlib import Path
import numpy as np
from pedalboard import load_plugin

plugin = load_plugin(str(Path("bundle/Studio Agent.vst3").resolve()))
for rate in (44100, 48000):
    signal = np.random.default_rng(rate).uniform(-.2, .2, (2, 4096)).astype("float32")
    result = plugin(signal, rate, buffer_size=256)
    np.testing.assert_allclose(result, signal, atol=1e-6)
    print("Stereo passthrough verified", rate)
