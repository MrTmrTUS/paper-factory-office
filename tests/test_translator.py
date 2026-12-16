"""Kiểm phần dịch luồng sự kiện Claude Code. Chạy: python -m unittest discover tests"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))

from agents import load_agents, parse_frontmatter  # noqa: E402
from claude_runner import StreamTranslator, summarize_tool  # noqa: E402

PIPELINE = json.loads((ROOT / "app" / "pipeline.json").read_text(encoding="utf-8"))
AGENTS = load_agents(ROOT / "demo-vault")


def lines():
    yield {"type": "system", "subtype": "init", "session_id": "s1", "model": "m",
           "agents": ["general-purpose", "pf-librarian", "pf-writer"]}
    yield {"type": "assistant", "parent_tool_use_id": None, "message": {"content": [
        {"type": "text", "text": "Bắt đầu P1."},
        {"type": "tool_use", "id": "b1", "name": "Bash",
         "input": {"command": "python -I .claude/skills/paper-factory/scripts/pf_project.py stage --state x P1"}},
        {"type": "tool_use", "id": "t1", "name": "Task",
         "input": {"subagent_type": "pf-librarian", "description": "Gói ngữ cảnh P1", "prompt": "..."}},
        {"type": "tool_use", "id": "t2", "name": "Agent",
         "input": {"subagent_type": "general-purpose", "description": "Vai pf-ideation: vòng hỏi", "prompt": "..."}},
    ]}}
    yield {"type": "assistant", "parent_tool_use_id": "t1", "message": {"content": [
        {"type": "tool_use", "id": "r1", "name": "Read", "input": {"file_path": "C:\\kho\\index.md"}}]}}
    yield {"type": "user", "parent_tool_use_id": None, "message": {"content": [
        {"type": "tool_result", "tool_use_id": "t1", "content": "xong"}]}}
    yield {"type": "result", "subtype": "success", "is_error": False, "session_id": "s1",
           "result": "Điểm duyệt CP1: anh duyệt RQ nhé?", "total_cost_usd": 0.12,
           "permission_denials": [{"tool_name": "WebFetch", "tool_input": {"url": "https://x"}}]}


class TranslatorTest(unittest.TestCase):
    def run_stream(self):
        out = []
        tr = StreamTranslator(AGENTS, PIPELINE, out.append)
        for ev in lines():
            tr.feed_line(json.dumps(ev, ensure_ascii=False))
        tr.feed_line("không phải json")
        return out

    def test_flow(self):
        out = self.run_stream()
        kinds = [e["kind"] for e in out]
        sess = out[0]
        self.assertEqual(sess["kind"], "session")
        self.assertIn("pf-analyst", sess["missing_agents"])
        self.assertIn({"kind": "stage", "stage": "P1", "source": "pf_project"}, out)
        working = [e for e in out if e["kind"] == "agent_status" and e["status"] == "working"]
        self.assertEqual([e["agent"] for e in working], ["pf-librarian", "pf-ideation"])
        act = [e for e in out if e["kind"] == "activity" and e["agent"] == "pf-librarian"]
        self.assertEqual(act[0]["text"], "Đọc index.md")
        done = [e for e in out if e["kind"] == "agent_status" and e["status"] == "done"]
        self.assertEqual(done[0]["agent"], "pf-librarian")
        end = [e for e in out if e["kind"] == "turn_end"][0]
        self.assertEqual(end["checkpoint"], "CP1")
        self.assertEqual(end["denials"][0]["tool"], "WebFetch")
        self.assertEqual(kinds[-1], "log")

    def test_frontmatter(self):
        fm = parse_frontmatter('\ufeff---\nname: pf-x\ndescription: "Một: hai"\ncolor: red\n---\nbody')
        self.assertEqual(fm, {"name": "pf-x", "description": "Một: hai", "color": "red"})
        self.assertEqual(parse_frontmatter("không có"), {})

    def test_summaries(self):
        self.assertTrue(summarize_tool("WebFetch", {"url": "https://api.crossref.org/works"}).endswith("api.crossref.org"))
        self.assertTrue(summarize_tool("Bash", {"command": "x" * 200}).endswith("…"))


if __name__ == "__main__":
    unittest.main()
