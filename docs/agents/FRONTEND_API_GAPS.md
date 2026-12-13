# AI Story Factory V1.1 — Frontend API Gaps (`FRONTEND_API_GAPS`)

- **Phiên bản Contract tham chiếu:** `1.1.0` (`docs/API_CONTRACT.md` + `docs/openapi_v1.1.json`)
- **Baseline:** `a3325f000e470d7cb344f1ec04ac182b0d6b814a` → Cập nhật Integration Milestone 04 (`integration/audio-only-v1.1`)
- **Tác giả:** Agent E (lập danh sách) & Agent C (tích hợp & phân công)
- **Ngày cập nhật:** 2026-12-13

## Bảng tổng hợp trạng thái FE-GAP-001 đến FE-GAP-009 (Milestone 04)

| Gap ID | Nội dung | Trạng thái | Phụ trách / Mã công việc |
|---|---|---|---|
| FE-GAP-001 | Automation Scheduler (`/api/v1/automation/schedules*`) | **RESOLVED** | Agent D + C (đã mount & nối `SchedulerPage.tsx`) |
| FE-GAP-002 | System Diagnostics (`GET /api/v1/system/diagnostics`) | **RESOLVED** | Agent C (đã triển khai & nối `SettingsPage.tsx`) |
| FE-GAP-003 | Backup/Restore HTTP (`POST /api/v1/system/backup`, Restore 409) | **RESOLVED** | Agent C (Backup online API, khóa HTTP Restore) |
| FE-GAP-004 | Production Modes (`manual / semi / auto` trên `StoryBatch`) | **RESOLVED** | Agent C (đã mở khóa trong `ProductionStudioPage.tsx`) |
| FE-GAP-005 | Prompt P12/P13 editable versioning | `ASSIGNED` | Agent A + B + C (`ASF-060`) |
| FE-GAP-006 | Voice Preview & Cost Estimate API | `ASSIGNED` | Agent B (`ASF-061`) |
| FE-GAP-007 | P13 `metadata.json` & Audio-Only `package` | **RESOLVED** | Agent C (đã triển khai & nối `ExportLibraryPage.tsx`) |
| FE-GAP-008 | Global Sanitized System Logs `/api/v1/logs` | `ASSIGNED` | Agent C (`ASF-062`) |
| FE-GAP-009 | Server-side Pagination `/api/v1/stories` | `ASSIGNED` | Agent A + C (`ASF-063`) |

---

## FE-GAP-001 — Automation Scheduler Endpoints chưa được mount

- **Màn hình liên quan:** E08 — Lịch tự động (`SchedulerPage.tsx`), E01 — Dashboard (ô Lịch sản xuất tiếp theo)
- **Endpoint hiện có:** Không có trên `backend/app/api.py` (nhánh `integration/audio-only-v1.1`)
- **Endpoint cần bổ sung:**
  - `GET /api/v1/schedules`
  - `POST /api/v1/schedules`
  - `POST /api/v1/schedules/{schedule_id}/{pause|resume|cancel}`
  - `GET /api/v1/schedules/{schedule_id}/runs`
- **Request schema đề xuất (`POST /api/v1/schedules`):**
  ```json
  {
    "name": "string",
    "schedule_type": "daily | interval",
    "start_time": "HH:MM",
    "interval_minutes": 60,
    "timezone": "Asia/Ho_Chi_Minh",
    "quantity": 5,
    "duration": 45,
    "genre": "Tự động",
    "voice_profile_id": "string | null",
    "budget_usd": 0,
    "mode": "MOCK"
  }
  ```
- **Response schema đề xuất:** `{ "id", "status", "next_run_at", "timezone", "last_run", "simulation" }`
- **Error cases:** `403` (chưa phê duyệt LIVE scheduler), `409` (trùng tên / trạng thái không hợp lệ), `422` (quantity ngoài 1–20, duration ngoài 30–60, timezone sai).
- **Mức độ ưu tiên:** P1 (Cao)
- **Agent phụ trách:** Agent D (Automation) + Agent C (Mount router vào `backend/app/api.py`)
- **Phương án giao diện tạm thời an toàn:** Hiển thị rõ badge `BLOCKED_BY_API`, khóa toàn bộ nút tạo lịch, không dùng `localStorage` giả lập, không cho bật LIVE Scheduler.
- **Trạng thái:** `BLOCKED_BY_API`

---

## FE-GAP-002 — System Health, Worker Heartbeat & Diagnostics Endpoint

- **Màn hình liên quan:** Header (`AppShell.tsx`), E01 — Dashboard (`DashboardPage.tsx`), E16 — Cài đặt (`SettingsPage.tsx`)
- **Endpoint hiện có:** `GET /api/v1/session` (chỉ trả `{csrf, simulation}`)
- **Endpoint cần bổ sung:** `GET /api/v1/system/diagnostics`
- **Request schema:** Không có (GET, yêu cầu session cookie `asf`)
- **Response schema đề xuất:**
  ```json
  {
    "app_version": "1.1.0",
    "worker": { "alive": true, "last_heartbeat": 1797163406.0, "concurrency": 1 },
    "database": { "status": "ok", "journal_mode": "wal", "schema_revision": "006" },
    "ffmpeg": { "available": true, "ffprobe_available": true, "version": "string" },
    "storage": { "data_dir": "sanitized_path", "free_bytes": 10737418240 }
  }
  ```
- **Error cases:** `401` (hết session), `500` (lỗi kiểm tra hệ thống).
- **Mức độ ưu tiên:** P2 (Trung bình)
- **Agent phụ trách:** Agent C
- **Phương án giao diện tạm thời an toàn:** Header hiển thị trạng thái kết nối Backend từ `/api/v1/session`; Settings & Dashboard ghi rõ "Chờ API (FE-GAP-002)", không hiển thị số liệu giả.
- **Trạng thái:** `OPEN`

---

## FE-GAP-003 — Backup & Restore HTTP API

- **Màn hình liên quan:** E16 — Cài đặt & Quản trị hệ thống (`SettingsPage.tsx`)
- **Endpoint hiện có:** Chỉ có cơ chế CLI/Python nội bộ (`tests/test_restore.py`), chưa có HTTP API.
- **Endpoint cần bổ sung:**
  - `POST /api/v1/system/backup`
  - `GET /api/v1/system/backups`
  - `POST /api/v1/system/restore` (yêu cầu xác nhận 2 bước + kiểm tra worker dừng)
- **Request / Response schema:** `{ "backup_id", "created_at", "size_bytes", "sha256" }`
- **Error cases:** `409` (worker đang chạy), `422` (checksum backup không khớp).
- **Mức độ ưu tiên:** P2
- **Agent phụ trách:** Agent C
- **Phương án giao diện tạm thời an toàn:** Khóa nút tạo backup qua HTTP, hiển thị modal cảnh báo hướng dẫn quy trình Restore an toàn qua `STOP.bat` và CLI chính thức.
- **Trạng thái:** `OPEN`

---

## FE-GAP-004 — Production Business Modes (`manual` / `auto`) & Per-Batch AI Provider Selection

- **Màn hình liên quan:** E02 — Production Studio (`ProductionStudioPage.tsx`)
- **Endpoint hiện có:** `POST /api/v1/story-batches` (`StoryBatch` kế thừa `Batch` với `mode: Literal["semi"] = "semi"`, `extra="forbid"`)
- **Dữ liệu cần bổ sung:** Cho phép `mode: Literal["manual", "semi", "auto"]` khi Automation pipeline sẵn sàng và tùy chọn `provider_override` nếu PO yêu cầu.
- **Error cases:** `422` nếu Frontend gửi trường ngoài `StoryBatch` hoặc `mode != "semi"`.
- **Mức độ ưu tiên:** P2
- **Agent phụ trách:** Agent A + Agent C
- **Phương án giao diện tạm thời an toàn:** Hiển thị 3 chế độ nghiệp vụ nhưng disable `Thủ công` và `Tự động hoàn toàn` kèm giải thích rõ; chỉ gửi payload hợp lệ 100% theo `StoryBatch`.
- **Trạng thái:** `OPEN`

---

## FE-GAP-005 — Prompt Library P12 & P13 Versioning

- **Màn hình liên quan:** E10 — Thư viện Prompt (`PromptLibraryPage.tsx`)
- **Endpoint hiện có:** `GET /api/v1/story-settings`, `POST /api/v1/story-prompts` (chỉ hỗ trợ `P01..P11`).
- **Dữ liệu cần bổ sung:** Expose `P12` (Audio Normalization) và `P13` (Metadata Audio-Only) trong danh sách prompt có phiên bản.
- **Mức độ ưu tiên:** P3
- **Agent phụ trách:** Agent A + Agent B + Agent C
- **Phương án giao diện tạm thời an toàn:** Hiển thị đầy đủ CRUD versioning cho P01–P11 từ API thật; P12 và P13 hiển thị nút disabled có tooltip giải thích.
- **Trạng thái:** `OPEN`

---

## FE-GAP-006 — Voice Preview & TTS Cost Estimate Endpoint

- **Màn hình liên quan:** E12 — Giọng đọc & TTS (`VoicesPage.tsx`), E07 — Phòng Audio (`AudioStudioPage.tsx`)
- **Endpoint hiện có:** `GET/POST/PUT/DELETE /api/v1/voices`
- **Endpoint cần bổ sung:**
  - `POST /api/v1/voices/{voice_id}/preview` (hỗ trợ `mode: "MOCK" | "LIVE"`, `live_approved: bool`)
  - `POST /api/v1/audio/estimate` (ước tính ký tự & chi phí USD trước khi tạo Audio Run)
- **Mức độ ưu tiên:** P2
- **Agent phụ trách:** Agent B
- **Phương án giao diện tạm thời an toàn:** Nút "Nghe thử" ở trạng thái disabled có tooltip giải thích; tuyệt đối không tự gọi API TTS trả phí.
- **Trạng thái:** `OPEN`

---

## FE-GAP-007 — Production Package Export (ZIP) & P13 Metadata JSON

- **Màn hình liên quan:** E14 — Thành phẩm (`ExportLibraryPage.tsx`)
- **Endpoint hiện có:** Tải từng file riêng lẻ qua `/api/v1/stories/{sid}/export/{file}` và `/api/v1/audio/{run_id}/export/{file}`.
- **Endpoint cần bổ sung:** `GET /api/v1/stories/{sid}/package` (gói xuất Audio-Only không chứa MP4) và `metadata.json` (P13).
- **Mức độ ưu tiên:** P2
- **Agent phụ trách:** Agent C (Phase 7)
- **Phương án giao diện tạm thời an toàn:** Cho phép tải trực tiếp từng artifact hợp lệ có kiểm tra SHA-256 (`full_script.txt`, `full_script.json`, `manifest.json`, `master.mp3`, `master.wav`, `subtitles.srt`, `subtitles.ass`, `audio_manifest.json`).
- **Trạng thái:** `OPEN`

---

## FE-GAP-008 — Global Sanitized System Logs Endpoint

- **Màn hình liên quan:** E15 — Nhật ký hệ thống (`SystemLogsPage.tsx`)
- **Endpoint hiện có:** `GET /api/v1/jobs/{job}/history` (theo từng job), `GET /api/v1/usage`
- **Endpoint cần bổ sung:** `GET /api/v1/logs?severity=&module=&story_id=&job_id=&limit=` trả về nhật ký đã sanitize tập trung (bao gồm lỗi disk full, worker interrupted, artifact corruption).
- **Mức độ ưu tiên:** P2
- **Agent phụ trách:** Agent C
- **Phương án giao diện tạm thời an toàn:** Tổng hợp trực tiếp từ `/api/v1/jobs`, `/api/v1/jobs/{id}/history` và `/api/v1/usage` kèm sanitize phía client để không hiển thị secret/header.
- **Trạng thái:** `OPEN`

---

## FE-GAP-009 — Story Library Server-Side Pagination & Extended Summary

- **Màn hình liên quan:** E04 — Kho truyện (`StoryLibraryPage.tsx`)
- **Endpoint hiện có:** `GET /api/v1/stories` (trả toàn bộ danh sách, chưa kèm `approved`, `quality_score`, `created_at`, `audio_status`).
- **Dữ liệu cần bổ sung:** Tham số phân trang `limit`, `offset` và các trường tóm tắt `approved`, `quality_score`, `simulation`, `audio_status`, `created_at`.
- **Mức độ ưu tiên:** P3
- **Agent phụ trách:** Agent A + Agent C
- **Phương án giao diện tạm thời an toàn:** Tìm kiếm, lọc và phân trang client-side trên dữ liệu thật từ `/api/v1/stories`, nạp trạng thái phê duyệt & audio thật khi mở từng truyện.
- **Trạng thái:** `OPEN`
