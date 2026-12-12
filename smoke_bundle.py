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
import struct
import math
for mode in ("master", "capture"):
    uid = uuid.uuid4().hex
    path = inbox / (uid + ".request")
    if mode == "capture":
        block = b"".join(struct.pack("<ff",v,v) for v in
                         (.1*math.sin(i*2*math.pi*440/48000) for i in range(4800)))
        path.with_suffix(".raw").write_bytes(block*50)
    path.write_text(json.dumps(dict(session=session,mode=mode,rate=48000)),encoding="utf8")
    subprocess.run([str(python), "-I", str(runtime / "launch.py"), uid], check=True, timeout=40)
    assert json.loads(path.with_suffix(".reply").read_text())["wav"]
    assert path.with_suffix(".wav").read_bytes().startswith(b"RIFF")
    assert not path.with_suffix(".raw").exists()
    print(mode, "WAV export verified")
for index,command in enumerate([dict(mode="edit",base=3,notes=[[0,0,.25,65,77],[1,0,.5,41,85]]),
                                dict(mode="load",source=str(directory/"0004/song.studio"))]):
    uid=uuid.uuid4().hex
    path=inbox/(uid+".request")
    path.write_text(json.dumps(dict(command,session=session)),encoding="utf8")
    subprocess.run([str(python), "-I", str(runtime / "launch.py"), uid], check=True, timeout=40)
    assert len(json.loads(path.with_suffix(".reply").read_text())["notes"])==2
assert (directory/"0004/song.mid").read_bytes()==(directory/"0005/song.mid").read_bytes()
print("Portable score round trip verified")
