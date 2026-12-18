## 18/12/2026 · Kết quả kiểm thử Xưởng Local

CHECK_LOCAL.bat đã build 1.688 module và chạy 497/497 ca đạt trong 980,89 giây, gồm 10 ca Playwright. Hai ca mới cho công cụ thử giọng chạy riêng đạt 2/2. Tổng cộng 499 ca khác nhau, Ruff và git diff --check đạt. Không chạy Git CI. Đã thử cài ZIP Windows vào thư mục riêng. Chưa có giọng Piper, Whisper hoặc model viết đã xác minh, chưa nghiệm thu sản lượng. [Báo cáo chi tiết](STUDIO_ACCEPTANCE_2026-12-18.md).

## 18/12/2026 · Khôi phục dữ liệu và bộ cài Windows

Đã thử giải nén, SETUP_KIT, mở giao diện, kiểm tra API 200, hàng đợi trống, schema 009 và dừng dịch vụ trên bản riêng. Bổ sung sao lưu trước nâng cấp và lệnh restore-copy có kiểm tra checksum, không ghi đè dữ liệu đang dùng. Ca thử nâng cấp 006 → 009, khôi phục và chặn bản sao hỏng đã đạt. 31/31 ca kiểm tra lại sau lỗi sao lưu đã đạt. 2/2 ca CHECK_VOICE với MOCK đạt. Kiểm tra tại máy chưa thấy model đủ điều kiện, Piper và Whisper. Xem [hướng dẫn](LOCAL_STUDIO.md).

## 18/12/2026 · Xưởng Local · kiểm tra tích hợp

Đã chạy lại build 1.688 module và đạt 9/9 ca Studio cùng giao diện trên Edge. Bao gồm kế hoạch nhập P01–P05, lịch chạy, kiểm tra model phụ, duyệt thủ công và một luồng MOCK thay hai model, dùng bộ ghép audio thật. Lần chạy đầu định vị sai ô chọn trong Playwright, đã chuyển sang vai trò combobox và kiểm tra ở 390 px. Chưa đủ tài nguyên chạy giọng thật. Đang kiểm tra hồi quy, chưa xác nhận sản lượng.

## 18/12/2026 · Xưởng Local · tích hợp bộ viết truyện

Đã ghép chọn lọc mô-đun truyện và kiểm duyệt có sẵn từ 786824b, mở rộng schema đến 009, giữ phê duyệt thủ công và chặn chuyển sang dịch vụ trả phí. 192 bài về kiểm duyệt, hàng đợi, checkpoint và GPU đạt, 80 bài kiểm tra tương thích đạt. Đang tích hợp UI và kiểm tra audio. Chưa nghiệm thu truyện thật.

## 18/12/2026 · Hoàn tất hồi quy offline V1.2

Tiếp tục từ codex/audit-local-v12-no-ci. Thiếu Piper và model giọng trong dự án. Chưa có bản xuất thật đủ điều kiện trong 24 giờ. Chỉ chạy kiểm thử local, giữ khóa suy luận Account và fallback trả phí.

[Kết quả khắc phục V1.2](V12_REMEDIATION_2026-12-18.md)

## 18/12/2026 · API V1.2 và audio local

OpenAPI 66 đường dẫn, 6 API trạng thái đã trả 200 qua Playwright. Gắn Piper cho nghe thử và Audio Service, thêm phép đo xuất 24 giờ. 50/50 test tập trung đạt, build và Ruff đạt. Còn thiếu binary và giọng thật trong dự án. Chờ hồi quy đầy đủ.

## 18/12/2026 · Xác minh OIDC và kiểm thử ASGI

Tái sử dụng xác minh OIDC của dự án tại 786824b. Kiểm tra quyền sau xác minh danh tính. Chuyển test sang HTTPX ASGITransport và AnyIO. 109/109 đạt, không cảnh báo. Chưa xác minh LIVE.

## 18/12/2026 · Tích hợp Local LLM

Đã gộp 5 commit đến ffe8ceb. Giữ kiểm tra digest và trạng thái Cloud. Sau khi bổ sung scope cho tài khoản MOCK, 36/36 test Local LLM và chống fallback đạt. Tiếp tục xác minh OIDC và 6 API.

## 18/12/2026 · Kiểm tra V1.2 offline trên codex/audit-local-v12-no-ci

Giữ các bảo vệ Local LLM ở ffe8ceb khi tích hợp. Xác minh ID token, nối router, chạy Playwright không thay phản hồi API chính. Chưa bật LIVE. Chạy kiểm thử local sau khi gỡ CI.

[Báo cáo kiểm tra hệ thống](SYSTEM_AUDIT_2026-12-18.md)

# Bàn giao Hotfix ASF-079 · Story LIVE Production Status (`integration/audio-only-v1.1`)

- **Trạng thái ASF-079:** **DONE** (đã sửa, kiểm thử hồi quy, cập nhật OpenAPI `docs/openapi_v1.1.json`, build Frontend và push lên `integration/audio-only-v1.1`).
- **Thay đổi API `GET /api/v1/stories/{story_id}/audio`:** giữ nguyên 100% các trường cũ, bổ sung 4 trường metadata (`production_stage`, `waiting_reason`, `next_action`, `action_label`) để Frontend phân biệt `AI_COST_CONSENT`, `QUALITY_REVIEW_REQUIRED` và `FINAL_SCRIPT_APPROVAL` mà không thêm trạng thái ngoài Contract V1.1.
- **Lưu ý:** Không gọi API trả phí, không merge `main`, sẵn sàng tiếp tục Full System QA Milestone 05.

---

# Bàn giao Final Offline Release Candidate V1.1 (`integration/audio-only-v1.1`, FEATURE FREEZE)

- **Báo cáo Release Candidate:** `docs/RELEASE_CANDIDATE_REPORT.md` (kèm bảng benchmark thực tế và đối chiếu `ASF-060..081`).
- **Kế hoạch Milestone 06 LIVE Validation:** `docs/LIVE_VALIDATION_PLAN.md`.
- **Hướng dẫn Project Owner cài đặt & chạy bản RC trên Windows:** `docs/RC_WINDOWS_INSTALL_GUIDE.md`.
- **Single-Pass Regression (`ASF-078`):** **`230/230 PASSED`** trong 1 lượt chạy duy nhất (`1368.87s`, 0 fail, 0 skip); `npm run build` **PASSED** (`3.08s`).
- **Cảnh báo:** Không gọi API trả phí, không merge `main`, chưa phát hành chính thức, **chưa tuyên bố LIVE production ready**.

---

# Bàn giao Milestone 05 · Offline Release Candidate V1.1 (`integration/audio-only-v1.1`)

- **Báo cáo Release Candidate:** `docs/RELEASE_CANDIDATE_REPORT.md`.
- **Nhánh tích hợp:** `integration/audio-only-v1.1` (đã push lên `origin`, **chưa merge `main`**, **chưa phát hành chính thức**).
- **Kết quả tổng hợp:**
  - Agent A (`ab8ec1e`) đã tích hợp sạch + đóng finding `WAITING_APPROVAL`/`LIVE_CHECK`.
  - `FE-GAP-001`..`FE-GAP-009`: **9/9 RESOLVED**, đồng bộ trong `docs/agents/FRONTEND_API_GAPS.md` và `docs/openapi_v1.1.json` (50 endpoints).
  - `ASF-060..078`: Đã đối chiếu, kiểm thử thực tế `ASF-072` (business modes), `ASF-073` (Scheduler `START.bat` lifespan), `ASF-074` (Offline multi-DB backup/restore), `ASF-075` (Package ZIP + FFprobe + security/stale), `ASF-078` (230/230 PASSED + `npm run build` PASS).
- **Cảnh báo:** Không gọi API trả phí, không merge `main`, **chưa tuyên bố LIVE production ready** (còn `ASF-027` và LIVE smoke test theo kế hoạch tại `docs/RELEASE_CANDIDATE_REPORT.md`).

---

# Bàn giao Integration Milestone 04 · Full Audio-Only V1.1 + Frontend (`integration/audio-only-v1.1`)

- **Nhánh tích hợp chính thức:** `integration/audio-only-v1.1` (đã push lên `origin`, chưa merge `main`).
- **Tình trạng tích hợp:**
  - `ASF-054..059` (Agent D `b4940f5`): **DONE** (merge `--no-ff`, 21/21 hardening tests PASS).
  - Frontend V1.1 (Agent E `2585652`): **DONE** (merge `--no-ff`, giữ nguyên lịch sử & file legacy, kết nối thật Scheduler, Diagnostics, Online Backup, P13 Metadata, Audio-Only Package, 3 chế độ `manual|semi|auto`).
  - **OpenAPI bàn giao cho Agent E:** `docs/openapi_v1.1.json` (50 endpoints thực tế).
  - **Thống nhất Scheduler API:** Duy nhất `/api/v1/automation/schedules*` + `/api/v1/automation/scheduler/status`.
  - **Phân công ASF-060..066 (FE-GAP còn lại):**
    - `ASF-060` (`FE-GAP-005` — Agent A/B/C): Expose P12/P13 prompt versioning.
    - `ASF-061` (`FE-GAP-006` — Agent B): Voice preview & TTS cost estimate API.
    - `ASF-062` (`FE-GAP-008` — Agent C): Global sanitized `/api/v1/logs` endpoint.
    - `ASF-063` (`FE-GAP-009` — Agent A/C): Server-side pagination & extended summary cho `/api/v1/stories`.
    - `ASF-064` (Agent E): Kết nối `DashboardPage.tsx` tới `/api/v1/system/diagnostics` & `/api/v1/automation/schedules` cho thẻ Worker & Lịch tiếp theo.
    - `ASF-065` (Agent C + E): Xác minh & dọn dẹp file frontend legacy (`Audio.tsx`, `Stories.tsx`, `Quality.tsx`, `Providers.tsx`) sau Full System QA.
    - `ASF-066` (Agent C + PO): Full System QA + xác minh Windows CI trước khi phê duyệt merge `main`.
- **Tổng kiểm thử:** **214/214 PASSED** (208 Python + 6 Playwright E2E), `npm run build` PASS.
- **Cảnh báo:** Không gọi API trả phí, không merge `main`, **chưa tuyên bố LIVE production ready**.

---

# Bàn giao Integration Milestone 04 & 05 Final · Audio-Only V1.1 (`integration/audio-only-v1.1`)

- **Nhánh tích hợp chính thức:** `integration/audio-only-v1.1` (đã push `origin`, chưa merge `main`).
- **Clean-Room Verified Commit:** `90e70cf4a8275dc8232d96feac052902fa4bfecc` (`220` tests collected, `npm run build` `3.17s`, `OpenAPI v1.1` 50 paths).
- **Trạng thái Findings (`ASF-037` → `ASF-071`):** Toàn bộ `ASF-037` đến `ASF-070` ở trạng thái `VERIFIED_OFFLINE`; toàn bộ `FE-GAP-001` đến `FE-GAP-009` đã đóng bằng endpoint thực.
- **LIVE Smoke Test Plan (`PENDING_LIVE_VALIDATION` — chỉ chạy khi Project Owner cho phép):**
  1. Lưu API key vào Windows Credential Manager qua màn hình AI Providers (không lưu trong Git/log/DB); đặt trần ngân sách thấp (ví dụ `$0.50`) và chế độ `single_attempt=true`, `allow_fallback=false`.
  2. Chạy `POST /api/v1/providers/test` xác nhận kết nối và `usage` thực tế.
  3. Tạo 1 truyện LIVE 30 phút duy nhất (`mode="semi"`), chạy Quality Gate (điểm ≥ 85, 0 critical/high, người đọc đánh giá nội dung), phê duyệt thủ công bản LIVE.
  4. Chạy `POST /api/v1/audio/estimate` kiểm tra dự toán chi phí TTS, sau đó chạy 1 `audio_run` LIVE (`live_approved=true`, trần `budget_microusd`), kiểm tra `ffprobe` MP3/WAV + nghe mẫu đầu/giữa/cuối + đối chiếu phụ đề SRT/ASS + đối soát sổ chi phí AI & TTS.
  5. Chạy `POST /api/v1/system/backup` kiểm tra sao lưu đồng bộ `asf.sqlite` + `scheduler.sqlite` + `limits.sqlite`.

---

# Bàn giao Integration Milestone 03 · Audio-Only V1.1 + Automation (`integration/audio-only-v1.1`)

- **Nhánh tích hợp chính thức:** `integration/audio-only-v1.1` (đã push lên `origin`, chưa merge `main`).
- **Tình trạng ASF-037 đến ASF-053:**
  - `ASF-037..042`: **DONE** (Story & Quality LIVE, TTS cache v2 + model, Audio idempotency theo `story_id + payload`, Unified Approval Gate, Windows CI FFmpeg `7.1.1`, full regression).
  - `ASF-043..051`: **DONE** (hợp nhất `139af8c` từ Agent D, mount `/api/v1/automation/*`, `RuntimeAudioAdapter` gọi Audio Service thực tế, Persistent Budget/RateLimit/Scheduler WAL, P13 Metadata & Audio-Only Production Export, không tạo migration 006 thứ hai).
  - `ASF-052`: **DONE** (commit sạch 2 file ASF-038 tại `2801448`, working tree sạch).
  - `ASF-053`: **DONE** (`199` tests collected, **199/199 PASSED** trong 1 lượt không loại trừ, bảo toàn 100% test từ `4a05a6a`).
- **Frontend Handoff (Agent E):** Đã bàn giao đặc tả endpoint, schema, state machine và quyền sở hữu tại `docs/agents/AGENT_E_FRONTEND_HANDOFF.md`.
- **Cảnh báo:** Không gọi API trả phí, không merge `main`, **chưa tuyên bố LIVE production ready**.

---

# Bàn giao Integration Milestone 02 · Audio-Only V1.1

- **Nhánh tích hợp:** `integration/audio-only-v1.1` (đã push lên `origin`, chưa merge `main`).
- **Tình trạng review findings:**
  - `ASF-037`: DONE — Story & Quality LIVE (`4a05a6a`) đã merge và kiểm thử (24/24 PASS).
  - `ASF-038`: DONE — TTS cache key `v2` đã bao gồm `model` và mọi tham số ảnh hưởng đầu ra.
  - `ASF-039`: DONE — Audio Idempotency ràng buộc `(story_id, payload)`, chặn `409 conflict` khi hai truyện dùng chung key.
  - `ASF-040`: DONE — `verify_approval_gate()` thống nhất gọi `approved_binding()` tại enqueue, worker claim và pre-publish.
  - `ASF-041`: DONE — Windows CI cài `ffmpeg 7.1.1` và persist qua `$env:GITHUB_PATH` + step xác minh độc lập.
  - `ASF-042`: DONE — Full regression **152/152 PASSED** trong một lần chạy (gồm Launcher, Playwright Edge Browser, Recovery).
- **Trạng thái Agent B / Agent D:** Agent B không có commit mới ngoài `62a5cd2`; Agent D (`feature/automation-qa`) chưa có commit Automation mới kèm báo cáo test nên chưa tích hợp.
- **Lưu ý:** Không gọi API trả phí, không merge `main` khi chưa có phê duyệt của Project Owner.

---

# Bàn giao Integration Milestone 01 · Audio-Only V1.1

- **Nhánh tích hợp:** `integration/audio-only-v1.1` (đã push lên `origin`, chưa merge `main`).
- **Tài liệu nguồn Contract:** `docs/API_CONTRACT.md`, `docs/SCOPE_V1_1.md`, `docs/MODULE_OWNERSHIP.md`, `docs/INTEGRATION_PLAN.md`, `docs/agents/ARCHITECT_REPORT.md`, `docs/agents/AUDIO_REPORT.md`.
- **Luồng sử dụng sau `START.bat`:**
  1. Vào **Kho truyện** → tạo lô truyện MOCK → chạy **Kiểm tra lại** (Quality Gate đạt `READY` ≥ 85) → bấm **Duyệt bản MOCK**.
  2. Chuyển sang tab **Phòng Audio** → quản lý Voice Profile → chọn truyện đã duyệt + giọng MOCK → bấm **Tạo Audio**.
  3. Theo dõi tiến độ, sử dụng **Tạm dừng / Tiếp tục / Thử lại / Hủy**, nghe trực tiếp trên trình phát Audio, và tải **MP3 / WAV / SRT / ASS / audio_manifest.json**.
  4. Mọi sản phẩm MOCK hiển thị nhãn `MOCK` và chi phí `0 USD (MOCK)`. Phê duyệt MOCK bị chặn cứng không thể chạy LIVE TTS.
- **Cảnh báo nghiệm thu:** Chưa gọi API LIVE, chưa đánh giá chất lượng giọng đọc thật. Chờ Project Owner review và phê duyệt trước khi merge vào `main`.

---

# Bàn giao Phase 4 · MOCK

Từ START.bat, vào Kho truyện, chọn truyện hoàn tất rồi chọn **Kiểm tra lại**. Đọc điểm, lỗi và mục so trùng. Chọn **Sửa chương** rồi lưu hoặc **Tự sửa MOCK** nếu phù hợp. Tải từng phiên bản ở mục Bản xuất. Chỉ dùng **Duyệt bản MOCK** khi trạng thái đủ điều kiện. Kiểm tra lại nếu kho đã thay đổi. Duyệt không chạy audio.

POST /api/v1/stories/{sid}/quality nhận script_version và rewrite (mặc định false). GET /api/v1/stories/{sid} trả quality với stage, report và history. Sau khi khởi động lại worker hãy tải lại truyện để xem kết quả. Các tệp xuất là ảnh chụp bất biến, state tại thời điểm sửa có thể là null. Xem state mới trong chi tiết truyện sau khi kiểm tra.

Nhánh phụ thuộc lần lượt main ← [Phase 2](pr/PHASE_2.md) ← [Phase 3](pr/PHASE_3.md) ← Phase 4. Bản nháp có liên kết điền sẵn, chưa mở PR trên GitHub do quyền trình duyệt. Không merge hoặc triển khai Phase 5. Chưa chạy LIVE.

## Lịch sử bàn giao Phase 3
Nhánh feature/phase-3-story-engine dựa trên e41e8a0 đã duyệt offline. DB 004, 62 bài kiểm thử cục bộ đạt. Thử bằng START.bat → Kho truyện → Tạo lô truyện. Đọc README.md để xem cách chỉnh sửa và tải từng phiên bản. Không gọi LIVE, merge hoặc sang Phase 4.

Chờ Project Owner review Phase 3. Tách PR Phase 2 từ feature/phase-2-ai-gateway vào main. Chưa tạo được PR vì quyền trình duyệt chặn github.com. Không dùng nhánh Phase 3 làm nguồn cho PR đó.

## Mốc Phase 2
Kho Git dùng origin tại https://github.com/June-wap/Audio-mBasic.git và nhánh feature/phase-2-ai-gateway. Chưa merge vào main. Khi clone mới, chạy INSTALL.bat trước START.bat.

Mở README.md để chạy bản đã cài. API và worker của phiên test đã dừng. DB chính trong data/database, backup ở data/backups. Không đưa .venv, dữ liệu, cache hay thư mục video ngoài phạm vi vào Git.

Đã xác minh luồng mô phỏng bằng Edge và pytest. Một cảnh báo TestClient còn tồn tại. Nếu thay đổi giao diện, build lại trước khi chạy test. Đã kiểm tra phục hồi DB thử vào thư mục mới.

Đọc AI_GATEWAY.md và LIVE_SMOKE.md nếu Project Owner quyết định thử LIVE riêng. Không nhập khóa vào chat hoặc CI. Phase 2 đã đạt 51 bài offline.

### V12-011 · Agent D · 14/12/2026
Đã đối chiếu SHA-256 của 7 tệp PoC trong agent-d-v12. Bản thô ở .runtime/V12-011-D (ngoài Git). Bản lưu script .py.txt chỉ dùng để đối chiếu, chưa có kiểm tra Cloud. JSON trong docs/benchmarks/local_llm chỉ giữ số liệu và mã tác vụ. Pytest Local LLM trước sửa đạt 5/5 MOCK. Agent C cần đối chiếu local_llm.py với d8b28d6 trước tích hợp. Không thay đổi thư mục chung.

### Agent D · P1 · 14/12/2026
Gemma mặc định, Qwen tùy chọn. Chỉ chấp nhận Ollama tắt Cloud với digest khớp. 14/14 test MOCK provider và contract đạt, build đạt. Smoke Gemma thật khớp 1/2 câu, hai lần unload thành công. Chưa chứng minh ngắt mạng vật lý. Xem LOCAL_LLM_POC_REPORT.md mục 9.

### Agent D · P2 và GPU · 14/12/2026
Agent C xem mục 10 LOCAL_LLM_POC_REPORT.md. Nối LocalExecution, P09 và hooks GPU hai chiều với cùng lease_path. Giữ chặn Paid API và kiểm tra Cloud/digest khi hợp nhất d8b28d6.

### Agent D · Đồng bộ d8b28d6 · 14/12/2026
Đã giải quyết xung đột local_llm.py với policy Agent C. 76/76 test provider, policy, gateway và contract đạt. Thử thật Gemma P06 bị cắt ở 16 token đã bị từ chối và unload thành công. P3 vẫn chờ tích hợp route.
