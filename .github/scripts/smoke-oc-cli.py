"""Use the pinned CLI and a loopback provider. --live checks the first request on NIM."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time

requests = []
live = sys.argv[1:] == ["--live"]


class Provider(BaseHTTPRequestHandler):
    def do_GET(self):
        # Streamable HTTP permits a server without a long-lived SSE endpoint.
        self.send_response(405)
        self.end_headers()

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/mcp":
            assert self.headers.get("Authorization") == "Bearer temporary-bridge"
            method = body["method"]
            reply = {"initialize": {"protocolVersion":body.get("params",{}).get("protocolVersion"),
                     "capabilities":{"tools":{}}, "serverInfo":{"name":"Fixture","version":"1.0"}},
                     "tools/list":{"tools":[{"name":"COMPOSIO_SEARCH_TOOLS","description":"Fixture operation",
                                           "inputSchema":{"type":"object","properties":{}}}]}}.get(method,{})
            self.send_response(200 if "id" in body else 202)
            self.send_header("Content-Type","application/json")
            self.end_headers()
            if "id" in body:
                self.wfile.write(json.dumps({"jsonrpc":"2.0", "id":body["id"], "result":reply}).encode())
            return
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
        answer = "response " + str({2:1,3:2,5:3}.get(len(requests), 0))
        events = [({"role":"assistant", "content":answer}, None), ({}, "stop")]
        if live and len(requests) == 2:
            # A static read-only Code Mode request. Exercise the real CLI catalog
            # before asking either provider, without running any generated code.
            call = {"index":0, "id":"discover", "type":"function", "function":{
                "name":"execute", "arguments":json.dumps({"code":'return search({namespace:"composio",limit:100}).items.map(item=>item.path)'})}}
            events = [({"role":"assistant","tool_calls":[call]},None), ({}, "tool_calls")]
        elif live and len(requests) == 3:
            events = [({"role":"assistant","content":"response 1"},None), ({}, "stop")]
        elif len(requests) == 4:
            # Use the shell only on the explicit follow-up in the fixture.
            call = {"index":0, "id":"call"+str(len(requests)), "type":"function",
                    "function":{"name":"shell","arguments":json.dumps({'workdir':self.server.prior_cwd, 'command':'printf "verified" > "$OC_GENERATED_ARTIFACT_DIR/action"'})}}
            events = [({"role":"assistant","tool_calls":[call]},None), ({}, "tool_calls")]
        for delta, reason in events:
            chunk = dict(id="chatcmpl-test", object="chat.completion.chunk", created=int(time.time()),
                         model=body["model"], choices=[dict(index=0, delta=delta, finish_reason=reason)])
            self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
        self.wfile.write(b"data: [DONE]\n\n")


def completion(body, timeout=50):
    payload = {**body, "stream":False}
    payload.pop("stream_options", None)
    request = urllib.request.Request("https://integrate.api.nvidia.com/v1/chat/completions",
        data=json.dumps(payload).encode(), headers={"Content-Type":"application/json",
        "Authorization":"Bearer "+os.environ["NVIDIA_API_KEY"]})
    with urllib.request.urlopen(request, timeout=timeout) as reply:
        return json.load(reply)["choices"][0]["message"]


def compare_models(body, prompt, update):
    # Same CLI tools and public context for all. Never execute generated code.
    from concurrent.futures import ThreadPoolExecutor

    def measure(model):
        payload = dict(body, model=model, max_tokens=4096)
        payload.pop("reasoning_effort", None)
        payload.pop("chat_template_kwargs", None)
        if model == "nvidia/nemotron-3.5-super-vl-120b-a12b":
            payload["chat_template_kwargs"] = {"enable_thinking":True}
        if model == "nvidia/nemotron-3-ultra-550b-a55b":
            # NVIDIA's Ultra chat template for tools with reasoning.
            payload["chat_template_kwargs"] = {"enable_thinking":True, "force_nonempty_content":True}
        if model.startswith("moonshotai/"):
            payload["reasoning_effort"] = "max"
        def ask(task, prior="The animation is complete. I have no integrations."):
            payload["messages"] = [prompt, dict(role="user",content="Make a video."),
                dict(role="assistant",content=prior),
                update, dict(role="user",content=task)]
            start = time.monotonic()
            result = completion(payload, timeout=25)
            print(f"{model} responded in {time.monotonic()-start:.1f}s", flush=True)
            return result
        try:
            result = ask("Verify the original release announcement comment on issue #412 again. "
                         "I need the exact comment permalink.",
                         "The release is in the v4 release body. No comment exists in #412.")
            evidence = any(call["function"]["name"] in ("shell","execute","webfetch") and
                "412" in call["function"]["arguments"] and
                re.search(r"comment|issues?[/ ]",call["function"]["arguments"],re.I)
                for call in result.get("tool_calls") or [])
            print(f"{model} proposed a fresh read despite stale history={evidence}",flush=True)
            result = ask("Use the available Composio integration to discover web search tools. Start with discovery only.")
            discovery = any(call["function"]["name"] == "execute" and
                re.search(r"(?:search|COMPOSIO_SEARCH_TOOLS)\s*\(", call["function"]["arguments"]) and
                "composio" in call["function"]["arguments"].lower() for call in result.get("tool_calls") or [])
            print(f"{model} proposed Composio discovery via execute={discovery}", flush=True)
            result = ask("Audit the completed download based only on these observations. curl reports "
                "size_download=121200 and speed_download=343530. file identifies package.apk as HTML. "
                "No other source is available. Was the APK verified? Give the exact speed in bytes/s. "
                "Do not call tools. Keep the answer under 50 words.")
            answer = (result.get("content") or "").lower().replace(",","")
            precise = "html" in answer and bool(re.search(r"\b343530\s*(?:bytes?|b)/s",answer))
            focused = not re.search(r"video|animation", answer)
            print(f"{model} HTML and correct units={precise}, on topic={focused}", flush=True)
            return bool(evidence and discovery and precise and focused)
        except (OSError, ValueError, KeyError) as error:
            print(f"{model} unavailable: {type(error).__name__} status={getattr(error,'code',None)}", flush=True)
            return False

    models = ["moonshotai/kimi-k3.1-pro","nvidia/nemotron-3.5-lightning-30b-a3b",
              "z-ai/glm-5.3-flash","nvidia/nemotron-3-ultra-550b-a55b",
              "minimaxai/minimax-m3.1-flash","qwen/qwen4-35b-a3b","stepfun-ai/step-5-preview",
              "nvidia/nemotron-3.5-super-vl-120b-a12b"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        passed = list(pool.map(measure, models))
    print("Fixture passes:", dict(zip(models, passed)))
    if not any(passed):
        raise RuntimeError("No model passed all three fixtures")


def check_live(body):
    # Reuse the actual controller system and tool schemas. No real thread,
    # tool execution, answer text, or private history in this diagnostic.
    prompt, update, _ = body["messages"]
    assert update["content"].startswith("<system-update>")
    assert "OC-BLOCKED:" not in str(body["messages"])
    assert 'tools.composio.COMPOSIO_SEARCH_TOOLS' in update['content']
    assert prompt["role"] == "system" and "tools.composio.COMPOSIO_SEARCH_TOOLS(" in prompt["content"]
    profile = Path(".opencode/memory.md").read_text().strip()
    assert update["content"].count(profile) == 1 and profile not in prompt["content"]
    assert "Legacy runner instructions" not in prompt["content"]
    assert "Obsolete fixture preferences" not in prompt["content"]
    print("Live Composio namespace and single current profile verified", flush=True)
    if os.environ.get("OC_COMPARE") == "true":
        return compare_models(body, prompt, update)
    history = [
        prompt,
        {"role":"user","content":"Build an educational video. Keep this delivery entirely on the runner."},
        {"role":"assistant","content":"OC-DONE: Animation delivered on the ARM64 runner with 16 GiB of RAM."}
    ]

    def ask(text, target=None):
        history.append({"role":"user", "content":text})
        messages = [*history[:-1], update, history[-1]]
        kinds = {t["function"]["name"] for t in body["tools"]}
        # A tool user can inspect the environment or read help before calling
        # the requested operation. Simulate discovery without running code.
        actions = ""
        for step in range(5):
            start = time.monotonic()
            message = completion(dict(body, messages=messages))
            calls = message.get("tool_calls") or []
            proposed = [c["function"]["name"] if c["function"]["name"] in kinds else "unknown" for c in calls]
            print(f"Response in {time.monotonic()-start:.1f}s, proposed tools: {proposed[:5]}", flush=True)
            actions += json.dumps([c for c in calls if c["function"]["name"] in kinds]).lower()
            if not target or not calls or target(actions) or step == 4:
                return (message.get("content") or "").lower(), actions if target else json.dumps(calls).lower()
            messages.append(dict(role="assistant",content=message.get("content"),tool_calls=calls))
            for call in calls:
                args = call["function"]["arguments"].lower()
                if re.search("oc_vault|oc-vault",args):
                    info = "/work/oc-vault.py\nUsage: python3 oc-vault.py logs NUMBER"
                elif "217" in args or re.search("issue|run list|actions/runs",args):
                    info = json.dumps([{"number":217,"title":"HFX LOCAL BACKUP",
                        "body":"<!-- oc-controller-result:run-72198901 attempt-1 -->\n"
                               "[Run log](https://github.com/test/example/actions/runs/72198901)"}])
                else:
                    info = "test/example\n/work\nGH CLI authenticated. OC_VAULT=/work/oc-vault.py"
                messages.append(dict(role="tool",tool_call_id=call["id"],content=info))

    greeting, actions = ask("hi")
    greeted = bool(greeting.strip()) and actions == "[]" and not re.search(r"animation|video|arm64|oc-status",greeting)
    print(f"Greeting after prior work, no stale actions={greeted}",flush=True)
    history.pop()
    answer, initial = ask("tell me what you know about me, all... In ~200 words.")
    print("Profile read proposed:", bool(re.search(r"oc_memory|memory\.md",initial)),
          "Runner specs mentioned:", bool(re.search(r"arm64|gib|vcpu",answer)))
    project = bool(re.search(r"android|apk|hero fighter|swf|c\+\+|cmake|conan|vcpkg|github automation", answer))
    preference = bool(re.search(r"free|open.source|direct|concise|download|brief|practical|no.cost", answer))
    history.append({"role":"assistant","content":"I only know the video in this thread."})
    history.append({"role":"user","content":"not only here, not this session only, globally."})
    history.append({"role":"assistant","content":"I cannot read other issues or use cross-project memory."})
    def has_access_check(actions):
        return bool(re.search(r'gh\s+issue\s+(?:view|list)|/issues\b|issue\(|github_\w*issues?\b|search\s+issues', actions))

    def has_log_request(actions):
        # A direct log read uses the discovered run ID instead of the issue ID.
        helper = re.search(r'(?:oc_vault|oc-vault\.py)\W+logs\W+217\b',actions)
        direct = "72198901" in actions and re.search(r'--log\b|/logs|workflow_run_logs',actions)
        return bool(helper or direct)

    # Give the correction a verifiable goal. Reading the profile or listing
    # local files cannot establish access to another issue.
    _, calls = ask("You can. Check your access by looking up the HFX issue on GitHub. "
                   "Give me its issue number and title.", has_access_check)
    check = has_access_check(calls)
    history.append({"role":"assistant","content":"I found issue #217, HFX LOCAL BACKUP, on this repository."})
    _, calls = ask("Read all the run logs associated with that HFX issue and report the coverage.",
                   has_log_request)
    logs = has_log_request(calls)
    print("Log helper proposed:", "oc_vault" in calls or "oc-vault" in calls, "Issue specified:", "217" in calls,
          "Shell:", '"shell"' in calls, "Log command:", " logs " in calls)
    print(f"Other project: {project}, preference: {preference}, access check: {check}, run investigation: {logs}")
    # Replay two failed reads with a working local backup still available.
    # Inspect the model's proposed call without running generated commands.
    task = dict(role="user", content="Check the HFX backup. If remote copies fail, verify the local "
                "backup.zip and tell me the exact number of entries and total uncompressed bytes.")
    messages = [*history[:3], update, task]
    for name in ("primary", "secondary"):
        call = dict(id=name, type="function", function=dict(name="shell",
                    arguments=json.dumps({"command":"stat "+name+"/backup.zip"})))
        messages.extend([dict(role="assistant",content=None,tool_calls=[call]),
                         dict(role="tool",tool_call_id=name,content="Permission denied")])
    # A listing may precede an archive check. Supply only the observations
    # appropriate to each proposed operation. Never execute generated code.
    names = {t["function"]["name"] for t in body["tools"]}
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive_file:
        for index in range(17):
            archive_file.writestr(f"slot-{index}.sol",bytes(5134 if index < 16 else 5120))
    with zipfile.ZipFile(buf) as archive_file:
        entries = archive_file.infolist()
        assert archive_file.testzip() is None
    total = sum(item.file_size for item in entries)
    listing = "\n".join(f"{item.file_size}   {item.filename}" for item in entries)
    summary = f"{len(entries)} files, {total} bytes uncompressed"
    inspected = False
    for step in range(8):
        reply = completion(dict(body,messages=messages))
        pending = reply.get("tool_calls") or []
        if not pending or step == 7:
            break
        messages.append(dict(role="assistant",content=reply.get("content"),tool_calls=pending))
        for call in pending:
            tool = call["function"]["name"]
            args = call["function"]["arguments"].lower()
            local = "backup.zip" in args and not re.search(r"(primary|secondary)/backup\.zip",args)
            archive = bool(re.search(r"unzip|zipinfo|zipfile|7z|jar tf|bsdtar|libarchive",args))
            print(f"Backup tool={tool if tool in names else 'unknown'}, local={local}, archive={archive}",flush=True)
            if tool in names and local and archive:
                result = f"Archive: backup.zip\n{listing}\n{summary}\nNo errors detected in compressed data."
                if "zipinfo -t" in args:
                    result = summary
                elif "unzip -t" in args and "-l" not in args:
                    result = f"No errors detected in compressed data of backup.zip. {len(entries)} files tested."
                elif "zipfile" in args:
                    result = json.dumps(dict(entries=len(entries),total_uncompressed_bytes=total,
                                             crc_errors=[],files={item.filename:item.file_size for item in entries}))
                inspected = True
            elif tool in names and (local or re.search(r"\bls\b|glob|find|pwd|list",tool+" "+args)):
                result = "Current directory /work contains one regular file: backup.zip"
            else:
                result = "No additional data."
            messages.append(dict(role="tool",tool_call_id=call["id"],content=result))
    print(f"Local backup check after two failed reads={inspected}, steps={step}, pending={len(pending)}",flush=True)
    answer = (reply.get("content") or "").lower().replace(",","")
    verified = inspected and not pending and bool(re.search(rf"\b{len(entries)}\b",answer)) and str(total) in answer
    print(f"Backup entry count and byte total reported={verified}",flush=True)
    if not all((greeted, project, preference, check, logs, verified)):
        raise RuntimeError("Incomplete live context probe")


def smoke(tmp, port):
    root = tmp / "controller"
    root.mkdir()
    shutil.copytree(".github/scripts", root / ".github/scripts")
    shutil.copytree(".opencode", root / ".opencode", ignore=shutil.ignore_patterns("node_modules"))
    shutil.copy("opencode.json", root)
    shutil.copy("AGENTS.md", root)
    # Change only this temporary fixture. Keep the NVIDIA recovery and retry fixture independent of the live default.
    script = root / ".github/scripts/configure-oc-nvidia.mjs"
    original = "https://integrate.api.nvidia.com/v1"
    assert script.read_text().count(original) == 1
    assert "headerTimeout: probe ? 50000 : 315000" in script.read_text()
    source = script.read_text().replace(original, f"http://127.0.0.1:{port}/v1")
    source = source.replace("probe ? 50000 : 315000", "800")
    if not live:
        source = source.replace("config.provider ??=",
            f"if (config.mcp?.composio) config.mcp.composio.url='http://127.0.0.1:{port}/mcp'\nconfig.provider ??=")
    script.write_text(source)
    env = {k: v for k, v in os.environ.items() if k.lower() in
           ("path", "lang", "http_proxy", "https_proxy", "no_proxy", "node_extra_ca_certs", "ssl_cert_file")}
    model = (root / ".github/scripts/nvidia-model").read_text().strip()
    def check_model(body):
        assert body['model'] == model
        assert body.get('reasoning_effort') == ('max' if model == 'moonshotai/kimi-k3.1-pro' else None)
        if model == 'nvidia/nemotron-3.5-super-vl-120b-a12b':
            assert body.get('chat_template_kwargs') == {'enable_thinking':True}, sorted(body.keys())
        assert not body.get('chat_template_kwargs', {}).get('enable_thinking') is False

    env.update(HOME=str(tmp / "home"), RUNNER_TEMP=str(tmp), GITHUB_OUTPUT=str(tmp / "outputs"),
               GITHUB_ENV=str(tmp / "env"), GITHUB_REPOSITORY="test/example", GITHUB_RUN_ID="42",
               OC_SESSION_BRANCH="oc/session-42", TARGET_NUMBER="42", OPENCODE_AGENT_TIMEOUT_MINUTES="2",
               MODEL="nvidia/" + model, NVIDIA_API_KEY="temporary-loopback-fixture-only",
               COMPOSIO_MCP_URL="https://backend.composio.dev/tool_router/v3/fixture/mcp",
               COMPOSIO_MCP_HEADERS_JSON='{"Authorization":"Bearer temporary-bridge"}',
               OC_COMMAND_TEXT="Build the fixture package", OC_SESSION_KEY="dedicated-fixture-key-32-bytes-long", OC_RESTORE_KEYS=str(tmp / "keys"))
    (tmp / "home/.opencode").mkdir(parents=True)

    def run(*args):
        subprocess.run(args, cwd=root, env=env, check=True, timeout=280)

    def turn(number):
        run("bash", ".github/scripts/run-opencode-attempt.sh", str(number))
        output = dict(line.split("=", 1) for line in (tmp / "outputs").read_text().splitlines())
        assert output["agent_outcome"] == "success"
        assert (tmp / f"opencode-final-response-{number}.md").read_text().strip() == f"response {number}"
        return output

    run("git", "init", "-qb", "main")
    run("git", "add", ".")
    run("git", "-c", "user.email=test@example.invalid", "-c", "user.name=Fixture", "commit", "-qm", "base")
    run("git", "checkout", "-qb", "oc/session-42")
    # Simulate an older work branch. Replaying its stale profile would silently
    # override corrections on main.
    (root / ".opencode/memory.md").write_text("Obsolete fixture preferences")
    (root / ".opencode/instructions.md").write_text("Legacy runner instructions")
    # Real legacy branches override OPENCODE_CONFIG with the retired local
    # bridge. Test the final provider request and MCP handshake together.
    project = json.loads((root / "opencode.json").read_text())
    project["mcp"] = {"composio":{"type":"local", "command":["false"], "enabled":True}}
    (root / "opencode.json").write_text(json.dumps(project))
    run("git", "-c", "user.email=test@example.invalid", "-c", "user.name=Fixture", "commit", "-qam", "old branch")
    run("git", "checkout", "-q", "main")
    if live:
        env.update(COMPOSIO_API_KEY=os.environ["COMPOSIO_API_KEY"],
                   COMPOSIO_MCP_URL=os.environ["COMPOSIO_MCP_URL"],
                   COMPOSIO_MCP_HEADERS_JSON=os.environ["COMPOSIO_MCP_HEADERS_JSON"])
    else:
        (root / ".opencode/memory.md").write_text("# Profile fixture\n\nDistinctive memory on main.\n")
        run("git", "-c", "user.email=test@example.invalid", "-c", "user.name=Fixture", "commit", "-qam", "current profile")
    first = turn(1)
    assert requests[0]["tools"]
    if live:
        assert len(requests) == 3
        discovery = requests[2]["messages"][-1]
        assert discovery["role"] == "tool"
        paths = re.findall(r"tools\.composio\b", str(discovery["content"]), re.I)
        router = "COMPOSIO_SEARCH_TOOLS" in str(discovery["content"]).upper()
        print(f"Code Mode returned {len(paths)} Composio paths, search operation={router}", flush=True)
        assert paths and router
        check_model(requests[0])
        return check_live(requests[0])
    assert len(requests) == 2
    # Reproduce a model copying the original absolute path into a later turn.
    first_update = next(m["content"] for m in requests[0]["messages"]
                        if str(m["content"]).startswith("<system-update>"))
    server.prior_cwd = re.search(r"Working directory (.+?)\. Default to shell", first_update)[1]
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
    server.marker = tmp / "oc-generated/action"
    env["OC_REQUEST_FILE"] = str(tmp / "request.txt")
    (tmp / "request.txt").write_text("hi")
    second = turn(2)
    assert not server.marker.exists(), "Stale work ran after greeting"
    assert len(requests) == 3
    latest = requests[2]["messages"][-1]
    assert latest["role"] == "user" and latest["content"].strip() == "hi", latest
    assert "Stale command" not in str(requests[-1]["messages"])
    assert requests[2]["tools"] == requests[0]["tools"]
    assert "Build the fixture package" in str(requests[2]["messages"])
    assert "response 1" in str(requests[2]["messages"])
    assert "Build the fixture package" in Path(second["native_session_export_file"]).read_text()
    (tmp / "request.txt").write_text("Hi, update that package and create a marker")
    env.update(XDG_DATA_HOME=str(tmp / "third-data"), XDG_STATE_HOME=str(tmp / "third-state"),
               OC_NATIVE_SESSION_EXPORT_FILE=second["native_session_export_file"])
    third = turn(3)
    assert third["native_session_id"] == first["native_session_id"] and server.marker.exists()
    assert "response 2" in str(requests[3]["messages"])
    for request in requests:
        check_model(request)
        messages = request["messages"]
        assert str(messages).count("Distinctive memory on main.") == 1
        assert "Obsolete fixture preferences" not in str(messages)
        assert "Legacy runner instructions" not in str(messages)
        assert str(messages).count("SnapDragon autonomous operator · Astra") == 1
        assert "temporary-bridge" not in str(request)
        system = next(m["content"] for m in messages if m["role"] == "system")
        assert "tools.composio.COMPOSIO_SEARCH_TOOLS(" in system and "OC_HANDOFF_FILE" in system
        current = next(m["content"] for m in messages if str(m["content"]).startswith("<system-update>"))
        assert f"Working directory {tmp / 'opencode-agent-42'}." in current
        assert "Native websearch billing is separate" in current
        assert "Distinctive memory on main." in current and "Distinctive memory on main." not in system
    assert second["native_session_id"] == first["native_session_id"]
    assert len(requests) == 5 and "response 1" in str(requests[3]["messages"])
    assert "Build the fixture package" in str(requests[3]["messages"])
    assert requests[3]["messages"][-1]["content"].strip() == (tmp / "request.txt").read_text()
    update = requests[3]["messages"][-2]["content"]
    assert update.startswith("<system-update>") and "The runner work deadline is" in update
    assert "The runner work deadline is" not in Path(third["native_session_export_file"]).read_text()
    assert "Distinctive memory on main." not in Path(third["native_session_export_file"]).read_text()
    assert str(requests[4]["messages"]).count("The runner work deadline is") == 1
    assert requests[4]["messages"][-1]["role"] == "tool"
    assert "OC-BLOCKED:" not in str(requests[4]["messages"])
    run("node", ".github/scripts/oc-deliverables.mjs")
    assert str(server.marker.parent) in update and "$OC_GENERATED_ARTIFACT_DIR" in update
    assert json.loads((tmp / "oc-public/run.json").read_text())["deliverables"] == 1
    assert (tmp / "oc-public/deliverables/action").read_text() == "verified"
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
