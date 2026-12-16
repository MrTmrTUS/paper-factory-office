"""Chạy Claude Code ở chế độ nền (`claude -p --output-format stream-json`) trong thư mục kho
và dịch luồng sự kiện của nó thành sự kiện cho văn phòng: agent nào đang làm, đang ở bước nào,
điều phối viên đang hỏi gì.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import threading
from pathlib import Path
from typing import Callable

SUBAGENT_TOOLS = {"Task", "Agent"}
STAGE_RE = re.compile(r"\bP([0-9])\b")
CP_RE = re.compile(r"\bCP\s?([1-9])\b")
UNSAFE_WIN_ARG = re.compile(r'[%"^&|<>\r\n]')


def _base(p: str) -> str:
    return re.split(r"[\\/]", str(p).rstrip("/\\"))[-1] or str(p)


def summarize_tool(name: str, inp: dict) -> str:
    """Một dòng ngắn mô tả việc một công cụ đang làm, hiện ở bong bóng trên bàn."""
    inp = inp or {}
    if name == "Read":
        return "Đọc " + _base(inp.get("file_path", ""))
    if name in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        return "Ghi " + _base(inp.get("file_path", inp.get("notebook_path", "")))
    if name == "Bash":
        cmd = " ".join(str(inp.get("command", "")).split())
        return "Chạy: " + (cmd[:70] + "…" if len(cmd) > 70 else cmd)
    if name == "Grep":
        return "Tìm trong kho: " + str(inp.get("pattern", ""))[:50]
    if name == "Glob":
        return "Liệt kê tệp: " + str(inp.get("pattern", ""))[:50]
    if name == "WebSearch":
        return "Tìm trên web: " + str(inp.get("query", ""))[:60]
    if name == "WebFetch":
        url = str(inp.get("url", ""))
        host = re.sub(r"^https?://", "", url).split("/")[0]
        return "Mở trang " + host
    if name == "Skill":
        return "Dùng skill " + str(inp.get("skill", inp.get("command", "")))
    if name in ("TodoWrite", "TaskCreate", "TaskUpdate"):
        return "Cập nhật danh sách việc"
    return "Dùng " + name


class StreamTranslator:
    """Biến sự kiện stream-json của Claude Code thành sự kiện văn phòng (dict có khóa `kind`)."""

    def __init__(self, agents: list[dict], pipeline: dict, emit: Callable[[dict], None]):
        self.agent_ids = [a["id"] for a in agents]
        self.pipeline = pipeline
        self.emit = emit
        self.coord = pipeline["coordinator"]["id"]
        self.active: dict[str, str] = {}  # tool_use_id của lệnh giao việc -> agent id
        self.stage: str | None = None
        self.session_id: str | None = None
        self.last_text: str = ""
        self.stage_ids = [s["id"] for s in pipeline["stages"]]

    # ---- bước -------------------------------------------------------------
    def set_stage(self, stage: str | None, source: str) -> None:
        if stage and stage in self.stage_ids and stage != self.stage:
            self.stage = stage
            self.emit({"kind": "stage", "stage": stage, "source": source})

    def _match_agent(self, text: str) -> str | None:
        text = text or ""
        for aid in sorted(self.agent_ids, key=len, reverse=True):
            if aid in text:
                return aid
        return None

    def _agent_of(self, parent_id: str | None) -> str:
        if parent_id and parent_id in self.active:
            return self.active[parent_id]
        return self.coord

    # ---- xử lý từng dòng --------------------------------------------------
    def feed_line(self, line: str) -> None:
        line = line.strip()
        if not line:
            return
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            self.emit({"kind": "log", "text": line[:300]})
            return
        self.feed(ev)

    def feed(self, ev: dict) -> None:
        t = ev.get("type")
        if t == "system" and ev.get("subtype") == "init":
            self.session_id = ev.get("session_id")
            loaded = [a for a in ev.get("agents", []) if isinstance(a, str)]
            self.emit(
                {
                    "kind": "session",
                    "session_id": self.session_id,
                    "model": ev.get("model"),
                    "permission_mode": ev.get("permissionMode"),
                    "loaded_agents": loaded,
                    "missing_agents": [a for a in self.agent_ids if loaded and a not in loaded],
                }
            )
            return
        if t == "assistant":
            self._assistant(ev)
            return
        if t == "user":
            self._user(ev)
            return
        if t == "result":
            self._result(ev)
            return

    def _assistant(self, ev: dict) -> None:
        msg = ev.get("message") or {}
        content = msg.get("content")
        if not isinstance(content, list):
            return
        who = self._agent_of(ev.get("parent_tool_use_id"))
        for block in content:
            bt = block.get("type")
            if bt == "text" and block.get("text", "").strip():
                text = block["text"]
                if who == self.coord:
                    self.last_text = text
                self.emit({"kind": "message", "agent": who, "text": text})
            elif bt == "tool_use":
                name = block.get("name", "")
                inp = block.get("input") or {}
                if name in SUBAGENT_TOOLS:
                    self._start_subagent(block["id"], inp)
                    continue
                self.emit({"kind": "activity", "agent": who, "text": summarize_tool(name, inp)})
                if name == "Bash":
                    self._watch_bash(str(inp.get("command", "")))

    def _start_subagent(self, tool_id: str, inp: dict) -> None:
        sub = str(inp.get("subagent_type", ""))
        desc = str(inp.get("description", ""))
        aid = None
        for cand in self.agent_ids:
            if sub == cand or sub.endswith(":" + cand) or sub.endswith("/" + cand):
                aid = cand
        if aid is None:  # chế độ dự phòng: agent chung được giao vai pf-*
            aid = self._match_agent(desc) or self._match_agent(str(inp.get("prompt", ""))[:2000])
        if aid is None:
            aid = self.coord
        self.active[tool_id] = aid
        if self.stage is None:
            self.set_stage(self.pipeline.get("agent_stage_hint", {}).get(aid), "agent")
        self.emit({"kind": "agent_status", "agent": aid, "status": "working", "task": desc or sub})

    def _watch_bash(self, cmd: str) -> None:
        if "pf_project.py" not in cmd:
            return
        m = re.search(r"pf_project\.py\s+(stage|checkpoint|gate)\b(.*)", cmd)
        if not m:
            return
        rest = m.group(2)
        if m.group(1) == "stage":
            s = STAGE_RE.search(rest)
            if s:
                self.set_stage("P" + s.group(1), "pf_project")
        cp = CP_RE.search(rest)
        if cp:
            self.emit({"kind": "checkpoint_mark", "checkpoint": "CP" + cp.group(1)})

    def _user(self, ev: dict) -> None:
        msg = ev.get("message") or {}
        content = msg.get("content")
        if not isinstance(content, list):
            return
        for block in content:
            if block.get("type") != "tool_result":
                continue
            tid = block.get("tool_use_id")
            if tid in self.active:
                aid = self.active.pop(tid)
                status = "error" if block.get("is_error") else "done"
                still = aid in self.active.values()
                if not still:
                    self.emit({"kind": "agent_status", "agent": aid, "status": status, "task": ""})

    def _result(self, ev: dict) -> None:
        for tid, aid in list(self.active.items()):
            self.emit({"kind": "agent_status", "agent": aid, "status": "done", "task": ""})
        self.active.clear()
        text = ev.get("result") or self.last_text or ""
        cps = CP_RE.findall(text)
        denials = []
        for d in ev.get("permission_denials") or []:
            if isinstance(d, dict):
                denials.append({"tool": d.get("tool_name", ""), "input": json.dumps(d.get("tool_input", {}), ensure_ascii=False)[:200]})
        self.emit(
            {
                "kind": "turn_end",
                "ok": not ev.get("is_error", False),
                "text": text,
                "checkpoint": ("CP" + cps[-1]) if cps else None,
                "cost_usd": ev.get("total_cost_usd"),
                "session_id": ev.get("session_id") or self.session_id,
                "denials": denials,
            }
        )


def find_claude(explicit: str | None = None) -> str | None:
    if explicit:
        return explicit if Path(explicit).exists() or shutil.which(explicit) else None
    return shutil.which("claude")


class ClaudeRun:
    """Một lượt chạy `claude -p`. Prompt đi qua stdin để không vướng lỗi trích dẫn trên Windows."""

    def __init__(self, vault: Path, prompt: str, settings: dict, translator: StreamTranslator,
                 emit: Callable[[dict], None], on_exit: Callable[[int], None]):
        self.vault = vault
        self.prompt = prompt
        self.settings = settings
        self.tr = translator
        self.emit = emit
        self.on_exit = on_exit
        self.proc: subprocess.Popen | None = None
        self.stopped = False

    def build_args(self, exe: str, resume: str | None) -> list[str]:
        s = self.settings
        args = [exe, "-p", "--output-format", "stream-json", "--verbose"]
        mode = s.get("permission_mode") or "acceptEdits"
        if mode != "default":
            args += ["--permission-mode", mode]
        if s.get("model"):
            args += ["--model", s["model"]]
        tools = [t.strip() for t in s.get("allowed_tools", []) if t and t.strip()]
        if tools:
            args += ["--allowedTools", *tools]
        if resume:
            args += ["--resume", resume]
        if os.name == "nt" and exe.lower().endswith((".cmd", ".bat")):
            bad = [a for a in args[1:] if UNSAFE_WIN_ARG.search(a)]
            if bad:
                raise ValueError("Tham số có ký tự không an toàn khi chạy qua .cmd: " + ", ".join(bad))
        return args

    def start(self, resume: str | None) -> None:
        exe = find_claude(self.settings.get("claude_path") or None)
        if not exe:
            raise FileNotFoundError("Không tìm thấy lệnh `claude`. Cài Claude Code rồi mở lại cửa sổ lệnh.")
        args = self.build_args(exe, resume)
        kw: dict = {}
        if os.name == "nt":
            kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        else:
            kw["start_new_session"] = True
        self.proc = subprocess.Popen(
            args, cwd=str(self.vault), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, **kw,
        )
        threading.Thread(target=self._feed_stdin, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        threading.Thread(target=self._read_stdout, daemon=True).start()

    def _feed_stdin(self) -> None:
        try:
            assert self.proc and self.proc.stdin
            self.proc.stdin.write(self.prompt.encode("utf-8"))
            self.proc.stdin.close()
        except OSError:
            pass

    def _read_stderr(self) -> None:
        assert self.proc and self.proc.stderr
        for raw in self.proc.stderr:
            line = raw.decode("utf-8", errors="replace").rstrip()
            if line:
                self.emit({"kind": "log", "text": line[:500], "stream": "stderr"})

    def _read_stdout(self) -> None:
        assert self.proc and self.proc.stdout
        for raw in self.proc.stdout:
            try:
                self.tr.feed_line(raw.decode("utf-8", errors="replace"))
            except Exception as exc:  # một dòng lạ không được làm hỏng cả lượt chạy
                self.emit({"kind": "log", "text": f"Lỗi đọc sự kiện: {exc}"})
        code = self.proc.wait()
        self.on_exit(code)

    def stop(self) -> None:
        self.stopped = True
        p = self.proc
        if not p or p.poll() is not None:
            return
        try:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
            else:
                os.killpg(p.pid, signal.SIGTERM)
        except Exception:
            p.kill()


def find_state_stage(vault: Path, stage_ids: list[str]) -> str | None:
    """Đọc bước hiện tại từ pf-state.json mới sửa gần nhất trong projects/ (nếu đọc được)."""
    root = vault / "projects"
    if not root.is_dir():
        return None
    files = sorted(root.rglob("pf-state.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for f in files[:1]:
        try:
            data = json.loads(f.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            return None
        found: list[str] = []

        def walk(o, key=""):
            if isinstance(o, dict):
                for k, v in o.items():
                    walk(v, str(k).lower())
            elif isinstance(o, str) and ("stage" in key or "buoc" in key or "step" in key):
                m = STAGE_RE.search(o)
                if m and ("P" + m.group(1)) in stage_ids:
                    found.append("P" + m.group(1))

        walk(data)
        return found[0] if found else None
    return None
