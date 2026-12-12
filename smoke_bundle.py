"""CI smoke test in a fresh runner user profile after extraction and setup."""
from pathlib import Path
import json
import subprocess
import os
import uuid

root = Path.home() / ".flstudio-agent"
runtime = root / "runtime"
inbox = root / "inbox"
inbox.mkdir(exist_ok=True)
python = runtime / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
subprocess.run([str(python), "-c", "import conductor, mix"], cwd=runtime, check=True)
session = uuid.uuid4().hex
for prompt, restore in [("8마디 R&B", 0), ("3~4마디 베이스 빼줘", 0), ("Restore", 1)]:
    uid = uuid.uuid4().hex
    path = inbox / (uid + ".request")
    path.write_text(json.dumps(dict(prompt=prompt, session=session, provider="offline",
                                    restore=restore)), encoding="utf8")
    subprocess.run([str(python), "-I", str(runtime / "launch.py"), uid], check=True, timeout=40)
    reply = json.loads(path.with_suffix(".reply").read_text())
    print(reply["message"])
    assert reply["notes"] and reply["metrics"]["peak"] < 0
    assert path.with_suffix(".pcm").stat().st_size % 16 == 0
    assert path.with_suffix(".mid").read_bytes().startswith(b"MThd")
    assert path.with_suffix(".pcm").stat().st_size > 48000
directory = root / "sessions" / session
assert (directory / "0001/song.mid").read_bytes() == (directory / "0003/song.mid").read_bytes()
assert (directory / "0002/song.mid").read_bytes() != (directory / "0003/song.mid").read_bytes()
