#!/bin/sh
cd "$(dirname "$0")" || exit 1
exec python3 -E -X utf8 desktop_host.py
