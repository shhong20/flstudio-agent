import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fl_chat import create_server, once
from piano_script import scripts_folder


class PianoScriptTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.server = create_server(self.root)

    async def test_preview_guards_and_timing(self):
        result = await once(self.server, "fl_piano_script", "{}")
        self.assertFalse(result["installed"] or result["live_change"])
        self.assertEqual(result["notes"], 18)
        notes, warnings, defaults = [], [], {}
        score = SimpleNamespace(noteCount=0, tsnum=4, tsden=4, PPQ=96, addNote=notes.append)
        form = SimpleNamespace(addInputCheckbox=defaults.__setitem__, getInputValue=defaults.get)
        api = SimpleNamespace(Note=SimpleNamespace, score=score, ScriptDialog=lambda *_: form,
                              Utils=SimpleNamespace(ShowMessage=warnings.append))
        ns = {}
        with patch.dict(sys.modules, flpianoroll=api):
            exec(Path(result["script"]).read_bytes(), ns)
        self.assertIs(ns["createDialog"](), form)
        ns["apply"](form)
        self.assertFalse(notes)
        defaults["Preview notes"] = True
        for score.noteCount, score.tsnum, score.tsden in [(1,4,4),(0,3,4),(0,4,8)]:
            ns["apply"](form)
        self.assertEqual(len(warnings), 3)
        self.assertFalse(notes)
        score.tsden = 4
        ns["apply"](form)
        score.noteCount = len(notes)
        ns["apply"](form)
        self.assertEqual([n.time for n in notes], [0]*5 + [384]*4 + [768]*4 + [1152]*5)
        self.assertEqual([n.number for n in notes if n.velocity == .77], [41,37,44,39])
        self.assertTrue(all(n.length == 361 for n in notes))

    async def test_install_exclusive(self):
        server = create_server(self.root, install_piano=True)
        with patch("piano_script.scripts_folder", return_value=self.root):
            result = await once(server, "fl_piano_script", "{}")
            file = self.root / "FL Chat.pyscript"
            self.assertEqual(result["script"], str(file))
            file.write_bytes(b"existing")
            with self.assertRaises(Exception):
                await once(server, "fl_piano_script", "{}")
            self.assertEqual(file.read_bytes(), b"existing")

    async def test_revision(self):
        draft = await once(self.server, "fl_compose", '{"changes":{"bars":4}}')
        rev = draft["revision"]
        result = await once(self.server, "fl_piano_script", '{"revision":"%s","part":"bass"}' % rev)
        self.assertIn("bass " + rev[:12], result["script"])
        self.assertGreater(result["notes"], 0)
        tool = next(t for t in await self.server.list_tools() if t.name == "fl_piano_script")
        self.assertEqual(set(tool.inputSchema["properties"]), {"revision", "part"})
        for raw in ['{"revision":"../bad"}', '{"part":"bass"}']:
            with self.assertRaises(Exception):
                await once(self.server, "fl_piano_script", raw)

    def test_no_implicit_linux_install(self):
        with patch("piano_script.platform.system", return_value="Linux"):
            with self.assertRaises(ValueError):
                scripts_folder(self.root)
