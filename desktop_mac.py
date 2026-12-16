"""macOS FL-only GUI integration. Quartz is optional for launch and status."""
from pathlib import Path
import subprocess
import tempfile
import time


class Mac:
    def pids(self):
        output = subprocess.check_output(["/bin/ps","-ax","-o","pid=,comm="],timeout=5,text=True)
        if not output.strip():
            raise RuntimeError("Cannot determine process list")
        rows = [r.strip().split(None,1) for r in output.splitlines()]
        return [int(r[0]) for r in rows if len(r)==2 and Path(r[1]).name=="OsxFL"]

    def foreground(self):
        from desktop_host import locations
        try:
            import AppKit
            import Quartz as q
        except ImportError:
            raise RuntimeError("Install pyobjc-framework-Quartz and pyobjc-framework-Cocoa in this Python")
        app = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
        if not app or not app.bundleURL() or Path(str(app.bundleURL().path())) not in locations("Darwin"):
            raise RuntimeError("Select FL Studio first")
        pid = app.processIdentifier()
        for win in q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionOnScreenOnly,q.kCGNullWindowID):
            if win.get("kCGWindowOwnerPID")==pid and win.get("kCGWindowLayer")==0:
                b=win["kCGWindowBounds"]
                if b["Width"]>0 and b["Height"]>0:
                    return (int(win["kCGWindowNumber"]),pid,b["X"],b["Y"],b["Width"],b["Height"])
        raise RuntimeError("FL window not available")

    def capture(self,window,output):
        import Quartz as q
        if not q.CGPreflightScreenCaptureAccess():
            raise RuntimeError("Screen recording permission required")
        if self.foreground()!=window:
            raise RuntimeError("Window changed")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "window.png"
            subprocess.run(["/usr/sbin/screencapture","-x","-o","-l",str(window[0]),str(path)],
                           check=True,timeout=10)
            data=path.read_bytes()
            if self.foreground()!=window or not data.startswith(b"\x89PNG"):
                raise RuntimeError("Capture failed or window changed")
            with output.open("xb") as f:
                f.write(data)

    def input(self,window,action,points):
        import Quartz as q
        if not q.CGPreflightPostEventAccess() or self.foreground()!=window:
            raise RuntimeError("Check focus and Accessibility permission")
        _,pid,left,top,width,height=window
        if not points:
            code={"space":49,"playlist":96,"rack":97,"piano":98,"mixer":101}[action]
            for down in (True,False):
                event=q.CGEventCreateKeyboardEvent(None,code,down)
                q.CGEventSetFlags(event,0)
                q.CGEventPostToPid(pid,event)
            return
        def post(kind,xy):
            event=q.CGEventCreateMouseEvent(None,kind,xy,q.kCGMouseButtonLeft)
            q.CGEventSetIntegerValueField(event,q.kCGMouseEventClickState,1)
            q.CGEventPostToPid(pid,event)
        xy=(left+width*points[0],top+height*points[1])
        post(q.kCGEventLeftMouseDown,xy)
        try:
            if action=="drag":
                for i in range(1,13):
                    if self.foreground()!=window:
                        raise RuntimeError("Focus changed")
                    xy=(left+width*(points[0]+(points[2]-points[0])*i/12),
                        top+height*(points[1]+(points[3]-points[1])*i/12))
                    post(q.kCGEventLeftMouseDragged,xy)
                    time.sleep(.016)
        finally:
            post(q.kCGEventLeftMouseUp,xy)
