"""Round-trip through the real crypto with a local GitHub artifact store."""
import importlib.util
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch
import zipfile
import subprocess

spec = importlib.util.spec_from_file_location("vault", Path(__file__).with_name("oc-vault.py"))
vault = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vault)


class Recovery(TestCase):
    def test_verified_delete_only(self):
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "GITHUB_REPOSITORY": "example/repo", "GITHUB_OUTPUT": tmp + "/output",
            "OC_SESSION_KEY": "test-only-material-for-an-archive",
            "OC_PREVIOUS_SESSION_KEY": "", "NVIDIA_API_KEY": ""
        }):
            folder = Path(tmp)
            source = json.dumps({"info": {"id": "ses_test"}, "messages": [{"text": "private example"}]}).encode()
            old = dict(id=1, name="opencode-native-session-42-ses_test", workflow_run=dict(id=25, head_branch="main"))
            new = dict(id=2, name="oc-vault-v1-1-35-1")
            current = dict(old, id=3, name="opencode-native-session-42-ses_another-id-sealed-12")
            vault.artifacts = lambda repo: [old, new, current]
            deleted = []
            vault.gh = lambda *args: deleted.append(args)
            def download(repo, artifact, dest):
                with zipfile.ZipFile(dest, "w") as archive:
                    if artifact == 1:
                        archive.writestr("session.json", source)
                    else:
                        archive.writestr("r25-ses_test.ocenc", payload)
            vault.download = download
            vault.stage("example/repo", 1, folder)
            self.assertEqual((folder / "output").read_text().splitlines(), ["count=1", "retained=0"])
            sealed = (folder / "encrypted/r25-ses_test.ocenc").read_bytes()
            self.assertNotIn(b"private example", sealed)
            payload = sealed[:-1] + bytes([sealed[-1] ^ 1])
            with self.assertRaises(subprocess.CalledProcessError):
                vault.verify_and_remove("example/repo", folder, 2)
            self.assertEqual(deleted, [])
            payload = sealed
            vault.verify_and_remove("example/repo", folder, 2)
            self.assertEqual(deleted, [("--method","DELETE","/repos/example/repo/actions/artifacts/1")])
            vault.lookup("example/repo", 25, "ses_test", folder / "restored")
            self.assertEqual((folder / "restored").read_bytes(), sealed)


if __name__ == "__main__":
    main()
