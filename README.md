<div align="center">

<img src="docs/assets/snapdragon-banner.gif" alt="SnapDragon" width="100%">

# 🐉 SnapDragon

**An autonomous OpenCode operator for GitHub issues and pull requests**

![OpenCode](https://img.shields.io/badge/OpenCode-2.6.4-8A2BE2?style=for-the-badge)
![Kimi](https://img.shields.io/badge/NVIDIA-Kimi_K3.1_Pro-76b900?style=for-the-badge)
![Composio](https://img.shields.io/badge/Composio-Remote_MCP-f97316?style=for-the-badge)
[![Controller tests](https://github.com/Jackie-SDX/SnapDragon/actions/workflows/oc-controller-tests.yml/badge.svg)](https://github.com/Jackie-SDX/SnapDragon/actions/workflows/oc-controller-tests.yml)

[Commands](#commands) · [Setup](#setup) · [Shared memory](#shared-memory) · [Operator playbook](.opencode/instructions.md) · [Recovery](#recovery) · [Actions](https://github.com/Jackie-SDX/SnapDragon/actions/workflows/opencode.yml)

</div>

Ask SnapDragon to investigate a failure, implement a change, review a specific revision, research a question or produce a file. It runs on a fresh GitHub Actions machine and replies in the same thread.

```text
/oc Reproduce the intermittent failure in this PR, fix it, run the regression test and show the evidence.
```

## Commands

Post a **new comment** as the repository owner. Use `/oc` or `/opencode` on an issue, a PR conversation or a PR review comment. Comments in the same thread share a session branch. GitHub serializes full OpenCode tasks per thread. Standalone chat can reply while a task is running.

| Command | Behavior |
|---|---|
| `/oc hi` | A short conversational reply from NVIDIA Nemotron 3.5 Lightning. Also handles standalone greetings and thanks. |
| `/oc chat <question>` | Ask a standalone question using Lightning and the public profile. No tools or prior thread history. |
| `/oc <request>` | Continue the thread. Completed work starts a fresh model turn with a compact handoff. |
| `/oc remember <preference or lesson>` | Ask for a change to the shared profile across threads. |
| `/oc forget <detail>` | Ask to remove a detail from the current profile. Older Git history remains public. |
| `/oc continue` | Pick up unfinished work. Include the answer to an outstanding question if applicable. |
| `/oc restart <request>` | Keep the branch and issue history, skip importing the native transcript. |
| `/oc recover <request>` | Explicitly request native history, including after a completed turn. |
| `/oc new <request>` | Start a distinct session and branch in the same thread. Previous branches remain available. |

When the model needs earlier details, it can inspect indexed comments, inspect the live branch and checks, or decrypt the previous session on demand. A fresh model turn does not delete earlier work.

The quick reply job reads the current message and public profile. It sends one request to Lightning with thinking disabled for low latency. It leaves task memory, branches, encrypted sessions and active jobs untouched. Greetings have an 8-second API timeout and explicit chat has 15 seconds, plus GitHub scheduling and publication. Failures are reported in the thread.

A greeting with a task, such as `/oc hi, check CI`, uses the full agent. The controller posts a receipt with a run link and updates that comment with the verified result. Use `/oc restart hi` to explicitly test a fresh full-agent conversation.

## Shared memory

[Read the profile](.opencode/memory.md) · [Download Markdown](https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/main/.opencode/memory.md) · [Edit on GitHub](https://github.com/Jackie-SDX/SnapDragon/edit/main/.opencode/memory.md)

Upload `memory.md` to another assistant to share working preferences, communication style, project interests and reusable lessons. It is a small, plain Markdown file. The controller loads the latest checked-out default-branch version into system context on fresh and restored runs, including older work branches. There is no second model call or bulk history replay. Thread-specific state and encrypted native transcripts stay separate.

For example, `/oc remember I prefer a direct download link before build details` or `/oc forget the note about emulator testing`. These commands leave the active thread’s task and recovery pointer intact. To replace the whole file, edit it on GitHub. A successful task can also contribute one short verified technical lesson. The controller checks for common secret patterns, compares the original Git blob SHA before updating and verifies the published bytes. A conflicting edit is reported without overwriting the newer file. The automated save accepts up to 8 KiB. Keep the file short to conserve context.

**This file and its Git history are public.** Use only shareable preferences and technical notes. Pattern checks can miss sensitive information. Keep private additions in your own local copy.

## Setup

Use [the controller workflow](.github/workflows/opencode.yml), [scripts](.github/scripts), [OpenCode directory](.opencode) and [project config](opencode.json) together. Enable Actions in a repository owned by the operator. The workflow checks the comment author's login against the repository owner. An organization needs an adapted authorization rule.

Set repository secrets under **Settings → Secrets and variables → Actions**.

| Secret | Purpose |
|---|---|
| `NVIDIA_API_KEY` | Required for the GitHub workflow's fixed `nvidia/moonshotai/kimi-k3.1-pro` route. Check the account's free quota and terms before using it. |
| `COMPOSIO_API_KEY` | Enables the Composio Tool Router. Bootstrap runs every time. Without a working connection, the controller warns and the agent continues with its other tools. |
| `UNIVERSAL_TOKEN` | Optional broader GitHub access for authorized cross-repository work. Repository operations normally use the automatic GitHub token. |
| `OPENCODE_API_KEY` | Optional OpenCode service credential. It does not select the Actions model. |
| `OC_SESSION_KEY` | Recommended dedicated random recovery secret. Generate with `openssl rand -hex 32` and store privately. Without it the controller derives per-export keys from the configured NVIDIA API key. |
| `OC_PREVIOUS_SESSION_KEY` | Optional previous recovery secret during key rotation. Retain access to the old secret until all dependent archives expire. |

Set `COMPOSIO_USER_ID` as a repository variable if your connected identity differs from the owner. `OPENCODE_VERSION` overrides both the CLI and plugin SDK pin. Use a release with a matching SDK and Linux ARM64 build. The workflow verifies the release archive against the GitHub release digest. The local `opencode.json` default remains `opencode/mimo-v2.6-flash-free`. Full agent jobs select Kimi. Quick conversations use Lightning on the same NVIDIA account. Neither path retries with a paid fallback.

## How a run works

1. Load trusted controller code from the default branch and verify bot-owned session state. Resolve the task branch, normally `oc/session-<number>`, and record its starting SHA.
2. Collect the issue, comments, review context, references and CI. A fresh turn starts with up to 12,000 bytes of selected history plus the active request. Full indexed evidence stays on the runner. Restored turns avoid another large history block.
3. Start OpenCode in a dedicated worktree with the `build` agent, unrestricted tool permissions, live `--thinking` and Composio bootstrap. On a fresh session a fixed title avoids an extra title-generation request.
4. The agent installs tools as needed, works through the request and checks results. It can write a public-safe handoff to `$OC_HANDOFF_FILE`, clarification to `$OC_CLARIFICATION_FILE` and public outputs to `$OC_GENERATED_ARTIFACT_DIR`.
5. Checkpoint roughly every five minutes and at exit. The controller checks remote HEAD against the session's starting SHA and verifies new pushes, including commits made directly by the agent.
6. Publish one result, update thread memory and check the outcome. Live progress and tool events are separate from the terminal root answer.

**Time budget.** The controller job runs for at most **5h45m**. Task work has a **5h30m** ceiling, including setup. The agent receives its UTC deadline and `OC_WORK_DEADLINE_EPOCH`. The remaining 15 minutes cover recovery, publication and cleanup. Memory pressure can stop work early.

## Recovery

The controller stores a compact handoff in a bot comment and Git changes on the session branch. A native export is compressed and encrypted with AES-256-GCM and a per-export key derived with HKDF-SHA256. The recovery pointer advances only after upload succeeds. A failed upload preserves the last known pointer. Session exports and public deliverables have 90-day retention.

- For missing details mid-run, `bash "$OC_RECOVER_SESSION"` prints a runner-local path to the recovered JSON. Never paste raw transcripts or keys into a log, artifact or comment.
- `/oc recover` requests native import. If the archive expired or cannot be recovered, use the handoff, Git history and live issue evidence.
- Before rotating a key, save its current value in `OC_PREVIOUS_SESSION_KEY`. If using the NVIDIA fallback, that means the **old** NVIDIA key. A dedicated `OC_SESSION_KEY` decouples future archives from provider changes.
- [Legacy migration](.github/workflows/oc-migrate.yml) is owner-dispatched on the default branch. It groups older native exports into encrypted archives. With `replace_verified` enabled it downloads each replacement, authenticates and decrypts every entry and compares its SHA-256 with the original before removing that batch's plaintext copies. Recovery uses the original run ID. Unconverted exports remain available for retry.

**Public repository notice.** Readers can download the encrypted bytes. The live reasoning and tool stream, issue replies, memory summaries, checkpoint branches and intended deliverables remain public. Actions masking and content checks cannot guarantee secrecy. Only use trusted requests and data appropriate for those surfaces. OpenCode's `share: disabled` setting governs OpenCode sharing. Keep secrets in Actions settings.

## Provider delays

The full OpenCode model is Kimi K3.1 Pro. Both normal runs and the manual probe explicitly request `"reasoning_effort": "max"`, the [highest setting documented by Moonshot](https://huggingface.co/moonshotai/Kimi-K3.1-Pro). The `--thinking` flag controls display separately.

A heartbeat measures the runner. The first model event requires generated content or a tool call. A provider retry is logged separately. In the [December 19 probe](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50518086811), NVIDIA returned HTTP 504 about every five minutes.

- **Normal jobs** allow 315 seconds for response headers and one retry on HTTP 504 or a header timeout. Two slow failures can take about 10½ minutes. A successful stream can continue within the full work budget. Other errors keep OpenCode’s native retry policy.
- **The [direct latency check](.github/workflows/nvidia-latency.yml)** measures one streaming API request with the repository key, without checking out the repository or starting OpenCode. Leave `chat` unchecked for Kimi or check it for Lightning. It reports HTTP status and elapsed seconds to headers, first token and first answer text. It does not print the response body.
- **The [manual NVIDIA probe](.github/workflows/nvidia-probe.yml)** runs only on dispatch. It checks the catalog, then makes a small generation request without retries. The header timeout is 50 seconds and the CLI command has a 60-second deadline, separate from setup.
- **Recovery** distinguishes failure before any model output from a later interruption. An empty failed turn leaves the previous recovery pointer in place. Check the published result and checkpoint before continuing.


## Reading the result

| Result | Meaning |
|---|---|
| Completed | Successful agent exit, terminal answer, published reply and saved memory. Check the actual evidence before relying on a build, deployment or claim. |
| Clarification required | A decision is needed. Answer and continue. |
| Stopped before completion | The controller reached a time or memory limit. Check the reported recovery point. |
| Failed or blocked | Check the failure, any verified checkpoint and the run log. A prior commit or a new checkpoint alone cannot make this run green. |

The public `opencode-generated-<run>-<attempt>` artifact contains a [run record](docs/oc-runs/README.md) and deliverables when present. Native transcripts, controller logs and progress messages are excluded from that automatic bundle.

## Verify a checkout

On Linux with Bash, Git, Node.js, Python 3, jq and the standard Unix utilities, run the offline controller fixtures from the repository root.

```bash
set -e
for test in .github/scripts/test-*.sh; do bash "$test"; done
for test in .github/scripts/test-*.mjs; do node "$test"; done
python3 -B .github/scripts/test-oc-vault.py
```

[Controller CI](.github/workflows/oc-controller-tests.yml) also runs ShellCheck, actionlint and syntax checks. It verifies the Linux CLI digest, then runs `python3 -B .github/scripts/smoke-oc-cli.py` with the actual CLI, an isolated loopback provider and a second fresh worktree. The fixtures exercise terminal messages, provider failure, real local Git pushes, session state, MCP header handling, encryption and recovery. They do not use a live provider account.
