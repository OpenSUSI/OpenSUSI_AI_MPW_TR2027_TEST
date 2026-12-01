#!/usr/bin/env python3
"""
Antigravity Agent (Self-Hosted Environment) Orchestrator for OpenSUSI Aggregation Site.

Uses the Gemini API v1beta Interactions API (`antigravity-preview-09-2026`) paired with
a Self-Hosted Environment (`mode: "self_hosted"`) running inside the pinned `opensusi-eda`
container via `gemini-api environments connect`.

Zero external Python dependencies (Python 3 stdlib only).

Two execution topologies:
  1. Zero-Secret Docker Sandbox (default for GitHub Actions & local macOS/Linux):
     python3 platform/scripts/run_antigravity_agent.py \
         --project designs/<project_id> \
         --docker-image ghcr.io/opensusi/opensusi-eda:v0.3.0
     (Host holds GEMINI_API_KEY; container receives ONLY the scoped GEMINI_ENVIRONMENT_KEY.)

  2. Single-Container Local Worker (used by `FLOW_MODE=agy-design` inside opensusi-eda):
     python3 platform/scripts/run_antigravity_agent.py \
         --project designs/<project_id> \
         --local-worker
     (Strips GEMINI_API_KEY from the child `gemini-api environments connect` process.)
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

def _detect_repo_root() -> Path:
    cand = Path(__file__).resolve().parent.parent.parent
    if (cand / "platform/scripts/config_loader.py").is_file():
        return cand
    cwd = Path.cwd().resolve()
    if (cwd / "platform/scripts/config_loader.py").is_file():
        return cwd
    raise FileNotFoundError("Could not locate OpenSUSI repository root containing platform/scripts/config_loader.py")


_ROOT_INIT = _detect_repo_root()
sys.path.insert(0, str(_ROOT_INIT / "platform/scripts"))

from config_loader import load_yaml, resolve_output_dir, resolve_project_dir

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com"
API_REVISION = "2026-05-20"
TERMINAL_STATUSES = {"completed", "failed", "incomplete", "cancelled"}


def api_request(
    method: str,
    url: str,
    api_key: str,
    payload: dict[str, Any] | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }
    if extra_headers:
        headers.update(extra_headers)
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} {method} {url}: {body}") from exc


def build_prompt(project_dir_rel: str, instruction: str) -> str:
    return f"""You are operating inside the OpenSUSI Aggregation Site workspace via a self-hosted Antigravity EDA environment.
Target project directory: {project_dir_rel}

Mandatory rules:
1. Read `AGENTS.md`, `tools/versions.yaml`, and the relevant skills under `.agents/skills/*/SKILL.md` before writing code.
2. Read `{project_dir_rel}/docs/design-spec.md` and `{project_dir_rel}/design.yaml`.
3. ONLY create or edit files inside `{project_dir_rel}/`. NEVER edit `.github/`, `tools/`, `.agents/`, `.gemini/`, `AGENTS.md`, `platform/`, `shuttle/`, or any other `designs/` directory.
4. Use `tr1um_os_sc_11t__BUF_X2` (`-pin Y`) for `set_driving_cell` in `{project_dir_rel}/constraints/timing.sdc`.
5. Run `bash platform/flow/run_all.sh --project {project_dir_rel}` and iterate on RTL, constraints, or testbench until `{project_dir_rel}/reports/summary.json` reports `"overall_status": "PASS"` across all 10 sign-off gates (`rtl_sim`, `synth`, `gl_sim`, `floorplan`, `route`, `precheck`, `drc`, `lvs`, `mdp_ip62`, `sta`).
6. Never waive or bypass DRC, LVS, Precheck, IP62, or testbench failures.

Designer instruction:
{instruction}
"""


def extract_output_text(interaction: dict[str, Any]) -> str:
    outputs = interaction.get("outputs") or []
    parts: list[str] = []
    for item in outputs:
        if isinstance(item, dict):
            if item.get("type") == "text" and item.get("text"):
                parts.append(str(item["text"]))
            elif "content" in item and isinstance(item["content"], str):
                parts.append(item["content"])
    if not parts and isinstance(interaction.get("output_text"), str):
        parts.append(interaction["output_text"])
    return "\n\n".join(parts).strip()


def start_worker(
    root: Path,
    env_key: str,
    worker_log_path: Path,
    docker_image: str | None,
    docker_platform: str | None,
    command_timeout: str,
) -> tuple[subprocess.Popen[bytes], str | None]:
    log_fp = worker_log_path.open("wb")

    if docker_image:
        container_name = f"opensusi-agy-worker-{os.getpid()}-{int(time.time())}"
        cmd = [
            "docker", "run", "--rm",
            "--name", container_name,
            "-v", f"{root}:/work",
            "-w", "/work",
            "-e", "FLOW_MODE=agy-worker",
            "-e", "GEMINI_ENVIRONMENT_KEY",
            "-e", "AGY_ROOT_DIR=/work",
            "-e", "AGY_WORKDIR=/work",
            "-e", f"AGY_COMMAND_TIMEOUT={command_timeout}",
        ]
        if docker_platform:
            cmd.extend(["--platform", docker_platform])
        cmd.append(docker_image)

        worker_env = dict(os.environ)
        worker_env.pop("GEMINI_API_KEY", None)
        worker_env["GEMINI_ENVIRONMENT_KEY"] = env_key
        print(f"Starting zero-secret Docker worker ({container_name}) using {docker_image}...", flush=True)
        proc = subprocess.Popen(cmd, env=worker_env, stdout=log_fp, stderr=subprocess.STDOUT)
        return proc, container_name

    # Local worker inside opensusi-eda container
    cmd = [
        "gemini-api", "environments", "connect",
        "--root-dir", str(root),
        "--workdir", str(root),
        "--command-timeout", command_timeout,
    ]
    worker_env = dict(os.environ)
    worker_env.pop("GEMINI_API_KEY", None)
    worker_env["GEMINI_ENVIRONMENT_KEY"] = env_key
    print(f"Starting local self-hosted worker in {root}...", flush=True)
    proc = subprocess.Popen(cmd, cwd=str(root), env=worker_env, stdout=log_fp, stderr=subprocess.STDOUT)
    return proc, None


def stop_worker(proc: subprocess.Popen[bytes] | None, container_name: str | None) -> None:
    if container_name:
        subprocess.run(["docker", "stop", "-t", "5", container_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if proc is not None and proc.poll() is None:
        try:
            proc.send_signal(signal.SIGTERM)
            proc.wait(timeout=10)
        except Exception:
            proc.kill()


def main() -> None:
    parser = argparse.ArgumentParser(description="Run OpenSUSI chip design via Antigravity Agent (Self-Hosted Environment)")
    parser.add_argument("--project", required=True, help="Project directory (e.g. designs/pwm4_ctrl)")
    parser.add_argument("--instruction", default="", help="Designer instruction or PR /gemini comment")
    parser.add_argument("--agent", default="", help="Override agent ID (default from tools/versions.yaml)")
    parser.add_argument("--model", default="", help="Override model ID (default from tools/versions.yaml)")
    parser.add_argument("--max-total-tokens", type=int, default=0, help="Override max_total_tokens budget")
    parser.add_argument("--timeout-sec", type=int, default=2400, help="Overall interaction timeout in seconds")
    parser.add_argument("--poll-interval-sec", type=int, default=5, help="Interaction polling interval in seconds")
    parser.add_argument("--command-timeout", default="10m", help="Per-command execute_bash timeout for worker")
    parser.add_argument("--docker-image", default="", help="Run worker in zero-secret Docker container using this image")
    parser.add_argument("--docker-platform", default="", help="Optional Docker --platform (e.g. linux/amd64)")
    parser.add_argument("--local-worker", action="store_true", help="Run gemini-api environments connect locally")
    parser.add_argument("--base-url", default=os.environ.get("GEMINI_API_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--dry-run", action="store_true", help="Print resolved config and request payload without calling API")
    args = parser.parse_args()

    root = _ROOT_INIT
    pdir = resolve_project_dir(args.project, root)
    out_dir = resolve_output_dir(pdir, root)
    project_dir_rel = str(pdir.relative_to(root))

    versions = load_yaml(root / "tools/versions.yaml")
    ai_cfg = versions.get("ai", {})

    agent_id = args.agent or os.environ.get("AGY_AGENT_ID") or ai_cfg.get("agent_id", "antigravity-preview-09-2026")
    model_id = args.model or os.environ.get("AGY_MODEL") or ai_cfg.get("antigravity_model", "gemini-4-hydrogen")
    max_tokens = args.max_total_tokens or int(os.environ.get("AGY_MAX_TOTAL_TOKENS", 0) or ai_cfg.get("max_total_tokens", 2000000))
    instruction = (
        args.instruction
        or os.environ.get("GEMINI_INSTRUCTION")
        or f"Implement the chip design from {project_dir_rel}/docs/design-spec.md and achieve PASS across all 10 sign-off gates."
    )

    prompt = build_prompt(project_dir_rel, instruction)
    interaction_payload = {
        "agent": agent_id,
        "environment": "<self_hosted_env_id>",
        "input": prompt,
        "agent_config": {
            "type": "antigravity",
            "model": model_id,
            "max_total_tokens": max_tokens,
        },
        "background": True,
    }

    if args.dry_run:
        print(json.dumps({
            "project_dir": project_dir_rel,
            "mode": "docker-worker" if args.docker_image else "local-worker",
            "docker_image": args.docker_image or None,
            "command_timeout": args.command_timeout,
            "interaction_payload": interaction_payload,
        }, indent=2))
        return

    if not args.docker_image and not args.local_worker:
        print("ERROR: Specify either --docker-image <image> or --local-worker.", file=sys.stderr)
        sys.exit(2)

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("ERROR: GEMINI_API_KEY environment variable is required for Antigravity Agent.", file=sys.stderr)
        sys.exit(2)

    (out_dir / "logs").mkdir(parents=True, exist_ok=True)
    (out_dir / "reports").mkdir(parents=True, exist_ok=True)
    worker_log_path = out_dir / "logs" / "agy_worker.log"
    agent_log_path = out_dir / "logs" / "antigravity_agent.log"
    usage_path = out_dir / "reports" / "ai_usage.json"

    base = args.base_url.rstrip("/")
    env_id: str | None = None
    worker_proc: subprocess.Popen[bytes] | None = None
    container_name: str | None = None
    started_at = datetime.now(timezone.utc).isoformat()

    try:
        # 1. Create ephemeral self-hosted environment
        print("=== [1/4] Creating Self-Hosted Antigravity Environment ===", flush=True)
        env_resp = api_request(
            "POST",
            f"{base}/v1beta/environments",
            api_key,
            payload={"mode": "self_hosted"},
        )
        env_id = env_resp.get("id")
        env_key = env_resp.get("environment_key") or env_resp.get("environmentKey")
        if not env_id or not env_key:
            raise RuntimeError(f"Unexpected environment creation response (missing id/environment_key): {list(env_resp.keys())}")
        print(f"  Environment ID : {env_id}", flush=True)

        # 2. Launch self-hosted worker (zero GEMINI_API_KEY exposure)
        print("=== [2/4] Launching Self-Hosted EDA Worker ===", flush=True)
        worker_proc, container_name = start_worker(
            root=root,
            env_key=env_key,
            worker_log_path=worker_log_path,
            docker_image=args.docker_image or None,
            docker_platform=args.docker_platform or None,
            command_timeout=args.command_timeout,
        )
        time.sleep(3)
        if worker_proc.poll() is not None:
            tail = worker_log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
            raise RuntimeError(f"Self-hosted worker exited prematurely (rc={worker_proc.returncode}):\n{tail}")

        # 3. Launch background Antigravity interaction
        print("=== [3/4] Starting Antigravity Agent Interaction ===", flush=True)
        print(f"  Agent          : {agent_id}", flush=True)
        print(f"  Model          : {model_id}", flush=True)
        print(f"  Token Budget   : {max_tokens}", flush=True)
        interaction_payload["environment"] = env_id
        created = api_request(
            "POST",
            f"{base}/v1beta/interactions",
            api_key,
            payload=interaction_payload,
            extra_headers={"Api-Revision": API_REVISION},
        )
        interaction_id = created.get("id")
        if not interaction_id:
            raise RuntimeError(f"Missing interaction id in response: {created}")
        print(f"  Interaction ID : {interaction_id}", flush=True)

        # 4. Poll until terminal status (resilient to transient HTTP/socket timeouts)
        print("=== [4/4] Polling Antigravity Interaction ===", flush=True)
        deadline = time.monotonic() + args.timeout_sec
        last_status = None
        final_resp = created
        consecutive_poll_errors = 0

        while True:
            try:
                final_resp = api_request(
                    "GET",
                    f"{base}/v1beta/interactions/{interaction_id}",
                    api_key,
                    extra_headers={"Api-Revision": API_REVISION},
                    timeout=30,
                )
                consecutive_poll_errors = 0
            except Exception as exc:
                consecutive_poll_errors += 1
                print(
                    f"  [{datetime.now(timezone.utc).strftime('%H:%M:%S')}Z] "
                    f"transient poll error ({consecutive_poll_errors}/12): {exc}",
                    file=sys.stderr,
                    flush=True,
                )
                if consecutive_poll_errors >= 12:
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Antigravity interaction {interaction_id} timed out after {args.timeout_sec}s")
                time.sleep(args.poll_interval_sec)
                continue

            status = str(final_resp.get("status", "unknown")).lower()
            if status != last_status:
                print(f"  [{datetime.now(timezone.utc).strftime('%H:%M:%S')}Z] status={status}", flush=True)
                last_status = status

            if status in TERMINAL_STATUSES:
                break

            if worker_proc.poll() is not None:
                tail = worker_log_path.read_text(encoding="utf-8", errors="replace")[-2000:]
                raise RuntimeError(f"Self-hosted worker died mid-interaction (rc={worker_proc.returncode}):\n{tail}")

            if time.monotonic() >= deadline:
                print("WARNING: Overall timeout reached; cancelling interaction...", file=sys.stderr, flush=True)
                try:
                    api_request(
                        "POST",
                        f"{base}/v1beta/interactions/{interaction_id}:cancel",
                        api_key,
                        payload={},
                        extra_headers={"Api-Revision": API_REVISION},
                    )
                except Exception as exc:
                    print(f"WARNING: Failed to cancel interaction: {exc}", file=sys.stderr)
                raise TimeoutError(f"Antigravity interaction {interaction_id} timed out after {args.timeout_sec}s")

            time.sleep(args.poll_interval_sec)

        output_text = extract_output_text(final_resp)
        finished_at = datetime.now(timezone.utc).isoformat()

        usage_record = {
            "harness": "antigravity-agent",
            "agent_id": agent_id,
            "model": model_id,
            "environment_id": env_id,
            "interaction_id": interaction_id,
            "status": final_resp.get("status"),
            "started_at_utc": started_at,
            "finished_at_utc": finished_at,
            "max_total_tokens": max_tokens,
            "usage": final_resp.get("usage"),
            "error": final_resp.get("error"),
        }
        usage_path.write_text(json.dumps(usage_record, indent=2) + "\n", encoding="utf-8")

        agent_log_path.write_text(
            f"# Antigravity Agent Transcript ({interaction_id})\n"
            f"status: {final_resp.get('status')}\n"
            f"model: {model_id}\n\n"
            f"{output_text}\n",
            encoding="utf-8",
        )

        print(f"Antigravity interaction finished: status={final_resp.get('status')}", flush=True)
        if output_text:
            print("--- Agent Final Response (tail) ---")
            print(output_text[-2000:])

        if str(final_resp.get("status", "")).lower() not in ("completed",):
            sys.exit(1)

    finally:
        stop_worker(worker_proc, container_name)
        if worker_log_path.is_file():
            wlog = worker_log_path.read_text(encoding="utf-8", errors="replace").strip()
            if wlog:
                print("--- Self-Hosted Worker Log (tail) ---", flush=True)
                print(wlog[-2000:], flush=True)
        if env_id:
            try:
                api_request("DELETE", f"{base}/v1beta/environments/{env_id}", api_key)
                print(f"Cleaned up ephemeral self-hosted environment {env_id}.", flush=True)
            except Exception as exc:
                print(f"WARNING: Failed to delete environment {env_id}: {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
