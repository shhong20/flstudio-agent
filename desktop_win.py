"""Native Windows user session. Window-targeted messages, no global input injection."""
import ctypes as c
from ctypes import wintypes as w
import csv
import io
from pathlib import Path
import struct
import subprocess
import time
import zlib

P = c.POINTER


def api(lib, name, returns, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = returns, args
    return fn


def png(width, height, raw):
    def chunk(tag, payload):
        return (struct.pack(">I",len(payload)) + tag + payload
                + struct.pack(">I",zlib.crc32(tag+payload)))
    rgb = bytearray((width*3 + 1)*height)
    for i in range(height):
        start = i*(width*3+1)+1
        row = raw[4*i*width:4*(i+1)*width]
        for j in range(3):
            rgb[start+j:start+width*3:3] = row[2-j::4]
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))
            + chunk(b"IDAT",zlib.compress(rgb,3)) + chunk(b"IEND",b""))


def identity(path, candidates):
    """Allow only FL executables in the known install roots, including aliases."""
    from desktop_host import FL_NAMES
    if path.name.casefold() not in {name.casefold() for name in FL_NAMES}:
        return "other_window"
    for expected in candidates:
        if expected.is_symlink():
            continue
        try:
            if path.samefile(expected):
                return "verified"
        except OSError:
            continue
    return "unknown_fl_location"


class FocusError(RuntimeError):
    pass


class Windows:
    def __init__(self):
        self.u, self.g, self.k = c.windll.user32, c.windll.gdi32, c.windll.kernel32
        self.u.SetProcessDPIAware()
        self.front = api(self.u,"GetForegroundWindow",w.HWND)
        self.getpid = api(self.u,"GetWindowThreadProcessId",w.DWORD,w.HWND,P(w.DWORD))
        self.client = api(self.u,"GetClientRect",w.BOOL,w.HWND,P(w.RECT))
        self.origin = api(self.u,"ClientToScreen",w.BOOL,w.HWND,P(w.POINT))
        self.pixel = api(self.u,"WindowFromPoint",w.HWND,w.POINT)
        self.root = api(self.u,"GetAncestor",w.HWND,w.HWND,w.UINT)
        self.to_client = api(self.u,"ScreenToClient",w.BOOL,w.HWND,P(w.POINT))
        self.post = api(self.u,"PostMessageW",w.BOOL,w.HWND,w.UINT,w.WPARAM,w.LPARAM)
        self.open = api(self.k,"OpenProcess",w.HANDLE,w.DWORD,w.BOOL,w.DWORD)
        self.image = api(self.k,"QueryFullProcessImageNameW",w.BOOL,w.HANDLE,w.DWORD,w.LPWSTR,P(w.DWORD))
        self.close = api(self.k,"CloseHandle",w.BOOL,w.HANDLE)
        folder = c.create_unicode_buffer(32768)
        if not self.k.GetSystemDirectoryW(folder,len(folder)):
            raise c.WinError()
        self.tasklist = str(Path(folder.value) / "tasklist.exe")

    def pids(self):
        data = subprocess.check_output([self.tasklist,"/FO","CSV","/NH"],timeout=5,
                                      creationflags=subprocess.CREATE_NO_WINDOW)
        rows = [r for r in csv.reader(io.StringIO(data.decode("mbcs",errors="replace")))
                if len(r)>1 and r[1].isdigit()]
        if not rows:
            raise RuntimeError("Cannot determine process list")
        from desktop_host import FL_NAMES
        names = {name.casefold() for name in FL_NAMES}
        return [int(r[1]) for r in rows if r[0].lower() in names]

    def pid(self, hwnd):
        pid = w.DWORD()
        if not self.getpid(hwnd,c.byref(pid)):
            raise c.WinError()
        return pid.value

    def classify(self, pid):
        from desktop_host import locations
        proc = self.open(0x1000,False,pid)
        if not proc:
            raise c.WinError()
        try:
            name = c.create_unicode_buffer(32768)
            n = w.DWORD(len(name))
            if not self.image(proc,0,name,c.byref(n)):
                raise c.WinError()
            return identity(Path(name.value), locations("Windows"))
        finally:
            self.close(proc)

    def process_match(self, pids):
        if not pids:
            return "absent"
        try:
            if any(self.classify(pid) == "verified" for pid in pids):
                return "verified"
            return "unknown_fl_location"
        except OSError:
            return "access_failed"

    def foreground(self):
        hwnd = self.front()
        if not hwnd:
            raise FocusError("no_foreground")
        pid = self.pid(hwnd)
        state = self.classify(pid)
        if state != "verified":
            raise FocusError(state)
        rect, point = w.RECT(), w.POINT()
        if not self.client(hwnd,c.byref(rect)) or not self.origin(hwnd,c.byref(point)):
            raise c.WinError()
        if not 0 < rect.right*rect.bottom <= 24000000:
            raise RuntimeError("Unsupported window size")
        return hwnd,pid,point.x,point.y,rect.right,rect.bottom

    def wait_foreground(self, expires):
        # Don't take focus or read window titles. Wait for the user's own
        # selection, then require a stable window before dispatching once.
        last = None
        stable = 0
        reason = "window_changing"
        for _ in range(80):
            if time.time() >= expires:
                raise RuntimeError("approval_expired")
            time.sleep(.25)
            try:
                win = self.foreground()
            except (FocusError, OSError) as exc:
                reason = str(exc) if isinstance(exc,FocusError) else "foreground_access_failed"
                last = None
                stable = 0
                continue
            stable = stable+1 if win == last else 1
            last = win
            if stable >= 4:
                return win
        raise RuntimeError("FL not selected: "+reason)

    def capture(self, window, output):
        if self.foreground() != window:
            raise RuntimeError("Window changed")
        hwnd,_,_,_,width,height = window
        getdc=api(self.u,"GetDC",w.HDC,w.HWND)
        release=api(self.u,"ReleaseDC",c.c_int,w.HWND,w.HDC)
        create=api(self.g,"CreateCompatibleDC",w.HDC,w.HDC)
        dib=api(self.g,"CreateDIBSection",w.HANDLE,w.HDC,c.c_void_p,w.UINT,P(c.c_void_p),w.HANDLE,w.DWORD)
        select=api(self.g,"SelectObject",w.HANDLE,w.HDC,w.HANDLE)
        delete=api(self.g,"DeleteObject",w.BOOL,w.HANDLE)
        free=api(self.g,"DeleteDC",w.BOOL,w.HDC)
        draw=api(self.u,"PrintWindow",w.BOOL,w.HWND,w.HDC,w.UINT)
        bits=c.c_void_p()
        header=struct.pack("<IiiHH6I",40,width,-height,1,32,0,0,0,0,0,0)
        screen=getdc(hwnd)
        dc=bitmap=old=None
        try:
            dc=create(screen)
            bitmap=dib(screen,header,0,c.byref(bits),None,0)
            if not screen or not dc or not bitmap or not bits.value:
                raise c.WinError()
            old=select(dc,bitmap)
            if not old or not draw(hwnd,dc,3):
                raise RuntimeError("FL window capture failed")
            self.g.GdiFlush()
            raw=c.string_at(bits,width*height*4)
        finally:
            if old: select(dc,old)
            if bitmap: delete(bitmap)
            if dc: free(dc)
            if screen: release(hwnd,screen)
        if self.foreground()!=window or raw == raw[:4]*(width*height):
            raise RuntimeError("Window changed or blank capture")
        with output.open("xb") as f:
            f.write(png(width,height,raw))

    def input(self, window, action, points):
        from desktop_link import KEYS
        hwnd,pid,left,top,width,height = window
        if self.foreground()!=window:
            raise RuntimeError("Window changed")
        if not points:
            key = 32 if action=="space" else 0x6f+KEYS[action]
            scan = self.u.MapVirtualKeyW(key,0)
            if not (self.post(hwnd,0x100,key,1|(scan<<16)) and
                    self.post(hwnd,0x101,key,0xc0000001|(scan<<16))):
                raise c.WinError()
            return
        start = (int(points[0]*width),int(points[1]*height))
        end = (int(points[-2]*width),int(points[-1]*height))
        child = self.pixel(w.POINT(left+start[0],top+start[1]))
        if self.root(child,2)!=hwnd or self.pid(child)!=pid:
            raise RuntimeError("Target is covered")
        def position(i):
            xy = w.POINT(left+round(start[0]+(end[0]-start[0])*i/12),
                         top+round(start[1]+(end[1]-start[1])*i/12))
            if not self.to_client(child,c.byref(xy)):
                raise c.WinError()
            return (xy.x&65535) | ((xy.y&65535)<<16)
        pos = position(0)
        if not self.post(child,0x201,1,pos):
            raise c.WinError()
        try:
            if action=="drag":
                for i in range(1,13):
                    if self.front()!=hwnd or self.pid(child)!=pid:
                        raise RuntimeError("Focus changed")
                    pos=position(i)
                    if not self.post(child,0x200,1,pos):
                        raise c.WinError()
                    time.sleep(.016)
        finally:
            if self.pid(child)==pid and not self.post(child,0x202,0,pos):
                raise c.WinError()
