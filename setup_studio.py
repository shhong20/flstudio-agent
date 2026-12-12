"""Per-user VST3 and Python runtime installer for unpacked Studio Agent bundles."""
import argparse
from pathlib import Path
import os
import shutil
import subprocess
import sys
from datetime import datetime

HERE = Path(__file__).resolve().parent
FILES = ["launch.py", "studio.py", "song.py", "agent.py", "install.py",
         "score.py", "mastering.py", "workstation.py", "mix.py", "conductor.py", "preview.py", "requirements.txt"]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-bridge", action="store_true")
    parser.add_argument("--setup-fl", action="store_true")
    parser.add_argument("--runtime-only", action="store_true")
    args = parser.parse_args()
    home = Path.home()
    runtime = home / ".flstudio-agent" / "runtime"
    bundle = HERE / "Studio Agent.vst3"
    if not args.runtime_only and not bundle.is_dir():
        parser.error("Extract the entire archive first")
    runtime.mkdir(parents=True, exist_ok=True, mode=0o700)
    for name in FILES:
        shutil.copy2(HERE / name, runtime / name)
    flags = ["--setup-fl"] if args.setup_fl else ["--with-bridge"] if args.with_bridge else []
    subprocess.run([sys.executable, str(runtime / "install.py"), *flags], check=True)
    python = runtime / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    subprocess.run([str(python), "-c", "import studio, preview, score, mastering, soundfile, keyring, mcp"],
                   cwd=runtime, check=True)
    if not args.runtime_only:
        if sys.platform == "darwin":
            base = home / "Library/Audio/Plug-Ins/VST3"
        elif os.name == "nt":
            base = Path(os.environ["LOCALAPPDATA"]) / "Programs/Common/VST3"
        else:
            parser.error("Use Windows or macOS")
        base.mkdir(parents=True, exist_ok=True)
        dest = base / bundle.name
        backup = base / ("StudioAgent-" + datetime.now().strftime("%Y%m%d%H%M%S") + ".bak")
        if dest.exists():
            dest.rename(backup)
        try:
            shutil.copytree(bundle, dest, symlinks=True)
        except Exception:
            if dest.exists():
                dest.rename(base / (backup.name + ".partial"))
            if backup.exists():
                backup.rename(dest)
            raise
        print("Scan plug-ins in", base)
        app = HERE / "Standalone" / ("Studio Agent.exe" if os.name == "nt" else "Studio Agent.app")
        if not app.exists():
            raise FileNotFoundError(app)
        apps = home / "Applications" if sys.platform=="darwin" else base.parent.parent / "Studio Agent"
        apps.mkdir(parents=True,exist_ok=True)
        destination = apps / app.name
        if destination.exists():
            destination.rename(apps / ("StudioAgent-" + datetime.now().strftime("%Y%m%d%H%M%S") + ".bak"))
        if app.is_dir():
            shutil.copytree(app,destination,symlinks=True)
        else:
            shutil.copy2(app,destination)
        print("Launch standalone from", destination)
    print("Runtime installed in", runtime)

if __name__ == "__main__":
    main()
