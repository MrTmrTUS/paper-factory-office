"""Văn phòng agent paper-factory: máy chủ web cục bộ (chỉ thư viện chuẩn của Python).

Chạy:  python app/server.py --vault "D:\\duong\\dan\\kho"      (chạy thật với Claude Code)
       python app/server.py --demo                              (chạy thử, không cần Claude)
Rồi mở http://127.0.0.1:8765
"""
from __future__ import annotations

import argparse
import json
import queue
import secrets
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agents import load_agents, load_commands  # noqa: E402
from claude_runner import ClaudeRun, StreamTranslator, find_claude, find_state_stage  # noqa: E402
from demo import DemoRun  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
CONFIG_FILE = ROOT / "config.local.json"
LOG_DIR = ROOT / "logs"
DEMO_VAULT = ROOT / "demo-vault"
PIPELINE = json.loads((ROOT / "app" / "pipeline.json").read_text(encoding="utf-8"))

DEFAULT_SETTINGS = {
    "vault": "",
    "permission_mode": "acceptEdits",
    "model": "",
    "claude_path": "",
    "allowed_tools": [
        "Read", "Grep", "Glob", "Write", "Edit", "Task", "Agent", "Skill",
        "WebSearch", "WebFetch", "Bash(python *)", "Bash(py *)",
    ],
    "last_session_id": "",
    "demo_speed": 1.0,
}
MAX_EVENTS = 8000
TOKEN = secrets.token_urlsafe(24)


def sse_safe(text: str) -> str:
    return text.replace("\r", "")


class Office:
    """Trạng thái chung: cài đặt, agent, lượt chạy hiện tại, nhật ký sự kiện."""

    def __init__(self, settings: dict, demo_default: bool):
        self.lock = threading.RLock()
        self.cond = threading.Condition(self.lock)
        self.settings = settings
        self.demo_default = demo_default
        self.events: list[dict] = []
        self.seq = 0
        self.status = "idle"  # idle | running | waiting | error
        self.mode = "demo" if demo_default else "real"
        self.run = None
        self.translator: StreamTranslator | None = None
        self.session_id: str | None = None
        self.got_turn_end = False
        self.demo_replies: "queue.Queue[str | None]" = queue.Queue()
        self.logfile = None
        self.agents: list[dict] = []
        self.reload_agents()

    # ---- agent và lệnh ----------------------------------------------------
    def vault_path(self, mode: str | None = None) -> Path:
        mode = mode or self.mode
        if mode == "demo":
            return DEMO_VAULT
        return Path(self.settings.get("vault") or ".").expanduser()

    def reload_agents(self) -> None:
        vault = self.vault_path()
        self.agents = load_agents(vault, PIPELINE.get("agent_prefix", "pf-"), PIPELINE.get("labels"))
        if not self.agents and self.mode == "real":
            # Chưa chọn kho: vẫn hiện văn phòng mẫu để anh thấy bố cục
            self.agents = load_agents(DEMO_VAULT, PIPELINE.get("agent_prefix", "pf-"), PIPELINE.get("labels"))
            for a in self.agents:
                a["placeholder"] = True

    def public_config(self) -> dict:
        vault = self.vault_path("real")
        real_ok = (vault / ".claude" / "agents").is_dir() and bool(self.settings.get("vault"))
        return {
            "mode": self.mode,
            "status": self.status,
            "session_id": self.session_id,
            "agents": [PIPELINE["coordinator"]] + self.agents,
            "commands": load_commands(self.vault_path(), PIPELINE.get("commands")),
            "pipeline": {k: PIPELINE[k] for k in ("stages", "checkpoints")},
            "settings": {k: v for k, v in self.settings.items()},
            "vault_ok": real_ok,
            "claude_found": bool(find_claude(self.settings.get("claude_path") or None)),
        }

    # ---- sự kiện ----------------------------------------------------------
    def emit(self, ev: dict) -> None:
        with self.cond:
            self.seq += 1
            ev = dict(ev, seq=self.seq, at=datetime.now().strftime("%H:%M:%S"))
            self.events.append(ev)
            if len(self.events) > MAX_EVENTS:
                self.events = self.events[-MAX_EVENTS:]
            self._on_event(ev)
            self.cond.notify_all()
        if self.logfile:
            try:
                self.logfile.write(json.dumps(ev, ensure_ascii=False) + "\n")
                self.logfile.flush()
            except OSError:
                pass

    def _on_event(self, ev: dict) -> None:
        k = ev["kind"]
        if k == "session" and ev.get("session_id") and ev["session_id"] != "demo":
            self.session_id = ev["session_id"]
        elif k == "turn_end":
            self.got_turn_end = True
            self.status = "idle" if ev.get("final") else "waiting"
            sid = ev.get("session_id")
            if sid and sid != "demo":
                self.session_id = sid
                self.settings["last_session_id"] = sid
                save_settings(self.settings)
        elif k == "turn_start":
            self.status = "running"
        self.events[-1]["office_status"] = self.status

    def emit_status(self) -> None:
        self.emit({"kind": "status", "status": self.status, "mode": self.mode})

    # ---- điều khiển lượt chạy --------------------------------------------
    def start(self, mode: str, prompt: str, resume: bool) -> None:
        with self.lock:
            if self.status == "running":
                raise RuntimeError("Đang có một lượt chạy. Bấm Dừng trước.")
            if self.run:
                self.run.stop()
            self.mode = mode
            self.reload_agents()
            self.events = []
            self.session_id = self.settings.get("last_session_id") if (resume and mode == "real") else None
            self._open_log()
        self.emit({"kind": "reset", "mode": mode, "agents": [PIPELINE["coordinator"]] + self.agents})
        if mode == "demo":
            self.demo_replies = queue.Queue()
            self.status = "running"
            self.emit({"kind": "turn_start", "prompt": prompt or "(chạy thử)"})
            self.run = DemoRun(self.emit, self._wait_demo_reply, float(self.settings.get("demo_speed") or 1))
            self.run.start()
            return
        if not prompt.strip():
            raise ValueError("Nhập lệnh hoặc ý tưởng để bắt đầu.")
        self._start_real(prompt, self.session_id)

    def _start_real(self, prompt: str, resume_id: str | None) -> None:
        vault = self.vault_path("real")
        if not self.settings.get("vault") or not vault.is_dir():
            raise ValueError("Chưa chọn thư mục kho, hoặc thư mục không tồn tại. Mở Cài đặt để chọn.")
        if self.translator is None or resume_id is None:
            self.translator = StreamTranslator(self.agents, PIPELINE, self.emit)
        first = prompt.strip().split()[0] if prompt.strip() else ""
        st = PIPELINE.get("command_stage", {}).get(first)
        if st:
            self.translator.set_stage(st, "command")
        self.got_turn_end = False
        self.status = "running"
        self.emit({"kind": "turn_start", "prompt": prompt})
        run = ClaudeRun(vault, prompt, self.settings, self.translator, self.emit, self._on_exit)
        self.run = run
        try:
            run.start(resume_id)
        except Exception:
            self.status = "error"
            raise

    def _on_exit(self, code: int) -> None:
        run = self.run
        if run is not None and getattr(run, "stopped", False):
            self.status = "idle"
            self.emit({"kind": "stopped", "text": "Đã dừng lượt chạy."})
            return
        if not self.got_turn_end:
            self.status = "error"
            self.emit({"kind": "error", "text": f"Claude Code dừng (mã {code}) mà không trả kết quả. Xem dòng nhật ký màu đỏ."})
            return
        stage = find_state_stage(self.vault_path("real"), [s["id"] for s in PIPELINE["stages"]])
        if stage and self.translator:
            self.translator.set_stage(stage, "pf-state")
        self.emit_status()

    def reply(self, text: str) -> None:
        if not text.strip():
            raise ValueError("Câu trả lời đang trống.")
        if self.status == "running":
            raise RuntimeError("Đội đang làm. Chờ tới điểm duyệt rồi trả lời.")
        if self.mode == "demo":
            if self.status != "waiting":
                raise RuntimeError("Lượt chạy thử đã xong. Bấm Bắt đầu để chạy lại.")
            self.demo_replies.put(text)
            return
        sid = self.session_id or self.settings.get("last_session_id")
        if not sid:
            raise RuntimeError("Chưa có phiên nào để trả lời. Bấm Bắt đầu.")
        self._start_real(text, sid)

    def _wait_demo_reply(self) -> str | None:
        while True:
            try:
                return self.demo_replies.get(timeout=0.5)
            except queue.Empty:
                if self.run is None or getattr(self.run, "stopped", False):
                    return None

    def stop(self) -> None:
        run = self.run
        if run:
            run.stop()
        if self.mode == "demo":
            self.demo_replies.put(None)
            self.status = "idle"
            self.emit({"kind": "stopped", "text": "Đã dừng lượt chạy thử."})

    def _open_log(self) -> None:
        try:
            LOG_DIR.mkdir(exist_ok=True)
            if self.logfile:
                self.logfile.close()
            name = datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{self.mode}.jsonl"
            self.logfile = open(LOG_DIR / name, "a", encoding="utf-8")
        except OSError:
            self.logfile = None


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    if CONFIG_FILE.exists():
        try:
            s.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            pass
    return s


def save_settings(s: dict) -> None:
    try:
        CONFIG_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


OFFICE: Office  # gán trong main()
ALLOWED_HOSTS: set[str] = set()
STATIC_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
                ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}


class Handler(BaseHTTPRequestHandler):
    server_version = "PaperFactoryOffice/1.0"

    def log_message(self, fmt, *args):  # yên lặng trên console
        pass

    # ---- bảo vệ: chỉ trang của chính app gọi được API --------------------
    def _host_ok(self) -> bool:
        return self.headers.get("Host", "") in ALLOWED_HOSTS

    def _token_ok(self, query: dict) -> bool:
        tok = self.headers.get("X-PF-Token") or (query.get("token") or [""])[0]
        return secrets.compare_digest(tok, TOKEN)

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if ctype.startswith("text/html"):
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def do_GET(self):
        if not self._host_ok():
            return self._send(HTTPStatus.FORBIDDEN, b"forbidden", "text/plain")
        url = urlparse(self.path)
        q = parse_qs(url.query)
        if url.path in ("/", "/index.html"):
            html = (WEB / "index.html").read_text(encoding="utf-8").replace("__PF_TOKEN__", TOKEN)
            return self._send(200, html.encode("utf-8"), STATIC_TYPES[".html"])
        if url.path.startswith("/static/"):
            name = url.path[len("/static/"):]
            f = (WEB / name).resolve()
            if f.parent != WEB.resolve() or not f.is_file() or f.suffix not in STATIC_TYPES:
                return self._send(404, b"not found", "text/plain")
            return self._send(200, f.read_bytes(), STATIC_TYPES[f.suffix])
        if not self._token_ok(q):
            return self._send(HTTPStatus.FORBIDDEN, b"forbidden", "text/plain")
        if url.path == "/api/config":
            return self._json(OFFICE.public_config())
        if url.path == "/api/events":
            return self._sse(int((q.get("after") or ["0"])[0] or 0))
        return self._send(404, b"not found", "text/plain")

    def _sse(self, after: int) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        last = after
        try:
            while True:
                with OFFICE.cond:
                    pending = [e for e in OFFICE.events if e["seq"] > last]
                    if not pending:
                        OFFICE.cond.wait(timeout=15)
                        pending = [e for e in OFFICE.events if e["seq"] > last]
                if pending:
                    for e in pending:
                        data = sse_safe(json.dumps(e, ensure_ascii=False))
                        self.wfile.write(f"id: {e['seq']}\ndata: {data}\n\n".encode("utf-8"))
                        last = e["seq"]
                else:
                    self.wfile.write(b": ping\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            return

    def do_POST(self):
        if not self._host_ok() or not self._token_ok({}):
            return self._send(HTTPStatus.FORBIDDEN, b"forbidden", "text/plain")
        if (self.headers.get("Content-Type") or "").split(";")[0] != "application/json":
            return self._send(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, b"json only", "text/plain")
        n = int(self.headers.get("Content-Length") or 0)
        if n > 1_000_000:
            return self._send(413, b"too large", "text/plain")
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "JSON không hợp lệ"}, 400)
        path = urlparse(self.path).path
        try:
            if path == "/api/start":
                mode = "demo" if body.get("mode") == "demo" else "real"
                OFFICE.start(mode, str(body.get("prompt", "")), bool(body.get("resume")))
            elif path == "/api/reply":
                OFFICE.reply(str(body.get("text", "")))
            elif path == "/api/stop":
                OFFICE.stop()
            elif path == "/api/settings":
                self._update_settings(body)
            else:
                return self._send(404, b"not found", "text/plain")
        except (ValueError, RuntimeError, FileNotFoundError, OSError) as exc:
            return self._json({"error": str(exc)}, 400)
        return self._json({"ok": True, "config": OFFICE.public_config()})

    def _update_settings(self, body: dict) -> None:
        s = OFFICE.settings
        if "vault" in body:
            v = str(body["vault"]).strip().strip('"')
            if v and not Path(v).expanduser().is_dir():
                raise ValueError(f"Không thấy thư mục: {v}")
            if v != s.get("vault"):
                s["last_session_id"] = ""
            s["vault"] = v
        if body.get("permission_mode") in ("default", "acceptEdits", "plan", "bypassPermissions", "dontAsk", "auto"):
            s["permission_mode"] = body["permission_mode"]
        if "model" in body:
            s["model"] = str(body["model"]).strip()
        if "claude_path" in body:
            s["claude_path"] = str(body["claude_path"]).strip().strip('"')
        if isinstance(body.get("allowed_tools"), list):
            s["allowed_tools"] = [str(t).strip() for t in body["allowed_tools"] if str(t).strip()]
        if "demo_speed" in body:
            try:
                s["demo_speed"] = max(0.25, min(4.0, float(body["demo_speed"])))
            except (TypeError, ValueError):
                pass
        save_settings(s)
        if OFFICE.status != "running":
            if body.get("mode") in ("real", "demo"):
                OFFICE.mode = body["mode"]
            OFFICE.reload_agents()


def main() -> None:
    global OFFICE
    ap = argparse.ArgumentParser(description="Văn phòng agent paper-factory")
    ap.add_argument("--vault", help="Thư mục kho có .claude/agents/paper-factory/")
    ap.add_argument("--demo", action="store_true", help="Mở ở chế độ chạy thử")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="Không tự mở trình duyệt")
    args = ap.parse_args()

    settings = load_settings()
    if args.vault:
        v = Path(args.vault).expanduser()
        if not v.is_dir():
            sys.exit(f"Không thấy thư mục kho: {v}")
        if str(v) != settings.get("vault"):
            settings["last_session_id"] = ""
        settings["vault"] = str(v.resolve())
        save_settings(settings)

    OFFICE = Office(settings, demo_default=args.demo or not settings.get("vault"))
    ALLOWED_HOSTS.update({f"127.0.0.1:{args.port}", f"localhost:{args.port}"})
    httpd = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    httpd.daemon_threads = True
    url = f"http://127.0.0.1:{args.port}"
    print("=" * 60)
    print(" Văn phòng agent paper-factory")
    print(f" Mở trình duyệt tại: {url}")
    print(f" Kho: {settings.get('vault') or '(chưa chọn, đang ở chế độ chạy thử)'}")
    print(f" Claude Code: {find_claude(settings.get('claude_path') or None) or 'KHÔNG TÌM THẤY'}")
    print(" Tắt: nhấn Ctrl+C trong cửa sổ này")
    print("=" * 60)
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nĐang tắt…")
        if OFFICE.run:
            OFFICE.run.stop()
        time.sleep(0.2)


if __name__ == "__main__":
    main()
