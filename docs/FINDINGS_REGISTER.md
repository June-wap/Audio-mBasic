## 15/12/2026 · Vá đoạn và đối chứng Qwen Local

Qwen đã chạy P08, xuất hai finding High trong đó một chưa xác minh. P07 và P10 chưa chạy. Chưa có điều kiện đo hiệu quả vá đoạn trên model thật hoặc xác nhận schema P08 mới giảm báo sai. Giữ yêu cầu bằng chứng và không tự hạ severity để mở gate.

## 15/12/2026 · Kiểm soát P06, P08 và P10

CR-QA-001, CR-QA-002, CR-QA-003 đã triển khai và có test. CR-QA-001 chặn lặp nguyên văn theo đơn vị phân tách khoảng trắng. Với độ tương đồng từ 98%, chỉ chặn nếu ngữ cảnh của mọi chứng cứ High/Critical đều còn nguyên. Mức tương đồng cao vẫn có thể là sửa nhỏ đúng yêu cầu. P08 chưa chứng minh giảm báo sai khi chạy thật. Việc Gemma đưa hồi hai vào Chương 1 vẫn là finding mở.

## 14/12/2026 · Tiếp nhận benchmark Local Antigravity

BUG-LOCAL-01 đóng với import evidence và ca hồi quy. Mâu thuẫn thời điểm hồi chuông trong chính kế hoạch được sửa cho lượt mới. Cần xác minh lại C01, U06/LD03, P10-ECHO và P08-OVERFLAG. Đối với P10, đo diff và xác minh từng finding mục tiêu đã được sửa. Đối với P08, chỉ đánh lỗi thiếu thông tin nếu đến hạn payoff hoặc vi phạm sự kiện bắt buộc. Các High/Critical chưa xác minh vẫn chặn theo chính sách hiện tại.

## 14/12/2026 · V1.2 Hybrid và Antigravity

Đã xử lý tại 0e64aaa việc ràng buộc ref vault, chống hai advance đồng thời trong cùng tiến trình, provenance ZIP, trùng bằng chứng và lưu ledger khi backup. Tại 2665966 sửa lời gọi Q2 lệch chữ ký và lỗi dựng lại chỉ dẫn Q1 từ registry thay vì snapshot. Tại f84a90e audit đúng diff bàn giao, giữ giới hạn 6 file CR và kiểm tra ancestry. Còn 9 High/Critical chưa xác minh của bản cũ. CI 49234223448 tại d75bc42 thất bại do timeout chờ audio trong bài V1.1 MOCK, 350 đạt và 1 lỗi. Không hạ tiêu chí test. Chưa xác minh quyền GPT hoặc mức phí project Gemini thực tế.

# Finding V1.2
Bằng chứng gốc ở `V1_2_INTEGRATION_STATUS.md`, `docs/INDEPENDENT_QA_REPORT.md` và `docs/REAL_LOCAL_STORY_REPORT.md`.
- `V12-033` (HIGH), `V12-034` (MEDIUM), `V12-035` (HIGH), `V12-E01` (HIGH), `V12-E02` (HIGH): **CLOSED_OFFLINE**.
- `V12-037` (Ollama Local Only): **CLOSED_LOCAL** (`cloud.disabled=true` với `OLLAMA_NO_CLOUD=1`, `OLLAMA_CONTEXT_LENGTH=32768`, `gemma3:4b` khớp digest).
- `V12-039` (Windows CI): **PASS** trên `10d2678` ([run 49218297389](https://github.com/June-wap/Audio-mBasic/actions/runs/49218297389)); đang cập nhật CI cho các commit sửa lỗi 4B mới nhất.
- `V12-038` (Truyện thật 30/45/60 phút): **PARTIAL / BLOCKED_AT_QC** — Truyện 30 phút thật *Gốm Vong Sinh* đã chạy toàn tuyến 7 chương (`6.545` từ, `28,46` phút ước tính, `$0`), nhưng bị chặn trung thực tại Quality Gate (`67/100 < 85`, còn `high/critical` sau 2 vòng `P10`). Chờ Owner đọc thử bản thảo và quyết định hướng xử lý trước khi mở 45/60p và Wave 4.
- `V12-040` (Account LIVE quota): **BLOCKED_NEEDS_OWNER_ACTION** (`LIVE_INFERENCE_ENABLED = False`, chờ Owner đăng nhập & duyệt hạn mức).
