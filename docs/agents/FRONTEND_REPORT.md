# AI Story Factory V1.1 — Frontend Engineering Report (`FRONTEND_REPORT`)

## 1–5. Thông tin môi trường & Git

| Hạng mục | Giá trị |
|---|---|
| **Branch** | `feature/frontend-v1.1` |
| **Worktree** | `D:/ASF-Worktrees/agent-e-frontend` |
| **Runtime Data (`ASF_DATA`)** | `D:/ASF-Worktrees/runtime/agent-e/data` |
| **Runtime Port (đề xuất)** | `8004` (`http://127.0.0.1:8004`) |
| **Baseline commit** | `a3325f000e470d7cb344f1ec04ac182b0d6b814a` (`integration/audio-only-v1.1`) |
| **HEAD commit** | *(cập nhật ở commit cuối của nhánh `feature/frontend-v1.1`)* |
| **Lưu ý tài liệu nguồn** | `docs/agents/AUTOMATION_QA_REPORT.md` chưa tồn tại trên nhánh `integration/audio-only-v1.1` (chỉ có `docs/agents/AGENT_D_AUTOMATION_QA.md`). |

---

## 6. Danh sách file thay đổi (Phạm vi sở hữu Agent E)

Không sửa bất kỳ file Backend, Migration, CI workflow hay tài liệu Contract/Architecture đóng băng nào.

- `frontend/index.html` (thêm favicon SVG nội tuyến, không dùng CDN)
- `frontend/src/main.tsx`
- `frontend/src/App.tsx`
- `frontend/src/types/api.ts`
- `frontend/src/services/apiClient.ts`
- `frontend/src/utils/format.ts`
- `frontend/src/styles/studio.css`
- `frontend/src/components/ui.tsx`
- `frontend/src/components/AudioPlayer.tsx`
- `frontend/src/components/AppShell.tsx`
- `frontend/src/pages/DashboardPage.tsx` (E01)
- `frontend/src/pages/ProductionStudioPage.tsx` (E02)
- `frontend/src/pages/QueuePage.tsx` (E03)
- `frontend/src/pages/StoryLibraryPage.tsx` (E04 + E05)
- `frontend/src/pages/QualityDashboardPage.tsx` (E06)
- `frontend/src/pages/AudioStudioPage.tsx` (E07)
- `frontend/src/pages/SchedulerPage.tsx` (E08)
- `frontend/src/pages/GenreManagerPage.tsx` (E09)
- `frontend/src/pages/PromptLibraryPage.tsx` (E10)
- `frontend/src/pages/ProvidersPage.tsx` (E11)
- `frontend/src/pages/VoicesPage.tsx` (E12)
- `frontend/src/pages/CostBudgetPage.tsx` (E13)
- `frontend/src/pages/ExportLibraryPage.tsx` (E14)
- `frontend/src/pages/SystemLogsPage.tsx` (E15)
- `frontend/src/pages/SettingsPage.tsx` (E16)
- `tests/frontend/test_frontend_acceptance.py` (FE-T01..FE-T12)
- `docs/agents/FRONTEND_API_GAPS.md`
- `docs/agents/FRONTEND_REPORT.md`
- `docs/agents/FRONTEND_HANDOFF.md`

---

## 7–8. Bảng trạng thái 16 nhóm chức năng (E01–E16)

| ID | Nhóm chức năng | Trạng thái | Kết nối Backend | Kiểm thử Runtime | Ghi chú / Blocker |
|---|---|---|---|---|---|
| E01 | Dashboard tổng quan | `VERIFIED_OFFLINE` | Có (`/jobs`, `/stories`, `/providers`, `/usage`, `/tts-usage`) | Playwright PASS | Worker heartbeat & Next schedule chờ FE-GAP-001/002 |
| E02 | Production Studio | `VERIFIED_OFFLINE` | Có (`POST /story-batches`, `/story-settings`, `/voices`) | Playwright FE-T02 PASS | Chế độ `manual`/`auto` chờ FE-GAP-004 |
| E03 | Production Queue | `VERIFIED_OFFLINE` | Có (`/jobs*`, SSE `/jobs/{id}/events`) | Playwright PASS | SSE reconnect + fallback history hoạt động |
| E04 | Story Library | `VERIFIED_OFFLINE` | Có (`/stories`, `/stories/{id}`, `/stories/{id}/audio`) | Playwright FE-T03 PASS | Phân trang client-side; server-side chờ FE-GAP-009 |
| E05 | Story Editor | `VERIFIED_OFFLINE` | Có (`PUT /chapters/{id}`, `/stories/{id}/export/*`) | Playwright FE-T03/T06 PASS | Dirty guard, đếm đơn vị, mất hiệu lực approval & STALE |
| E06 | Quality Dashboard | `VERIFIED_OFFLINE` | Có (`POST /stories/{id}/quality`, `/approve`) | Playwright FE-T04 PASS | Không bypass Quality Gate, highlight High/Critical |
| E07 | Audio Studio | `VERIFIED_OFFLINE` | Có (`/stories/{id}/audio`, `/audio/{id}*`, `/export/*`) | Playwright FE-T05/T06/T07 PASS | 300 segments MOCK + MP3/SRT download + LIVE confirm |
| E08 | Scheduler | `BLOCKED_BY_API` | Chưa có router | Playwright FE-T08 PASS (verify blocked state) | Chờ Agent D/C mount `/api/v1/schedules*` (FE-GAP-001) |
| E09 | Genre & Trope Manager | `VERIFIED_OFFLINE` | Có (`/story-settings`, `POST /story-catalog`) | Playwright `test_story_editor` PASS | Quản lý trọng số & khóa hoạt động thật |
| E10 | Prompt Library | `VERIFIED_OFFLINE` | Có (`/story-settings`, `POST /story-prompts`) | Playwright `test_story_editor` PASS | P01–P11 live; P12–P13 chờ FE-GAP-005 |
| E11 | AI Provider Manager | `PENDING_LIVE_VALIDATION` | Có (`/providers*`, `/models`, `/routes`, `/generate`, `/usage`) | Playwright `test_studio` & FE-T09 PASS | MOCK PASS; LIVE chưa chạy key thật |
| E12 | TTS Provider & Voice Manager | `PENDING_LIVE_VALIDATION` | Có (`GET/POST/PUT/DELETE /voices`) | Playwright PASS | CRUD Voice PASS; Preview chờ FE-GAP-006 |
| E13 | Cost & Budget Management | `VERIFIED_OFFLINE` | Có (`/providers`, `/usage`, `/usage/reconcile`, `/tts-usage`) | Playwright PASS | Không tự tính lại ledger, giữ nguyên nhãn UNKNOWN |
| E14 | Production Export | `VERIFIED_OFFLINE` | Có (`/stories/{id}/export/*`, `/audio/{id}/export/*`) | Playwright FE-T05 PASS | Audio-Only (không MP4); gói ZIP chờ FE-GAP-007 |
| E15 | System Logs & Recovery | `VERIFIED_OFFLINE` | Tổng hợp từ `/jobs`, `/jobs/{id}/history`, `/usage` | Playwright PASS | Sanitized; endpoint tổng hợp chờ FE-GAP-008 |
| E16 | Settings & System Management | `IMPLEMENTED` | `/session` + LocalWeb theme | Playwright PASS | Diagnostics & Backup/Restore chờ FE-GAP-002/003 |

---

## 9. API Endpoints đã tích hợp thực tế

- Session & Queue: `GET /api/v1/session`, `POST /api/v1/batches`, `GET /api/v1/jobs`, `GET /api/v1/jobs/{id}`, `POST /api/v1/jobs/{id}/{pause|resume|retry|cancel}`, `GET /api/v1/jobs/{id}/history`, `GET /api/v1/jobs/{id}/manifest`, `GET /api/v1/jobs/{id}/events` (SSE).
- Story & Quality: `GET /api/v1/story-settings`, `POST /api/v1/story-catalog`, `POST /api/v1/story-prompts`, `POST /api/v1/story-batches`, `GET /api/v1/stories`, `GET /api/v1/stories/{sid}`, `PUT /api/v1/chapters/{cid}`, `POST /api/v1/stories/{sid}/quality`, `POST /api/v1/stories/{sid}/approve`, `GET /api/v1/stories/{sid}/export/{file}`.
- AI Gateway: `GET /api/v1/providers`, `POST /api/v1/providers`, `POST /api/v1/providers/delete-key`, `POST /api/v1/providers/test`, `POST /api/v1/models`, `POST /api/v1/routes`, `POST /api/v1/generate`, `GET /api/v1/usage`, `POST /api/v1/usage/reconcile`.
- Audio Engine: `GET/POST/PUT/DELETE /api/v1/voices`, `POST/GET /api/v1/stories/{sid}/audio`, `GET /api/v1/audio/{run_id}`, `POST /api/v1/audio/{run_id}/{pause|resume|retry|cancel}`, `GET /api/v1/audio/{run_id}/export/{file}`, `GET /api/v1/tts-usage`.

---

## 10. API Gaps

Chi tiết 9 gap (`FE-GAP-001` đến `FE-GAP-009`) được ghi đầy đủ tại `docs/agents/FRONTEND_API_GAPS.md`. Không sử dụng dữ liệu giả để che giấu gap.

---

## 11–13. Kết quả Build & Kiểm thử

- **TypeScript (`tsc --noEmit`):** PASS (strict mode, 0 error).
- **Production Build (`npm run build` / Vite 7.3.8):** PASS (`dist/assets/index-*.js` ~344 kB, `dist/assets/index-*.css` ~31 kB, 0 CDN font/asset).
- **Existing Browser Regression (`tests/test_browser.py`):** 2/2 PASSED (`test_studio`, `test_story_editor`).
- **New Acceptance Suite (`tests/frontend/test_frontend_acceptance.py`):** 3/3 test functions (phủ đủ FE-T01 đến FE-T12) PASSED trên Backend thật + FFmpeg thật + 300 segments TTS thật.

---

## 14–16. Xác minh Security, Responsive & Visual QA

- **Security (P0):**
  - API key dùng `type="password"`, `autoComplete="new-password"`, không hiển thị lại, không lưu trong `localStorage`/`sessionStorage`, không xuất hiện trong URL hay console (xác minh qua `test_studio` & `FE-T09`).
  - Hủy modal xác nhận LIVE không gửi request `/audio` hoặc `/generate` (`test_studio` & `FE-T07`).
  - Cố gửi LIVE TTS trên kịch bản MOCK bị Backend từ chối (`mode_mismatch`) và UI hiển thị lỗi tiếng Việt rõ ràng (`FE-T07`).
  - Không có menu/tùy chọn Video, 16:9, 9:16, MP4 (`FE-T12`).
- **Responsive (`FE-T10`):** Đã xác minh `scrollWidth <= viewportWidth` tại cả 4 kích thước `1920x1080`, `1366x768`, `768x1024`, `390x844`.
- **Visual QA Screenshots (lưu cục bộ ngoài Git tại `D:/ASF-Worktrees/runtime/agent-e/screenshots/`):**
  - `01_dashboard_light.png`, `02_production_studio.png`, `03_production_queue.png`, `04_story_editor.png`, `05_quality_dashboard.png`, `06_audio_studio.png`, `07_scheduler.png`, `08_providers.png`, `09_costs.png`, `10_settings.png`, `11_dashboard_dark.png`, `12_mobile_390.png`.
  - Đã rà soát trực tiếp bằng ảnh chụp: phát hiện và sửa 2 điểm thẩm mỹ (ẩn nút menu mobile trên desktop `>= 1025px` và giới hạn chiều cao cuộn `max-h-56` cho danh sách 300 segment TTS trong Audio Studio).

---

## 17–20. Blockers, Công việc còn lại & Đề xuất nghiệm thu

- **Remaining Blockers:**
  - `FE-GAP-001` (Scheduler Router chưa mount — E08 ở trạng thái `BLOCKED_BY_API`).
  - Các API phụ trợ `FE-GAP-002..009` (Diagnostics, Backup/Restore, Voice Preview, ZIP Package, Global Logs).
  - Nghiệm thu LIVE với API key thật (OpenAI / Gemini / TTS) chưa thực hiện theo nguyên tắc không tự gọi API trả phí (`PENDING_LIVE_VALIDATION`).
- **GitHub Actions URL:** Sẽ kích hoạt khi push nhánh `feature/frontend-v1.1` lên `origin`.
- **Đề xuất nghiệm thu:** Sẵn sàng để Agent C review và tích hợp vào `integration/audio-only-v1.1` ở mức **VERIFIED_OFFLINE (MOCK)**; chưa tuyên bố LIVE-ready cho đến khi có bước kiểm thử LIVE có phê duyệt riêng.
