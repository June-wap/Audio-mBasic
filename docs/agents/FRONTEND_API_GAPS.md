# AI Story Factory V1.1 — Frontend API Gaps (`FRONTEND_API_GAPS`)

- **Phiên bản Contract tham chiếu:** `1.1.0` (`docs/API_CONTRACT.md` + `docs/openapi_v1.1.json`, 50 endpoints)
- **Baseline:** `a3325f000e470d7cb344f1ec04ac182b0d6b814a` → Hoàn tất tại Milestone 05 (`integration/audio-only-v1.1`)
- **Tác giả:** Agent E (lập danh sách) & Agent C (tích hợp, triển khai & đồng bộ tài liệu — ASF-076)
- **Ngày cập nhật:** 2026-12-13

## Bảng tổng hợp trạng thái FE-GAP-001 đến FE-GAP-009 (Đồng bộ 100% với chi tiết bên dưới)

| Gap ID | Nội dung | Endpoint thực tế | Trạng thái | Kiểm thử xác minh |
|---|---|---|---|---|
| FE-GAP-001 | Automation Scheduler | `/api/v1/automation/schedules*`, `/api/v1/automation/scheduler/status` | **RESOLVED** | `test_asf043_automation_router_mounted_on_app`, `test_asf068`, `test_asf073`, `FE-T08` |
| FE-GAP-002 | System Diagnostics | `GET /api/v1/system/diagnostics` | **RESOLVED** | `test_m04_system_diagnostics_and_backup_security` |
| FE-GAP-003 | Backup/Restore HTTP Security | `GET /api/v1/system/backups`, `POST /api/v1/system/backup`, `POST /api/v1/system/restore` (`409`) | **RESOLVED** | `test_m04_system_diagnostics_and_backup_security`, `test_asf074` |
| FE-GAP-004 | Production Business Modes | `StoryBatch.mode ∈ {manual, semi, auto}` + `worker.py` hook | **RESOLVED** | `test_m04_production_modes_manual_semi_auto_and_p13_package`, `test_asf072` |
| FE-GAP-005 | Prompt P12/P13 Versioning | `GET /api/v1/story-settings`, `POST /api/v1/story-prompts` (P01–P13) | **RESOLVED** | `test_fe_gaps_005_through_009_real_endpoints` |
| FE-GAP-006 | Voice Preview & TTS Cost Estimate | `POST /api/v1/voices/{id}/preview`, `POST /api/v1/audio/estimate` | **RESOLVED** | `test_fe_gaps_005_through_009_real_endpoints` |
| FE-GAP-007 | P13 Metadata & Production Package ZIP | `GET /api/v1/stories/{sid}/export/metadata.json`, `/package`, `/package.zip` | **RESOLVED** | `test_fe_gaps_005_through_009_real_endpoints`, `test_asf075` |
| FE-GAP-008 | Global Sanitized System Logs | `GET /api/v1/system/logs?limit=` | **RESOLVED** | `test_fe_gaps_005_through_009_real_endpoints` |
| FE-GAP-009 | Story Library Server Pagination | `GET /api/v1/stories?limit=&offset=` | **RESOLVED** | `test_fe_gaps_005_through_009_real_endpoints` |

---

## Chi tiết từng API Gap (Đã đồng bộ trạng thái RESOLVED)

### FE-GAP-001 — Automation Scheduler Endpoints
- **Màn hình liên quan:** E08 — `SchedulerPage.tsx`, E01 — `DashboardPage.tsx`
- **Giải pháp đã triển khai:** Thống nhất đường dẫn duy nhất `/api/v1/automation/schedules*` và `/api/v1/automation/scheduler/status`; gắn `SchedulerRuntime` vào FastAPI lifespan; nối đầy đủ `SchedulerPage.tsx`.
- **Trạng thái:** `RESOLVED`

### FE-GAP-002 — System Health & Diagnostics Endpoint
- **Màn hình liên quan:** E16 — `SettingsPage.tsx`, Header
- **Giải pháp đã triển khai:** `GET /api/v1/system/diagnostics` trả về tình trạng SQLite (`integrity_check`, `journal_mode`, `schema_revision`), FFmpeg/FFprobe, dung lượng ổ đĩa trống, worker & scheduler runtime status; nối vào `SettingsPage.tsx`.
- **Trạng thái:** `RESOLVED`

### FE-GAP-003 — Backup & Restore HTTP Security
- **Màn hình liên quan:** E16 — `SettingsPage.tsx`
- **Giải pháp đã triển khai:** `POST /api/v1/system/backup` (SQLite Online Backup API đồng bộ Core + Scheduler + Limits DB kèm SHA-256) và `GET /api/v1/system/backups`; khóa cứng `POST /api/v1/system/restore` trả `409 restore_requires_offline_cli` khi ứng dụng đang chạy.
- **Trạng thái:** `RESOLVED`

### FE-GAP-004 — Production Business Modes (`manual` / `semi` / `auto`)
- **Màn hình liên quan:** E02 — `ProductionStudioPage.tsx`
- **Giải pháp đã triển khai:** Mở rộng `StoryBatch.mode` sang `manual | semi | auto` (giữ `Batch.mode = "semi"` cho hồi quy Phase 1) và thực thi hành vi thực tế trong `backend/app/worker.py` (`ASF-072`: `auto` bắt buộc qua 11 điều kiện Quality Gate và chỉ chạy MOCK).
- **Trạng thái:** `RESOLVED`

### FE-GAP-005 — Prompt Library P12 & P13 Versioning
- **Màn hình liên quan:** E10 — `PromptLibraryPage.tsx`
- **Giải pháp đã triển khai:** Mở rộng `story-settings` và `story-prompts` hỗ trợ đầy đủ P01–P13; cập nhật `PromptLibraryPage.tsx` hiển thị trực tiếp từ API.
- **Trạng thái:** `RESOLVED`

### FE-GAP-006 — Voice Preview & TTS Cost Estimate
- **Màn hình liên quan:** E12 — `VoicesPage.tsx`, E07 — `AudioStudioPage.tsx`
- **Giải pháp đã triển khai:** Bổ sung `POST /api/v1/voices/{voice_id}/preview` (trả WAV MOCK 0 USD, chặn gọi LIVE không phê duyệt) và `POST /api/v1/audio/estimate`; nối nút nghe thử MOCK trong `VoicesPage.tsx`.
- **Trạng thái:** `RESOLVED`

### FE-GAP-007 — Production Package ZIP & P13 Metadata JSON
- **Màn hình liên quan:** E14 — `ExportLibraryPage.tsx`
- **Giải pháp đã triển khai:** Bổ sung `GET /api/v1/stories/{sid}/export/metadata.json`, `/package`, `/package.zip` (kèm `checksums.json`, `package_status: COMPLETED | INCOMPLETE`, kiểm tra SHA-256 & path traversal trả `409`, cấm MP4); nối nút tải vào `ExportLibraryPage.tsx`.
- **Trạng thái:** `RESOLVED`

### FE-GAP-008 — Global Sanitized System Logs
- **Màn hình liên quan:** E15 — `SystemLogsPage.tsx`
- **Giải pháp đã triển khai:** Bổ sung `GET /api/v1/system/logs?limit=` lọc toàn bộ secret-like tokens (`[REDACTED]`).
- **Trạng thái:** `RESOLVED`

### FE-GAP-009 — Story Library Server-Side Pagination
- **Màn hình liên quan:** E04 — `StoryLibraryPage.tsx`
- **Giải pháp đã triển khai:** Bổ sung query `limit` và `offset` cho `GET /api/v1/stories`.
- **Trạng thái:** `RESOLVED`
