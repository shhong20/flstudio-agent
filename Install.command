#!/bin/bash
set -eu
cd "$(dirname "$0")"
if [[ -x worker/studio-worker ]]; then
    exec ./worker/studio-worker --install
fi
exec python3 setup_studio.py
