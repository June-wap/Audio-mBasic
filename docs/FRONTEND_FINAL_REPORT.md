# Báo Cáo Cuối Cùng Frontend — V1.2 SCRIPT ONLY

- **Nhánh:** `codex/v12-final-d`
- **Phạm vi:** Giao diện Xưởng Kịch Bản (`SCRIPT ONLY`), không có bất kỳ thành phần TTS / Audio / Video nào.

## 1. Các tệp đã cập nhật / bổ sung
- `frontend/src/scriptTypes.ts`: Định nghĩa kiểu dữ liệu và hằng số V1.2 (`ExecutionMode`, `Strategy`, `Duration` 30/45/60 phút, `BatchSize` 5/10/20, bảng tiến trình `P01`–`P13`, `QueueItem`, `DiskUsage`, `AccountStatus`).
- `frontend/src/scriptErrors.ts`: Bộ phân tích lỗi và hướng dẫn khắc phục bằng tiếng Việt (`diagnoseError`) cho các mã lỗi GPU/lease, ownership, quota 429, approval gate, QC < 85, checkpoint/checksum, phiên/CSRF và kết nối Ollama.
- `frontend/src/script.tsx`: Giao diện đầy đủ đóng `V12-E02` cho `SCRIPT ONLY`:
  - **Tổng quan (Dashboard):** Thống kê số truyện, hàng đợi, trạng thái Local Only, model đang dùng, phiên OAuth thực tế, dung lượng ổ đĩa.
  - **Tạo kịch bản & Lô:** Tạo truyện đơn (30/45/60 phút) và tạo lô hàng loạt (5/10/20 truyện) kèm giãn cách lịch chạy, chọn chiến lược `manual` / `semi` / `auto` và chế độ `LOCAL` / `ACCOUNT` / `HYBRID`.
  - **Thư viện & Biên tập:** Tìm kiếm/lọc theo trạng thái; không gian làm việc gồm 3 tab con:
    - *Tiến độ P01–P13:* Hiển thị trực quan từng bước, chạy tiếp / dừng sau bước hiện tại, duyệt bản đọc thử và tải `script.zip`.
    - *Trình biên tập (Story Editor):* Chỉnh sửa tiêu đề, nội dung bản thảo, đếm từ theo chuẩn 230 từ/phút, lưu thay đổi và duyệt xuất.
    - *Chất lượng (Quality Dashboard):* Điểm QC/100 (ngưỡng 85), trạng thái cổng QC, số chương, token vào/ra, chi phí `$0.00` và hộp xuất `script.zip`.
  - **Hàng đợi (Scheduler):** Danh sách `script_queue`, nút điều khiển `Pause` / `Resume` / `Cancel` / `Retry`, hiển thị `owner`, `run_at`, `error`.
  - **Chế độ & Tài khoản:** Cấu hình `LOCAL` / `ACCOUNT` / `HYBRID` (khóa `allow_paid_fallback = false`), định tuyến Hybrid P01–P13, hiển thị trạng thái OAuth và cooldown quota.
  - **Cảnh báo dung lượng đĩa:** Banner cảnh báo `warning` / `critical` theo dữ liệu `disk`.
- `frontend/src/script.css`: Giao diện responsive, tương thích desktop và mobile.

## 2. Hợp đồng API `script_api.py` kỳ vọng (để Lead nối)
Ngoài các endpoint đã có (`GET /session`, `GET/POST /scripts`, `GET /scripts/{sid}`, `POST /scripts/{sid}/advance`, `POST /scripts/{sid}/approve`, `GET /scripts/{sid}/export`), UI hỗ trợ các endpoint V1.2 sau (và xử lý an toàn nếu chưa nối):
- `POST /api/v1/scripts/batch`: `{ quantity, duration, genre, strategy, mode, stagger_seconds }`
- `GET /api/v1/scripts/queue`: `{ items: QueueItem[], disk: DiskUsage }`
- `POST /api/v1/scripts/{sid}/queue/{pause|resume|cancel|retry}`
- `PATCH /api/v1/scripts/{sid}`: `{ title, content }`
- `GET /api/v1/system/account-status` & `POST /api/v1/system/mode`
- `POST /api/v1/auth/openai/start` & `POST /api/v1/auth/openai/logout`

## 3. Kết quả kiểm tra build
- Lệnh: `npm --prefix frontend run build` (`tsc --noEmit && vite build`)
- Kết quả: **0 lỗi**, build thành công (`dist/index.html`, `dist/assets/index-*.css`, `dist/assets/index-*.js`).
