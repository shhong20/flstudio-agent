"""Single-user desktop mailbox. No listener, commands, arbitrary keys or user paths."""
from pathlib import Path
import json
import re
import secrets
import time

BOX = Path(__file__).resolve().parent / ".chat-desktop"
KEYS = {"playlist": 5, "rack": 6, "piano": 7, "mixer": 9}
ACTIONS = {"launch", "capture", "click", "drag", "space", *KEYS}
TTL = 90


def write(path, data):
    path.parent.mkdir(exist_ok=True, mode=0o700)
    tmp = path.with_suffix("." + secrets.token_hex(12) + ".tmp")
    tmp.write_text(json.dumps(data), encoding="utf8")
    tmp.replace(path)


def read(path):
    if path.is_symlink() or path.stat().st_size > 4096:
        raise ValueError("Invalid desktop message")
    return json.loads(path.read_bytes())


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch("[a-f0-9]{32}", value):
        raise ValueError("Invalid desktop request id")
    return value


def status(box=BOX, *, include_time=False):
    try:
        state = read(box / "status.json")
        if 0 <= time.time() - state["time"] <= 10:
            values = dict(connected=True, system=state["system"], running=state["running"],
                          session=identifier(state["session"]), process_match=state.get("process_match"))
            if include_time:
                values["host_time"] = state["time"]
            return values
    except (OSError, ValueError, TypeError, KeyError):
        pass
    return dict(connected=False, running=None)


def validate(action, points, frame):
    if action not in ACTIONS:
        raise ValueError("Unknown desktop action")
    count = {"click":2, "drag":4}.get(action, 0)
    if not isinstance(points, list) or len(points) != count or any(
            type(x) not in (int,float) or not 0 <= x < 1 for x in points):
        raise ValueError("Use normalized client coordinates in [0,1)")
    if count:
        identifier(frame)
    elif frame is not None:
        raise ValueError("Only pointer actions accept a frame id")


def submit(action, points, frame, box=BOX):
    validate(action, points, frame)
    state = status(box, include_time=True)
    if not state["connected"]:
        raise ValueError("Desktop helper offline. Start it locally first.")
    request = secrets.token_hex(16)
    # The native process checks both ends of the TTL. A fast WSL clock
    # must not create a future ticket. Anchor to the last host heartbeat.
    deadline = state["host_time"] + TTL
    write(box / (request + ".pending"), dict(session=state["session"], action=action,
          points=points, frame=frame, expires=deadline))
    return dict(request=request, state="waiting_for_local_approval", expires_in=max(0,int(deadline-time.time())))


def result(request, box=BOX):
    path = box / (identifier(request) + ".json")
    if path.is_file():
        return read(path)
    for suffix in (".pending", ".busy"):
        try:
            if read(path.with_suffix(suffix))["expires"] > time.time():
                return dict(state="pending")
        except FileNotFoundError:
            pass
    return dict(state="unknown_or_expired")


def image(frame, box=BOX):
    reply = result(frame, box)
    if (reply.get("state") != "captured" or reply.get("frame") != frame or
            not 0 <= time.time() - reply["captured_at"] < 600):
        raise ValueError("Capture missing or expired")
    path = box / (identifier(frame)+".png")
    if path.is_symlink() or path.stat().st_size > 12*1024*1024:
        raise ValueError("Unsupported frame")
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid PNG")
    return data


class Desktop:
    def __init__(self, driver, box=BOX):
        self.driver = driver
        self.box = box
        self.session = secrets.token_hex(16)
        self.frame = None

    def heartbeat(self):
        driver = self.driver
        info = dict(system=driver.system, session=self.session)
        if driver.system == "Windows":
            pids = driver.pids()
            info.update(running=bool(pids), process_match=driver.process_match(pids))
        else:
            info["running"] = driver.running()
        write(self.box / "status.json", dict(info, time=time.time()))

    def handle(self, path, confirm):
        request = identifier(path.stem)
        claimed = path.with_suffix(".busy")
        try:
            path.rename(claimed)
        except FileNotFoundError:
            return
        try:
            data = read(claimed)
            action, points, frame = data["action"], data["points"], data["frame"]
            validate(action, points, frame)
            expiry = data["expires"]
            if data["session"] != self.session or not 0 < expiry - time.time() <= TTL:
                raise ValueError("Expired or previous session")
            if points and (not self.frame or self.frame[0] != frame):
                raise ValueError("Capture the current FL window again")
            if not confirm(action, points):
                reply = dict(state="declined")
            elif time.time() >= expiry:
                reply = dict(state="expired")
            elif action == "launch":
                reply = self.driver.launch()
            else:
                # The confirmation dialog takes focus. Give the user time to
                # select FL, then validate the foreground process again.
                if self.driver.system == "Windows":
                    window = self.driver.wait_foreground(expiry)
                else:
                    time.sleep(3)
                    window = self.driver.foreground()
                if time.time() >= expiry:
                    raise ValueError("Expired")
                if action == "capture":
                    output = self.box / (request + ".png")
                    self.driver.capture(window, output)
                    self.frame = (request, window, time.monotonic())
                    reply = dict(state="captured", frame=request, file=output.name, captured_at=time.time())
                else:
                    if points and (self.frame[1] != window or time.monotonic()-self.frame[2] > 120):
                        raise ValueError("FL window changed or frame expired")
                    self.frame = None
                    self.driver.input(window, action, points)
                    reply = dict(state="input_sent", verified=False)
        except Exception as exc:
            reply = dict(state="failed", error=str(exc)[:220])
        finally:
            claimed.unlink(missing_ok=True)
        write(self.box / (request + ".json"), reply)


def audio_status(box=BOX):
    """Only expose a recent, local, user-initiated diagnostic summary."""
    try:
        data = read(box / "audio.json")
        age = time.time() - data["checked_at"]
        if not 0 <= age <= 300 or type(data["fl_verified"]) is not bool:
            return None
        if data["output"] not in ("unmuted", "muted_or_zero", "unavailable"):
            return None
        if data["fl_session"] not in ("signal", "no_signal_observed", "meter_unavailable",
                                     "muted_or_zero", "unobserved"):
            return None
        return dict(output=data["output"], fl_session=data["fl_session"],
                    fl_verified=data["fl_verified"], age_seconds=int(age))
    except (KeyError, OSError, ValueError, TypeError, OverflowError):
        return None
