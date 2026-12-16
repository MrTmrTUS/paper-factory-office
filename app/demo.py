"""Chế độ chạy thử: giả lập một lượt đi qua P0–P9 để xem giao diện, không gọi Claude, không tốn usage.

Nội dung dưới đây là kịch bản minh họa, không phải kết quả thật.
"""
from __future__ import annotations

import threading
import time
from typing import Callable

# (bước, [nhóm việc chạy song song], điểm duyệt, lời điều phối viên ở điểm duyệt)
# mỗi việc: (agent, mô tả việc, [các hoạt động])
SCRIPT = [
    ("P0", [[("coordinator", "", ["Chạy: python -I .claude/skills/paper-factory/scripts/pf_project.py init --field demo",
                                  "Ghi project.md", "Ghi pf-state.json"])]], None, None),
    ("P1", [
        [("pf-librarian", "Lập gói ngữ cảnh cho P1", ["Đọc index trường", "Tìm trong kho: source card", "Ghi ctx-P1.md"])],
        [("pf-ideation", "Vòng câu hỏi bản lề", ["Đọc ctx-P1.md", "Ghi research-charter.md"]),
         ("pf-literature", "Scoping review sơ bộ", ["Tìm trên web: OpenAlex", "Ghi literature-matrix.csv"])],
    ], "CP1",
     "**Điểm duyệt CP1.** Mình đề xuất vấn đề nghiên cứu và 2 RQ trong `10-problem/research-charter.md`. "
     "Loại bài: nghiên cứu thực nghiệm. Anh duyệt, hay muốn sửa RQ nào?"),
    ("P2", [
        [("pf-ideation", "Theory map và giả thuyết", ["Ghi theory-map.md", "Ghi construct-dictionary.md"])],
        [("pf-writer", "Contribution statement và dàn ý", ["Đọc theory-map.md", "Ghi outline.md", "Ghi claim-evidence.csv"]),
         ("pf-citation-checker", "Kiểm tồn tại tài liệu", ["Chạy: python -I pf_verify_refs.py verify", "Ghi verification.csv"])],
        [("pf-reviewer", "Soát nhanh dàn ý", ["Đọc outline.md", "Ghi review-outline.md"])],
    ], "CP2",
     "**Điểm duyệt CP2.** Dàn ý và contribution statement đã xong; 3 giả thuyết; 18/20 tài liệu VERIFIED, "
     "2 tài liệu chưa tìm thấy DOI. Anh duyệt dàn ý chứ?"),
    ("P3", [
        [("pf-methodologist", "Design brief và analysis plan", ["Tìm trên web: EQUATOR", "Ghi design-brief.md", "Ghi analysis-plan.md"])],
    ], "CP3", "**Điểm duyệt CP3.** Thiết kế khảo sát cắt ngang, cỡ mẫu tối thiểu theo tính toán trong design brief, "
              "hướng dẫn báo cáo STROBE. Anh duyệt để khóa analysis plan nhé?"),
    ("P4", [
        [("pf-analyst", "Bức tranh dữ liệu", ["Đọc data/raw", "Ghi dataset-card.md", "Ghi data-picture.md"])],
    ], "CP4", "**Điểm duyệt CP4.** Bức tranh dữ liệu: dữ liệu sạch, ít thiếu. Có 3 hướng bài khả dĩ trong `data-picture.md`. Anh chọn hướng nào?"),
    ("P4", [
        [("pf-analyst", "Chạy theo plan đã khóa", ["Chạy: python src/main.py --seed 42", "Ghi run-metadata.json", "Ghi results-summary.md"])],
    ], "CP5", "**Điểm duyệt CP5.** Kết quả chính và mức khẳng định cho phép ở `results-summary.md`. Anh chọn phân tích nào vào bài?"),
    ("P5", [
        [("pf-journal-scout", "Shortlist tạp chí", ["Tìm trên web: scope tạp chí", "Mở trang scimagojr.com", "Ghi journal-shortlist.md"])],
    ], "CP6", "**Điểm duyệt CP6.** Shortlist 4 tạp chí kèm scope, chỉ mục, APC và thời gian phản hồi. Anh chọn tạp chí đích nào?"),
    ("P6", [
        [("pf-librarian", "Gói ngữ cảnh cho Methods", ["Ghi ctx-P6-methods.md"])],
        [("pf-writer", "Viết Methods", ["Đọc analysis-plan.md", "Ghi draft/methods.md"])],
        [("pf-citation-checker", "Kiểm trích dẫn của Methods", ["Chạy: python -I pf_audit_draft.py draft/methods.md"])],
    ], None, None),
    ("P7", [
        [("pf-reviewer", "Phản biện vòng 1", ["Đọc draft/", "Ghi review-report-r1.md"]),
         ("pf-citation-checker", "Audit trích dẫn bốn lớp", ["Mở trang api.crossref.org", "Ghi citation-audit.md"])],
    ], "CP7", "**Điểm duyệt CP7.** Reviewer nêu 2 mục Chặn nộp, 5 mục Nên sửa. Anh chọn mục nào sửa ở vòng này?"),
    ("P8", [
        [("pf-submission", "Hồ sơ nộp", ["Đọc journal-card.md", "Ghi cover-letter.md", "Ghi declarations.md", "Ghi submission-checklist.md"])],
    ], "CP8", "**Điểm duyệt CP8.** Hồ sơ nộp đã sẵn sàng trong `submission/`. Anh tự nộp trên hệ thống của tạp chí."),
    ("P9", [
        [("pf-submission", "Ma trận phản hồi reviewer", ["Đọc decision-letter.md", "Ghi response-matrix.md"]),
         ("pf-reviewer", "Soát mức đáp ứng", ["Ghi review-response.md"])],
    ], "CP9", "**Điểm duyệt CP9.** Thư trả lời reviewer đã có bản nháp. Anh duyệt hướng trả lời từng nhận xét nhé?"),
]


class DemoRun:
    def __init__(self, emit: Callable[[dict], None], wait_reply: Callable[[], str | None], speed: float = 1.0):
        self.emit = emit
        self.wait_reply = wait_reply
        self.delay = 0.8 / max(speed, 0.1)
        self.stopped = False

    def stop(self) -> None:
        self.stopped = True

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _sleep(self, k: float = 1.0) -> bool:
        end = time.time() + self.delay * k
        while time.time() < end:
            if self.stopped:
                return False
            time.sleep(0.05)
        return True

    def _run(self) -> None:
        self.emit({"kind": "session", "session_id": "demo", "model": "demo", "loaded_agents": [], "missing_agents": []})
        for stage, groups, cp, question in SCRIPT:
            if self.stopped:
                return
            self.emit({"kind": "stage", "stage": stage, "source": "demo"})
            for group in groups:
                for agent, task, _ in group:
                    if agent != "coordinator":
                        self.emit({"kind": "activity", "agent": "coordinator", "text": f"Giao việc: {task}"})
                        self.emit({"kind": "agent_status", "agent": agent, "status": "working", "task": task})
                if not self._sleep(0.6):
                    return
                longest = max(len(acts) for _, _, acts in group)
                for i in range(longest):
                    for agent, _, acts in group:
                        if i < len(acts):
                            self.emit({"kind": "activity", "agent": agent, "text": acts[i]})
                    if not self._sleep():
                        return
                for agent, task, _ in group:
                    if agent != "coordinator":
                        self.emit({"kind": "agent_status", "agent": agent, "status": "done", "task": ""})
                        self.emit({"kind": "message", "agent": agent, "text": f"Xong: {task.lower()}."})
                if not self._sleep(0.4):
                    return
            if cp:
                self.emit({"kind": "message", "agent": "coordinator", "text": question})
                self.emit({"kind": "turn_end", "ok": True, "text": question, "checkpoint": cp,
                           "cost_usd": 0, "session_id": "demo", "denials": []})
                answer = self.wait_reply()
                if answer is None or self.stopped:
                    return
                self.emit({"kind": "turn_start", "prompt": answer})
        text = "Đã đi hết P0–P9 trong chế độ chạy thử. Bấm Chạy thật khi anh sẵn sàng."
        self.emit({"kind": "message", "agent": "coordinator", "text": text})
        self.emit({"kind": "turn_end", "ok": True, "text": text, "checkpoint": None, "cost_usd": 0,
                   "session_id": "demo", "denials": [], "final": True})
