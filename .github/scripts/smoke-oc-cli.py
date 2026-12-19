"""Use the real pinned OpenCode binary and a loopback-only synthetic provider."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

requests = []


class Provider(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests.append(body)
        if self.server.fail_gateway:
            self.send_response(504)
            self.end_headers()
            return
        if len(requests) == 1:
            # Withhold headers once to exercise OpenCode's own retry policy.
            time.sleep(1.5)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        answer = "OC-DONE: response " + str({2:1,4:2,6:3}.get(len(requests), 0))
        events = [({"role":"assistant", "content":answer}, None), ({}, "stop")]
        if len(requests) in (3,5):
            # Try the same harmless shell action after a bare greeting and
            # after a greeting followed by an actual instruction.
            call = {"index":0, "id":"call"+str(len(requests)), "type":"function",
                    "function":{"name":"shell","arguments":json.dumps({"command":"touch "+str(self.server.marker)})}}
            events = [({"role":"assistant","tool_calls":[call]},None), ({}, "tool_calls")]
        for delta, reason in events:
            chunk = dict(id="chatcmpl-test", object="chat.completion.chunk", created=int(time.time()),
                         model=body["model"], choices=[dict(index=0, delta=delta, finish_reason=reason)])
            self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


def smoke(tmp, port):
    root = tmp / "controller"
    root.mkdir()
    shutil.copytree(".github/scripts", root / ".github/scripts")
    shutil.copytree(".opencode", root / ".opencode", ignore=shutil.ignore_patterns("node_modules"))
    shutil.copy("opencode.json", root)
    shutil.copy("AGENTS.md", root)
    # Change only this temporary fixture. The real workflow always uses NVIDIA.
    script = root / ".github/scripts/configure-oc-nvidia.mjs"
    original = "https://integrate.api.nvidia.com/v1"
    assert script.read_text().count(original) == 1
    assert "headerTimeout: probe ? 50000 : 315000" in script.read_text()
    script.write_text(script.read_text().replace(original, f"http://127.0.0.1:{port}/v1")
                      .replace("probe ? 50000 : 315000", "800"))
    env = {k: v for k, v in os.environ.items() if k.lower() in
           ("path", "lang", "http_proxy", "https_proxy", "no_proxy", "node_extra_ca_certs", "ssl_cert_file")}
    model = (root / ".github/scripts/nvidia-model").read_text().strip()
    def check_model(body):
        assert body['model'] == model
        assert body.get('reasoning_effort') == ('max' if model == 'moonshotai/kimi-k3.1-pro' else None)
        assert not body.get('chat_template_kwargs', {}).get('enable_thinking') is False

    env.update(HOME=str(tmp / "home"), RUNNER_TEMP=str(tmp), GITHUB_OUTPUT=str(tmp / "outputs"),
               GITHUB_ENV=str(tmp / "env"), GITHUB_REPOSITORY="test/example", GITHUB_RUN_ID="42",
               OC_SESSION_BRANCH="oc/session-42", TARGET_NUMBER="42", OPENCODE_AGENT_TIMEOUT_MINUTES="2",
               MODEL="nvidia/" + model, NVIDIA_API_KEY="temporary-loopback-fixture-only",
               OC_COMMAND_TEXT="Build the fixture package", OC_SESSION_KEY="dedicated-fixture-key-32-bytes-long", OC_RESTORE_KEYS=str(tmp / "keys"))
    (tmp / "home/.opencode").mkdir(parents=True)

    def run(*args):
        subprocess.run(args, cwd=root, env=env, check=True, timeout=280)

    def turn(number):
        run("bash", ".github/scripts/run-opencode-attempt.sh", str(number))
        output = dict(line.split("=", 1) for line in (tmp / "outputs").read_text().splitlines())
        assert output["agent_outcome"] == "success"
        assert (tmp / f"opencode-final-response-{number}.md").read_text().strip() == f"OC-DONE: response {number}"
        return output

    run("git", "init", "-qb", "main")
    run("git", "add", ".")
    run("git", "-c", "user.email=test@example.invalid", "-c", "user.name=Fixture", "commit", "-qm", "base")
    run("git", "checkout", "-qb", "oc/session-42")
    # Simulate an older work branch. Replaying its stale profile would silently
    # override corrections on main.
    (root / ".opencode/memory.md").write_text("Obsolete fixture preferences")
    (root / ".opencode/instructions.md").write_text("Legacy runner instructions")
    run("git", "-c", "user.email=test@example.invalid", "-c", "user.name=Fixture", "commit", "-qam", "old branch")
    run("git", "checkout", "-q", "main")
    (root / ".opencode/memory.md").write_text("# Profile fixture\n\nDistinctive memory on main.\n")
    run("git", "-c", "user.email=test@example.invalid", "-c", "user.name=Fixture", "commit", "-qam", "current profile")
    first = turn(1)
    assert len(requests) == 2 and requests[0]["tools"]
    log = (tmp / "opencode-1-safe.log").read_text()
    assert log.index("Provider retry 2") < log.index("first model event")
    assert requests[0]["messages"] == requests[1]["messages"]
    assert "OC_HANDOFF_FILE" in str(requests[0]["messages"])
    env.update(OC_NATIVE_SESSION_ID=first["native_session_id"], OC_NATIVE_SESSION_RUN_ID="42")
    crypto = ".github/scripts/oc-archive.mjs"
    run("node", crypto, "seal", first["native_session_export_file"], tmp / "session.ocenc")
    run("node", crypto, "prepare", env["OC_RESTORE_KEYS"])
    run("node", crypto, "open", tmp / "session.ocenc", tmp / "recovered.json")
    env.update(XDG_DATA_HOME=str(tmp / "fresh-data"), XDG_STATE_HOME=str(tmp / "fresh-state"),
               OC_NATIVE_SESSION_EXPORT_FILE=str(tmp / "recovered.json"), OC_COMMAND_TEXT="hi",
               OC_PREVIOUS_PHASE="completed", OC_PREVIOUS_STATUS="complete")
    (tmp / "oc-thread-delta.md").write_text("Stale command to resume the old job")
    env["OC_ISSUE_CONTEXT_SEED_FILE"] = str(tmp / "oc-thread-delta.md")
    server.marker = tmp / "action"
    env["OC_REQUEST_FILE"] = str(tmp / "request.txt")
    (tmp / "request.txt").write_text("hi")
    second = turn(2)
    assert not server.marker.exists(), "Stale work ran after greeting"
    assert len(requests) == 4 and "only a greeting" in str(requests[-1]["messages"])
    latest = requests[2]["messages"][-1]
    assert latest["role"] == "user" and latest["content"].strip() == "hi", latest
    assert "Stale command" not in str(requests[-1]["messages"])
    assert requests[-1]["tools"] and "Build the fixture package" not in str(requests[2]["messages"])
    assert "OC-DONE: response 1" not in str(requests[2]["messages"])
    assert "Build the fixture package" in Path(second["native_session_export_file"]).read_text()
    assert "short friendly greeting" in str(requests[2]["messages"])
    (tmp / "request.txt").write_text("Hi, update that package and create a marker")
    env.update(XDG_DATA_HOME=str(tmp / "third-data"), XDG_STATE_HOME=str(tmp / "third-state"),
               OC_NATIVE_SESSION_EXPORT_FILE=second["native_session_export_file"])
    third = turn(3)
    assert third["native_session_id"] == first["native_session_id"] and server.marker.exists()
    assert "OC-DONE: response 2" in str(requests[4]["messages"])
    for request in requests:
        check_model(request)
        messages = request["messages"]
        assert str(messages).count("Distinctive memory on main.") == 1
        assert "Obsolete fixture preferences" not in str(messages)
        assert "Distinctive memory on main." in str([m for m in messages if m["role"] == "system"])
    assert second["native_session_id"] == first["native_session_id"]
    assert len(requests) == 6 and "OC-DONE: response 1" in str(requests[4]["messages"])
    assert "Build the fixture package" in str(requests[4]["messages"])
    assert "The runner work deadline is" in str(requests[4]["messages"])
    run("node", ".github/scripts/oc-deliverables.mjs")
    assert [f.name for f in (tmp / "oc-public").rglob("*")] == ["run.json"]
    print("Fresh CLI worktree, encrypted recovery and second turn: OK")
    # Replay the exact empty 504 seen in the manual NVIDIA probe. Exercise the
    # installed retry hook with the real CLI in both modes, without an API key.
    server.fail_gateway = True
    config = tmp / "nvidia.json"
    for probe, count in [("1",1), ("0",2)]:
        before = len(requests)
        config.write_text("{}")
        env.update(OC_NVIDIA_PROBE=probe, OPENCODE_CONFIG=str(config))
        run("node", str(script), str(config))
        result = subprocess.run(["opencode", "--standalone", "run", "--title", "Test",
                                 "--format", "json", "--model", env["MODEL"], "--agent", "build",
                                 "--thinking", "Gateway fixture"], cwd=root, env=env,
                                capture_output=True, text=True, timeout=60)
        assert result.returncode != 0
        assert len(requests) == before + count
        for body in requests[before:]:
            check_model(body)
        assert any('"type":"error"' in line and '"status":504' in line for line in result.stdout.splitlines())
    print("Single NVIDIA model, one probe attempt and one production retry on 504: OK")


with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as server, tempfile.TemporaryDirectory() as folder:
    server.fail_gateway = False
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        smoke(Path(folder), server.server_port)
    finally:
        server.shutdown()
