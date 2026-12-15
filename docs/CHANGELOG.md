## 15/12/2026 · P07 Story Memory và accounting P08

Bổ sung dàn ý, kế hoạch tiết lộ và chỉ dẫn trích bằng chứng cho P07 Hybrid. Giữ danh sách lượt gọi trong suốt một checkpoint để ghi đủ review và phân xử P08. Thêm năm ca hồi quy, giữ nguyên Quality Gate. [Báo cáo bản vá](P07_P08_FIX_REPORT.md)

## 15/12/2026 · Gemini Free 30 phút · Run 2

Chạy đối chứng bằng hồ sơ mới, giữ kế hoạch và Quality Gate. Chỉ bổ sung báo cáo, không sửa mã ứng dụng. Ghi nhận thiếu một lượt P08 trong usage. [Báo cáo Run 2](GEMINI_RUN2_017AA9F.md)

## 15/12/2026 · Vá đoạn và đối chứng Qwen Local

P06 nhận gợi ý chia bốn nhịp và danh sách sự kiện của hai chương kế. Kiểm tra cơ học nhận biết một số mốc chuông khai báo rõ và mẫu giới thiệu nhân vật có tên. P10 ở giai đoạn nháp Local vá một đoạn có bằng chứng duy nhất, tối đa 1.024 token. Backend ghép và kiểm lại chương. Với Qwen tùy chọn, P08 tách rule_violations khỏi style_notes và backend tính passed. Không đổi định dạng checkpoint cũ.

## 15/12/2026 · Kiểm soát P06, P08 và P10

P10 trước khi chấp nhận chương ghi p10_echo cho đầu ra lặp, giữ artifact đang dùng và tính lượt vào giới hạn hai vòng. P06 phân biệt số chương sai, độ dài và câu kết. P08 nhận planned_reveals cùng hướng dẫn kiểm tra nút thắt theo kỳ hạn dàn ý.

## 14/12/2026 · Tiếp nhận benchmark Local Antigravity

Nhập bản vá evidence cùng test hồi quy và bàn giao Antigravity. Đồng bộ hook P01/P05 với hồi chuông thứ nhất ở Chương 1. Giữ dữ liệu và báo cáo đối chứng gốc.

## V1.2 · Chuẩn bị benchmark Local

Local Offline có thể nhận gói kế hoạch hợp lệ, chốt hợp đồng và chạy các bước AI sau P05 qua Ollama loopback. ASF_SCRIPT_OLLAMA_URL hỗ trợ chọn tiến trình cô lập.

## 14/12/2026 · Kết quả Hybrid LIVE

Owner đã duyệt một truyện Biên bản chuông thứ ba, 30 phút, Quality First, cap 26. Tại mã bb63dde, kế hoạch P01–P05 và CONTEXT-01 qua kiểm tra. Hai phản hồi Gemini hoàn tất ở tầng HTTP nhưng đều bị chặn khi xác thực chương P06-01. Điều kiện trả cùng mã lỗi gồm ordinal chương và độ dài 800–1.200 đơn vị. Phản hồi bị loại không lưu văn bản, nên chưa xác định điều kiện nào sai. Ledger ghi 3/26 request gồm 1 discovery và 2 lượt P06, 3.700 input và 2.538 output token. Hai lượt viết mất 6,66 và 9,22 giây theo usage. Thinking, RAM/VRAM, số dư thực phía Google và phí thực trên báo cáo Google chưa đo. Chưa có chương đạt, QC, review, duyệt hay ZIP. Giữ checkpoint để đối chiếu hợp đồng P06 trước khi chạy tiếp.

## V1.2 · Phiên cục bộ

Đặt tên cookie phiên SCRIPT ONLY theo cổng để phiên V1.1 không ghi đè.

## V1.2 · Gemini auth key

Dùng chung bộ kiểm tra định dạng khóa Gemini khi lưu vào Vault và trước request.

## 14/12/2026 · Hybrid LIVE readiness

Thêm thông tin duyệt một truyện trên giao diện. Checkpoint lưu mức trần request được duyệt. Request discovery và lượt thử lại tính vào cap. Bổ sung gói kế hoạch 7 chương, kiểm tra chín finding nghiêm trọng và hướng dẫn đo benchmark.

## 14/12/2026 · V1.2 Hybrid và Antigravity

Wave 3B đọc lại 47 finding và 122 lần thử, gồm 121 lần có token. Wave 3C–3D bổ sung Gemini Free, Windows Vault, quota bền vững, GPT thủ công, fallback, hàng đợi bản nháp, kiểm tra kế hoạch trước P06 và giao diện. Tích hợp 173 quy tắc nền cùng 71 mở rộng, chỉ dẫn ghim theo truyện, chẩn đoán P09, QA độc lập và kiểm thử không phát sinh phí. Mốc mã f84a90e. Chưa mở Wave 3E.

## 14/12/2026 · Final CI & Owner Approval Gate

- Đã kiểm tra SHA 077ff7cb330f5553d29105b7316cb1840474d616 với log 285 PASS. Bản 98595355eb20583efa4aae69578fb39beda70b84 chỉ sửa V1_2_INTEGRATION_STATUS.md và docs/{CHANGELOG,HANDOFF,PROJECT_STATUS,TEST_REPORT}.md.
- Giữ lịch sử gốc local. Tạo 5 commit tương ứng với danh tính kỹ thuật, bảo toàn cây tệp, thứ tự và merge D. Các SHA cũ bên dưới là bằng chứng local. Bản công bố tương ứng 22915f20 và c8f86f8e.
- Phát hiện thiếu phê duyệt riêng sau QC. Đã bổ sung duyệt bản chuẩn hóa với cursor và phiên bản, chặn P13 và tải ZIP khi thiếu duyệt. Kiểm thử 3 Story, 1 Playwright và npm run build PASS. Chờ CI Windows trên commit mới. Không sử dụng 285 PASS làm bằng chứng cho mã mới.
- V12-033/034/035 giữ mức CLOSED_OFFLINE theo bộ test đã nêu. Chưa có đánh giá của người đọc. Phải dừng trước P13 tới khi Owner duyệt.

---

## V1.2 SCRIPT ONLY · 14/12/2026 · VERIFIED_OFFLINE

Nhánh `codex/integration-v12-script-only` · SHA kiểm thử `077ff7cb330f5553d29105b7316cb1840474d616`.
[Chi tiết tích hợp và 55 tệp thay đổi](../V1_2_INTEGRATION_STATUS.md) · [Phạm vi](SCOPE_V1_2.md).
V12-033/034/035 đóng ở mức offline. Mã và dữ liệu V1.1 được giữ nguyên. Chưa merge main.

1. Provider và contract, gồm GPU đa tiến trình, 29 PASS.
2. Zero-billing và gateway, 56 PASS. OAuth dùng MOCK transport.
3. Nâng DB thử từ 006 qua 007 đến 008, kiểm tra khóa ngoại, dữ liệu cũ và API, 2 PASS.
4. Story LOCAL dùng MOCK transport, 3 PASS. Không phải benchmark thật.
5. npm run build PASS và Playwright SCRIPT ONLY trên Edge 390 × 844 PASS. Kiểm tra tạo/mở lại nháp, bảo vệ CSRF và không có route audio.
6. Windows local, Python 3.12, pytest single-pass **285/285 PASS** trong 956,94 giây. Một StarletteDeprecationWarning về TestClient/httpx. Log cục bộ test-results/regression-077ff7c.log. Lượt trước 280/280 không dùng để cộng kết quả. Fixture 5/10/20 lịch sử chỉ là MOCK V1.1.
7. Windows GitHub Actions cho SHA này chưa chạy do chỉ chạy local. [Run của D](https://github.com/June-wap/Audio-mBasic/actions/runs/49199065117) không xác minh SHA tích hợp.

**Truyện 30 phút thật · BLOCKED**. Ollama trả cloud.disabled=false. Có đúng một tag gemma3:4b với digest 68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7. Provider trả local_cloud trước khi gửi prompt, kể cả sau hồi quy. Không chạy batch thật, không có số đo token, thời gian, RAM, VRAM, retry, QC hay bản xuất thật. Phí API $0. Không có kết luận về sản lượng. Chỉ chạy một truyện sau khi CI tích hợp đạt và server xác nhận Cloud đã tắt.

Các mục dưới đây là lịch sử, gồm kết quả riêng của từng agent.

## 14/12/2026 · Đối chiếu finding Supervisor trên fdf0211

- V12-033 HIGH · Provider mặc định cũng dùng SQLite lease. Test mất tiến trình thật, stale, fencing, xác minh unload và tranh chấp hai tiến trình.
- V12-034 MEDIUM · Đã có P01–P13 trong fdf0211. Bổ sung kiểm tra nguồn checkpoint, digest đã ghim, thiếu chương và văn bản quá ngắn.
- V12-035 HIGH · Registry và Gateway hỗ trợ local_llm và openai_account, xác thực riêng, giá 0, chặn tuyến trả phí cả khi cấu hình DB bị đổi. Không sửa OAuth.
- Kiểm tra offline lại theo thứ tự 29 + 56 + 2 + 3, build và Playwright 1 PASS. Đang chờ hồi quy toàn bộ. Máy có đúng digest gemma3:4b nhưng cloud.disabled=false. Dừng trước prompt.

## SCRIPT ONLY · P1–P5 · 14/12/2026

Launcher V1.2 chỉ chạy script_api. LOCAL qua LocalExecution, SQLite lease, migration 008, QC ≥85, P12/P13. Test local theo thứ tự: 28 provider/contract, 17 billing, 2 migration/shared API, 2 Story (MOCK transport), build và 1 Playwright PASS. Lần đầu 1 fixture thiếu /api/ps đã sửa. Chờ full regression và Windows CI.

## V1.2 P0 · 14/12/2026

Integration riêng từ f0cd762, snapshot C 8e6e461, merge D 70872c6. Hai xung đột registry và GPU đã xử lý. Chưa nghiệm thu. OAuth A chưa có commit riêng trong refs local.

# 14/12/2026
## V1.2 Architecture & Integration Baseline · V12-004, V12-008, V12-010 (`integration/account-local-v1.2`)
Tạo `backend/app/core/execution_contract.py` tách độc lập `ConnectionMode` (`MOCK|LOCAL|ACCOUNT|API`) khỏi `DataMode` (`MOCK|LIVE`) và thực thi `ZERO-SURPRISE-BILLING` trong `ai/registry.py` và `ai/gateway.py` (`V12-004`); cập nhật `tts/contracts.py` và `tts/local_piper.py`. Nâng cấp `backend/app/core/gpu_coordinator.py` thành SQLite WAL lease đa tiến trình có heartbeat, stale lease recovery, monotonic fencing token và strict unload verification (`V12-008`). Tạo migration `007_account_local_modes.py` (tái sử dụng `providers.base_url` từ `001_core.py`, thêm `auth_mode`, `execution_mode`, `account_sessions` không lưu token), bổ sung Shared API `/api/v1/system/execution-contract` & `/api/v1/system/gpu-lease`, chuẩn hóa ma trận cô lập Agent A–E và bảng finding V1.2 (`V12-010`). Xác minh **241/241 tests PASS** (230 V1.1 + 11 V1.2) và `npm run build` PASS (`2.91s`). Báo cáo tại `V1_2_INTEGRATION_STATUS.md`.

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
