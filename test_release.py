from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from rc_install import replace_group

class Release(unittest.TestCase):
    def test_rollback(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            pairs=[(root/f"s{i}",root/f"d{i}") for i in range(3)]
            for src,dst in pairs:
                src.write_text("new")
                dst.write_text("old")
            rename=Path.rename
            def fail(path,dest):
                if path.name.startswith(".stage") and dest.name=="d2":
                    raise PermissionError("in use")
                return rename(path,dest)
            with patch.object(Path,"rename",fail),self.assertRaises(PermissionError):
                replace_group(pairs)
            self.assertEqual([p.read_text() for _,p in pairs],["old"]*3)
            replace_group(pairs)
            self.assertEqual([p.read_text() for _,p in pairs],["new"]*3)
            self.assertEqual(len(list(root.glob("*.bak"))),3)

    def test_redirect(self):
        from agent import ask
        import io
        for provider,key in [("openai","authorization"),("anthropic","x-api-key")]:
            with patch.dict("os.environ",OPENAI_API_KEY="stub",ANTHROPIC_API_KEY="stub"), patch(
                     "urllib.request.urlopen",return_value=io.BytesIO(
                     b'{"choices":[{"message":{"content":"{}"}}],"content":[]}')) as send:
                ask(provider,"model","prompt","instruction")
                req=send.call_args.args[0]
                self.assertNotIn(key,[k.lower() for k in req.headers])
                self.assertIn(key,[k.lower() for k in req.unredirected_hdrs])
