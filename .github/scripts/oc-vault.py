"""Move legacy native session JSON into authenticated, independently verified shards."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
# Native IDs can contain hyphens. Exclude the encrypted upload suffix explicitly.
LEGACY = re.compile(r"opencode-native-session-([1-9]\d*)-(?!.*-sealed-\d+$)(ses_[\w-]+)")
SHARDS = 8


def gh(*args):
    return subprocess.check_output(["gh", "api", *args], timeout=180)


def artifacts(repo):
    pages = json.loads(gh("--paginate", "--slurp", f"/repos/{repo}/actions/artifacts?per_page=100"))
    return [a for page in pages for a in page["artifacts"] if not a["expired"]]


def download(repo, artifact_id, path):
    # GitHub can return 404 briefly after a successful artifact upload.
    for delay in (0, 3, 10, 30, 60):
        time.sleep(delay)
        try:
            with path.open("wb") as out:
                subprocess.run(["gh", "api", f"/repos/{repo}/actions/artifacts/{int(artifact_id)}/zip"],
                               stdout=out, timeout=300, check=True)
            if zipfile.is_zipfile(path):
                return
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
            pass
    raise OSError(f"Cannot download a complete ZIP for artifact {artifact_id}")


def entry(run, sid):
    return f"r{int(run)}-{sid}.ocenc"


def lookup(repo, run, sid, dest):
    # Original run IDs remain stable even if a migration is resumed in another run.
    prefix = f"oc-vault-v1-{int(run) % SHARDS}-"
    for a in artifacts(repo):
        if not a["name"].startswith(prefix):
            continue
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / "vault.zip"
            download(repo, a["id"], archive)
            with zipfile.ZipFile(archive) as z:
                name = entry(run, sid)
                if name in z.namelist():
                    dest.write_bytes(z.read(name))
                    return
    raise FileNotFoundError("No migrated session in retained recovery archives")


def crypto(action, item, source, dest=None):
    args = ["node", str(BASE / "oc-archive.mjs"), action, str(source)]
    if dest:
        args.append(str(dest))
    env = dict(os.environ, OC_NATIVE_SESSION_ID=item["sid"], TARGET_NUMBER=item["target"],
               OC_NATIVE_SESSION_RUN_ID=str(item["run"]))
    subprocess.run(args, check=True, env=env, timeout=240)


def stage(repo, shard, root):
    vault = root / "encrypted"
    vault.mkdir(mode=0o700)
    manifest = []
    failures = []
    for a in artifacts(repo):
        match = LEGACY.fullmatch(a["name"])
        run = a.get("workflow_run") or {}
        if not match or run.get("head_branch") != "main" or run["id"] % SHARDS != shard:
            continue
        item = dict(target=match[1], sid=match[2], run=run["id"], id=a["id"])
        try:
            with tempfile.TemporaryDirectory(dir=root) as td:
                td = Path(td)
                download(repo, item["id"], td / "source.zip")
                with zipfile.ZipFile(td / "source.zip") as z:
                    names = [n for n in z.namelist() if not n.endswith("/")]
                    if len(names) != 1 or not names[0].endswith(".json"):
                        raise ValueError("unexpected archive layout")
                    raw = z.read(names[0])
                item["digest"] = hashlib.sha256(raw).hexdigest()
                (td / "original").write_bytes(raw)
                crypto("seal", item, td / "original", vault / entry(item["run"], item["sid"]))
                manifest.append(item)
        except Exception as error:
            print(f"::warning::Retained artifact {a['id']} ({type(error).__name__})")
            failures.append(a["id"])
    (root / "manifest").write_text(json.dumps(manifest))
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print(f"count={len(manifest)}", file=output)
        print(f"retained={len(failures)}", file=output)
    print(f"Prepared {len(manifest)} sessions, retained {len(failures)}")


def verify_and_remove(repo, root, replacement):
    manifest = json.loads((root / "manifest").read_text())
    # Verify the *downloaded* artifact, not the runner's staged files.
    download(repo, replacement, root / "verification.zip")
    with zipfile.ZipFile(root / "verification.zip") as z:
        for item in manifest:
            with tempfile.TemporaryDirectory(dir=root) as td:
                td = Path(td)
                (td / "cipher").write_bytes(z.read(entry(item["run"], item["sid"])))
                os.environ["OC_RESTORE_KEYS"] = str(td / "key")
                crypto("prepare", item, td / "key")
                crypto("open", item, td / "cipher", td / "verified")
                if hashlib.sha256((td / "verified").read_bytes()).hexdigest() != item["digest"]:
                    raise ValueError("Recovery verification failed. Keeping all originals.")
    print(f"Verified recovery for all {len(manifest)} sessions in artifact {replacement}", flush=True)
    for item in manifest:
        gh("--method", "DELETE", f"/repos/{repo}/actions/artifacts/{int(item['id'])}")
        print(f"Replaced legacy export {item['id']} from run {item['run']}", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    repository = os.environ["GITHUB_REPOSITORY"]
    workspace = Path(os.environ["RUNNER_TEMP"])
    if sys.argv[1] == "lookup":
        lookup(repository, os.environ["OC_NATIVE_SESSION_RUN_ID"], os.environ["OC_NATIVE_SESSION_ID"], Path(sys.argv[2]))
    elif sys.argv[1] == "stage":
        stage(repository, int(sys.argv[2]), workspace)
    elif sys.argv[1] == "verify":
        verify_and_remove(repository, workspace, int(sys.argv[2]))
