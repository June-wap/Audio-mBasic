## 15/12/2026 · P07 Story Memory và accounting P08

Bản vá đã qua kiểm thử cục bộ. Chưa xác minh LIVE. Không tự tiếp tục Run 2 hoặc chạy Run 3. Số liệu lịch sử Run 2 vẫn cần đọc từ sổ quota. Không chuyển phase. [Báo cáo bản vá](P07_P08_FIX_REPORT.md)

## 15/12/2026 · Gemini Free 30 phút · Run 2

Story 39675dd1b0fb47aa840a432e702508ea ở P07-01, queue IDLE. Giữ checkpoint và sổ quota trong .runtime/gemini_30m_017aa9f. Không tự tiếp tục. Cần kiểm tra conflicts, revealed, evidence và ghi nhận đầy đủ cả hai lượt P08. Chưa tới P09 hay duyệt cuối. [Báo cáo Run 2](GEMINI_RUN2_017AA9F.md)

## 15/12/2026 · Vá đoạn và đối chứng Qwen Local

Xem GENRE_RULE_BENCHMARK_REPORT.md và báo cáo Antigravity LOCAL_CONTROLLED_RETEST_6F4FD2C_REPORT.md. Lượt thử mới dùng dữ liệu cô lập .runtime/qwen-controlled-20261215, job giữ tại BLOCKED. Sau lượt thật đã tách schema review của Qwen và sửa nhãn log Local, kiểm tra bằng MOCK. P10 chưa được kích hoạt ở lượt Qwen thật. Không dùng số đo này tuyên bố giải quyết trọn vẹn vấn đề 4B.

## 15/12/2026 · Kiểm soát P06, P08 và P10

Báo cáo gốc tại docs/antigravity/LOCAL_CONTROLLED_RETEST_HANDOFF.md. Chưa chạy Local thật trên ba thay đổi. Khi được phép đối chứng tiếp, dùng job riêng và so sánh P06, P08, P10 với d958b31 trong báo cáo Antigravity. Giữ checkpoint lịch sử và Quality Gate.

## 14/12/2026 · Tiếp nhận benchmark Local Antigravity

Đọc docs/antigravity/LOCAL_BENCHMARK_HANDOFF_TO_CODEX.md và docs/benchmarks/HYBRID_MANUAL_30M_PLAN.md. Lượt cũ vẫn ở checkpoint BLOCKED. Lượt sau cần đo lại có kiểm soát với kế hoạch hiệu chỉnh. Chưa chạy benchmark mới hoặc duyệt xuất.

## V1.2 · Chuẩn bị benchmark Local

Dùng prompt Local 30 phút trong docs/benchmarks và giữ nguyên checkpoint Gemini. Phiên Ollama mặc định báo Cloud chưa tắt. Chỉ chạy khi tiến trình riêng xác minh cloud.disabled=true.

## 14/12/2026 · Kết quả Hybrid LIVE

Owner đã duyệt một truyện Biên bản chuông thứ ba, 30 phút, Quality First, cap 26. Tại mã bb63dde, kế hoạch P01–P05 và CONTEXT-01 qua kiểm tra. Hai phản hồi Gemini hoàn tất ở tầng HTTP nhưng đều bị chặn khi xác thực chương P06-01. Điều kiện trả cùng mã lỗi gồm ordinal chương và độ dài 800–1.200 đơn vị. Phản hồi bị loại không lưu văn bản, nên chưa xác định điều kiện nào sai. Ledger ghi 3/26 request gồm 1 discovery và 2 lượt P06, 3.700 input và 2.538 output token. Hai lượt viết mất 6,66 và 9,22 giây theo usage. Thinking, RAM/VRAM, số dư thực phía Google và phí thực trên báo cáo Google chưa đo. Chưa có chương đạt, QC, review, duyệt hay ZIP. Giữ checkpoint để đối chiếu hợp đồng P06 trước khi chạy tiếp.

## V1.2 · Phiên cục bộ

Tải lại V1.2 tại 127.0.0.1:8766 sau khi backend khởi động lại. Sử dụng hồ sơ Gemini đã xác minh trước benchmark.

## V1.2 · Gemini auth key

Tải lại cổng 8766 sau khi dịch vụ đã khởi động lại. Chỉ lưu khóa mới trực tiếp qua ứng dụng. Chờ FREE_TIER_VERIFIED trước khi tạo truyện.

## 14/12/2026 · Hybrid LIVE readiness

Dùng HYBRID_LIVE_READINESS.md cùng docs/benchmarks/HYBRID_MANUAL_30M_PLAN.md. Nhập gói P01–P05 cục bộ, kiểm tra đúng project/model Free Tier và xác nhận riêng cho một truyện. Giữ V12-038 BLOCKED_AT_QC. Chi tiết bằng chứng trong GOM_VONG_SINH_EVIDENCE_RECHECK.md. V12-039 đã đạt trên mốc 58c3535. V12-040 BLOCKED_ACCOUNT_AUTHORIZATION.

## 14/12/2026 · V1.2 Hybrid và Antigravity

Dùng nhánh codex/integration-v12-script-only. Xem CODEX_ANTIGRAVITY_COORDINATION.md, STORY_WRITING_CONTRACT.md, GENRE_RULE_BENCHMARK_REPORT.md và TEST_REPORT.md. Mã f84a90e bao gồm merge 04d1254. Không lấy lại các commit Antigravity đã tích hợp. Quyền push và CI chỉ cho nhánh tích hợp khi kiểm tra đạt. Chưa có quyền Hybrid LIVE. Không yêu cầu khóa qua chat, không ghi khóa trong Git hoặc báo cáo. Chờ Owner duyệt mẫu rồi mới thử thật.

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
