"""Real encryption and local Git with an in-memory release transport."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch
import zipfile

spec = importlib.util.spec_from_file_location("vault", Path(__file__).with_name("oc-vault.py"))
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


class Recovery(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = p = Path(tmp.name)
        self.blobs = {}
        self.key = "test-only-material-for-an-archive-123"
        self.plain = p / "session.json"
        self.plain.write_text(json.dumps({"info":{"id":"ses_example"}, "messages":[{"text":"private example"}]}))
        self.item = dict(issue=42, run=101, sid="ses_example")
        subprocess.run(["git","init","--bare","-q",str(p / "remote")], check=True)
        (p / "state").write_text("{}")
        env = dict(GITHUB_REPOSITORY="example/repo", OC_SESSION_KEY=self.key,
                   GITHUB_RUN_ID="101", GITHUB_RUN_ATTEMPT="1", OC_TRIGGER_ID="123", TARGET_NUMBER="42",
                   GITHUB_OUTPUT=str(p / "out"), GITHUB_ENV=str(p / "env"), HOME=str(p),
                   OC_NATIVE_SESSION_ID="ses_example", OC_SESSION_STATE_FILE=str(p / "state"),
                   OC_PREVIOUS_SESSION_KEY="", OC_NEXT_SESSION_KEY="", OC_RUN_KEY="",
                   NVIDIA_API_KEY="dummy-model-credential-not-for-archive-use",
                   GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="url."+str(p / "remote")+".insteadOf",
                   GIT_CONFIG_VALUE_0="https://github.com/example/repo.git")
        self.enterContext(patch.dict(os.environ,env))

        def upload(store, file, suffix):
            i = len(self.blobs)+1
            self.blobs[i] = file.read_bytes()
            return dict(asset_id=i, sha256=v.digest(file), saved="today", expires_at=None)

        def fetch(record, dest):
            dest.write_bytes(self.blobs[record["asset_id"]])
            if v.digest(dest) != record["sha256"]:
                raise ValueError()
        self.enterContext(patch.object(v.Store, "upload", upload))
        self.enterContext(patch.object(v, "fetch_asset", fetch))

    def test_runner_lost_after_heartbeat(self):
        p = self.tmp
        store = v.Store(p)
        store.prepare()
        os.environ.update(OC_RUN_KEY=str(p / "oc-run-key"), OC_SESSION_KEY="")
        store.snapshot(self.plain, "heartbeat")
        self.assertNotIn(b"private example", self.blobs[1])
        os.environ.update(OC_SESSION_KEY=self.key, GITHUB_RUN_ID="102", OC_RUN_KEY="")
        fresh = p / "runner"
        fresh.mkdir()
        other = v.Store(fresh)
        other.prepare()
        self.assertEqual(json.loads((fresh / "oc-knowledge/runs.json").read_text()), {"42":[101]})
        self.assertEqual(self.plain.read_bytes(), (fresh / "previous.json").read_bytes())
        self.assertNotIn("private example", other.ledger.git("show", ":threads/42/latest.json"))
        self.blobs[1] += b"tampered"
        with self.assertRaises(ValueError):
            v.Store(p / "damaged").prepare()

    def test_inspection_is_bounded_and_contains_no_content(self):
        def call(command):
            return dict(type="tool", name="shell", state=dict(status="completed", input={"command":command}))
        history = [{"type":"user","text":"private example"}]*6
        history.append(dict(type="assistant",content=[call("gh run list"),call("gh run view 11 --log"),
            call("gh api /repos/example/repo/actions/runs/50/logs"),call("gh issue view 4 --comments")]))
        stats = v.inspect_calls(history)
        self.assertEqual(len(stats),5)
        self.assertEqual(stats[-1]["calls"],4)
        self.assertEqual(stats[-1]["log_requests"],2)
        self.assertEqual(stats[-1]["issue_reads"],1)
        self.assertNotIn("private",json.dumps(stats))
        self.assertNotIn("example",json.dumps(stats))

    def test_error_categories_are_private(self):
        tools = [dict(type="tool", name=name, state=dict(status="error", input=args, error=error))
                 for name, args, error in [
                     ("shell", {"workdir":"/private/opencode-agent-4812-1"}, "ENOENT /private/file"),
                     ("websearch", {}, "HTTP 402 payment required")]]
        prior = dict(type="tool",name="shell",state=dict(status="completed",input=tools[0]["state"]["input"]))
        _, row = v.inspect_calls([{"type":"user"},dict(type="assistant",content=[prior]),
                                  {"type":"user"},dict(type="assistant",content=tools)])
        self.assertEqual(row["shell_failed_prior_dir"], 1)
        for key in ("shell_errors","shell_pid_path","missing_path","websearch","payment"):
            self.assertEqual(row[key], 1)
        self.assertNotIn("private", json.dumps(row))

    def test_comment_search_reads_every_page(self):
        first = [dict(id=n, html_url=f"https://example.org/#issuecomment-{n}", body="older") for n in range(100)]
        last = dict(id=101, html_url="https://example.org/#issuecomment-101", body="A"*8000+"New build (r2).")
        with patch.object(v, "gh", return_value=json.dumps([first, [last]])) as gh:
            report = v.find_comments(42, "(R2)")
            gh.assert_called_once_with("--paginate", "--slurp", "/repos/example/repo/issues/42/comments?per_page=100")
        self.assertEqual(report["scanned"], 101)
        hit, = report["matches"]
        self.assertEqual(hit["url"], last["html_url"])
        self.assertIn("(r2)", hit["excerpt"])
        self.assertLess(len(hit["excerpt"]), 320)

    def test_log_coverage(self):
        def result(run, extra="", author="github-actions[bot]"):
            return dict(user=dict(login=author), body=f"<!-- oc-controller-result:run-{run}{extra} -->\nDone")

        def fetch(cmd, stdout, **kwargs):
            self.assertEqual(cmd[-1],"--log")
            if cmd[3] != "105":
                stdout.write(b"private fixture\n")
            return subprocess.CompletedProcess(cmd, int(cmd[3] == "104"))

        comments = [[result(101), result(999,author="someone")], [result(102," attempt-2"),result(104),result(105)]]
        with patch.object(v, "pages", return_value=comments), patch.object(v.subprocess, "run", fetch):
            report = v.collect_logs(self.tmp, 42, {"42":[101,103], "43":[500]})
        self.assertEqual(report, dict(runs=[101,102,103,104,105], unavailable=[104,105], downloaded=3))
        folder = next(self.tmp.glob("oc-logs-*"))
        self.assertEqual(sorted(p.stem for p in folder.glob("*.log")), ["101","102","103"])
        self.assertEqual(report, json.loads((folder / "coverage.json").read_text()))

    def test_legacy_user_wrappers(self):
        old = {"info":{"id":"ses_example", "time":{"created":1,"updated":2}, "projectID":"global"},
               "messages":[{"info":{"role":"user","id":"msg_1","time":{"created":1}},
                           "parts":[{"type":"text","text":"You are continuing an existing /oc task thread on this GitHub issue/PR.\n\nCURRENT USER REQUEST (active instruction):\noriginal task\n\nHISTORICAL /OC CONTEXT (evidence):\nwrong task"}]}]}
        self.plain.write_text(json.dumps(old))
        destination = self.tmp / "portable"
        v.crypto("upgrade",self.item,self.plain,destination)
        converted = json.loads(destination.read_text())
        self.assertEqual(converted["info"]["id"], "ses_example")
        self.assertEqual(converted["messages"][0]["text"],"original task")
        self.assertIn("wrong task",self.plain.read_text())

    def test_identity_and_key_rotation(self):
        p = self.tmp
        store = v.Store(p)
        os.environ["OC_SESSION_KEY"] = ""
        with self.assertRaises(subprocess.CalledProcessError):
            v.crypto("seal", self.item, self.plain, p / "bad")
        os.environ["OC_SESSION_KEY"] = self.key
        store.snapshot(self.plain, "final")
        (p / "sealed").write_bytes(self.blobs[1])
        with self.assertRaises(subprocess.CalledProcessError):
            v.crypto("open", dict(self.item,issue=43), p / "sealed", p / "wrong")
        os.environ["OC_NEXT_SESSION_KEY"] = self.key+"-new"
        store.rotate()
        os.environ.update(OC_SESSION_KEY=self.key+"-new", OC_NEXT_SESSION_KEY="")
        store.prepare()
        self.assertEqual(self.plain.read_bytes(), (p / "previous.json").read_bytes())
        self.assertEqual(store.ledger.read("threads/42/latest.json")["asset_id"],2)

    def test_stale_writer_cannot_rewind_thread(self):
        left = v.Store(self.tmp)
        right = v.Store(self.tmp / "other")
        pointer = "threads/42/latest.json"
        left.ledger.update({pointer:{"asset_id":2}})
        with self.assertRaises(RuntimeError):
            right.ledger.update({pointer:{"asset_id":1}})
        self.assertEqual(right.ledger.read(pointer),{"asset_id":2})

    def test_concurrent_threads_and_binary(self):
        left = v.Store(self.tmp)
        right = v.Store(self.tmp / "other")
        left.snapshot(self.plain, "final")
        folder = right.tmp / "oc-public"
        (folder / "deliverables").mkdir(parents=True)
        (folder / "deliverables/output.bin").write_bytes(b"\x00\xff\x80")
        (folder / "run.json").write_text('{"deliverables":1,"agent_outcome":"success"}')
        os.environ.update(TARGET_NUMBER="43")
        right.delivery()
        self.assertTrue(right.ledger.read("threads/42/latest.json"))
        fresh = v.Store(self.tmp / "fresh")
        fresh.prepare()
        self.assertTrue((fresh.tmp / "oc-knowledge/tasks/43-101-1.json").is_file())
        self.assertEqual(right.ledger.read("tasks/43-101-1.json")["deliveries"][0]["asset_id"],2)
        archive = self.tmp / "delivery.zip"
        right.retrieve(101,1,archive)
        with self.assertRaises(FileExistsError):
            right.retrieve(101,1,archive)
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(z.read("output.bin"), b"\x00\xff\x80")

    def test_heartbeat_delivery_survives_runner_loss(self):
        store = v.Store(self.tmp)
        generated = self.tmp / "oc-generated"
        generated.mkdir()
        (generated / "package.bin").write_bytes(b"sample package")
        os.environ["RUNNER_TEMP"] = str(self.tmp)
        store.snapshot(self.plain, "heartbeat")
        fresh = v.Store(self.tmp / "another")
        zip_path = self.tmp / "restored.zip"
        fresh.retrieve(101,1,zip_path)
        with zipfile.ZipFile(zip_path) as z:
            self.assertEqual(z.read("package.bin"), b"sample package")
        subprocess.run(["node", str(v.BASE / "oc-deliverables.mjs")],check=True)
        fresh.tmp = self.tmp
        fresh.delivery()
        self.assertEqual(len(self.blobs),2)

    def test_verified_delete_only(self):
        store = v.Store(self.tmp)
        old = dict(id=1,name="opencode-native-session-42-ses_example",expired=False,
                   expires_at="tomorrow",workflow_run=dict(id=101,head_branch="other"))
        def download(path, dest):
            with zipfile.ZipFile(dest, "w") as z:
                z.write(self.plain, "session.json")
        with patch.object(v,"pages",return_value=[{"artifacts":[old]}]), patch.object(v,"download",download), \
             patch.object(v,"gh") as gh, patch.object(v,"legacy_map",return_value={}):
            with patch.object(v,"fetch_asset",side_effect=ValueError()):
                with self.assertRaises(RuntimeError):
                    v.migrate(store,True)
                gh.assert_not_called()
            v.migrate(store,True)
            gh.assert_called_once_with("-X","DELETE","/repos/example/repo/actions/artifacts/1")

    def test_searchable_knowledge(self):
        good = dict(project="SnapDragon", tags=["CI"], lesson="Confirmed stable deployment", evidence="https://github.com/example/repo")
        self.assertEqual(good, v.validate_lesson(good))
        with self.assertRaises(ValueError):
            v.validate_lesson(dict(good,evidence="https://example.org/?token=test"))


if __name__ == "__main__":
    main()
