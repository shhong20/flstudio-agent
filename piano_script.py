"""Build an FL Piano roll script from validated note data only."""
import hashlib
import json
from pathlib import Path
import platform
import secrets

from agent import demo
from score import build
from studio import plan_part


SCRIPT = '''import flpianoroll as flp

NOTES = __ROWS__


def createDialog():
    form = flp.ScriptDialog("FL Chat", "Empty 4/4 piano roll only. Check Preview notes, then Accept or Cancel.")
    form.addInputCheckbox("Preview notes", False)
    return form


def apply(form):
    if not form.getInputValue("Preview notes"):
        return
    if flp.score.noteCount != 0:
        flp.Utils.ShowMessage("Choose an empty pattern and instrument first.")
        return
    if flp.score.tsnum != 4 or flp.score.tsden != 4:
        flp.Utils.ShowMessage("FL Chat requires a 4/4 project.")
        return
    ticks = 4 * flp.score.PPQ
    for pitch, start, duration, velocity in NOTES:
        note = flp.Note()
        note.number = pitch
        note.time = round(start * ticks)
        note.length = max(1, round((start + duration) * ticks) - note.time)
        note.velocity = velocity
        flp.score.addNote(note)
'''


def scripts_folder(checkout):
    """Support native defaults and a Windows Downloads checkout through WSL."""
    home = Path.home()
    if platform.system() == "Linux":
        checkout = checkout.resolve()
        home = checkout.parent.parent
        if home.parent != Path("/mnt/c/Users") or checkout.parent.name != "Downloads":
            raise ValueError("Use a Windows Downloads checkout for WSL installation")
    folder = home / "Documents/Image-Line/FL Studio/Settings/Piano roll scripts"
    if not folder.is_dir() or folder.resolve() != folder:
        raise ValueError("Default Piano roll scripts folder missing or redirected")
    return folder


def export_script(root, revision, part, load, *, install=False):
    if revision is None:
        if part != "piano":
            raise ValueError("Supply a revision for other parts")
        notes = demo().notes
        name = "FL Chat"
    else:
        song, rows = load(revision)
        notes = plan_part(build(song, rows), part).notes
        name = f"FL Chat {part} {revision[:12]}"
    data = [[n.pitch, n.time_bars, n.length_bars, n.velocity] for n in notes]
    payload = SCRIPT.replace("__ROWS__", json.dumps(data, allow_nan=False)).encode("ascii")
    if install:
        folder = scripts_folder(root.parent)
    else:
        folder = root / secrets.token_hex(16)
        folder.mkdir(mode=0o700)
    path = folder / (name + ".pyscript")
    with path.open("xb") as stream:
        stream.write(payload)
    if path.read_bytes() != payload:
        raise OSError("Piano script verification failed")
    return dict(script=str(path), installed=install, live_change=False, part=part,
                revision=revision, notes=len(notes), sha256=hashlib.sha256(payload).hexdigest())
