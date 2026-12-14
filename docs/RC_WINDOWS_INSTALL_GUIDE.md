# AI Story Factory V1.1 (Audio-Only) — Hướng dẫn Cài đặt & Chạy bản RC trên Windows 10/11

- **Phiên bản:** V1.1 Offline Release Candidate (`integration/audio-only-v1.1`)
- **Phạm vi:** Audio-Only (MP3, WAV, SRT, ASS, Metadata P13, Package ZIP) — Không dựng video, không tự đăng tải mạng xã hội, chỉ chạy cục bộ trên `127.0.0.1`.

---

## 1. Yêu cầu hệ thống

- **Hệ điều hành:** Windows 10 / Windows 11 (64-bit).
- **Python:** `3.12` (khuyến nghị cài kèm `uv`).
- **Node.js:** `20+` hoặc `22+` / `24+` (kèm `npm`) để build Frontend.
- **FFmpeg & FFprobe:** Đã cài và nằm trong biến môi trường `PATH` (chỉ dùng cho xử lý âm thanh PCM/WAV/MP3, không cần GPU video encoder).
  - Kiểm tra nhanh trên PowerShell:
    ```powershell
    python --version
    node --version
    ffmpeg -version
    ffprobe -version
    ```
- **Trình duyệt:** Microsoft Edge hoặc Chrome hiện đại.

---

## 2. Cài đặt từ mã nguồn bản RC

1. Mở PowerShell tại thư mục dự án (hoặc clone nhánh `integration/audio-only-v1.1`):
   ```powershell
   git checkout integration/audio-only-v1.1
   ```
2. Cài đặt môi trường Python cô lập (khuyến nghị dùng `uv` hoặc chạy `INSTALL.bat`):
   ```powershell
   uv sync --frozen --python 3.12
   ```
   *(Hoặc chạy `.\INSTALL.bat` để tự động thiết lập `.venv` và cài gói).*
3. Cài đặt và build Frontend Production Bundle:
   ```powershell
   cd frontend
   npm ci
   npm run build
   cd ..
   ```

---

## 3. Khởi động, Dừng & Sao lưu ứng dụng

- **Khởi động ứng dụng (API + Worker + SchedulerRuntime):**
  ```powershell
  .\START.bat
  ```
  Mặc định ứng dụng chạy tại **`http://127.0.0.1:8000`** (có thể đổi port qua biến môi trường `ASF_PORT`, và đổi thư mục dữ liệu qua `ASF_DATA`).
- **Dừng ứng dụng an toàn (giải phóng lease Worker & Scheduler):**
  ```powershell
  .\STOP.bat
  ```
- **Sao lưu dữ liệu cục bộ:**
  - Qua giao diện: Vào **Cài đặt** (`SettingsPage`) → bấm **Tạo bản sao lưu SQLite** (tự động sao lưu đồng bộ `asf.sqlite`, `scheduler.sqlite`, `limits.sqlite` vào `DATA\backups\` kèm SHA-256).
  - Hoặc qua script: `.\BACKUP.bat`.

---

## 4. Quy trình Khôi phục dữ liệu Offline an toàn (Restore)

> **Lưu ý bảo mật:** Endpoint `POST /api/v1/system/restore` cố tình bị khóa (`409`) khi ứng dụng đang chạy để chống hỏng DB.

1. Dừng hoàn toàn ứng dụng bằng `.\STOP.bat` và xác nhận không còn tiến trình Python/Uvicorn chạy trên thư mục dữ liệu.
2. Sao chép dự phòng thư mục `DATA` hiện tại sang vị trí an toàn khác.
3. Đối chiếu SHA-256 của các tệp sao lưu trong `DATA\backups\`:
   - `asf-backup-<timestamp>.sqlite` → chép đè vào `DATA\database\asf.sqlite`
   - `asf-scheduler-<timestamp>.sqlite` → chép đè vào `DATA\automation\scheduler.sqlite`
   - `asf-limits-<timestamp>.sqlite` → chép đè vào `DATA\automation\limits.sqlite`
4. Xóa các tệp `-wal` và `-shm` cũ (nếu có) trước khi khởi động lại.
5. Chạy `.\START.bat` và kiểm tra trang **Cài đặt** → **Chẩn đoán hệ thống** hiển thị `SQLite: OK · WAL · rev 006`.

---

## 5. Checklist kiểm tra nhanh cho Project Owner (Chế độ MOCK · 0 USD)

1. Mở `http://127.0.0.1:8000` → kiểm tra Header báo **Backend trực tuyến**, nhãn **MOCK**, thử chuyển **Light/Dark Mode**.
2. Vào **Cài đặt** → kiểm tra `SQLite: OK`, `FFmpeg/FFprobe: Sẵn sàng`, dung lượng ổ đĩa, và thử bấm **Tạo bản sao lưu SQLite**.
3. Vào **Sản xuất mới** → thử tạo 1 truyện 30 phút với chế độ **Bán tự động (semi)** hoặc **Tự động (auto)** → theo dõi tiến độ ở **Hàng đợi sản xuất**.
4. Vào **Kho truyện** → xem kịch bản, báo cáo **Kiểm duyệt chất lượng**, bấm **Duyệt bản MOCK** (nếu dùng `semi`/`manual`).
5. Vào **Phòng Audio** → chọn truyện đã duyệt, chọn giọng `MOCK`, bấm **Tạo Audio** → nghe thử bằng Audio Player và tải `master.mp3`, `subtitles.srt`, `subtitles.ass`.
6. Vào **Thành phẩm** → tải `metadata.json (P13)` và `package.zip` (xác nhận không có file `.mp4`).
7. Vào **Lịch tự động** → tạo 1 lịch MOCK (`Asia/Ho_Chi_Minh`), thử **Tạm dừng / Tiếp tục / Hủy lịch**.
8. Chỉ khi sẵn sàng cho **Milestone 06 LIVE Validation**, thực hiện theo [LIVE_VALIDATION_PLAN.md](LIVE_VALIDATION_PLAN.md).
