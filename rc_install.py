"""Transactional, per-user installation of a prebuilt Studio Agent bundle."""
import os
from pathlib import Path
import shutil
import sys
import uuid

def replace_group(pairs):
    """Stage on each destination filesystem, keep old copies and revert failed swaps."""
    staged, committed = [], []
    suffix=uuid.uuid4().hex
    try:
        for src, dst in pairs:
            if not src.exists() or src.is_symlink():
                raise FileNotFoundError(src)
            dst.parent.mkdir(parents=True,exist_ok=True)
            if dst.is_symlink():
                raise ValueError("Unexpected destination link")
            temp=dst.with_name(".stage-"+suffix+"-"+dst.name)
            backup=dst.with_name(".previous-"+suffix+"-"+dst.name+".bak")
            staged.append((temp,dst,backup))
            if src.is_dir():
                shutil.copytree(src,temp,symlinks=True)
            else:
                shutil.copy2(src,temp)
        for temp,dst,backup in staged:
            if dst.exists():
                dst.rename(backup)
            committed.append((temp,dst,backup))
            temp.rename(dst)
    except Exception:
        for temp,dst,backup in reversed(committed):
            if dst.exists():
                dst.rename(temp)
            if backup.exists():
                backup.rename(dst)
        raise
    finally:
        for temp,_,_ in staged:
            if temp.is_dir():
                shutil.rmtree(temp)
            else:
                temp.unlink(missing_ok=True)

def install():
    root=Path(sys.executable).resolve().parent.parent
    home=Path.home()
    if sys.platform=="darwin":
        plugins=home/"Library/Audio/Plug-Ins/VST3"
        app=home/"Applications/Studio Agent.app"
    elif os.name=="nt":
        programs=Path(os.environ["LOCALAPPDATA"])/"Programs"
        plugins=programs/"Common/VST3"
        app=programs/"Studio Agent/Studio Agent.exe"
    else:
        raise RuntimeError("Windows or macOS required")
    runtime=home/".flstudio-agent"/"worker"
    bundle="Studio Agent.vst3"
    replace_group([(root/"worker",runtime),(root/"Standalone"/app.name,app),
                   (root/bundle,plugins/bundle)])
    print("Installed Studio Agent RC1",app,plugins,runtime,sep="\n")
