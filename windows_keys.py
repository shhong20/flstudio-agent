"""One staged piano part, one native Windows console, one local confirmation."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time

from desktop_link import identifier, read, write

ROOT = Path(__file__).resolve().parent / ".chat-data"
PENDING = "keys.pending"
REPORT = "keys.status"


def stage(root, revision, play):
    identifier(revision)
    path = root / revision / "song.studio"
    item = dict(revision=revision, play=play, created=time.time(),
                score_hash=hashlib.sha256(path.read_bytes()).hexdigest())
    # Exclusive create prevents a second conversation replacing a pending take.
    try:
        with (root / PENDING).open("x", encoding="utf8") as f:
            json.dump(item, f)
    except FileExistsError:
        raise ValueError("A piano part is already staged. Run or cancel it locally first.") from None
    return dict(revision=revision, play=play, live_change=False, instrument="FL Keys",
                start="Run-FL-Keys.cmd")


def pending(root):
    item = read(root / PENDING)
    path = root / identifier(item["revision"]) / "song.studio"
    if type(item["play"]) is not bool or path.stat().st_size > 2_000_000:
        raise ValueError("Invalid staged part")
    if hashlib.sha256(path.read_bytes()).hexdigest() != item["score_hash"]:
        raise ValueError("Staged score changed")
    return item


def claim(root, item):
    dest = root / (secrets.token_hex(16) + ".keys-used")
    (root / PENDING).rename(dest)
    if read(dest) != item:
        raise ValueError("Staged request changed. Stopped.")


def report(root, item, state, result=None, *, ports=None):
    data = dict(revision=item["revision"], state=state, updated=time.time())
    if ports:
        data.update(rx=ports["rx"], tx=ports["tx"])
    if result is not None:
        for k in ("selected", "notes_triggered", "notes_verified", "playback_started"):
            data[k] = result.get(k) is True
        if type(result.get("master_peak_db")) in (float, int):
            data["master_peak_db"] = result["master_peak_db"]
        if "stopped_at" in result:
            data["stopped_at"] = result["stopped_at"]
    write(root / REPORT, data)


def status(root):
    try:
        data = read(root / REPORT)
        age = time.time() - data["updated"]
        if not 0 <= age <= 1800 or not re.fullmatch("[A-Z_]{1,48}", data["state"]):
            return None
        result = dict(revision=identifier(data["revision"]), state=data["state"], age_seconds=int(age))
        for k in ("selected", "notes_triggered", "notes_verified", "playback_started", "rx", "tx"):
            if type(data.get(k)) is bool:
                result[k] = data[k]
        if type(data.get("master_peak_db")) in (int, float):
            result["master_peak_db"] = data["master_peak_db"]
        if re.fullmatch("[a-z_]{1,32}", data.get("stopped_at", "")):
            result["stopped_at"] = data["stopped_at"]
        return result
    except (OSError, KeyError, ValueError, TypeError):
        return None


def install_files(settings, controller, source, script, empty_script, receipt):
    """Only create missing files. Do not overwrite an unrelated MCP Apply script."""
    if not settings.is_dir() or not controller.is_relative_to(settings) or not script.is_relative_to(settings):
        raise ValueError("Check FL Studio user data folder")
    for path in (controller, script):
        # Windows may use a short (8.3) alias for the settings root. Compare
        # below its canonical path while still rejecting redirected children.
        relative = path.relative_to(settings)
        if ".." in relative.parts or path.resolve() != settings.resolve() / relative:
            raise ValueError("Redirected FL script path")
    if controller.exists() and controller.read_bytes() != source:
        raise ValueError("Existing controller differs. Inspect it before upgrading.")
    if script.exists() and script.read_bytes() != empty_script:
        if not receipt.is_file() or receipt.read_text() != hashlib.sha256(script.read_bytes()).hexdigest():
            raise ValueError("Existing MCP Apply script differs. Back it up and inspect it first.")
    fresh = not controller.exists()
    for path, payload in ((controller, source), (script, empty_script)):
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as f:
                f.write(payload)
    return fresh


def console(*values, flush=False):
    # Redirected Windows stdout can be a legacy code page without Hangul.
    text = " ".join(str(v) for v in values)
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(text.encode(encoding, errors="backslashreplace").decode(encoding), flush=flush)


async def perform(root, item, call, ask=input):
    report(root, item, "PREVIEW")
    args = dict(name="FL Keys", revision=item["revision"], part="piano", play=item["play"])
    preview = await call("fl_select_instrument", args)
    action = preview["action"]
    console("FL Keys | 채널", action["channel"], "| 패턴", action["pattern"],
          "| 추가할 음표", action["count"], "| 재생", action["play"])
    console("기존 음표는 유지됩니다. 프로젝트 템포와 재생 모드는 바꾸지 않습니다.")
    report(root, item, "AWAITING_CONFIRMATION")
    if ask("빈 패턴과 MCP Apply를 확인했다면 120초 안에 YES 입력 > ").strip() != "YES":
        claim(root, item)
        report(root, item, "CANCELLED")
        return
    if pending(root) != item:
        raise ValueError("Staged part changed")
    claim(root, item)
    report(root, item, "APPLYING")
    console("5초 안에 FL Studio 피아노롤을 클릭한 뒤 그대로 두세요.", flush=True)
    await asyncio.sleep(5)
    result = (await call("fl_apply", {"ticket":preview["ticket"]}))["result"]
    report(root, item, "STOPPED" if result.get("stopped_at") else "RETURNED", result)
    console(result)
    console("음표가 실제로 들어갔는지 피아노롤에서 확인하세요. 중복 입력에 주의하세요.")


def midi_ports():
    """Expose only availability of the expected pair, never other device names."""
    from fl_studio_mcp import connection, protocol
    ports = connection.list_ports()
    # FL RX is the bridge's output; FL TX is the bridge's input.
    return {"rx": any(protocol.port_to_fl_name().casefold() in n.casefold() for n in ports["outputs"]),
            "tx": any(protocol.port_from_fl_name().casefold() in n.casefold() for n in ports["inputs"])}


def diagnose(bridge):
    # The upstream Windows process probes tasklist in text mode. Keep its
    # native code page separate from the UTF-8 console of this launcher.
    try:
        proc = subprocess.run([str(bridge), "doctor", "--json"], timeout=40,
                              capture_output=True, env=dict(os.environ, PYTHONUTF8="0"))
    except subprocess.TimeoutExpired:
        return "DOCTOR_TIMEOUT", "브리지 진단 시간이 초과됐습니다."
    except OSError:
        return "DOCTOR_START_FAILED", "브리지 실행 파일을 확인하세요."
    try:
        check = json.loads(proc.stdout)
        if (not isinstance(check, dict) or not isinstance(check.get("status"), str)
                or not re.fullmatch("[A-Z_]{1,48}", check["status"])
                or proc.returncode != (0 if check["status"] == "READY" else 1)):
            raise ValueError("Invalid doctor response")
    except ValueError:
        # Keep private device names and paths local. Never infer readiness from
        # partial output, a failed process, or a traceback mentioning READY.
        console(proc.stderr.decode("utf-8", errors="replace")[-1200:])
        if b"UnicodeDecodeError" in proc.stderr:
            return "DOCTOR_ENCODING_ERROR", "Windows 문자 인코딩을 확인하세요."
        if not proc.stdout.strip():
            return "DOCTOR_EMPTY", "브리지 응답이 없습니다. 위 오류를 확인하세요."
        return "DOCTOR_INVALID", "브리지 진단 응답 형식을 확인하세요."
    return check["status"], check.get("next", "")


def connection_check(root, item, bridge):
    try:
        ports = midi_ports()
    except Exception:
        ports = {}
    report(root, item, "CHECKING_MIDI", ports=ports)
    if ports:
        console("FLStudioMCP RX", ports["rx"], "| FLStudioMCP TX", ports["tx"], flush=True)
    code, hint = diagnose(bridge)
    report(root, item, code, ports=ports)
    console(code, hint)
    if code == "NO_HEARTBEAT":
        console("FL Studio에서 F10 > MIDI를 열고 RX 입력 Enable, FLStudioMCP 컨트롤러와 TX의 동일 포트 번호를 확인하세요.")
    return code == "READY"


def failure_code(phase, error):
    # FastMCP wraps exceptions. Map known guard messages to public codes only.
    if phase == "PREVIEW":
        for fragment, code in (
            ("Need one exact rack match", "FL_KEYS_NOT_UNIQUE"),
            ("Generator mismatch", "GENERATOR_MISMATCH"),
            ("Stop playback/recording", "PROJECT_NOT_IDLE"),
            ("Check instrument mute", "CHANNEL_MUTED_OR_ZERO"),
            ("Incomplete Channel Rack", "RACK_INCOMPLETE"),
            ("Bridge failed", "PREVIEW_BRIDGE_FAILED"),
            ("ticket", "PREVIEW_TICKET_ERROR"),
        ):
            if fragment in str(error):
                return code
    return phase + "_FAILED"


def main():
    if sys.platform != "win32":
        raise SystemExit("Run locally on Windows.")
    from fl_studio_mcp import paths, pyscript_gen
    from fl_chat import create_server, once
    from install import BRIDGE
    item = pending(ROOT)
    if input("FL Keys 테스트 준비 (Enter 계속 / CANCEL 취소) > ").strip().upper() == "CANCEL":
        claim(ROOT, item)
        report(ROOT, item, "CANCELLED")
        return
    phase = "SETUP"
    report(ROOT, item, "STARTING")
    try:
        script = Path(pyscript_gen.PIANO_ROLL_SCRIPTS_DIR) / pyscript_gen.APPLY_SCRIPT_NAME
        receipt = ROOT / "keys-script.sha256"
        empty = pyscript_gen.render_apply_script([], "append").encode("ascii")
        fresh = install_files(paths.fl_settings_dir(), paths.installed_controller(),
                              paths.bundled_controller().read_bytes(), script, empty, receipt)
        if script.read_bytes() != empty:
            # Neutralize the previous generated take before the user can arm it.
            if receipt.read_text() != hashlib.sha256(script.read_bytes()).hexdigest():
                raise ValueError("Unexpected script change")
            script.write_bytes(empty)
        if fresh:
            console("컨트롤러를 설치했습니다. FL Studio가 실행 중이면 저장하고 다시 여세요.")
        console("loopMIDI에서 FLStudioMCP RX, FLStudioMCP TX 포트를 만들고 켜 두세요.")
        console("FL Studio > Options > MIDI settings")
        console("Input: FLStudioMCP RX / Enable / Controller type: FLStudioMCP")
        console("Output: FLStudioMCP TX / 두 항목의 Port 번호를 같게 설정하세요.")
        phase = "DIAGNOSIS"
        if fresh:
            report(ROOT, item, "MIDI_SETUP")
            input("FL Studio에서 프로젝트를 열고 설정 후 Enter > ")
        while not connection_check(ROOT, item, BRIDGE):
            input("연결 설정을 확인하고 진단을 다시 하려면 Enter > ")
        phase = "PREVIEW"
        console("빈 4/4 패턴에서 FL Keys 한 개를 열고 PAT 모드로 설정하세요. 재생과 녹음은 중지하세요.")
        console("피아노롤의 렌치 메뉴에서 MCP Apply를 이번 세션에 한 번만 실행하세요.")
        input("피아노롤을 열어 둔 상태에서 미리보려면 Enter > ")
        server = create_server(ROOT, live=True)
        async def call(name, args):
            return await once(server, name, json.dumps(args))
        if script.read_bytes() != empty:
            raise ValueError("MCP Apply changed. Check the active script.")
        asyncio.run(perform(ROOT, item, call))
        if not (ROOT / PENDING).exists() and script.read_bytes().startswith(b'# Script.Name = "MCP Apply"'):
            receipt.write_text(hashlib.sha256(script.read_bytes()).hexdigest())
    except (KeyboardInterrupt, EOFError):
        report(ROOT, item, "INTERRUPTED")
        raise
    except Exception as exc:
        if not (ROOT / PENDING).exists():
            phase = "APPLY"
        report(ROOT, item, failure_code(phase, exc))
        raise


if __name__ == "__main__":
    main()
