"""A thread's remote journal is authoritative for native sessions and deliveries.

Write immutable draft assets first, verify GitHub's digest, then commit the small
index. A killed worker cannot move the pointer to a local or incomplete file.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

BASE = Path(__file__).resolve().parent
E = os.environ
BRANCH = "oc/ledger"
NATIVE = re.compile(r"opencode-native-session-([1-9]\d*)-(ses_[\w-]+?)(?:-sealed-(\d+))?")
ENTRY = re.compile(r"r(\d+)-(ses_[\w-]+)\.ocenc")


def gh(*args):
    return subprocess.check_output(["gh", "api", *args], timeout=120)


def api(path):
    return "/repos/" + E["GITHUB_REPOSITORY"] + "/" + path


def pages(path):
    return json.loads(gh("--paginate", "--slurp", api(path + "?per_page=100")))


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def crypto(mode, item, *files, root=None):
    env = dict(E, TARGET_NUMBER=str(item["issue"]), OC_NATIVE_SESSION_ID=item.get("sid", ""),
               OC_NATIVE_SESSION_RUN_ID=str(item["run"]))
    if root:
        env["OC_SESSION_KEY"] = root
    return subprocess.check_output(["node", "--max-old-space-size=6144", str(BASE / "oc-archive.mjs"),
                                    mode, *map(str, files)], env=env, timeout=300).decode().strip()


def download(path, dest, expected=None):
    for delay in (0, 2, 6):
        time.sleep(delay)
        try:
            with dest.open("wb") as stream:
                # The Actions ZIP endpoint requires JSON negotiation for its
                # redirect. Release assets need octet-stream for the bytes.
                accept = ["-H", "Accept: application/octet-stream"] if path.startswith("releases/assets/") else []
                subprocess.run(["gh", "api", *accept, api(path)],
                               stdout=stream, check=True, timeout=300)
            if expected and digest(dest) != expected:
                raise ValueError("Remote SHA-256 mismatch")
            return
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError, ValueError):
            if delay == 6:
                raise


def fetch_asset(record, dest):
    download("releases/assets/" + str(int(record["asset_id"])), dest, record["sha256"])


class Ledger:
    """A data-only orphan branch. Never check out a remote tree or force-push."""
    def __init__(self, folder):
        self.folder = folder
        self.folder.mkdir(parents=True, exist_ok=True)
        self.git("init", "-q")
        self.url = "https://github.com/" + E["GITHUB_REPOSITORY"] + ".git"
        self.refresh()

    def git(self, *args, data=None):
        return subprocess.check_output(["git", "-c", "user.name=github-actions[bot]", "-c",
            "user.email=41898282+github-actions[bot]@users.noreply.github.com", *args],
            cwd=self.folder, input=data, timeout=90).decode().strip()

    def refresh(self):
        if self.git("ls-remote", "--heads", self.url, "refs/heads/" + BRANCH):
            self.git("fetch", "-q", "--depth=1", "--no-tags", self.url, "refs/heads/" + BRANCH)
            self.head = self.git("rev-parse", "FETCH_HEAD")
            self.git("read-tree", self.head)
        else:
            self.head = ""
            self.git("read-tree", "--empty")

    def read(self, path):
        if self.git("ls-files", "--", path):
            return json.loads(self.git("show", ":" + path))
        return {}

    def files(self, prefix):
        return self.git("ls-files", "--", prefix).splitlines()

    def update(self, records):
        # Rebase disjoint writes. A concurrent rotation, restore or newer
        # checkpoint for the SAME path must never be silently overwritten.
        initial = {path:self.read(path) for path in records}
        for i in range(5):
            if i:
                self.refresh()
                for path, value in records.items():
                    if self.read(path) not in (initial[path], value):
                        raise RuntimeError("Recovery entry advanced during publication")
            for path, value in records.items():
                if not re.fullmatch(r"(threads|lessons|tasks)/[a-zA-Z0-9_./-]+\.json", path) or ".." in path:
                    raise ValueError("Invalid journal path")
                blob = self.git("hash-object", "-w", "--stdin", data=(json.dumps(value, sort_keys=True,
                                ensure_ascii=False, indent=2) + "\n").encode())
                self.git("update-index", "--add", "--cacheinfo", "100644", blob, path)
            tree = self.git("write-tree")
            if self.head and tree == self.git("rev-parse", self.head + "^{tree}"):
                return
            parent = ["-p", self.head] if self.head else []
            commit = self.git("commit-tree", tree, *parent, "-m", "Index verified OpenCode recovery and task records")
            try:
                self.git("push", "-q", self.url, commit + ":refs/heads/" + BRANCH)
                self.head = commit
                return
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                if i == 4:
                    raise
                time.sleep(i + 1)


class Store:
    def __init__(self, tmp):
        self.tmp = tmp
        self.ledger = Ledger(tmp / "oc-index")
        self.release = None

    def container(self):
        if not self.release:
            for page in pages("releases"):
                for r in page:
                    if (r["draft"] and r["tag_name"].startswith("oc-recovery-v2-")
                            and len(r["assets"]) < 850):
                        self.release = r
                        return r
            tag = "oc-recovery-v2-" + str(time.time_ns())
            self.release = json.loads(gh("-X", "POST", api("releases"), "-f", "tag_name="+tag,
                "-F", "draft=true", "-f", "name=OpenCode recovery · keep draft",
                "-f", "body=Recovery store for oc/ledger. Keep this release unpublished."))
        return self.release

    def upload(self, file, suffix):
        sha = digest(file)
        release = self.container()
        rid = int(release["id"])
        if not release["draft"]:
            raise ValueError("Expected unpublished storage")
        name = f"oc-{time.time_ns()}-{sha[:16]}.{suffix}"
        url = f"https://uploads.github.com{api('releases')}/{rid}/assets?name={name}"
        # Never put the bearer token on the command line or forward it on redirect.
        reply = subprocess.check_output(["curl", "-fsS", "--connect-timeout", "10", "--max-time", "420",
            "-H", "@-", "-H", "Content-Type: application/octet-stream", "--data-binary", "@"+str(file), url],
            input=("Authorization: Bearer " + E["GH_TOKEN"] + "\n").encode())
        obj = json.loads(reply)
        if obj["state"] != "uploaded" or obj["size"] != file.stat().st_size or obj.get("digest") != "sha256:"+sha:
            raise ValueError("Upload not verified")
        release["assets"].append(obj)
        if len(release["assets"]) >= 850:
            self.release = None
        return dict(release_id=rid, asset_id=obj["id"], sha256=sha, bytes=obj["size"],
                    saved=obj["created_at"], expires_at=None, retention="draft-release")

    def seal(self, item, plain, folder, root=None, verify=False):
        sealed = folder / "new.ocs"
        crypto("seal", item, plain, sealed, root=root)
        with sealed.open("rb") as stream:
            key_id = stream.read(28)[4:].decode()
        record = dict(item, **self.upload(sealed, "ocs"), key_id=key_id)
        if verify:
            fetch_asset(record, folder / "readback")
            crypto("open", item, folder / "readback", folder / "verified", root=root)
            if digest(plain) != digest(folder / "verified"):
                raise ValueError("Native export differs after download")
        return record

    def snapshot(self, source, phase):
        issue, run, attempt = int(E["TARGET_NUMBER"]), int(E["GITHUB_RUN_ID"]), int(E["GITHUB_RUN_ATTEMPT"])
        sid = E["OC_NATIVE_SESSION_ID"]
        if not re.fullmatch(r"ses_[\w-]+", sid):
            raise ValueError("Invalid session")
        item = dict(issue=issue, run=run, attempt=attempt, sid=sid, phase=phase, trigger=E["OC_TRIGGER_ID"])
        pointer = f"threads/{issue}/latest.json"
        previous = self.ledger.read(pointer)
        if previous and (previous["run"], previous.get("attempt", 0)) == (run, attempt) and previous["phase"] == "final":
            raise ValueError("Already finalized")
        with tempfile.TemporaryDirectory(dir=self.tmp) as td:
            record = self.seal(item, source, Path(td))
        path = f"threads/{issue}/{run}-{attempt}-{record['asset_id']}.json"
        self.ledger.update({path:record, pointer:record})
        print(f"Durable native {phase} · asset {record['asset_id']} · key {record['key_id']}", flush=True)
        if phase == "heartbeat":
            generated = self.tmp / "oc-generated"
            if generated.is_dir() and any(generated.iterdir()):
                with tempfile.TemporaryDirectory(dir=self.tmp) as tmp:
                    stage = Path(tmp) / "stage"
                    subprocess.run(["node", str(BASE / "oc-deliverables.mjs"), str(stage)], check=True)
                    self.delivery(stage)
        if phase == "final":
            with open(E["GITHUB_OUTPUT"], "a") as out:
                print("verified=true", file=out)
                print("asset=" + str(record["asset_id"]), file=out)

    def prepare(self):
        issue = int(E["TARGET_NUMBER"])
        scoped = self.tmp / "oc-run-key"
        crypto("prepare", dict(issue=issue, run=E["GITHUB_RUN_ID"]), scoped)
        state = json.loads(Path(E["OC_SESSION_STATE_FILE"]).read_text())
        item = self.ledger.read(f"threads/{issue}/latest.json")
        if not item and state.get("native_session_id"):
            run = int(state["native_session_run_id"])
            sid = state["native_session_id"]
            if not re.fullmatch(r"ses_[\w-]+", sid):
                raise ValueError("Invalid saved ID")
            item = self.ledger.read(f"threads/{issue}/legacy-{run}-{sid}.json")
            if not item:
                raise FileNotFoundError("Saved session missing from ledger. Run recovery migration before retrying.")
        if not item:
            # Pre-bot threads can have history even without a state comment.
            legacy = [self.ledger.read(path) for path in self.ledger.files(f"threads/{issue}/")
                      if "/legacy-" in path]
            item = max(legacy, key=lambda x: (x["run"], x["attempt"]), default=None)
        with open(E["GITHUB_ENV"], "a") as out:
            print("OC_RUN_KEY="+str(scoped), file=out)
            if item:
                if item["issue"] != issue:
                    raise ValueError("Thread mismatch")
                fetch_asset(item, self.tmp / "previous.ocs")
                restored = self.tmp / "previous.json"
                crypto("open", item, self.tmp / "previous.ocs", restored)
                if item["phase"] == "legacy":
                    upgraded = self.tmp / "compatible.json"
                    report = crypto("upgrade", item, restored, upgraded)
                    if report:
                        print(report)
                        print("OC_LEGACY_EXPORT_FILE="+str(restored), file=out)
                        restored = upgraded
                print("OC_NATIVE_SESSION_ID=" + item["sid"], file=out)
                print("OC_NATIVE_SESSION_RUN_ID=" + str(item["run"]), file=out)
                print("OC_NATIVE_SESSION_EXPORT_FILE="+str(restored), file=out)
                print(f"Verified native {item['phase']} from {item['run']} · key {item['key_id']}")
            knowledge = self.tmp / "oc-knowledge"
            for prefix in ("lessons", "tasks"):
                (knowledge / prefix).mkdir(parents=True, exist_ok=True)
                paths = self.ledger.files(prefix)
                if paths:
                    # One Git process per group instead of one per prior turn.
                    self.ledger.git("checkout-index", "--prefix="+str(knowledge)+"/", "--",
                                    *[p for p in paths if re.fullmatch(r"(lessons|tasks)/[0-9-]+(?:-live)?[.]json",p)])
            (knowledge / "runs.json").write_text(json.dumps(self.run_index(), sort_keys=True))
            print("OC_KNOWLEDGE_DIR="+str(knowledge), file=out)
            print("OC_LESSON_FILE="+str(self.tmp / "oc-lesson.json"), file=out)

    def run_index(self):
        # Include migrated history and failed runs with a task but no snapshot.
        runs = {}
        for prefix, pattern in [
            ("threads", r"threads/(\d+)/(?:legacy-)?(\d+)-.*\.json"),
            ("tasks", r"tasks/(\d+)-(\d+)-.*\.json"),
        ]:
            for name in self.ledger.files(prefix):
                match = re.fullmatch(pattern, name)
                if match:
                    runs.setdefault(match[1], set()).add(int(match[2]))
        return {issue:sorted(ids) for issue, ids in runs.items()}

    def retrieve(self, run, attempt, dest):
        # Join only the indexed parts, in manifest order. Never auto-extract a
        # ZIP, execute its contents, or overwrite an existing owner file.
        issue = int(E["TARGET_NUMBER"])
        entry = self.ledger.read(f"tasks/{issue}-{run}-{attempt}.json")
        if not entry.get("deliveries"):
            entry = self.ledger.read(f"tasks/{issue}-{run}-{attempt}-live.json")
        if not entry.get("deliveries"):
            raise FileNotFoundError("No durable delivery in this thread for the selected run and attempt")
        with tempfile.TemporaryDirectory(dir=dest.parent) as td:
            part = Path(td) / "part"
            archive = Path(td) / "delivery"
            with archive.open("wb") as stream:
                for record in entry["deliveries"]:
                    fetch_asset(record, part)
                    with part.open("rb") as src:
                        shutil.copyfileobj(src, stream)
            if not zipfile.is_zipfile(archive):
                raise ValueError("Invalid delivery ZIP")
            os.link(archive, dest)
        print(f"Verified delivery saved to {dest}")

    def delivery(self, stage=None):
        issue, run = int(E["TARGET_NUMBER"]), int(E["GITHUB_RUN_ID"])
        attempt = int(E["GITHUB_RUN_ATTEMPT"])
        srcdir = stage or self.tmp / "oc-public"
        record = json.loads((srcdir / "run.json").read_text())
        base = f"tasks/{issue}-{run}-{attempt}"
        if stage:
            if not record["deliverables"]:
                return
            record["agent_outcome"] = "working"
            record["termination"] = None
        previous = self.ledger.read(base+"-live.json")
        record["trigger"] = E["OC_TRIGGER_ID"]
        record["deliveries"] = []
        if record.get("delivery_digest") and record["delivery_digest"] == previous.get("delivery_digest"):
            if stage:
                return
            record["deliveries"] = previous["deliveries"]
        elif record["deliverables"]:
            root = srcdir / "deliverables"
            with tempfile.TemporaryDirectory(dir=self.tmp) as td:
                # Split the ZIP stream below GitHub's per-asset cap.
                archive = Path(shutil.make_archive(td+"/files", "zip", root))
                with archive.open("rb") as src:
                    while src.tell() < archive.stat().st_size:
                        part = Path(td) / "part"
                        with part.open("wb") as dst:
                            for _ in range(1800):
                                data = src.read(1024*1024)
                                if not data:
                                    break
                                dst.write(data)
                        record["deliveries"].append(self.upload(part, "zip"))
        records = {base+("-live.json" if stage else ".json"):record}
        lesson = self.tmp / "oc-lesson.json"
        if not stage and lesson.exists() and record["agent_outcome"] == "success":
            try:
                if lesson.is_symlink() or not lesson.is_file() or lesson.stat().st_nlink != 1:
                    raise ValueError()
                records[f"lessons/{issue}-{run}-{attempt}.json"] = validate_lesson(json.loads(lesson.read_text()))
            except (OSError, ValueError):
                print("::warning::Skipped invalid project lesson")
        self.ledger.update(records)
        print("Verified task journal and", len(record["deliveries"]), "durable delivery parts")

    def rotate(self):
        root = E["OC_NEXT_SESSION_KEY"]
        target = crypto("id", dict(issue=1, run=1), root=root)
        for path in self.ledger.files("threads"):
            if path.endswith("/latest.json"):
                continue
            old = self.ledger.read(path)
            if old["key_id"] == target:
                continue
            with tempfile.TemporaryDirectory(dir=self.tmp) as td:
                td = Path(td)
                fetch_asset(old, td / "cipher")
                crypto("open", old, td / "cipher", td / "plain")
                item = {k:old[k] for k in ("issue","sid","run","phase","attempt","trigger","source") if k in old}
                updated = self.seal(item, td / "plain", td, root=root, verify=True)
                pointer = f"threads/{old['issue']}/latest.json"
                changes = {path:updated}
                if self.ledger.read(pointer).get("asset_id") == old["asset_id"]:
                    changes[pointer] = updated
                self.ledger.update(changes)
        self.ledger.refresh()
        if any(self.ledger.read(p)["key_id"] != target for p in self.ledger.files("threads")):
            raise RuntimeError("Rotation incomplete. Retain both keys and run again.")
        print("Verified rotation to", target)


def validate_lesson(note):
    if not isinstance(note, dict) or set(note) != {"project", "lesson", "evidence", "tags"}:
        raise ValueError()
    if not isinstance(note["tags"], list) or not all(isinstance(s,str) and s.strip() for s in
            [note["project"], note["lesson"], note["evidence"], *note["tags"]]):
        raise ValueError()
    if re.search(r"(?i)PRIVATE KEY|Bearer\s|gh[pousr]_|github_pat_|nvapi-|sk-[\w-]{15}|comp_[\w-]{15}|AIza[\w-]{15}|"
                 r"opencode_[\w-]{20}|https?://[^/\s]+@|[?&](token|key|signature|sig)=|<!--|\{(env|file):", json.dumps(note)):
        raise ValueError()
    return note


def legacy_map():
    # V1 shard entry names omitted the issue. This map comes from the verified
    # original artifact inventory. No plaintext or session content is in Git.
    return json.loads((BASE.parents[1] / "docs/oc-runs/v1-threads.json").read_text())


def migrate(store, replace=False):
    known = legacy_map()
    artifacts = [a for page in pages("actions/artifacts") for a in page["artifacts"] if not a["expired"]]
    failures = []
    # Newer shards first. Duplicate uploads have the same run/session names.
    for a in artifacts:
        native = NATIVE.fullmatch(a["name"])
        if not native and not a["name"].startswith("oc-vault-v1-"):
            continue
        try:
            with tempfile.TemporaryDirectory(dir=store.tmp) as folder:
                archive = Path(folder) / "source.zip"
                download(f"actions/artifacts/{int(a['id'])}/zip", archive)
                with zipfile.ZipFile(archive) as z:
                    names = [n for n in z.namelist() if not n.endswith("/")]
                    if not names or (native and len(names) != 1):
                        raise ValueError("Unexpected archive layout")
                    for name in names:
                        if native:
                            issue, sid, attempt = native.groups()
                            run = int(a["workflow_run"]["id"])
                        else:
                            run, sid = ENTRY.fullmatch(name).groups()
                            issue, run, attempt = known[run], int(run), "1"
                        path = f"threads/{int(issue)}/legacy-{run}-{sid}.json"
                        old = store.ledger.read(path)
                        if old and (not native or (old.get("source") == a["id"] and attempt)):
                            continue
                        item = dict(issue=int(issue), run=run, sid=sid, phase="legacy",
                                    attempt=int(attempt or 1), source=a["id"], source_expires=a["expires_at"])
                        with tempfile.TemporaryDirectory(dir=folder) as sub:
                            td = Path(sub)
                            plain = td / "plain"
                            if not attempt:
                                plain.write_bytes(z.read(name))
                            else:
                                (td / "old").write_bytes(z.read(name))
                                crypto("open", item, td / "old", plain)
                            if old:
                                if old["attempt"] > item["attempt"]:
                                    continue
                            record = store.seal(item, plain, td, verify=True)
                            store.ledger.update({path:record})
                            print(f"Verified session from run {run} · issue {issue} · key {record['key_id']}", flush=True)
                        if native and not attempt and replace:
                            gh("-X", "DELETE", api(f"actions/artifacts/{int(a['id'])}"))
        except Exception as error:
            print(f"::error::Retained source {a['id']} ({type(error).__name__})", flush=True)
            failures.append(a["id"])
    indexed = [store.ledger.read(path) for path in store.ledger.files("threads") if "/legacy-" in path]
    missing = set(map(int, known)) - {item["run"] for item in indexed}
    print(f"Indexed {len(indexed)} legacy exports, {len(missing)} missing, {len(failures)} failures")
    if missing or failures:
        raise RuntimeError("Incomplete migration")


def read_point(store, issue, run):
    # Explicit owner-selected rollback. Verify before moving the pointer. Restore
    # the native conversation only. Never move a work branch.
    prefix = f"threads/{issue}/"
    hits = [store.ledger.read(path) for path in store.ledger.files(prefix)
            if not path.endswith("/latest.json") and store.ledger.read(path)["run"] == run]
    if not hits:
        raise FileNotFoundError("No verified session for this issue and run")
    item = max(hits, key=lambda i: (i["attempt"], i["phase"] == "final", i["saved"]))
    fetch_asset(item, store.tmp / "check.ocs")
    crypto("open", item, store.tmp / "check.ocs", store.tmp / "check.json")
    return item


def find_comments(issue, query):
    """Search entire comment bodies while returning compact, citable matches."""
    rows = [comment for page in pages(f"issues/{issue}/comments") for comment in page]
    pattern = re.compile(re.escape(query), re.I)
    hits = []
    for comment in rows:
        body = comment.get("body") or ""
        match = pattern.search(body)
        if match:
            hits.append(dict(id=comment["id"], url=comment["html_url"],
                             excerpt=body[max(0,match.start()-90):match.end()+210]))
    return dict(scanned=len(rows), matches=hits)


def collect_logs(tmp, issue, index):
    # One file per run (latest attempt). Never print raw logs to Actions.
    ids = set(index.get(str(issue), []))
    for page in pages(f"issues/{issue}/comments"):
        for comment in page:
            if (comment.get("user") or {}).get("login") != "github-actions[bot]":
                continue
            marker = re.match(r"<!-- oc-controller-result:run-(\d+)(?: attempt-\d+)? -->", comment.get("body") or "")
            if marker:
                ids.add(int(marker[1]))
    folder = Path(tempfile.mkdtemp(prefix=f"oc-logs-{issue}-", dir=tmp))

    def fetch(run):
        dest = folder / f"{run}.log"
        with dest.open("xb") as stream, (folder / f"{run}.err").open("xb") as err:
            try:
                result = subprocess.run(["gh", "run", "view", str(run), "--repo", E["GITHUB_REPOSITORY"],
                                         "--log"], stdout=stream, stderr=err, timeout=180)
                if result.returncode == 0 and stream.tell():
                    return True
            except subprocess.TimeoutExpired:
                err.write(b"Timed out fetching run logs\n")
        dest.unlink()
        return False

    runs = sorted(ids)
    with ThreadPoolExecutor(max_workers=3) as pool:
        missing = [run for run, ok in zip(runs, pool.map(fetch, runs)) if not ok]
    report = dict(runs=runs, unavailable=missing, downloaded=len(runs)-len(missing))
    (folder / "coverage.json").write_text(json.dumps(report))
    print(f"Downloaded {report['downloaded']}/{len(runs)} linked runs (latest attempts) to {folder}. "
          "Inspect coverage.json and read the relevant log contents before reporting findings.")
    return report


def inspect_calls(messages):
    # Only bounded counters leave the runner. Neither commands, arguments,
    # responses, user text nor model output belong in public diagnostics.
    turns = []
    successful_dirs = set()
    for message in messages:
        if message.get("type") == "user":
            previous_dirs = successful_dirs.copy()
            turns.append(dict(calls=0, errors=0, issue_reads=0, run_metadata=0,
                              shell=0, shell_errors=0, shell_workdir=0, shell_pid_path=0, shell_failed_prior_dir=0,
                              missing_path=0, permission=0, bad_input=0, timeout=0, payment=0,
                              websearch=0, search_provider=0,
                              log_requests=0, profile_reads=0, composio=0, discovery=0, direct_search=0,
                              execute=0, router_call=0, router_listed=0, verifier_fetch=0, verifier_check=0, invalid_archive=0))
        if not turns or message.get("type") != "assistant":
            continue
        stats = turns[-1]
        for part in message.get("content", []):
            if part["type"] != "tool":
                continue
            stats["calls"] += 1
            state = part.get("state", {})
            stats["errors"] += state.get("status") == "error"
            request = part.get("name","") + " " + json.dumps(state.get("input",{}))
            # Emit only fixed counters. Paths and command text can contain secrets.
            if part.get("name") == "shell":
                stats["shell"] += 1
                stats["shell_errors"] += state.get("status") == "error"
                args = state.get("input") or {}
                if isinstance(args, dict):
                    directory = str(args.get("workdir") or args.get("cwd") or "")
                    if directory and state.get("status") == "completed":
                        successful_dirs.add(directory)
                    if state.get("status") == "error" and directory in previous_dirs:
                        stats["shell_failed_prior_dir"] += 1
                    stats["shell_workdir"] += bool(directory)
                    stats["shell_pid_path"] += bool(re.search(r"/opencode-agent-\d+-\d+", directory))
            stats["websearch"] += part.get("name") == "websearch"
            stats["search_provider"] += part.get("name") == "execute" and bool(re.search(
                r"SERPER_|EXA_SEARCH|FIRECRAWL_SEARCH|TAVILY_SEARCH|COMPOSIO_SEARCH_WEB", request, re.I))
            if state.get("status") == "error":
                error = str(state.get("error") or state.get("output") or "")
                stats["missing_path"] += bool(re.search(r"ENOENT|no such file|not found|does not exist|directory", error, re.I))
                stats["permission"] += bool(re.search(r"denied|permission|forbidden|EACCES", error, re.I))
                stats["bad_input"] += bool(re.search(r"invalid|argument|expected|required field|parameter|schema", error, re.I))
                stats["timeout"] += bool(re.search(r"timed? ?out", error, re.I))
                stats["payment"] += bool(re.search(r"\b402\b|payment required", error, re.I))
            stats["issue_reads"] += bool(re.search(r"gh issue (?:view|list)|/issues(?:/|\?)", request))
            stats["run_metadata"] += bool(re.search(r"gh run (?:view|list)|/actions/(?:runs|jobs)", request))
            stats["log_requests"] += bool(re.search(r"--log\b|(?:OC_VAULT|oc-vault\.py)\W+logs\b|/(?:logs|logs\.zip)\b|(?:fetch|download|get)_\w*logs", request, re.I))
            stats["profile_reads"] += bool(re.search(r"OC_MEMORY_FILE|OC_KNOWLEDGE_DIR|memory\.md", request))
            stats["composio"] += "composio" in request.lower()
            stats["execute"] += part.get("name") == "execute"
            stats["direct_search"] += part.get("name") == "search"
            if part.get("name") == "execute":
                stats["discovery"] += "composio" in request.lower() and "search(" in request
                stats["router_call"] += bool(re.search(r"tools\.composio|COMPOSIO_(?:SEARCH|MULTI|REMOTE)",request,re.I))
                stats["router_listed"] += "COMPOSIO_SEARCH_TOOLS" in str(state).upper()
            if re.search(r"ffdec|jpexs|jadx|apktool",request,re.I):
                stats["verifier_check"] += 1
                stats["verifier_fetch"] += bool(re.search(r"curl|wget|install|download|releases|urlretrieve",request,re.I))
            stats["invalid_archive"] += bool(re.search(r"HTML document|not a zip file|end-of-central-directory",str(state.get("output","")),re.I))
    return turns[-5:]


def restore_point(store, issue, run):
    item = read_point(store, issue, run)
    prefix = f"threads/{issue}/"
    compatible = store.tmp / "import.json"
    report = crypto("upgrade", item, store.tmp / "check.json", compatible)
    if report:
        print(report)
    # Confirm the pinned CLI accepts this specific export in a blank database.
    # Do not start a model or give the CLI the maintenance credentials.
    with tempfile.TemporaryDirectory(dir=store.tmp) as empty:
        env = {"HOME":empty, "PATH":E["PATH"], "LANG":"C.UTF-8"}
        def test_cli(*args):
            return subprocess.check_output(["opencode", "--standalone", "session", *args], env=env,
                cwd=empty, stderr=subprocess.DEVNULL, timeout=240)
        test_cli("import", str(compatible), "--directory", empty)
        session = json.loads(test_cli("export", item["sid"]))
        expected = json.loads(compatible.read_text())
        if session["info"]["id"] != item["sid"] or len(session["messages"]) != len(expected["messages"]):
            raise ValueError("Import changed session identity or message count")
        active = 0
        for message in session["messages"]:
            if message["type"] == "compaction" and message.get("status") == "completed":
                active = 0
            active += len(json.dumps(message).encode())
        print(f"Native CLI round trip passed, {len(session['messages'])} messages, active JSON bytes {active}")
    store.ledger.update({prefix+"latest.json":item})
    with open(E["GITHUB_OUTPUT"], "a") as out:
        print("sid="+item["sid"], "asset="+str(item["asset_id"]), sep="\n", file=out)
    print(f"Restored verified history for issue {issue} from run {run}")


if __name__ == "__main__":
    os.umask(0o077)
    action = sys.argv[1]
    tmp = Path(E["RUNNER_TEMP"])
    if action == "comments":
        print(json.dumps(find_comments(int(sys.argv[2]), " ".join(sys.argv[3:])), ensure_ascii=False))
        sys.exit(0)
    if action == "logs":
        issue = int(sys.argv[2])
        index = (json.loads((Path(E["OC_KNOWLEDGE_DIR"]) / "runs.json").read_text())
                 if E.get("OC_KNOWLEDGE_DIR") else Store(tmp).run_index())
        report = collect_logs(tmp, issue, index)
        sys.exit(1 if report["unavailable"] or not report["runs"] else 0)
    store = Store(tmp)
    if action == "prepare":
        store.prepare()
    elif action in ("heartbeat", "final"):
        store.snapshot(Path(sys.argv[2]), action)
    elif action == "delivery":
        store.delivery()
    elif action == "files":
        store.retrieve(int(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4]))
    elif action == "migrate":
        migrate(store, E.get("REPLACE_VERIFIED") == "true")
    elif action == "rotate":
        store.rotate()
    elif action == "inspect":
        read_point(store, int(E["TARGET_NUMBER"]), int(E["SOURCE_RUN"]))
        data = json.loads((store.tmp / "check.json").read_text())
        print("Recent tool request counts, oldest first. Pattern matches do not prove successful reads.")
        for stats in inspect_calls(data["messages"]):
            print("Audit", json.dumps(stats, sort_keys=True))
    elif action == "restore":
        restore_point(store, int(E["TARGET_NUMBER"]), int(E["SOURCE_RUN"]))
    else:
        raise ValueError("Unknown recovery operation")
