# Văn phòng paper-factory

Giao diện web chạy trên máy anh để điều khiển và theo dõi đội 10 agent `pf-*` viết bài báo. Mỗi agent ngồi một bàn trong văn phòng; agent nào đang làm thì sáng đèn và hiện việc đang làm; băng-rôn đỏ ở trên cho biết đang ở bước nào (P0–P9); tới điểm duyệt CP1–CP9 thì đội dừng, anh đọc và bấm **Duyệt, làm tiếp** hoặc gõ điều cần sửa.

![Văn phòng paper-factory](docs/office-preview.png)

- Không cần cài thêm thư viện: chỉ dùng Python có sẵn (anh đang có Python 3.11).
- Đọc danh sách agent **từ kho của anh lúc chạy** (`.claude/agents/paper-factory/*.md`), nên sửa hay thêm agent thì văn phòng tự cập nhật. Repo này **không chứa** agent thật của anh.
- Chạy Claude Code ở chế độ nền (`claude -p`) **ngay trong thư mục kho**, nên skill `paper-factory`, các lệnh `/viet-bai-bao`, `/pf-*` và cả 10 agent được nạp như khi anh tự mở Claude Code.
- Có **chế độ chạy thử**: giả lập cả quy trình để xem giao diện, không gọi Claude, không tốn usage.

## 1. Cần có

| Thứ | Kiểm bằng lệnh (gõ trong PowerShell hoặc cmd) |
|---|---|
| Windows 10 hoặc 11 | |
| Python 3.9 trở lên | `py --version` hoặc `python --version` |
| Claude Code đã cài và đã đăng nhập | `claude --version`, rồi `claude` một lần để chắc đã đăng nhập |
| Kho có đội agent | thư mục kho có `.claude\agents\paper-factory\` |

Chế độ chạy thử chỉ cần Python.

## 2. Tải về

Repo đang để riêng tư, nên anh tải bằng tài khoản GitHub của anh.

**Cách 1, dễ nhất:** mở trang repo trên GitHub (đã đăng nhập) → nút xanh **Code** → **Download ZIP** → giải nén, ví dụ vào `D:\paper-factory-office`.

**Cách 2, dùng git** (cập nhật về sau chỉ cần `git pull`):

```bat
cd /d D:\
git clone https://github.com/MrTmrTUS/paper-factory-office.git
```

Lần đầu Windows sẽ mở cửa sổ đăng nhập GitHub.

## 3. Chạy thử (không cần Claude)

Bấm đúp **`chay-thu.bat`**. Cửa sổ đen hiện địa chỉ, trình duyệt tự mở `http://127.0.0.1:8765`. Bấm **Bắt đầu chạy thử**, xem các agent làm việc, và ở mỗi điểm duyệt bấm **Duyệt, làm tiếp**.

Hoặc gõ tay:

```bat
cd /d D:\paper-factory-office
py app\server.py --demo
```

Tắt: bấm Ctrl+C trong cửa sổ đen, hoặc đóng cửa sổ đó.

## 4. Chạy thật với đội agent của anh

1. Bấm đúp **`chay.bat`** (hoặc `py app\server.py --vault "D:\duong\dan\toi\kho"`).
2. Trên giao diện, bấm **Chạy thật**. Lần đầu, cửa sổ **Cài đặt** mở ra: dán đường dẫn thư mục kho (thư mục có `.claude\agents\paper-factory\`), bấm **Lưu**. Văn phòng hiện đúng 10 agent đọc từ kho.
3. Chọn lệnh (mặc định `/viet-bai-bao`), gõ mô tả ý tưởng hoặc mã dự án, bấm **Bắt đầu**.
4. Theo dõi: bàn sáng là agent đang làm; bong bóng trên đầu là thao tác hiện tại (đọc tệp nào, chạy lệnh gì); cột phải là nhật ký đầy đủ. Bấm vào một bàn để xem mô tả agent và hoạt động gần đây.
5. Khi điều phối viên dừng ở điểm duyệt (hoặc cần anh trả lời), thẻ vàng **Điểm duyệt CPn** hiện câu hỏi. Bấm **Duyệt, làm tiếp**, hoặc gõ ý kiến rồi **Gửi trả lời** (Ctrl+Enter cũng gửi). Đội làm tiếp đúng phiên đó.
6. Đóng app giữa chừng cũng không sao: lần sau tích **Làm tiếp phiên trước** khi bấm Bắt đầu.

Đường dẫn kho, quyền và phiên gần nhất được lưu trong `config.local.json` cạnh app (không đưa lên GitHub).

## 5. Quyền của Claude khi chạy nền (đọc kỹ)

Khi chạy nền, Claude Code **không hỏi được anh** "cho phép chạy lệnh này không?". Thao tác nào chưa được phép sẽ bị chặn và đội báo lại. Vì vậy app cho anh đặt trước trong **Cài đặt**:

- **Chế độ quyền**: mặc định `acceptEdits` (tự ghi và sửa tệp trong kho; các lệnh khác chỉ chạy nếu có trong danh sách cho phép). `plan` chỉ đọc và lập kế hoạch. `bypassPermissions` bỏ mọi kiểm tra; chỉ dùng khi anh chắc chắn.
- **Công cụ được phép** (mỗi dòng một mục, cú pháp của Claude Code). Mặc định: `Read`, `Grep`, `Glob`, `Write`, `Edit`, `Task`, `Agent`, `Skill`, `WebSearch`, `WebFetch`, `Bash(python *)`, `Bash(py *)`. Các script `pf_*.py` chạy bằng `python -I ...` nên đã nằm trong `Bash(python *)`.
- Danh sách cho phép trong `.claude\settings.json` của kho vẫn có hiệu lực song song.

Nếu một thao tác bị chặn, thẻ vàng phía trên cột phải ghi tên công cụ bị chặn. Thêm nó vào danh sách (ví dụ `Bash(git *)`), bấm Lưu, rồi trả lời "Làm lại bước vừa rồi".

## 6. App biết agent nào đang làm và đang ở bước nào bằng cách nào

- **Agent đang làm**: mỗi lần điều phối viên giao việc (công cụ `Task`/`Agent` với `subagent_type: pf-...`), bàn đó sáng lên; khi agent trả kết quả, bàn hiện dấu ✓. Nếu phiên không nạp được agent `pf-*` và điều phối viên dùng chế độ dự phòng, app đoán agent theo tên `pf-...` trong mô tả việc.
- **Bước P0–P9**, theo thứ tự ưu tiên: lệnh `pf_project.py stage ... Pn` mà điều phối viên chạy; trường có chữ `stage` trong `pf-state.json` mới sửa gần nhất trong `projects\`; lệnh anh chọn (ví dụ `/pf-thiet-ke` là P3); agent đầu tiên được giao việc.
- **Điểm duyệt**: khi điều phối viên dừng chờ anh, app lấy mã `CPn` trong câu hỏi cuối.

Bước, tên bước và điểm duyệt nằm trong `app\pipeline.json`; sửa ở đó nếu anh đổi `SKILL.md`. Muốn đặt nhãn riêng cho một bàn, thêm vào mục `"labels"`, ví dụ `"pf-reviewer": "Phản biện khoa học"`.

## 7. Dữ liệu và an toàn

- App chỉ mở cổng trên `127.0.0.1` (chỉ máy anh truy cập được) và mỗi lần chạy tạo một mã bí mật mới, nên trang web khác không gọi được app.
- Nội dung chạy chỉ ở máy anh: nhật ký mỗi lượt lưu ở thư mục `logs\` cạnh app. Xóa thư mục này bất cứ lúc nào.
- App không gửi gì ra ngoài; Claude Code gửi tới Anthropic như khi anh dùng Claude Code thường ngày.

## 8. Lỗi hay gặp

| Hiện tượng | Cách xử lý |
|---|---|
| `'py' is not recognized` và `'python' is not recognized` | Cài Python từ python.org, tích **Add python.exe to PATH**. |
| Cài đặt báo "Chưa tìm thấy lệnh claude" | Mở cửa sổ lệnh mới sau khi cài Claude Code; hoặc gõ `where claude` rồi dán đường dẫn đó vào ô **Đường dẫn lệnh claude**. |
| Nhật ký hiện dòng đỏ, lượt chạy dừng ngay | Thường là Claude Code chưa đăng nhập: mở `claude` một lần trong cửa sổ lệnh để đăng nhập. |
| Thẻ vàng "không nạp được agent" | Kiểm frontmatter của agent; điều phối viên sẽ dùng chế độ dự phòng của `SKILL.md`. |
| Lệnh `/viet-bai-bao` không được nhận | Chọn **(gõ tự do)** và gõ "Chạy đội agent viết bài: ..." |
| Cổng 8765 đang bận | `py app\server.py --port 8800` |
| Đường dẫn kho có dấu ngoặc đơn | Dán đường dẫn trong **Cài đặt** thay vì gõ sau `chay.bat`. |

## 9. Giới hạn hiện tại

- Đã kiểm trên máy chủ Linux: chế độ chạy thử đi đủ P0–P9 và 9 điểm duyệt; chế độ chạy thật được kiểm với một chương trình giả lập luồng sự kiện của Claude Code và với 10 tệp agent của anh. **Chưa chạy với Claude Code thật trên Windows của anh**, nên lần đầu nên thử một bước nhỏ (ví dụ `/pf-trang-thai`).
- Mỗi lần anh trả lời là một lượt `claude -p --resume <phiên>`. Câu hỏi dạng nút bấm của Claude Code (AskUserQuestion) không hiện được ở chế độ nền; điều phối viên sẽ hỏi bằng chữ và anh trả lời ở thẻ điểm duyệt.
- Bước hiện tại là suy ra từ các dấu hiệu ở mục 6, nên có lúc trễ một nhịp.
- Chi phí hiện trong nhật ký là ước tính của Claude Code; với gói thuê bao, đó không phải số tiền bị trừ.

## 10. Cấu trúc

```text
app/server.py          máy chủ web (thư viện chuẩn), điều khiển lượt chạy
app/claude_runner.py   gọi `claude -p --output-format stream-json`, dịch sự kiện thành trạng thái văn phòng
app/agents.py          đọc frontmatter agent và lệnh trong kho
app/demo.py            kịch bản chạy thử
app/pipeline.json      bước P0–P9, điểm duyệt, gợi ý bước theo lệnh và agent
web/                   giao diện (HTML, CSS, JS thuần; văn phòng vẽ bằng SVG)
demo-vault/            10 agent mẫu rút gọn cho chạy thử (không phải agent thật)
tests/                 kiểm phần dịch sự kiện: py -m unittest discover tests
chay.bat, chay-thu.bat lối tắt chạy trên Windows
```
