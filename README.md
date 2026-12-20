<div align="center">

<img src="docs/assets/snapdragon-banner.gif" alt="SnapDragon" width="100%">

# 🐉 SnapDragon

**An autonomous OpenCode operator for GitHub issues and pull requests**

![OpenCode](https://img.shields.io/badge/OpenCode-2.6.4-8A2BE2?style=for-the-badge)
![OpenCode](https://img.shields.io/badge/OpenCode-configurable_model-276DC3?style=for-the-badge)
![Composio](https://img.shields.io/badge/Composio-Remote_MCP-f97316?style=for-the-badge)
[![Controller tests](https://github.com/Jackie-SDX/SnapDragon/actions/workflows/oc-controller-tests.yml/badge.svg)](https://github.com/Jackie-SDX/SnapDragon/actions/workflows/oc-controller-tests.yml)

[Commands](#commands) · [Setup](#setup) · [Shared memory](#shared-memory) · [Operator playbook](.opencode/instructions.md) · [Recovery](#recovery) · [Actions](https://github.com/Jackie-SDX/SnapDragon/actions/workflows/opencode.yml)

</div>

Ask SnapDragon to investigate a failure, implement a change, review a specific revision, research a question or produce a file. It runs on a fresh GitHub Actions machine and replies in the same thread.

```text
/oc Reproduce the intermittent failure in this PR, fix it, run the regression test and show the evidence.
```

## Commands

**One issue or PR is one native OpenCode conversation.** As the repository owner, post a new `/oc` or `/opencode` comment in an issue, PR conversation or review. Each comment adds a turn, including after successful delivery. Use another issue for a separate session.

| Example | What happens |
|---|---|
| `/oc hi` | The model greets you. Prior work stays in the session. |
| `/oc change the icon in that APK` | The same agent can retrieve the previous package and edit it. |
| `/oc continue with the failing test` | The latest message asks for work to resume. |
| `/oc remember I prefer the download first` | Update the portable profile. |
| `/oc forget the emulator preference` | Remove the detail from the current profile. Older Git revisions remain public. |

The owner text after the command goes straight to the same model with the same tools and native conversation on every turn. The agent interprets greetings, corrections and follow-ups. The controller neither classifies prompts nor intercepts tool calls. Ordinary words such as `new` and `restart` are part of your sentence.

GitHub queues [up to 100 pending jobs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency) per thread with `queue: max`. Each job processes its own event payload. Different threads can run in parallel. A full queue, manual cancellation or an outage can still interrupt delivery.

## Shared memory

[Read the profile](.opencode/memory.md) · [Download Markdown](https://raw.githubusercontent.com/Jackie-SDX/SnapDragon/main/.opencode/memory.md) · [Edit on GitHub](https://github.com/Jackie-SDX/SnapDragon/edit/main/.opencode/memory.md)

Upload `memory.md` to another assistant to share working preferences, communication style, project interests and reusable lessons. It is a small, plain Markdown file. The controller loads the latest checked-out default-branch version into system context on fresh and restored runs, including older work branches. There is no second model call or bulk history replay. Thread-specific state and encrypted native transcripts stay separate.

The controller verifies the original blob SHA before saving profile edits and checks the remote bytes afterwards. Automatic edits can append one verified lesson. Explicit edits can revise the whole profile up to 8 KiB. Those turns share the native session, too.

For deeper context the controller keeps a separate [searchable journal](https://github.com/Jackie-SDX/SnapDragon/tree/oc/ledger). The agent can search `$OC_KNOWLEDGE_DIR/lessons` and `$OC_KNOWLEDGE_DIR/tasks` with `rg` or `jq`. Project records can include public evidence links, versions, implementation details and tags. Run records include the request ID, timing, outcome, Git checkpoint and verified delivery locations. The agent reads relevant records on demand. Only the small profile is loaded into every prompt. `$OC_KNOWLEDGE_DIR/runs.json` maps issue numbers to indexed runs, including migrated sessions.

For an exact comment link, `python3 "$OC_VAULT" comments NUMBER "phrase"` searches all pages in the current repository. It reports how many comments were scanned and returns matching IDs, permalinks and excerpts.

For a run investigation, the agent can call `python3 "$OC_VAULT" logs NUMBER` on demand. It combines the index with paginated bot replies and downloads the latest attempt for each linked run into a temporary directory. `coverage.json` records missing runs. A failed or empty download gives a nonzero exit while keeping usable files. The agent should report which logs it actually examined and cite the evidence.

**This file and its Git history are public.** Use only shareable preferences and technical notes. Pattern checks can miss sensitive information. Keep private additions in your own local copy.

## Setup

Use [the controller workflow](.github/workflows/opencode.yml), [scripts](.github/scripts), [OpenCode directory](.opencode) and [project config](opencode.json) together. Enable Actions in a repository owned by the operator. The workflow checks the comment author's login against the repository owner. An organization needs an adapted authorization rule.

Set repository secrets under **Settings → Secrets and variables → Actions**.

| Secret | Purpose |
|---|---|
| `NVIDIA_API_KEY` | Required for NVIDIA routes and the separate NVIDIA probes. Check the account's free quota and terms before using it. |
| `COMPOSIO_API_KEY` | Enables the Composio Tool Router. Bootstrap runs every time. Without a working connection, the controller warns and the agent continues with its other tools. |
| `UNIVERSAL_TOKEN` | Optional broader GitHub access for authorized cross-repository work. Repository operations normally use the automatic GitHub token. |
| `OPENCODE_API_KEY` | OpenCode service credential for OpenCode routes. Free usage is subject to provider limits. |
| `OC_SESSION_KEY` | Required dedicated random recovery secret. Generate with `openssl rand -hex 32` and keep an independent secure copy when provisioning. |
| `OC_NEXT_SESSION_KEY` | Staged replacement for a verified rotation. |
| `OC_PREVIOUS_SESSION_KEY` | Optional previous key for reading older exports during transition. |

Set `COMPOSIO_USER_ID` as a repository variable if your connected identity differs from the owner. `OPENCODE_VERSION` overrides both the CLI and plugin SDK pin. Use a release with a matching SDK and Linux ARM64 build. The workflow verifies the release archive against the GitHub release digest. The local `opencode.json` default remains `opencode/deepseek-v4.1-flash-free#max`. Actions uses the same model for every comment. No paid fallback or automatic switching.

## How a run works

1. **Receive** the owner event, load the bot-owned state and resolve the work branch, normally `oc/session-<number>`. Git is authoritative for code.
2. **Restore** the exact verified session referenced by `threads/<issue>/latest.json` on `oc/ledger`. For an older thread use its indexed legacy export. A missing known export, failed authentication or failed native import stops the turn and preserves the existing pointer.
3. **Run** the build agent in a separate worktree with Composio, live `--thinking`, the current profile and operator instructions. CI primes the CLI and npm download cache on default-branch pushes. Comment jobs verify the CLI digest again. The agent can collect GitHub history and CI with `bash "$OC_LOAD_CONTEXT"`.
4. **Checkpoint** the branch and native conversation about every five minutes and at exit. The journal advances only after remote verification. A stopped runner can lose work since the last verified checkpoint.
5. **Publish** the terminal root reply and record the turn. Progress, child sessions and tool events never supply the final answer. A green workflow requires verified storage, delivery, reply, memory and successful execution.

Tool results go directly to the agent. It decides how to recover from failed calls and how to verify the requested outputs. The terminal answer needs no special prefix or status file. A green workflow confirms successful execution, recovery and publication. Read the agent's evidence to establish what the work achieved.

**Time budget.** The controller job runs for at most **5h45m**. Task work has a **5h30m** ceiling, including setup. The agent receives its UTC deadline and `OC_WORK_DEADLINE_EPOCH`. The remaining 15 minutes cover recovery, publication and cleanup. Memory pressure can stop work early.

## Recovery

The [journal](https://github.com/Jackie-SDX/SnapDragon/tree/oc/ledger) contains small JSON records. The controller stores large files as assets of **unpublished draft releases** named `OpenCode recovery · keep draft`. Leave those drafts unpublished and undeleted. They have no Actions artifact expiry. They remain dependent on this repository, its permissions, GitHub storage limits and the integrity of the draft assets. Keep independent backups of irreplaceable work.

- Each native record identifies the issue, run, attempt, session ID, release and asset IDs, SHA-256, key ID, size, timestamp and retention. Recovery downloads one indexed asset and checks its digest, AES-256-GCM authentication and session identity. New exports use HKDF-SHA256 with a dedicated root and repository, thread and run scope. The key ID is a public fingerprint. The model API key cannot seal an export.
- The ordinary public Actions bundle expires after 90 days. Completed files placed in `$OC_GENERATED_ARTIFACT_DIR` also get a verified, persistent ZIP copy at checkpoints and final delivery. To retrieve a package on a later run, look up the original run and attempt in `$OC_KNOWLEDGE_DIR/tasks`, then use `python3 "$OC_VAULT" files RUN ATTEMPT "$RUNNER_TEMP/package.zip"`. It checks each indexed part and refuses to overwrite an existing file. These deliverables are intended for public release and are **not encrypted**.
- Use [OpenCode recovery maintenance](.github/workflows/oc-migrate.yml) on the default branch for administrative operations. **Migrate** reads all retained native exports across branches and the original v1 shards. A repository importing unmigrated v1 ciphertext can temporarily supply its historical secret as `OC_LEGACY_SESSION_KEY`. The maintenance workflow has no provider credential. Every new asset is downloaded, decrypted and checked against the original before indexing. `replace_verified` allows removal of verified plaintext originals. Previously encrypted originals remain available until expiry.
- **Restore** with an issue and original run ID for a deliberate conversation rollback. It verifies the pinned CLI can import and re-export the session before moving the pointer. It leaves code branches alone. Legacy 1.x exports are adapted for 2.x with the same session ID, conversation and compaction boundaries. Large historical tool outputs are represented by references. The original authenticated export remains in the journal.

### Rotate the recovery key

1. Let active jobs finish and pause new requests for the rotation. Keep `OC_SESSION_KEY` unchanged. Generate a new random value and save it securely, then stage it as `OC_NEXT_SESSION_KEY`.
2. Run **OpenCode recovery maintenance → rotate** on `main`. Each entry is downloaded, authenticated, resealed and downloaded again for verification. Both keys are accepted while the index changes. Leave both in place and retry after any failure.
3. After successful verification, set `OC_SESSION_KEY` to the staged value. Check a resumed turn and its recorded key ID before clearing `OC_NEXT_SESSION_KEY`. Keep the old key privately if you need older backup copies. GitHub Actions secrets cannot be read back through Settings.

### Checking capabilities and evidence

On older session branches the controller prioritizes the current playbook, profile and hosted Composio connection while retaining the native conversation and project files. On ordinary turns an OpenCode system update places the current profile once, between history and the latest message. It stays out of saved conversations. Check the `[OC] Context` line for what reached OpenCode. When the hosted session supplies a URL without headers, a temporary loopback process adds the project credential only for that exact Composio backend session. It rejects redirects and keeps the key out of OpenCode's environment and configuration. A visible Composio namespace means the CLI discovered tools. Check account access for the specific operation.

The owner can use **Inspect** in recovery maintenance with an issue and run number to check tool-request counts for up to five recent turns in a verified snapshot. These pattern matches help diagnose missing checks. They cannot prove a successful read. **Logs** takes an issue number and checks linked log availability. Neither operation moves the restore point or prints transcript or log contents.

**Public repository notice.** Live model reasoning, tool activity, replies, checkpoint branches, the profile, journal metadata, lessons and intended deliverables are public. Protect credentials and third-party data. Checkpoint and delivery packaging ignore credential-shaped strings such as PEM labels in compiled libraries. A file containing an exact configured runner token is omitted while other files publish. These checks cannot detect unrelated credentials or secrets inside compressed data.

## Model settings and provider delays

Edit the **`model` line in [opencode.json](opencode.json)** on `main`. The format is `provider/model-id#variant`. The next `/oc` or `/opencode` request uses that route even in a restored issue. The build agent, profile, reasoning display and Composio setup stay enabled. Use a new issue for a clean conversation.

| Choice | Value for `model` |
| --- | --- |
| DeepSeek V4.1 Flash Free at maximum effort | `opencode/deepseek-v4.1-flash-free#max` |
| NVIDIA Super VL with full thinking | `nvidia/nvidia/nemotron-3.5-super-vl-120b-a12b` |
| NVIDIA Kimi with maximum effort | `nvidia/moonshotai/kimi-k3.1-pro` |

The first `nvidia/` selects the provider. The rest is the complete NVIDIA catalog ID. Only use a variant supported by the selected model. [OpenCode free models](https://opencode.ai/docs/zen/) have usage limits and can change. No automatic paid fallback is configured. Manually run **OpenCode controller tests** to check the active route with a small live reasoning request. Push and PR checks use a local provider fixture.

The [NVIDIA diagnostic pin](.github/scripts/nvidia-model) is separate. It controls the NVIDIA comparison and latency checks, independent of the active agent. Super VL supports 1M tokens in the model architecture, while NVIDIA advertises 262K for its hosted endpoint.

Compare `setup_seconds`, `first_event_seconds` and `attempt_seconds` in `run.json` with the per-step timings in Actions. A heartbeat measures the runner. The first model event requires generated content or a tool call. A provider retry is logged separately. In the [December 19 probe](https://github.com/Jackie-SDX/SnapDragon/actions/runs/50518086811), NVIDIA returned HTTP 504 about every five minutes.

- **NVIDIA jobs** allow 315 seconds for response headers and one retry on HTTP 504 or a header timeout. Two slow failures can take about 10½ minutes. A successful stream can continue within the full work budget. Other errors keep OpenCode’s native retry policy.
- **The [direct latency test](.github/workflows/nvidia-latency.yml)** times one streaming request to the NVIDIA diagnostic model without OpenCode.
- **The [manual NVIDIA probe](.github/workflows/nvidia-probe.yml)** runs only on dispatch. It checks the catalog, then makes a small generation request without retries. The header timeout is 50 seconds and the CLI command has a 60-second deadline, separate from setup. Select **context** to run a real Code Mode catalog lookup and test the same model with the public profile and simulated history. The probe covers a greeting after prior work, personal preferences, access checks and issue logs. It also checks whether the model tries a local backup after two failed reads and reports its entry count and byte total. The test supplies simulated tool results. It never runs generated commands, restores a real conversation or posts a reply.
- **Model comparison** runs only on manual dispatch. The `compare` option in the NVIDIA probe runs the same synthetic checks against several NVIDIA endpoints, including Kimi at maximum effort and Lightning. It tests fresh source checks after an incorrect answer, Composio discovery and download verification. The latency workflow’s `kimi` option checks streaming at both default and maximum effort. Neither changes the active model or enables fallback.
- **Recovery** distinguishes failure before any model output from a later interruption. An empty failed turn leaves the previous recovery pointer in place. Check the published result and checkpoint before continuing.


## Reading the result

| Result | Meaning |
|---|---|
| Completed | Successful agent exit, terminal answer, published reply and saved memory. Check the actual evidence before relying on a build, deployment or claim. |
| Clarification required | A decision is needed. Answer and continue. |
| Stopped before completion | The controller reached a time or memory limit. Check the reported recovery point. |
| Run failed | Check the failure, any verified checkpoint and the run log. A prior commit or a new checkpoint alone cannot make this run green. |

The reply footer shows the generated file count and links to the actual uploaded ZIP when it contains files. The public `opencode-generated-<run>-<attempt>` artifact contains a [run record](docs/oc-runs/README.md) and deliverables when present. Native transcripts, controller logs and progress messages are excluded from that automatic bundle.

## Verify a checkout

On Linux with Bash, Git, Node.js, Python 3, jq and the standard Unix utilities, run the offline controller fixtures from the repository root.

```bash
set -e
for test in .github/scripts/test-*.sh; do bash "$test"; done
for test in .github/scripts/test-*.mjs; do node "$test"; done
python3 -B .github/scripts/test-oc-vault.py
```

[Controller CI](.github/workflows/oc-controller-tests.yml) also runs ShellCheck, actionlint and syntax checks. It verifies the Linux CLI digest, then runs `python3 -B .github/scripts/smoke-oc-cli.py` with the actual CLI, an isolated loopback provider and three disposable worktrees. The fixtures exercise terminal messages, provider failure, real local Git pushes, session state, MCP header handling, encryption and recovery. They do not use a live provider account.

## Contact

Maintainer: [naylacruz1303@gmail.com](mailto:naylacruz1303@gmail.com)

## Projects

The HFX projects are organized under [`projects/`](projects/):

- [`projects/hfx-repackaging/`](projects/hfx-repackaging/) — Route A r13 APK/source/tests/evidence, level-50 save and guides
- [`projects/hfx-save-editor/`](projects/hfx-save-editor/) — latest `hfxsave.py`, manual and 539-test suite
- [`projects/swf-abc-diff/`](projects/swf-abc-diff/) — `swf-abc-diff` v1.2.0 plus the organized diff reports and evidence

See [`projects/README.md`](projects/README.md) for versions, checksums, cleanup notes and the consolidated archive contents.

**Consolidated archive (158.2 MiB):** [GitHub release `hfx-consolidated-2026-12-20`](https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-consolidated-2026-12-20) · [Box ZIP](https://app.box.com/s/jalcx7fhsbsc2v9ge25qontwtk6y32vf) — SHA-256 `4ffd9a5383bedf649349df4311b39c46b202bf4bbe196923c41bb48c71bde9a3`. The ZIP adds the r13 APK at `projects/hfx-repackaging/apk/HeroFighterX-r13-arm64.apk` (binary APKs stay out of Git). Old releases and download links are unchanged.

**32-bit r13 build (older ARMv7 phones):** [GitHub release `hfx-r13-armv7-2026-12-20`](https://github.com/Jackie-SDX/SnapDragon/releases/tag/hfx-r13-armv7-2026-12-20) · [Box APK](https://app.box.com/s/fd0y5eqcrzx22fr0hsofmvspgs9ko0f9) · [Box evidence ZIP](https://app.box.com/s/b1a2cgbn8e46cwrjog69vsykh3hjqhm7) — `HeroFighterX-r13-armv7.apk` (51,589,903 bytes, SHA-256 `17b11ec2f086457c518e42064607298fb70e214b3a1e1305f9dbacc43346a6bb`) plus emulator evidence, report and checksums. It uses a fresh test signing key: export your save, then uninstall any previous copy before installing. See [`projects/hfx-repackaging/docs/32-bit-armv7.md`](projects/hfx-repackaging/docs/32-bit-armv7.md).
