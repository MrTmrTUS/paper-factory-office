"""Đọc danh sách agent và lệnh từ thư mục kho (vault) lúc chạy.

Không cần PyYAML: frontmatter của agent Claude Code chỉ gồm các dòng `khóa: giá trị`.
"""
from __future__ import annotations

import re
from pathlib import Path

AGENT_SUBDIR = Path(".claude") / "agents"
COMMAND_SUBDIR = Path(".claude") / "commands"

# Màu frontmatter của Claude Code -> mã màu trên giao diện
COLOR_HEX = {
    "red": "#e5484d",
    "orange": "#f08c2e",
    "yellow": "#e6b422",
    "green": "#30a46c",
    "cyan": "#12a5b8",
    "blue": "#3e7bfa",
    "purple": "#8e4ec6",
    "pink": "#d6409f",
    "gray": "#8b8d98",
    "grey": "#8b8d98",
}
DEFAULT_COLORS = list(COLOR_HEX.values())


def parse_frontmatter(text: str) -> dict[str, str]:
    """Trả về dict các khóa trong khối --- ... --- đầu tệp (rỗng nếu không có)."""
    text = text.lstrip("﻿")
    if not text.startswith("---"):
        return {}
    lines = text.splitlines()
    out: dict[str, str] = {}
    key = None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", line)
        if m:
            key = m.group(1)
            val = m.group(2).strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            out[key] = val
        elif key and line.startswith((" ", "\t")):
            # giá trị nhiều dòng (ví dụ description gập dòng)
            out[key] = (out[key] + " " + line.strip()).strip()
    return out


def short_label(name: str, description: str) -> str:
    """Nhãn ngắn hiện trên bàn: câu đầu của description, bỏ phần 'của đội ...'."""
    first = re.split(r"(?<=[.!?])\s", description.strip(), maxsplit=1)[0].rstrip(".")
    first = re.sub(r"\s+(của|for)\s+(đội|the)\s+[\w-]+.*$", "", first, flags=re.I)
    first = re.sub(r"^(Agent|Subagent)\s+", "", first, flags=re.I)
    if len(first) > 30 and " và " in first:
        first = first.split(" và ")[0]
    if not first or len(first) > 48:
        return name
    return first[0].upper() + first[1:]


def load_agents(vault: Path, prefix: str = "pf-", labels: dict | None = None) -> list[dict]:
    """Quét đệ quy .claude/agents/ trong kho, lấy các agent có name bắt đầu bằng prefix."""
    labels = labels or {}
    base = vault / AGENT_SUBDIR
    agents = []
    if not base.is_dir():
        return agents
    for path in sorted(base.rglob("*.md")):
        try:
            fm = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        name = fm.get("name", "").strip()
        if not name or not name.startswith(prefix):
            continue  # tệp không có name là tài liệu, Claude Code cũng bỏ qua
        desc = fm.get("description", "")
        color = fm.get("color", "").lower()
        agents.append(
            {
                "id": name,
                "label": labels.get(name) or short_label(name, desc),
                "description": desc,
                "color": COLOR_HEX.get(color, color if color.startswith("#") else ""),
                "model": fm.get("model", ""),
                "tools": fm.get("tools", ""),
                "file": str(path.relative_to(vault)).replace("\\", "/"),
            }
        )
    for i, a in enumerate(agents):
        if not a["color"]:
            a["color"] = DEFAULT_COLORS[i % len(DEFAULT_COLORS)]
    return agents


def load_commands(vault: Path, names: list[str] | None = None) -> list[dict]:
    """Các lệnh /viet-bai-bao và /pf-* trong .claude/commands/ (đệ quy)."""
    base = vault / COMMAND_SUBDIR
    out = []
    if not base.is_dir():
        return out
    for path in sorted(base.rglob("*.md")):
        cmd = path.stem
        if names is not None and not any(cmd == n or cmd.startswith(n) for n in names):
            continue
        try:
            fm = parse_frontmatter(path.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            fm = {}
        out.append(
            {
                "command": "/" + cmd,
                "description": fm.get("description", ""),
                "hint": fm.get("argument-hint", ""),
            }
        )
    first = {"/viet-bai-bao": 0, "/pf-trang-thai": 1}
    out.sort(key=lambda c: (first.get(c["command"], 2), c["command"]))
    return out
