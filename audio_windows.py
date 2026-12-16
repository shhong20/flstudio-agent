"""Read only Windows default multimedia output and verified FL sessions.

No input device, recording, volume setters, device names or project data.
Run as a stand-alone Windows process so COM lifetime is scoped to this check.
"""
import ctypes as c
from contextlib import ExitStack
import sys
import time
from uuid import UUID

from desktop_link import BOX, write

ENUMERATOR = "bcde0395-e52f-467c-8e3d-c4579291692e"
DEVICES = "a95664d2-9614-4f35-a746-de8db63617e6"
ENDPOINT_VOLUME = "5cdf2c82-841e-4546-9722-0cf74078229a"
SESSION_MANAGER = "77aa99a0-1bd6-484f-8bc7-2c654c9a9b6f"
CONTROL = "bfb7ff88-7239-4fc9-8fa2-07c950be9c6d"
SIMPLE_VOLUME = "87ce5498-68d6-44e5-9215-6da47ef883d8"
METER = "c02216f6-8c67-4b5b-9d00-d008e73e0064"
PTR, UINT, FLOAT = c.c_void_p, c.c_uint32, c.c_float


def guid(value):
    return c.create_string_buffer(UUID(value).bytes_le, 16)


def check(hr):
    if hr < 0:
        raise OSError("Core Audio HRESULT %08X" % (hr & 0xffffffff))


def method(obj, slot, *types):
    table = c.cast(obj, c.POINTER(c.POINTER(PTR)))[0]
    return c.WINFUNCTYPE(c.c_int32, PTR, *types)(table[slot])


def get(obj, slot, kind):
    out = kind()
    check(method(obj, slot, c.POINTER(kind))(obj, c.byref(out)))
    return out.value


def interface(stack, obj, slot, *args):
    out = PTR()
    if obj is None:
        # CoCreateInstance(CLSID_MMDeviceEnumerator, CLSCTX_INPROC_SERVER)
        create = c.windll.ole32.CoCreateInstance
        create.argtypes = (PTR, PTR, UINT, PTR, c.POINTER(PTR))
        check(create(guid(ENUMERATOR), None, 1, guid(DEVICES), c.byref(out)))
    else:
        types = [UINT if isinstance(arg, int) else PTR for arg in args]
        check(method(obj, slot, *types, c.POINTER(PTR))(obj, *args, c.byref(out)))
    if not out.value:
        raise OSError("Missing COM interface")
    stack.callback(method(out, 2), out)  # IUnknown::Release
    return out


def inspect_sessions(stack, device, verified):
    manager = interface(stack, device, 3, guid(SESSION_MANAGER), 23, None)
    sessions = interface(stack, manager, 5)
    matches = []
    for index in range(get(sessions, 3, UINT)):
        try:
            item = interface(stack, sessions, 4, index)
            control = interface(stack, item, 0, guid(CONTROL))
            if get(control, 14, UINT) not in verified:
                continue
            volume = interface(stack, item, 0, guid(SIMPLE_VOLUME))
            muted = bool(get(volume, 6, UINT)) or get(volume, 4, FLOAT) == 0
            matches.append((muted, item))
        except OSError:
            # Sessions can disappear between enumeration and inspection.
            continue
    if not matches:
        return "unobserved"
    if all(muted for muted, _ in matches):
        return "muted_or_zero"
    meters = []
    for muted, item in matches:
        if not muted:
            try:
                meters.append(interface(stack, item, 0, guid(METER)))
            except OSError:
                pass
    if not meters:
        return "meter_unavailable"
    for _ in range(60):
        if any(get(meter, 3, FLOAT) > 0.0001 for meter in meters):
            return "signal"
        time.sleep(.05)
    return "no_signal_observed"


def probe(verified):
    # IMMDeviceEnumerator::GetDefaultAudioEndpoint(eRender, eMultimedia)
    ole = c.windll.ole32
    check(ole.CoInitializeEx(None, 0))
    with ExitStack() as stack:
        stack.callback(ole.CoUninitialize)
        devices = interface(stack, None, None)
        try:
            device = interface(stack, devices, 4, 0, 1)
        except OSError:
            return "unavailable", "unobserved"
        volume = interface(stack, device, 3, guid(ENDPOINT_VOLUME), 23, None)
        # IAudioEndpointVolume::GetMute / GetMasterVolumeLevelScalar
        muted = bool(get(volume, 15, UINT)) or get(volume, 9, FLOAT) == 0
        output = "muted_or_zero" if muted else "unmuted"
        try:
            session = inspect_sessions(stack, device, verified) if verified else "unobserved"
        except OSError:
            session = "unobserved"
        return output, session


def diagnose():
    from desktop_win import Windows
    windows = Windows()
    verified = set()
    for pid in windows.pids():
        try:
            if windows.classify(pid) == "verified":
                verified.add(pid)
        except OSError:
            continue
    output, session = probe(verified)
    return dict(output=output, fl_session=session, fl_verified=bool(verified), checked_at=time.time())


def main():
    if sys.platform != "win32":
        raise SystemExit("Run on Windows.")
    if BOX.is_symlink() or getattr(BOX, "is_junction", lambda: False)():
        raise SystemExit("Unexpected mailbox path")
    BOX.mkdir(exist_ok=True, mode=0o700)
    print("FL Studio에서 재생을 켜 주세요. 5초 뒤 기본 출력과 FL 신호를 확인합니다.")
    print("녹음이나 설정 변경 없이 진단 결과만 FL Chat에 5분간 표시합니다.", flush=True)
    time.sleep(5)
    result = diagnose()
    write(BOX / "audio.json", result)
    print("Windows 기본 출력:", {"muted_or_zero":"음소거 또는 볼륨 0", "unmuted":"음소거 아님",
                                "unavailable":"조회 불가"}[result["output"]])
    print("FL Studio:", {"muted_or_zero":"앱 볼륨 0 또는 음소거", "signal":"출력 신호 감지",
                        "no_signal_observed":"3초간 신호 미감지", "meter_unavailable":"레벨 조회 불가",
                        "unobserved":"기본 출력에서 확인 불가 (다른 장치 또는 ASIO 가능)"}[result["fl_session"]])
    if not result["fl_verified"]:
        print("실행 중인 FL Studio를 확인하지 못했습니다.")


if __name__ == "__main__":
    main()
