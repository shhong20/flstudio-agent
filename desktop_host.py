"""Interactive native launcher for FL Studio. Run locally in the GUI user session."""
import os
from pathlib import Path
import platform
import subprocess
import time
import threading

from desktop_link import BOX, Desktop

SYSTEM = platform.system()
LABEL = {"launch":"FL Studio 실행", "capture":"FL Studio 창 캡처 및 채팅 공유",
         "space":"스페이스 키 (재생/정지 전환)", "click":"왼쪽 클릭", "drag":"왼쪽 드래그",
         "piano":"F7 피아노롤", "playlist":"F5 플레이리스트", "rack":"F6 채널 랙", "mixer":"F9 믹서"}


FL_NAMES = ("FL64.exe", "FL64 (scaled).exe", "FL.exe", "FL (scaled).exe")


def locations(system):
    if system == "Windows":
        for name in FL_NAMES:
            yield Path(r"D:\FL-Studio") / name
        base = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Image-Line"
        for folder in sorted(base.glob("FL Studio *"), reverse=True):
            for name in FL_NAMES:
                yield folder / name
    elif system == "Darwin":
        yield from sorted(Path("/Applications").glob("FL Studio*.app"), reverse=True)


def installed(system):
    for item in locations(system):
        if item.is_symlink():
            continue
        if system == "Windows" and item.name == "FL64.exe" and item.is_file():
            return item
        if system == "Darwin" and (item / "Contents/MacOS/OsxFL").is_file():
            return item
    raise RuntimeError("FL Studio installation not found")


class Native:
    def __init__(self, system):
        self.system = system
        if system == "Windows":
            from desktop_win import Windows
            self.ui = Windows()
        elif system == "Darwin":
            from desktop_mac import Mac
            self.ui = Mac()
        else:
            raise RuntimeError("Run on native Windows or macOS")
        self.last_launch = float("-inf")

    def running(self):
        return bool(self.ui.pids())

    def launch(self):
        if self.running():
            return dict(state="already_running", running=True)
        now = time.monotonic()
        if now - self.last_launch < 60:
            return dict(state="launch_pending", running=False)
        path = installed(self.system)
        if self.running():
            return dict(state="already_running", running=True)
        argv = [str(path)] if self.system == "Windows" else ["/usr/bin/open", "-a", str(path)]
        self.last_launch = now
        proc = subprocess.Popen(argv, cwd=str(path.parent), stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(30):
            time.sleep(.4)
            if self.running():
                return dict(state="process_seen", running=True)
            if proc.poll() not in (None,0):
                raise RuntimeError("FL launcher failed")
        return dict(state="launch_unverified", running=False)

    def __getattr__(self, name):
        return getattr(self.ui, name)


def confirm(action, points):
    print("\n요청:", LABEL[action], points or "", flush=True)
    if action != "launch":
        if SYSTEM == "Windows":
            print("승인 후 FL Studio 본창을 클릭하고 그대로 유지하세요. 최대 20초간 기다립니다.")
        else:
            print("승인 후 3초 안에 FL Studio 창을 선택하세요.")
    return input("이번 요청만 허용하려면 YES 입력 > ").strip() == "YES"


def main():
    if SYSTEM not in ("Windows", "Darwin"):
        raise SystemExit("Start from the Windows or macOS desktop. WSL cannot host the GUI.")
    BOX.mkdir(exist_ok=True, mode=0o700)
    if BOX.is_symlink():
        raise SystemExit("Unexpected mailbox symlink")
    from contextlib import ExitStack
    with ExitStack() as stack:
        guard = stack.enter_context((BOX / "host.lock").open("a+b"))
        guard.seek(0)
        if SYSTEM == "Windows":
            import msvcrt
            msvcrt.locking(guard.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        host = Desktop(Native(SYSTEM))
        print("FL Studio Chat | 로컬 연결 시작 · 종료 Ctrl+C")
        print("실행 상태:", host.driver.launch(), flush=True)
        print("이 창을 열어 두세요. 새 작업은 이 창에서 직접 승인합니다.", flush=True)
        stop = threading.Event()
        def beat():
            while not stop.is_set():
                host.heartbeat()
                stop.wait(2)
        thread = threading.Thread(target=beat, daemon=True)
        thread.start()
        try:
            while thread.is_alive():
                for pending in BOX.glob("*.pending"):
                    if len(pending.stem)==32 and all(c in "0123456789abcdef" for c in pending.stem):
                        host.handle(pending, confirm)
                        from desktop_link import result
                        report = result(pending.stem)
                        print("결과:", report.get("state"), report.get("error",""), flush=True)
                time.sleep(.4)
        except (KeyboardInterrupt, EOFError):
            pass
        finally:
            stop.set()
            thread.join(4)
            (BOX / "status.json").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
