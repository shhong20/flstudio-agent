import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zlib

import desktop_link as link
from desktop_host import Native
from desktop_win import png, identity, FocusError, Windows
from fl_chat import create_server, once


class DesktopTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.box = Path(temp.name)
        self.driver = Mock(system="Windows")
        self.driver.running.return_value = True
        self.driver.pids.return_value = [11]
        self.driver.process_match.return_value = "verified"
        self.driver.wait_foreground.side_effect = lambda _: self.driver.foreground()
        self.driver.foreground.return_value = (10,11,0,0,1200,800)
        self.host = link.Desktop(self.driver,self.box)
        self.host.heartbeat()
        sleeper = patch("desktop_link.time.sleep")
        self.sleep = sleeper.start()
        self.addCleanup(sleeper.stop)

    def send(self, action, points=None, frame=None, confirm=True):
        request = link.submit(action,points or [],frame,self.box)["request"]
        path = self.box / (request+".pending")
        self.assertEqual(link.result(request,self.box)["state"],"pending")
        self.host.handle(path,lambda *_:confirm)
        self.host.handle(path,lambda *_:True)
        return link.result(request,self.box)

    def test_verified_executables(self):
        from desktop_host import FL_NAMES
        paths = [self.box / name for name in FL_NAMES]
        for path in paths:
            path.touch()
            self.assertEqual(identity(path, paths), "verified")
        self.assertEqual(identity(self.box / "other.exe", paths), "other_window")
        self.assertEqual(identity(self.box / "other" / "FL64.exe", paths), "unknown_fl_location")

    def test_process_match(self):
        probe = Mock()
        self.assertEqual(Windows.process_match(probe,[]),"absent")
        probe.classify.side_effect=["unknown_fl_location", "verified", PermissionError()]
        self.assertEqual(Windows.process_match(probe,[12,14]),"verified")
        self.assertEqual(Windows.process_match(probe,[14]),"access_failed")
        self.assertEqual(link.status(self.box)["process_match"],"verified")

    def test_stable_focus_only(self):
        import time
        win = (10,11,0,0,1200,800)
        probe = Mock()
        probe.foreground.side_effect = [FocusError("other_window")]*16+[win]*3+[
            FocusError("other_window")]+[win]*4
        self.assertEqual(Windows.wait_foreground(probe,time.time()+30),win)
        self.assertEqual(probe.foreground.call_count,24)

    def test_unverified_blocked(self):
        import time
        probe = Mock()
        probe.foreground.side_effect = FocusError("unknown_fl_location")
        with self.assertRaisesRegex(RuntimeError, "unknown_fl_location"):
            Windows.wait_foreground(probe,time.time()+30)
        with self.assertRaisesRegex(RuntimeError, "approval_expired"):
            Windows.wait_foreground(probe,time.time()-1)

    def test_refuse(self):
        self.assertEqual(self.send("space",confirm=False)["state"],"declined")
        self.driver.input.assert_not_called()
        self.assertEqual(self.send("capture",confirm=False)["state"],"declined")
        self.driver.capture.assert_not_called()

    def test_frame_required_and_one_use(self):
        frame=self.send("capture")["frame"]
        self.assertEqual(self.send("drag",[0,0,.5,.4],frame)["state"],"input_sent")
        self.assertEqual(self.send("click",[.3,.4],frame)["state"],"failed")
        self.driver.input.assert_called_once()

    def test_window_moved(self):
        frame=self.send("capture")["frame"]
        self.driver.foreground.return_value=(10,11,10,0,1200,800)
        self.assertEqual(self.send("click",[.1,.9],frame)["state"],"failed")
        self.driver.input.assert_not_called()

    def test_invalid(self):
        for action,points,frame in [("cmd",[],None),("launch",[1],None),("click",[1,.2],"a"*32),
                                   ("click",[.1,float("nan")],"a"*32),("drag",[0,0,0,0],"../"),
                                   ("space",[],"f"*32),("click",[],None)]:
            with self.assertRaises(ValueError):
                link.submit(action,points,frame,self.box)
        with self.assertRaises(ValueError):
            link.result("../anything",self.box)

    def test_stale_helper_and_restart(self):
        request=link.submit("launch",[],None,self.box)["request"]
        with patch("desktop_link.time.time",return_value=9999999999):
            self.assertFalse(link.status(self.box)["connected"])
            with self.assertRaises(ValueError):
                link.submit("launch",[],None,self.box)
        host=link.Desktop(self.driver,self.box)
        confirm=Mock(return_value=True)
        host.handle(self.box/(request+".pending"),confirm)
        confirm.assert_not_called()
        self.driver.launch.assert_not_called()

    def test_fast_wsl_clock(self):
        host_time = link.read(self.box/"status.json")["time"]
        with patch("desktop_link.time.time",return_value=host_time+4.1):
            req = link.submit("space",[],None,self.box)
        path = self.box / (req["request"]+".pending")
        self.assertEqual(link.read(path)["expires"],host_time+link.TTL)
        self.assertEqual(req["expires_in"],85)
        with patch("desktop_link.time.time",return_value=host_time+0.1):
            self.host.handle(path,lambda *_:False)
        self.assertEqual(link.result(req["request"],self.box)["state"],"declined")
        self.driver.input.assert_not_called()

    def test_confirmation_timeout(self):
        request=link.submit("launch",[],None,self.box)["request"]
        def late(*args):
            clock.return_value += 100
            return True
        with patch("desktop_link.time.time",return_value=link.read(self.box/"status.json")["time"]+1) as clock:
            self.host.handle(self.box/(request+".pending"),late)
        self.assertEqual(link.result(request,self.box)["state"],"expired")
        self.driver.launch.assert_not_called()

    def test_frame_share(self):
        data=png(1,1,bytes([0,10,0,0]))
        self.driver.capture.side_effect=lambda win,path:path.write_bytes(data)
        f=self.send("capture")["frame"]
        self.assertEqual(link.image(f,self.box),data)
        with patch("desktop_link.time.time",return_value=9999999999), self.assertRaises(ValueError):
            link.image(f,self.box)
        with self.assertRaises(ValueError):
            link.image("0"*32,self.box)

    def test_png(self):
        image=png(2,1,bytes([1,2,3,4,5,6,7,8]))
        self.assertTrue(image.startswith(b"\x89PNG"))
        self.assertEqual(zlib.decompress(image.split(b"IDAT")[1]),bytes([0,3,2,1,7,6,5]))

    @patch("desktop_host.subprocess.Popen")
    def test_running(self,popen):
        driver=Native("Darwin")
        driver.ui=Mock()
        driver.ui.pids.return_value=[42]
        self.assertEqual(driver.launch()["state"],"already_running")
        popen.assert_not_called()

    @patch("desktop_host.installed",return_value=Path("FL Studio.app"))
    @patch("desktop_host.subprocess.Popen")
    def test_launch_and_verify(self,popen,installed):
        driver=Native("Darwin")
        driver.ui=Mock()
        driver.ui.pids.side_effect=[[],[],[13]]
        self.assertEqual(driver.launch()["state"],"process_seen")
        self.assertEqual(popen.call_args.args[0],["/usr/bin/open","-a","FL Studio.app"])

    @patch("desktop_host.installed",return_value=Path("FL64.exe"))
    @patch("desktop_host.subprocess.Popen")
    def test_windows_launch_cooldown(self,popen,installed):
        driver=Native("Darwin")
        driver.system="Windows"
        driver.ui=Mock()
        driver.ui.pids.return_value=[]
        popen.return_value.poll.return_value=None
        self.assertEqual(driver.launch()["state"],"launch_unverified")
        self.assertEqual(driver.launch()["state"],"launch_pending")
        popen.assert_called_once()
        self.assertEqual(popen.call_args.args[0],["FL64.exe"])

    def test_mcp_gate(self):
        for enabled in [False,True]:
            s=create_server(self.box,desktop=enabled)
            with patch("desktop_link.submit",return_value={"state":"waiting_for_local_approval"}) as queue:
                coro=once(s,"fl_desktop_request",json.dumps({"action":"playlist"}))
                if enabled:
                    self.assertEqual(asyncio.run(coro)["state"],"waiting_for_local_approval")
                    queue.assert_called_once_with("playlist",[],None)
                else:
                    with self.assertRaisesRegex(Exception,"disabled"):
                        asyncio.run(coro)
                    queue.assert_not_called()

    @unittest.skipUnless(sys.platform in ("win32","darwin"),"native GUI OS required")
    def test_native_process_probe(self):
        from desktop_host import SYSTEM
        driver=Native(SYSTEM)
        self.assertIsInstance(driver.running(),bool)
