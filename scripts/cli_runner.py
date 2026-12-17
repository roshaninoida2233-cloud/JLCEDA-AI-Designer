#!/usr/bin/env python3
"""V1.0 Core CLI Runner & Environment Safety Guard for JLCEDA Pro / EasyEDA Pro.

Implements:
- Executable discovery (lceda-pro / easyeda-pro across Windows, WSL, macOS, Linux)
- Safe APP_PROJECT_DIR path validation with symlink resolution (realpath) and forward slashes
- Automatic pre-modification backup snapshots
- Dual-envelope JSON verification (outer CLI `ok` + inner `invoke` / `format validate` `value`)
- Credential-scrubbed JSON step evidence persistence
- Idempotent timeout handling & `--code-file` / `--args` invocation contract
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

SENSITIVE_KEY_RE = re.compile(r"(token|secret|password|passwd|apikey|api_key|cookie|authorization)", re.I)

CANDIDATE_BINARIES = [
    "lceda-pro",
    "easyeda-pro",
    "C:/Program Files/lceda-pro/lceda-pro.exe",
    "C:/Program Files/easyeda-pro/easyeda-pro.exe",
    "D:/Program Files/lceda-pro/lceda-pro.exe",
    "D:/Program Files/easyeda-pro/easyeda-pro.exe",
    "/mnt/c/Program Files/lceda-pro/lceda-pro.exe",
    "/mnt/c/Program Files/easyeda-pro/easyeda-pro.exe",
    "/Applications/LCEDA-Pro.app/Contents/MacOS/lceda-pro",
    "/Applications/EasyEDA-Pro.app/Contents/MacOS/easyeda-pro",
]


def to_forward_slashes(path: str | Path) -> str:
    """Normalize any OS path to forward slashes as required by JLCEDA CLI."""
    return str(path).replace("\\", "/")


def scrub_credentials(data: Any) -> Any:
    """Recursively redact sensitive keys before writing JSON evidence."""
    if isinstance(data, dict):
        out = {}
        for k, v in data.items():
            if SENSITIVE_KEY_RE.search(str(k)):
                out[k] = "***REDACTED***"
            else:
                out[k] = scrub_credentials(v)
        return out
    if isinstance(data, list):
        return [scrub_credentials(x) for x in data]
    return data


def locate_executable(explicit_bin: str | None = None) -> str:
    """Locate lceda-pro or easyeda-pro executable without downloading anything."""
    candidates = [explicit_bin] if explicit_bin else []
    env_bin = os.environ.get("JLCEDA_PRO_BIN")
    if env_bin:
        candidates.append(env_bin)
    candidates.extend(CANDIDATE_BINARIES)

    # Also check Windows %LOCALAPPDATA% / %USERPROFILE% if present
    for env_key in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
        base = os.environ.get(env_key)
        if base:
            for folder, exe in (("lceda-pro", "lceda-pro.exe"), ("easyeda-pro", "easyeda-pro.exe")):
                candidates.append(str(Path(base) / folder / exe))

    for cand in candidates:
        if not cand:
            continue
        found = shutil.which(cand)
        if found:
            return to_forward_slashes(found)
        p = Path(cand)
        if p.is_file():
            return to_forward_slashes(p)

    raise FileNotFoundError(
        "未找到嘉立创 EDA 专业版桌面客户端可执行文件（lceda-pro / easyeda-pro）。"
        "请先手动安装或通过 --bin / JLCEDA_PRO_BIN 指定路径（严禁自动下载二进制）。"
    )


def discover_config_json_paths() -> list[Path]:
    """Find candidate config.json files for domestic & overseas editions."""
    home = Path.home()
    docs = [
        home / "Documents" / "LCEDA-Pro" / "config.json",
        home / "Documents" / "EasyEDA-Pro" / "config.json",
    ]
    userprofile = os.environ.get("USERPROFILE")
    if userprofile:
        up = Path(userprofile)
        docs.extend(
            [
                up / "Documents" / "LCEDA-Pro" / "config.json",
                up / "Documents" / "EasyEDA-Pro" / "config.json",
            ]
        )
    seen: set[Path] = set()
    result: list[Path] = []
    for p in docs:
        rp = p.resolve() if p.exists() else p
        if rp not in seen and p.is_file():
            seen.add(rp)
            result.append(p)
    return result


def load_allowed_project_dirs(extra_allowed: list[str] | None = None) -> list[Path]:
    """Read APP_PROJECT_DIR from local config.json and resolve symlinks."""
    allowed: list[Path] = []
    for cfg_path in discover_config_json_paths():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            dirs = cfg.get("APP_PROJECT_DIR", [])
            if isinstance(dirs, list):
                for d in dirs:
                    if isinstance(d, str) and d.strip():
                        allowed.append(Path(d).resolve())
        except (OSError, json.JSONDecodeError):
            continue
    for d in extra_allowed or []:
        allowed.append(Path(d).resolve())
    return allowed


def verify_writable_project_path(target: str | Path, allowed_roots: list[Path]) -> str:
    """Resolve symlinks and confirm target resides strictly inside APP_PROJECT_DIR."""
    if not allowed_roots:
        raise PermissionError(
            "未读取到任何许可的 APP_PROJECT_DIR 目录，拒绝写入。请先核对 config.json 或传入授权目录。"
        )
    resolved_target = Path(target).resolve()
    for root in allowed_roots:
        resolved_root = root.resolve()
        try:
            resolved_target.relative_to(resolved_root)
            return to_forward_slashes(resolved_target)
        except ValueError:
            continue
    roots_str = ", ".join(to_forward_slashes(r) for r in allowed_roots)
    raise PermissionError(
        f"目标路径 '{to_forward_slashes(resolved_target)}' 不在许可的 APP_PROJECT_DIR 白名单内: [{roots_str}]"
    )


def backup_existing_project(project_dir: str | Path, backup_root: str | Path | None = None) -> str | None:
    """Create a timestamped restorable copy before modifying an existing .eprj3 project."""
    src = Path(project_dir).resolve()
    if not src.exists():
        return None
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dst_parent = Path(backup_root).resolve() if backup_root else src.parent / ".jlceda_backups"
    dst_parent.mkdir(parents=True, exist_ok=True)
    dst = dst_parent / f"{src.name}_backup_{ts}"
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)
    return to_forward_slashes(dst)


@dataclass
class CliCallResult:
    exit_code: int
    outer_ok: bool
    business_ok: bool
    envelope: dict[str, Any]
    raw_stdout: str
    raw_stderr: str
    evidence_file: str | None = None


def evaluate_envelope(command_args: list[str], envelope: dict[str, Any]) -> tuple[bool, bool]:
    """Check outer CLI `ok` AND nested business `ok` for `invoke` / `format validate`."""
    outer_ok = bool(envelope.get("ok") is True)
    if not outer_ok:
        return False, False

    val = envelope.get("value")
    # `format validate` returns outer ok:true even when validation fails (`value.ok: false`)
    if len(command_args) >= 2 and command_args[0] == "format" and command_args[1] == "validate":
        biz_ok = isinstance(val, dict) and bool(val.get("ok") is True)
        return True, biz_ok

    # `invoke` returns outer ok:true as long as JS didn't throw uncaught; check nested { ok: false }
    if len(command_args) >= 1 and command_args[0] == "invoke":
        if isinstance(val, dict) and val.get("ok") is False:
            return True, False
        return True, True

    return True, True


class JlcedaCliRunner:
    """Safe wrapper around lceda-pro / easyeda-pro CLI."""

    def __init__(
        self,
        binary: str | None = None,
        evidence_dir: str | Path | None = None,
        dry_run: bool = False,
    ) -> None:
        self.dry_run = dry_run
        self.binary = binary or ("lceda-pro" if dry_run else locate_executable())
        self.evidence_dir = Path(evidence_dir) if evidence_dir else None
        if self.evidence_dir:
            self.evidence_dir.mkdir(parents=True, exist_ok=True)
        self._step_counter = 0

    def _save_evidence(self, label: str, args: list[str], payload: dict[str, Any]) -> str | None:
        if not self.evidence_dir:
            return None
        self._step_counter += 1
        safe_label = re.sub(r"[^a-zA-Z0-9_-]+", "_", label).strip("_") or "step"
        fname = f"{self._step_counter:03d}_{safe_label}.json"
        fpath = self.evidence_dir / fname
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "command": [self.binary, *scrub_credentials(args)],
            "response": scrub_credentials(payload),
        }
        fpath.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return to_forward_slashes(fpath)

    def run(self, args: list[str], label: str = "cmd", timeout_sec: int = 90) -> CliCallResult:
        if self.dry_run:
            mock_env = {"ok": True, "value": {"dryRun": True, "args": args}, "logs": [], "durationMs": 0}
            ev = self._save_evidence(label, args, mock_env)
            return CliCallResult(0, True, True, mock_env, json.dumps(mock_env), "", ev)

        proc = subprocess.run(
            [self.binary, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
            check=False,
        )
        stdout = proc.stdout.strip()
        try:
            envelope = json.loads(stdout) if stdout.startswith("{") else {"ok": proc.returncode == 0, "text": stdout}
        except json.JSONDecodeError:
            envelope = {"ok": False, "parseError": True, "raw": stdout}

        outer_ok, biz_ok = evaluate_envelope(args, envelope)
        ev = self._save_evidence(label, args, envelope)
        return CliCallResult(proc.returncode, outer_ok, biz_ok, envelope, proc.stdout, proc.stderr, ev)

    def invoke_js(
        self,
        session_id: str,
        code: str | None = None,
        code_file: str | Path | None = None,
        fn_args: dict[str, Any] | None = None,
        timeout_ms: int = 120000,
        label: str = "invoke",
    ) -> CliCallResult:
        """Execute JS inside a target session using --code-file to avoid OS 32KB command-line limits."""
        if fn_args is not None and not isinstance(fn_args, dict):
            raise ValueError("--args 必须是 JSON 对象 (dict)")

        temp_file: Path | None = None
        try:
            if code_file:
                js_path = to_forward_slashes(Path(code_file).resolve())
            elif code is not None:
                fd, tmp_name = tempfile.mkstemp(prefix="jlceda_invoke_", suffix=".js")
                os.close(fd)
                temp_file = Path(tmp_name)
                temp_file.write_text(code, encoding="utf-8")
                js_path = to_forward_slashes(temp_file)
            else:
                raise ValueError("必须提供 code 或 code_file")

            cmd = ["invoke", "--session", session_id, "--code-file", js_path, "--timeout", str(timeout_ms)]
            if fn_args is not None:
                cmd.extend(["--args", json.dumps(fn_args, ensure_ascii=False)])

            wall_timeout = max(30, int(timeout_ms / 1000) + 15)
            return self.run(cmd, label=label, timeout_sec=wall_timeout)
        finally:
            if temp_file and temp_file.exists():
                try:
                    temp_file.unlink()
                except OSError:
                    pass

    def preflight(self) -> dict[str, Any]:
        """Standard V1.0 preflight: --help, doctor, mode query, session list, config.json check."""
        help_res = self.run(["--help"], label="preflight_help")
        doc_res = self.run(["doctor"], label="preflight_doctor")
        mode_res = self.run(["mode", "query"], label="preflight_mode")
        sess_res = self.run(["session", "list"], label="preflight_sessions")
        allowed_dirs = [to_forward_slashes(p) for p in load_allowed_project_dirs()]
        return {
            "binary": self.binary,
            "helpHeader": (help_res.raw_stdout.splitlines()[0] if help_res.raw_stdout else ""),
            "doctor": doc_res.envelope,
            "mode": mode_res.envelope,
            "sessions": sess_res.envelope,
            "allowedProjectDirs": allowed_dirs,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="JLCEDA Pro V1.0 Safe CLI Runner & Preflight Checker")
    parser.add_argument("--bin", help="Explicit path to lceda-pro / easyeda-pro")
    parser.add_argument("--evidence-dir", help="Directory to persist scrubbed JSON step evidence")
    parser.add_argument("--dry-run", action="store_true", help="Run without invoking local desktop binary")
    sub = parser.add_subparsers(dest="action", required=True)

    sub.add_parser("preflight", help="Run --help, doctor, mode query, session list, and APP_PROJECT_DIR check")

    p_check = sub.add_parser("check-path", help="Validate target path against APP_PROJECT_DIR whitelist")
    p_check.add_argument("--target", required=True, help="Target project directory or file path")
    p_check.add_argument("--allow-root", action="append", default=[], help="Extra allowed root for testing")

    p_bkp = sub.add_parser("backup", help="Create restorable timestamped backup of an existing project")
    p_bkp.add_argument("--project", required=True, help="Existing .eprj3 folder path")
    p_bkp.add_argument("--backup-root", help="Optional backup destination root")

    args = parser.parse_args()

    if args.action == "preflight":
        runner = JlcedaCliRunner(binary=args.bin, evidence_dir=args.evidence_dir, dry_run=args.dry_run)
        print(json.dumps(runner.preflight(), ensure_ascii=False, indent=2))
    elif args.action == "check-path":
        roots = load_allowed_project_dirs(args.allow_root)
        safe = verify_writable_project_path(args.target, roots)
        print(json.dumps({"ok": True, "resolvedPath": safe}, ensure_ascii=False))
    elif args.action == "backup":
        bkp = backup_existing_project(args.project, args.backup_root)
        print(json.dumps({"ok": True, "backupPath": bkp}, ensure_ascii=False))


if __name__ == "__main__":
    main()
