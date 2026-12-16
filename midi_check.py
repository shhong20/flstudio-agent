"""Windows FLStudioMCP troubleshooting. No setup, note writes or transport commands."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


def doctor_facts(report):
    """Keep booleans, never device names, paths, FL version or exception details."""
    labels = {"FL Studio running": "running", "MIDI bridge": "bridge",
              "Controller script installed": "controller", "Heartbeat from FL Studio": "heartbeat",
              "Ping round trip": "ping"}
    result = {}
    checks = report.get("checks")
    if isinstance(checks, list):
        for row in checks:
            if isinstance(row, dict) and type(row.get("ok")) is bool:
                key = labels.get(str(row.get("check")))
                if key:
                    result[key] = row["ok"]
    return result


def listen(mido, protocol, seconds=4):
    """Listen only on loopMIDI's two default FLStudioMCP endpoints, never send."""
    names = mido.get_input_names()
    result = {}
    with ExitStack() as stack:
        ports = {}
        for side in ("TX", "RX"):
            matches = [n for n in names if re.fullmatch(
                rf"FLStudioMCP {side}(?: [0-9]+)?", n, re.IGNORECASE)]
            if len(matches) != 1:
                result[side] = "ambiguous" if matches else "missing"
                continue
            try:
                ports[side] = stack.enter_context(mido.open_input(matches[0]))
            except (OSError, RuntimeError, ValueError):
                result[side] = "open_failed"
                continue
            result[side] = "silent"
        deadline = time.monotonic() + seconds
        while ports and time.monotonic() < deadline:
            for side, port in ports.items():
                msg = port.poll()
                if msg is None or result[side] == "heartbeat":
                    continue
                if msg.type == "sysex":
                    result[side] = "sysex"
                    if len(msg.data) <= 4096:
                        frame = protocol.decode_message(msg.data)
                        if frame and frame[0] == protocol.DIR_HEARTBEAT:
                            result[side] = "heartbeat"
            time.sleep(0.005)
    return result


def classify(ports):
    if ports.get("TX") == "heartbeat":
        return "TX_HEARTBEAT_AFTER_CHECK"
    if ports.get("RX") == "heartbeat":
        return "HEARTBEAT_ON_RX"
    if ports.get("TX") == "sysex":
        return "TX_SYSEX_WITHOUT_HEARTBEAT"
    if ports.get("TX") == "silent":
        return "TX_NO_SYSEX"
    return "TX_UNAVAILABLE"


def check(bridge):
    proc = subprocess.run([str(bridge), "doctor", "--json"], capture_output=True,
                          timeout=40, env=dict(os.environ, PYTHONUTF8="0"))
    report = json.loads(proc.stdout)
    code = report.get("status") if isinstance(report, dict) else None
    if (not isinstance(code, str) or not re.fullmatch("[A-Z_]{1,48}", code)
            or proc.returncode != (0 if code == "READY" else 1)):
        raise ValueError("Invalid doctor response")
    facts = doctor_facts(report)
    data = dict(doctor=code, checks=facts, result=code)
    if code == "NO_HEARTBEAT":
        if facts.get("heartbeat") is True:
            data["result"] = "PING_FAILED"
        elif facts.get("heartbeat") is False:
            from fl_studio_mcp import protocol
            import mido
            if protocol.port_names_overridden():
                data["result"] = "CUSTOM_PORTS"
            else:
                data["ports"] = listen(mido, protocol)
                data["result"] = classify(data["ports"])
    return data


def main():
    if sys.platform != "win32":
        raise SystemExit("Run on Windows using Check-MIDI-Windows.cmd")
    bridge = Path(sys.executable).with_name("fl-studio-mcp.exe")
    folder = bridge.parent.parent.parent / ".chat-data"
    folder.mkdir(exist_ok=True)
    print("Checking MIDI for up to 45 seconds. Keep FL Studio and loopMIDI open.", flush=True)
    try:
        result = check(bridge)
    except subprocess.TimeoutExpired:
        result = {"result": "DOCTOR_TIMEOUT"}
    except (OSError, ImportError, ValueError, RuntimeError) as exc:
        result = {"result": "CHECK_FAILED", "error": type(exc).__name__}
    result["updated"] = time.time()
    print(json.dumps(result, indent=2))
    with (folder / f"midi-{time.time_ns()}.json").open("x", encoding="ascii") as f:
        json.dump(result, f)
    return 0 if result["result"] == "READY" else 1


if __name__ == "__main__":
    sys.exit(main())
