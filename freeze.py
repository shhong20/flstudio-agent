"""Build in an isolated Python 3.12 environment with requirements and PyInstaller."""
import subprocess
import sys
from pathlib import Path
import importlib.metadata as md
import json
import shutil

args = [sys.executable,"-m","PyInstaller","--noconfirm","--clean","--onedir",
        "--name","studio-worker","--collect-all","keyring","--copy-metadata","mcp",
        "--collect-submodules","pyloudnorm","--collect-data","certifi",
        "--exclude-module","pytest","--exclude-module","matplotlib",
        "--exclude-module","IPython","--exclude-module","pandas","launch.py"]
subprocess.run(args,check=True)
shutil.move("dist/studio-worker","worker")
notices=Path("worker/NOTICES")
notices.mkdir()
inventory=[]
for d in md.distributions():
    name=d.metadata["Name"]
    inventory.append({"name":name,"version":d.version,
                      "license":d.metadata.get("License-Expression") or d.metadata.get("License")
                      or "See upstream notices"})
    for i,f in enumerate(d.files or []):
        if f.name.lower().startswith(("license","copying","notice")) and f.suffix!=".py":
            src=d.locate_file(f)
            if src.is_file():
                shutil.copyfile(src,notices/f"{name}-{i}-{src.name}")
(notices/"build-environment.json").write_text(json.dumps(inventory,indent=2),encoding="utf8")
for f in [Path("build/_deps/juce-src/LICENSE.md"),Path(sys.base_prefix)/"LICENSE.txt",
          Path(sys.base_prefix)/"lib/python3.12/LICENSE.txt"]:
    if f.is_file():
        shutil.copyfile(f,notices/("JUCE.md" if f.suffix==".md" else "Python.txt"))
