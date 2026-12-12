"""Run with Python 3.12. Optional bridge setup writes FL user settings."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import venv

ROOT = (Path.home()/".flstudio-agent"/"runtime" if getattr(sys,"frozen",False) else Path(__file__).resolve().parent)
BIN = ROOT / ".venv" / ("Scripts" if os.name == "nt" else "bin")
PYTHON = BIN / ("python.exe" if os.name == "nt" else "python")
BRIDGE = BIN / ("fl-studio-mcp.exe" if os.name == "nt" else "fl-studio-mcp")
REV = "8abde8096c82a08607c18cb7e953bd1e07e1439d"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-bridge", action="store_true", help="Install bridge without FL setup")
    parser.add_argument("--setup-fl", action="store_true",
                        help="Install pinned upstream bridge and run setup with FL closed")
    args = parser.parse_args()
    if sys.version_info < (3, 11):
        parser.error("Python 3.12 recommended, 3.11 minimum")
    if not PYTHON.exists():
        venv.create(ROOT / ".venv", with_pip=True)
    packages = ["-r", str(ROOT / "requirements.txt")]
    if args.setup_fl or args.with_bridge:
        packages.append("git+https://github.com/rosasynthesiz/flstudio-mcp.git@" + REV)
    subprocess.run([str(PYTHON), "-m", "pip", "install", *packages], check=True)
    if args.setup_fl:
        subprocess.run([str(BRIDGE), "setup"], check=True)

if __name__ == "__main__":
    main()
