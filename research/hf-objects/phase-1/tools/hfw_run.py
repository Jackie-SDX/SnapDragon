import pexpect, sys, re, json, os

HFW = "/home/runner/work/_temp/opencode-agent-2596-1/research/hf-objects/phase-1/tools/hf-workshop/HFWorkshop_x64.bin"
ROOT = "/home/runner/work/_temp/opencode-agent-2596-1/research/hf-objects/phase-1"

cfg = json.load(open(sys.argv[1]))
cwd = os.path.join(ROOT, cfg["cwd"])
os.makedirs(cwd, exist_ok=True)

child = pexpect.spawn(
    cfg.get("hfw", HFW),
    cwd=cwd,
    encoding="utf-8",
    codec_errors="replace",
    timeout=cfg.get("timeout", 60),
)
log = open(sys.argv[2], "w")


def emit(tag, text):
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    log.write("\n===== %s =====\n%s" % (tag, text))
    log.flush()


child.expect("File path:")
emit("HEADER", child.before)
child.sendline(cfg["file"])

for i, step in enumerate(cfg["steps"]):
    try:
        child.expect(step["expect"], timeout=step.get("timeout", 60))
    except pexpect.TIMEOUT:
        emit("STEP %d TIMEOUT waiting for %r" % (i, step["expect"]), child.before)
        break
    emit("AFTER STEP %d (matched %s)" % (i, child.after), child.before)
    child.sendline(step["send"])

try:
    child.expect(pexpect.EOF, timeout=cfg.get("final_timeout", 30))
    emit("FINAL", child.before)
except pexpect.TIMEOUT:
    emit("FINAL TIMEOUT", child.before)
    child.sendline("0")
    try:
        child.expect(pexpect.EOF, timeout=20)
    except pexpect.TIMEOUT:
        child.terminate(force=True)

child.close()
log.write("\nEXITSTATUS: %s signal: %s\n" % (child.exitstatus, child.signalstatus))
log.close()
print("done exitstatus=%s signal=%s" % (child.exitstatus, child.signalstatus))
