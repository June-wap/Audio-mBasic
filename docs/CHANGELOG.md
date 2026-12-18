## 18/12/2026 · Kết quả kiểm thử Xưởng Local

CHECK_LOCAL.bat đã build 1.688 module và chạy 497/497 ca đạt trong 980,89 giây, gồm 10 ca Playwright. Hai ca mới cho công cụ thử giọng chạy riêng đạt 2/2. Tổng cộng 499 ca khác nhau, Ruff và git diff --check đạt. Không chạy Git CI. Đã thử cài ZIP Windows vào thư mục riêng. Chưa có giọng Piper, Whisper hoặc model viết đã xác minh, chưa nghiệm thu sản lượng. [Báo cáo chi tiết](STUDIO_ACCEPTANCE_2026-12-18.md).

## 18/12/2026 · Khôi phục dữ liệu và bộ cài Windows

Đã thử giải nén, SETUP_KIT, mở giao diện, kiểm tra API 200, hàng đợi trống, schema 009 và dừng dịch vụ trên bản riêng. Bổ sung sao lưu trước nâng cấp và lệnh restore-copy có kiểm tra checksum, không ghi đè dữ liệu đang dùng. Ca thử nâng cấp 006 → 009, khôi phục và chặn bản sao hỏng đã đạt. 31/31 ca kiểm tra lại sau lỗi sao lưu đã đạt. 2/2 ca CHECK_VOICE với MOCK đạt. Kiểm tra tại máy chưa thấy model đủ điều kiện, Piper và Whisper. Xem [hướng dẫn](LOCAL_STUDIO.md).

## 18/12/2026 · Xưởng Local · kiểm tra tích hợp

Đã chạy lại build 1.688 module và đạt 9/9 ca Studio cùng giao diện trên Edge. Bao gồm kế hoạch nhập P01–P05, lịch chạy, kiểm tra model phụ, duyệt thủ công và một luồng MOCK thay hai model, dùng bộ ghép audio thật. Lần chạy đầu định vị sai ô chọn trong Playwright, đã chuyển sang vai trò combobox và kiểm tra ở 390 px. Chưa đủ tài nguyên chạy giọng thật. Đang kiểm tra hồi quy, chưa xác nhận sản lượng.

## 18/12/2026 · Xưởng Local · tích hợp bộ viết truyện

Đã ghép chọn lọc mô-đun truyện và kiểm duyệt có sẵn từ 786824b, mở rộng schema đến 009, giữ phê duyệt thủ công và chặn chuyển sang dịch vụ trả phí. 192 bài về kiểm duyệt, hàng đợi, checkpoint và GPU đạt, 80 bài kiểm tra tương thích đạt. Đang tích hợp UI và kiểm tra audio. Chưa nghiệm thu truyện thật.

## 18/12/2026 · Hoàn tất hồi quy offline V1.2

Tích hợp 5 commit, xác minh OIDC, nối 6 API đọc và các thao tác cấu hình, kết nối Piper với Audio Service, bổ sung đo sản lượng local 24 giờ. Giữ workflow CI ngoài nhánh.

[Kết quả khắc phục V1.2](V12_REMEDIATION_2026-12-18.md)

## 18/12/2026 · API V1.2 và audio local

OpenAPI 66 đường dẫn, 6 API trạng thái đã trả 200 qua Playwright. Gắn Piper cho nghe thử và Audio Service, thêm phép đo xuất 24 giờ. 50/50 test tập trung đạt, build và Ruff đạt. Còn thiếu binary và giọng thật trong dự án. Chờ hồi quy đầy đủ.

## 18/12/2026 · Xác minh OIDC và kiểm thử ASGI

Tái sử dụng xác minh OIDC của dự án tại 786824b. Kiểm tra quyền sau xác minh danh tính. Chuyển test sang HTTPX ASGITransport và AnyIO. 109/109 đạt, không cảnh báo. Chưa xác minh LIVE.

## 18/12/2026 · Tích hợp Local LLM

Đã gộp 5 commit đến ffe8ceb. Giữ kiểm tra digest và trạng thái Cloud. Sau khi bổ sung scope cho tài khoản MOCK, 36/36 test Local LLM và chống fallback đạt. Tiếp tục xác minh OIDC và 6 API.

## 18/12/2026 · Kiểm tra V1.2 offline trên codex/audit-local-v12-no-ci

Ghi nhận bản local OAuth, Local LLM, UI và kiểm thử V1.2. Ẩn định danh trong báo cáo OAuth và gỡ .github/workflows/checks.yml theo yêu cầu.

[Báo cáo kiểm tra hệ thống](SYSTEM_AUDIT_2026-12-18.md)

# 14/12/2026
## Final Offline Release Candidate Acceptance · ASF-078, ASF-080, ASF-081 (FEATURE FREEZE)
Phân biệt hành vi nghiệp vụ thực tế `manual` (pause sau `P04` Dàn ý chờ `resume`) vs `semi` (chạy liền mạch `P01..EXPORT`) vs `auto` (`ASF-081`), đóng hoàn chỉnh 9/9 FE-GAP ở cả Backend và Frontend (`SystemLogsPage`, `DashboardPage`), chạy lượt single-pass duy nhất đạt **230/230 PASSED** (`1368.87s`, đóng chính thức `ASF-078`), cập nhật bảng benchmark thực tế (Batch 5/10/20 + FFmpeg + Full-Duration 30/45/60m FFprobe drift `0ms`), và ban hành `docs/LIVE_VALIDATION_PLAN.md` cùng `docs/RC_WINDOWS_INSTALL_GUIDE.md`.

# 13/12/2026
## Milestone 05 · Offline Release Candidate V1.1 (ASF-072 đến ASF-078)
Hợp nhất `--no-ff` bàn giao Agent A (`ab8ec1e`) và sửa finding `WAITING_APPROVAL`/`LIVE_CHECK` trong `backend/app/audio/service.py`. Hoàn thiện hành vi runtime thực tế cho `manual/semi/auto` (`ASF-072`), kiểm thử Scheduler tự khởi động & dispatch qua `START.bat` + lifespan (`ASF-073`), Offline Backup/Restore đa DB + artifacts (`ASF-074`), làm cứng Production Package ZIP kiểm tra SHA-256/path traversal/stale + FFprobe (`ASF-075`), đồng bộ `FE-GAP-001..009` (`RESOLVED`) & `ASF-060..078`, chuyển `test_audio_only_v11_ui.py` sang ephemeral port, xuất `docs/RELEASE_CANDIDATE_REPORT.md` và `docs/openapi_v1.1.json` (50 endpoints). Tổng kiểm thử: **230/230 PASSED** và `npm run build` PASS.

## Integration Milestone 04 & 05 Final · ASF-067 đến ASF-071 & FE-GAP-001..009
Gắn `SchedulerRuntime` vào FastAPI `lifespan` với real queue dispatcher (ASF-068), đóng toàn bộ `FE-GAP-001` đến `FE-GAP-009` (`/system/diagnostics`, `/system/backup` đồng bộ multi-DB, `/system/logs` có redaction, `P12`/`P13` prompts, `/voices/{id}/preview`, `/audio/estimate`, `/stories/{sid}/package.zip`, `/stories?limit=&offset=`), xuất `docs/openapi_v1.1.json` (50 paths), xác minh clean-room `90e70cf` (**220 tests collected**, `uv sync --frozen`, `npm ci`, `npm run build` `3.17s`), gia cố wait button trong `test_audio_only_v11_ui.py`, và cập nhật đủ 6 tài liệu quản trị kèm LIVE Smoke Test Plan.

## Integration Milestone 04 · Agent D (ASF-054..059), Agent E Frontend V1.1 & OpenAPI (`integration/audio-only-v1.1`)
Hợp nhất `--no-ff` Agent D (`b4940f5`, ASF-054..059) và Agent E Frontend V1.1 (`feature/frontend-v1.1`, `2585652`) giữ nguyên lịch sử commit và file frontend legacy. Thống nhất đường dẫn Scheduler API tại `/api/v1/automation/schedules*`, bổ sung `GET /api/v1/system/diagnostics`, `GET/POST /api/v1/system/backup(s)` (chặn HTTP Restore `409`), mở rộng `StoryBatch.mode` (`manual|semi|auto`), bổ sung `GET /api/v1/stories/{sid}/export/metadata.json` (P13) & `GET /api/v1/stories/{sid}/package`, xuất OpenAPI thực tế 50 endpoints tại `docs/openapi_v1.1.json`. Kết nối thật `SchedulerPage`, `SettingsPage`, `ProductionStudioPage`, `ExportLibraryPage`. Tổng kiểm thử: **214/214 PASSED** (208 Python + 6 Playwright E2E) và `npm run build` đạt.

## Integration Milestone 03 · Automation & QA (ASF-043 đến ASF-053)
Đóng ASF-052 (`2801448`) và ASF-053 (`199` test collected, **199/199 PASSED** trong 1 lượt không loại trừ). Hợp nhất Phase 7 Automation & QA hardening (`139af8c`, ASF-043–051) của Agent D vào `integration/audio-only-v1.1`, mount `/api/v1/automation/*` vào `backend/app/api.py`, xác minh `RuntimeAudioAdapter` gọi trực tiếp `backend.app.audio.service` (không dùng fixture trong runtime), giữ duy nhất migration `006_audio.py`, và ban hành tài liệu bàn giao Frontend Agent E (`docs/agents/AGENT_E_FRONTEND_HANDOFF.md`).

## Integration Milestone 02 · ASF-037 đến ASF-042
Hợp nhất Story & Quality LIVE (`4a05a6a`), phiên bản hóa TTS cache key `v2` kèm `model` (ASF-038), ràng buộc Audio Idempotency theo `(story_id, payload)` (ASF-039), thống nhất `verify_approval_gate()` qua `approved_binding()` (ASF-040), gia cố Windows CI `GITHUB_PATH` cho FFmpeg/FFprobe `7.1.1` (ASF-041), và chạy full regression không loại trừ đạt **152/152 PASSED** cùng frontend build sạch (ASF-042).

## Integration Milestone 01 · Audio-Only V1.1
Hợp nhất Phase 4 Quality (`b3a0b6e`), Architect Contract V1.1 và Phase 5 Audio Engine (`62a5cd2`) trên `integration/audio-only-v1.1`. Thêm migration `006_audio.py` (`voice_profiles`, `audio_runs`, `audio_chunks`, `audio_exports`, `tts_usage`), mount Audio API + Worker lease/fencing + WindowsVault + Tier-2 Approval Gate 3 điểm, thực thi SCOPE-001 bỏ yêu cầu video, bổ sung giao diện `Audio.tsx`, bộ E2E `test_audio_integration_e2e.py` và cấu hình FFmpeg/FFprobe trong Windows CI. 124/124 bài kiểm thử Python và `npm run build` đạt.

## Phase 4 · MOCK
Tách thực thi và context, ghi nhận provider, model, token và chi phí. Thêm dọn artifact khi rollback, migration 005, kiểm tra P08–P11, so trùng, chấm điểm, lịch sử sửa, khôi phục và chặn duyệt sai phiên bản. Bổ sung giao diện Việt, kiểm thử và hai bản nháp PR.

Hoàn tất phạm vi MOCK Phase 3 cho review. Thêm P08 kiểm tra cấu trúc chương, ghim P01–P08, vô hiệu duyệt khi sửa chương, tra cứu usage theo story_id, xuất theo phiên bản. Cập nhật README, bộ test Python, Edge và báo cáo. 62 bài kiểm thử cục bộ đạt.
Phase 3 thêm migration 004, backend/app/story, tuyến MOCK nội bộ của Gateway, hàng đợi nhiều bước và giao diện Stories. Lần build TypeScript và Vite đầu tiên đạt.
Rà soát Phase 2 từ 797eba1. Thêm migration 003, accounting.py, fixtures.py và fixtures.json. Cập nhật gateway, registry, vault, API, contracts, providers và Providers.tsx. Bổ sung kiểm thử Gateway, Playwright, hướng dẫn LIVE_SMOKE.md và cập nhật tài liệu dự án. 51 bài qua cục bộ. LIVE chưa chạy.
Phase 2 thêm workflow Windows, migration 002 và kiểm tra khôi phục sang ASF_DATA mới.
Thêm backend/app/ai, nối API và launcher, cập nhật pyproject.toml, uv.lock và .gitignore. Thêm Providers.tsx, providers.css và điều hướng React. Thêm test Gateway, mở rộng Playwright, cập nhật README và tài liệu vận hành. 37 bài qua trên máy Windows. Không dùng khóa thật, chưa thử LIVE.
Đóng gói mã nguồn Phase 1 trên nhánh main cho June-wap/Audio-mBasic. Loại trừ dữ liệu chạy, bản sao lưu, thư viện đã cài và video ngoài dự án.
Phase 0 tạo Git, .gitignore, AGENTS.md và docs gồm nguồn, quyết định, báo cáo máy, kế hoạch, tiến độ, kiểm thử và bàn giao. Không sửa tài liệu gốc.

Phase 1 thêm backend/app (API, DB, mock, queue, worker), backend/migrations, alembic.ini, pyproject.toml và uv.lock. Thêm frontend React/TypeScript, Tailwind, cấu hình build và package-lock.json. Thêm tests, manage.py, INSTALL/START/STOP/BACKUP.bat, .env.example, README và cập nhật docs. Đã chạy build, 14 test đạt. Xem TEST_REPORT.md.

### V12-011 · Agent D · 14/12/2026
Đã đối chiếu SHA-256 của 7 tệp PoC trong agent-d-v12. Bản thô ở .runtime/V12-011-D (ngoài Git). Bản lưu script .py.txt chỉ dùng để đối chiếu, chưa có kiểm tra Cloud. JSON trong docs/benchmarks/local_llm chỉ giữ số liệu và mã tác vụ. Pytest Local LLM trước sửa đạt 5/5 MOCK. Agent C cần đối chiếu local_llm.py với d8b28d6 trước tích hợp. Không thay đổi thư mục chung.

### Agent D · P1 · 14/12/2026
Gemma mặc định, Qwen tùy chọn. Chỉ chấp nhận Ollama tắt Cloud với digest khớp. 14/14 test MOCK provider và contract đạt, build đạt. Smoke Gemma thật khớp 1/2 câu, hai lần unload thành công. Chưa chứng minh ngắt mạng vật lý. Xem LOCAL_LLM_POC_REPORT.md mục 9.

### Agent D · P2 và GPU · 14/12/2026
Chặn JSON lỗi và chương hụt, thử lại một lần khi bị cắt, áp dụng P08/P09. GPUCoordinator hỗ trợ file lock liên tiến trình và xác minh VRAM.

### Agent D · Đồng bộ d8b28d6 · 14/12/2026
Đã giải quyết xung đột local_llm.py với policy Agent C. 76/76 test provider, policy, gateway và contract đạt. Thử thật Gemma P06 bị cắt ở 16 token đã bị từ chối và unload thành công. P3 vẫn chờ tích hợp route.
