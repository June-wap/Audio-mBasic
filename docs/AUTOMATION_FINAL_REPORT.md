# Báo Cáo Cuối Cùng Tự Động Hóa & Hàng Đợi — V1.2 SCRIPT ONLY

- **Nhánh:** `codex/v12-final-d`
- **Module:** `backend/app/script_queue.py`
- **Kiểm thử:** `tests/test_script_queue.py`

## 1. Kiến trúc `backend/app/script_queue.py`
Module quản lý hàng đợi bền vững trên SQLite WAL cho phạm vi `SCRIPT ONLY` theo lược đồ:
`script_queue(story_id, strategy, state, run_at, owner, lease_until, error, updated)`.

Các chức năng đã triển khai:
- `ensure_table(q)`: Khởi tạo bảng `script_queue` và chỉ mục `idx_script_queue_state_run_at` nếu chưa tồn tại.
- `check_owner(q, sid, owner=None)`:
  - Khi `owner=None` (thao tác thủ công từ UI): chặn với `Fault("ownership", ..., 409)` nếu đang có worker giữ lease `RUNNING` còn hạn.
  - Khi `owner` được chỉ định (worker): xác minh đúng `state='RUNNING'`, đúng `owner`, và `lease_until > now`.
- `enqueue(...)` & `enqueue_batch(...)`: Đưa truyện đơn hoặc lô 5/10/20 truyện vào hàng đợi với thời gian giãn cách `stagger_seconds`; tự động chống trùng lặp (`deduplicated=True`) cho các truyện đang hoạt động hoặc đã `COMPLETED`.
- `claim(owner, now=None, lease_ttl=30.0)`: Nhận việc nguyên tử qua `transaction(True)`, hỗ trợ **crash recovery** (tự động thu hồi các dòng `RUNNING` có `lease_until <= now`).
- `heartbeat(story_id, owner, ...)` & `release(story_id, owner, next_state, ...)`: Gia hạn lease và giải phóng quyền sở hữu an toàn.
- `control(story_id, action, ...)`: Điều khiển `pause`, `resume`, `cancel`, `retry` theo máy trạng thái hợp lệ; trả `404` nếu không tìm thấy và `409` nếu chuyển trạng thái không hợp lệ.
- `recover_stale(now=None)`: Thu hồi hàng loạt các lease hết hạn về `WAITING_RETRY`.
- `disk_usage(path=None, warn_gb=2.0, critical_gb=0.5)`: Kiểm tra dung lượng trống ổ đĩa và dung lượng thư mục `DATA`, trả về mức `ok` / `warning` / `critical` kèm cảnh báo tiếng Việt.

## 2. Kết quả kiểm thử
- `tests/test_script_queue.py`: **6/6 tests passed** (0.80s) — bao gồm enqueue & deduplication, batch staggered, claim/heartbeat/check_owner/release, crash recovery (`claim` & `recover_stale`), pause/resume/cancel/retry, và cảnh báo dung lượng đĩa.
- `tests/test_script_local.py`: **3/3 tests passed** (baseline không hồi quy).
