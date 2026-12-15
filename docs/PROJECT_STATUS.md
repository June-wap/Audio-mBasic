## 15/12/2026 · P07 Story Memory và accounting P08

Đã vá P07 và accounting P08 trên nhánh integration, kiểm chứng MOCK. Run 2 vẫn dừng tại P07-01, 0/7 chương có bộ nhớ. Chưa chạy Run 3. [Báo cáo bản vá](P07_P08_FIX_REPORT.md)

## 15/12/2026 · Gemini Free 30 phút · Run 2

Run 2 LIVE trên HEAD 017aa9f vượt P08-01 sau phân xử nhưng dừng ở P07-01 sau 6 lỗi schema. 0/7 chương có bộ nhớ đã lưu. Không chuyển phase. [Báo cáo Run 2](GEMINI_RUN2_017AA9F.md)

## 15/12/2026 · Windows CI PASS (`49442030155`) & First Gemini Free 30m LIVE Benchmark (`d0fd6761...`)

Windows CI run `49442030155` trên `codex/integration-v12-script-only` (`fa39e1e`) đạt **SUCCESS**. Sau khi backend xác minh lại hồ sơ Gemini Free (`profile_id=5fc88f1a...`, `model=gemini-3.1-flash-lite`, live discovery `OK`, `request_cap=32`), đã chạy 1 lượt benchmark LIVE *Biên bản chuông thứ ba* (`d0fd6761...`, `GPT_MANUAL_GEMINI_FREE`, `QUALITY_FIRST`). `P01–P05` qua sạch (`0` LLM calls); `P06-01` viết đạt `863` từ (`6,84s`, đúng POV, 0 lặp đoạn, 1 đoạn gộp) sau 2 lượt sai `ordinal`; `P08-01` (`8,38s`) dừng **`BLOCKED`** (`0/7` chương accepted, `6/32` req, `8.759` in / `3.818` out, `cost_microusd=0`) do 3 lỗi kỹ thuật rõ ràng: `CR-GEM-01` (`local.py:317` chỉ bật `adjudicate_findings` cho `LOCAL`, chưa bật cho `HYBRID`), `CR-GEM-02` (tiền tố `!U08`/`!C02` chưa parse ra rule ID), `CR-GEM-03` (`P06` ordinal & tách đoạn `\n\n`). Chi tiết tại `docs/antigravity/GEMINI_30M_ACCEPTANCE_REPORT.md`.

## 15/12/2026 · Phase A Final Integration hoàn tất cục bộ (`codex/integration-v12-script-only` @ `67af0007`)

Thực hiện thay Codex Lead theo ủy quyền Owner: tích hợp `--no-ff` nhánh `antigravity/wave-semantic-verification` (`aeafb95`) vào `codex/integration-v12-script-only` (base `3f3f487`, merge `67af0007`, 0 conflict, bảo toàn Q0–Q6, snapshot `7965cd24...` và V1.1 UI). Xác minh full regression toàn repo: **`558/558` backend pytest PASS** (`18m00s`), **`npm --prefix frontend run build` PASS** (`6,82s`), **`2/2` Playwright V1.2 SCRIPT ONLY PASS** (`17,59s`). Phase B (Local Freeze & checkpoint `43c8f5d3...`) nguyên vẹn; Phase C/D dừng **`BLOCKED_NEEDS_OWNER_ACTION`** chờ Owner xác nhận tươi hồ sơ Gemini Free Tier và cho phép push Windows CI; chưa merge `main`, chưa production ready.

## 15/12/2026 · V1.2 Final Integration Audit & Gemini Free Readiness (`antigravity/wave-semantic-verification`)

Dừng mở rộng Local Engine theo Strategy Freeze; bảo toàn nguyên vẹn checkpoint `43c8f5d3...` (`PRAGMA integrity_check=ok`, `1/7` chương, `P07-01` committed, `BLOCKED` tại `P08-02`). Hoàn tất Validator Safety Audit (`VAL-SAFE-01`: siết miễn trừ duplicate dialogue/rule/foreshadowing ở `<= 30` từ), GPT Manual Import (`MOCK_VERIFIED`) và ban hành `FINAL_INTEGRATION_REPORT.md`, `GEMINI_FREE_LIVE_READINESS_REPORT.md`, `V12_RELEASE_READINESS_REPORT.md`. Trạng thái Gemini LIVE: **`BLOCKED_NEEDS_OWNER_ACTION`** (chờ Codex Lead tích hợp `antigravity/wave-semantic-verification` vào `codex/integration-v12-script-only` đang ở `3f3f487` và Owner duyệt hồ sơ Free Tier mới). Chưa production ready.

## 15/12/2026 · Wave Chapter 2 Recovery & Hybrid Acceptance (Antigravity `antigravity/wave-semantic-verification`)

Hoàn tất audit Chapter 2 (`43c8f5d3...`, Gate H4 PASSED `1/7` chương, `P07-01` committed 1 lần, dừng `BLOCKED` ở `P08-02` do `21/30` đoạn lệch POV + `10/30` đoạn lặp 5× trên Gemma 4B và tag `[P11.S2]` ở finding `2-1`), bổ sung `check_pov_consistency()`, `classify_duplicate_scenes()`, đồng bộ `P06 incomplete` trên `live_execution.py` và bộ test Task I (`79/79` MOCK + `2/2` Playwright + build PASS). Dừng tối ưu Local theo Stop Condition, bàn giao Codex Lead tích hợp và ưu tiên GPT Manual + Gemini Free Tier khi Owner duyệt hồ sơ (`BLOCKED_NEEDS_OWNER_ACTION`).

## 15/12/2026 · Vá đoạn và đối chứng Qwen Local

Đã nhận báo cáo 336f2ec qua 7464595 và triển khai vá đoạn Local, ràng buộc sự kiện tương lai cùng kiểm tra cơ học trước P08. Qwen 7B là lựa chọn Local cho P08/P10, xác minh đúng digest. Một lượt Gemma viết và Qwen kiểm dừng BLOCKED tại Chương 1 vì còn High chưa xác minh. Chưa chuyển phase.

## 15/12/2026 · Kiểm soát P06, P08 và P10

Nhận bàn giao 0576727 qua 851ee5c. Lượt Local sau sửa hook vẫn BLOCKED ở P08-01, 0/7 chương được chấp nhận. Đã triển khai ba CR-QA và xác minh bằng kiểm thử có mục tiêu. Chờ lượt đối chứng mới để đánh giá hành vi Gemma.

## 14/12/2026 · Tiếp nhận benchmark Local Antigravity

Đã nhận bàn giao 05f41af và tích hợp vá NameError khi API đọc finding có Writing Contract tại 18868e8. Gemma 4B có bản nháp Chương 1 đạt độ dài, nhưng dừng ở P08 sau hai lượt sửa và 0/7 chương được chấp nhận. Cập nhật hook trong kế hoạch cho lượt tiếp theo. Vẫn chặn chuyển phase.

## V1.2 · Chuẩn bị benchmark Local

Đã chuẩn bị đường Local Offline nhập P01–P05 để đối chứng cùng kế hoạch. Chưa chạy Gemma thật trong mốc này. Antigravity nhận prompt qua docs/benchmarks/PROMPT_ANTIGRAVITY_LOCAL_30M.md.

## 14/12/2026 · Kết quả Hybrid LIVE

Owner đã duyệt một truyện Biên bản chuông thứ ba, 30 phút, Quality First, cap 26. Tại mã bb63dde, kế hoạch P01–P05 và CONTEXT-01 qua kiểm tra. Hai phản hồi Gemini hoàn tất ở tầng HTTP nhưng đều bị chặn khi xác thực chương P06-01. Điều kiện trả cùng mã lỗi gồm ordinal chương và độ dài 800–1.200 đơn vị. Phản hồi bị loại không lưu văn bản, nên chưa xác định điều kiện nào sai. Ledger ghi 3/26 request gồm 1 discovery và 2 lượt P06, 3.700 input và 2.538 output token. Hai lượt viết mất 6,66 và 9,22 giây theo usage. Thinking, RAM/VRAM, số dư thực phía Google và phí thực trên báo cáo Google chưa đo. Chưa có chương đạt, QC, review, duyệt hay ZIP. Giữ checkpoint để đối chiếu hợp đồng P06 trước khi chạy tiếp.

## V1.2 · Phiên cục bộ

V1.2 chạy trên cổng 8766 với phiên riêng. Hồ sơ Gemini chưa lưu.

## V1.2 · Gemini auth key

V1.2 chạy cục bộ tại cổng 8766. Hỗ trợ định dạng auth key có tiền tố AQ. Hồ sơ vẫn NOT_CONFIGURED.

## 14/12/2026 · Hybrid LIVE readiness

Đã kiểm tra mốc local và origin 58c3535, Windows CI 49300228142 đạt. Wave readiness chuẩn bị một truyện 30 phút và kiểm tra hồ sơ trước khi duyệt. GPT LIVE vẫn khóa. Gemini chưa cấu hình trong worktree tích hợp. BLOCKED_NEEDS_OWNER_ACTION. Tra cứu HYBRID_LIVE_READINESS.md.

## 14/12/2026 · V1.2 Hybrid và Antigravity

Mốc V1.2 SCRIPT ONLY f84a90e sau merge 99e8afd tại 04d1254. Đã tích hợp preset, quota, Smart Fallback, hợp đồng quy tắc và giao diện. Owner cho phép push riêng nhánh tích hợp và chạy Windows CI sau khi local đạt. Chưa duyệt Hybrid LIVE, batch, merge main hoặc phát hành. Trạng thái BLOCKED_NEEDS_OWNER_ACTION cho benchmark. Không nâng phần trăm từ số test. V1.1 giữ nguyên phạm vi đã chốt.

## 14/12/2026 · Wave 3 Real Story & Wave 5A Windows CI

- **Wave 5A (Windows CI):** Đã push `codex/integration-v12-script-only`; [Run 49218297389](https://github.com/June-wap/Audio-mBasic/actions/runs/49218297389) trên `10d2678` đạt **SUCCESS**. Đang kích hoạt CI cho các commit sửa lỗi 4B thực tế.
- **Wave 3 (`V12-037` CLOSED, `V12-038` PARTIAL/BLOCKED_AT_QC):** Khởi động Ollama Local Only (`OLLAMA_NO_CLOUD=1`, `OLLAMA_CONTEXT_LENGTH=32768`, `cloud.disabled=true`). Chạy thật 1 truyện 30 phút bằng `gemma3:4b` (*Gốm Vong Sinh*, `Linh dị/quy tắc`, 7 chương, `6.545` từ, `28,46` phút ước tính, `469.659` in / `163.222` out tokens, `45,9` tok/s, Peak VRAM `2,90 GB`, `$0`). Sau 2 vòng `P10`, `P09` đạt `100/100` reviewer score nhưng tổng điểm sau trừ lỗi `P08`/`validators` là **`67/100 < 85`** nên Quality Gate chặn xuất (`BLOCKED`). Chờ Owner đọc thử bản thảo để quyết định bước tiếp theo.

---

## 14/12/2026 · Wave 2 Integration & Independent QA (`76a976e` / `6f69af4`)

- Đã điều phối và tích hợp 5 Subagent (`A: d75aada`, `B: e5a28e8`, `C: 8e914b2`, `D: f1dc518`, `E: 6f69af4`) trên `codex/integration-v12-script-only`.
- Đóng offline `V12-E01` (gói xuất B14 đầy đủ trong `script_export.py` + `local.py`) và `V12-E02` (`script_queue.py`, `009_script_queue.py`, `route.py`, `script_api.py`, `script.tsx`).
- **Single-pass full regression:** **351 passed, 0 failed, 0 skipped** (`893.43s`, `1` `StarletteDeprecationWarning`).
- **Frontend build (`npm --prefix frontend run build`):** **PASSED** (`2.04s`, 0 errors).
- **Gate 1 (Integration):** `VERIFIED_OFFLINE` (chờ Owner duyệt push để chạy Windows CI).
- **Gate 2 (Real Story):** `BLOCKED_NEEDS_OWNER_ACTION` (Ollama `127.0.0.1:11434` đang offline, cần Owner bật với `OLLAMA_NO_CLOUD=1`).

---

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

# Trạng thái ngày 14/12/2026

## V1.2 Architecture & Integration Baseline (`integration/account-local-v1.2`, `V12-004`, `V12-008`, `V12-010`)

Hoàn tất kiến trúc nền và hợp đồng tích hợp V1.2 (`Account & Local AI Edition`) trên nhánh `integration/account-local-v1.2` từ baseline `f0cd762` (**bảo toàn 100% V1.1 `VERIFIED_OFFLINE`**, **không merge `main`**, **không gọi API trả phí**). Báo cáo chi tiết tại `V1_2_INTEGRATION_STATUS.md` và `docs/V1_2_ARCHITECTURE_CONTRACT.md`:

- **V12-004 (`VERIFIED_OFFLINE`):** Hoàn thiện Unified Execution Contract (`backend/app/core/execution_contract.py`), tách trực giao `ConnectionMode` (`MOCK|LOCAL|ACCOUNT|API`) khỏi `DataMode` (`MOCK|LIVE`), enforce `ZERO-SURPRISE-BILLING` trong `Registry.route()` và `Gateway.generate()`, cập nhật `PiperTTSProvider` (`connection_mode="LOCAL"`, `execution_mode="LIVE"`, `is_mock=False`, `$0`).
- **V12-008 (`VERIFIED_OFFLINE`):** Nâng cấp `GPUCoordinator` (`backend/app/core/gpu_coordinator.py`) lên SQLite WAL đa tiến trình với background heartbeat, stale lease recovery, monotonic fencing token, và bắt buộc xác minh unload thành công trước khi cấp GPU (`GPUUnloadError`).
- **V12-010 (`VERIFIED_OFFLINE`):** Ban hành migration `007_account_local_modes.py` (`006 → 007`, tái sử dụng `providers.base_url`, thêm `providers.auth_mode`, `routes.execution_mode`, bảng `account_sessions` không lưu token), Shared API (`/api/v1/system/execution-contract`, `/api/v1/system/gpu-lease`, mở rộng `/api/v1/system/diagnostics`), Ma trận cô lập Worktree/DB/Port/Output cho Agent A–E, và chuẩn hóa bảng Finding `V12-001..010`.
- **Kiểm thử hồi quy:** **241/241 tests xác minh PASS** (230 V1.1 + 11 V1.2; full suite 240/241 khi chạy song song `npm ci` + 3/3 Playwright acceptance PASS độc lập `131.32s`); `npm run build` **PASSED** (`2.91s`, 0 lỗi).
- **Chính sách song song:** Không chờ `ACCOUNT_MODE` mới cho phép Local TTS phát triển; chỉ tích hợp từng module sau khi đạt PoC Gate.

---

## Milestone 05 · Final Offline Release Candidate V1.1 (`integration/audio-only-v1.1`, `ASF-072` → `ASF-081`, FEATURE FREEZE)

Hoàn tất nghiệm thu **Phase 8 — Final Offline Release Candidate V1.1 (Audio-Only)** trên nhánh `integration/audio-only-v1.1` (**chưa merge `main`**, **chưa phát hành chính thức**, **chưa tuyên bố LIVE production ready**). Báo cáo đầy đủ tại `docs/RELEASE_CANDIDATE_REPORT.md`:

- **Single-Pass Full Regression (`ASF-078`):** **`230/230 PASSED`** trong **1 lượt chạy đơn duy nhất** (`1368.87s`, 0 fail, 0 skipped, không cộng dồn); `npm run build` **PASSED** (`3.08s`, 0 lỗi, 0 warning).
- **Khắc phục `ASF-080` & `ASF-081`:** Chuyển `test_audio_only_v11_ui.py` sang ephemeral port (hết lỗi đụng port `8003`); phân biệt hành vi nghiệp vụ thực tế `manual` (pause sau `P04` Dàn ý chờ người dùng `resume`) vs `semi` (chạy liền mạch đến `EXPORT`, dừng trước Quality/Approval Gate) vs `auto` (MOCK-only, qua đủ 11 điều kiện Quality Gate).
- **Đóng 9/9 API Gaps (Backend + Frontend):** Hoàn tất nối `SystemLogsPage` (`/api/v1/system/logs`) và `DashboardPage` (`/api/v1/system/diagnostics`, `/api/v1/automation/schedules`).
- **Tài liệu Milestone 06 & Cài đặt RC:** Ban hành `docs/LIVE_VALIDATION_PLAN.md` và `docs/RC_WINDOWS_INSTALL_GUIDE.md`.

---

## Integration Milestone 04 & 05 Final · ASF-067 đến ASF-071 (`integration/audio-only-v1.1`)

Hoàn tất **Milestone 04 & 05 Final Integration** trên nhánh tích hợp chính thức `integration/audio-only-v1.1` (xác nhận `b4940f5` và `2585652` đã là ancestor của `20f6a59`, không merge lặp; **không merge `main`**, **không gọi API trả phí**, **không tạo video**):

| Nhóm Finding | Trạng thái | Bằng chứng thực tế |
|---|---|---|
| `ASF-037` → `ASF-042` | `VERIFIED_OFFLINE` | Story/Quality LIVE (`4a05a6a`), TTS cache v2 + model, Audio idempotency `(story_id, payload)`, Unified Approval Gate, Windows CI `ffmpeg 7.1.1`, full regression. |
| `ASF-043` → `ASF-059` | `VERIFIED_OFFLINE` | Automation hardening (`139af8c` + `b4940f5`): `RuntimeAudioAdapter` gọi Audio Service thực, Persistent Budget/RateLimit fail-closed, Scheduler WAL + lease + `Asia/Ho_Chi_Minh`, full-duration 30/45/60p benchmark. |
| `ASF-060` → `ASF-066` | `VERIFIED_OFFLINE` | Đóng toàn bộ `FE-GAP-001`..`FE-GAP-009` trên backend thực (`docs/openapi_v1.1.json`, 50 endpoints) + Frontend V1.1 (`2585652`). |
| `ASF-067` (Collection Audit) | `VERIFIED_OFFLINE` | Clean-room `90e70cf`: **220 tests collected** (≥ 212 dự kiến, bảo toàn 100% tên test). |
| `ASF-068` (Scheduler Lifecycle) | `VERIFIED_OFFLINE` | `SchedulerRuntime` gắn FastAPI `lifespan` tự động dispatch batch vào `queue` thật không cần trigger thủ công (`test_asf068_*` PASS). |
| `ASF-069` (Unified Accounting) | `VERIFIED_OFFLINE` | Cross-module fail-closed, unknown usage, active/expired lease, concurrent workers (`test_final_hardening_asf054_059.py` 7/7 PASS); giữ LIVE bị khóa. |
| `ASF-070` (Clean Baseline) | `VERIFIED_OFFLINE` | Clean-room worktree `90e70cf` (0 dirty): `uv sync --frozen`, `npm ci`, `npm run build` (`3.17s`), `219/220` trong lượt tải nặng + `1/1` (`test_audio_only_v11_ui.py` PASS `12.85s`, đã gia cố wait button). |
| `ASF-071` (Docs & LIVE Gate) | `VERIFIED_OFFLINE` / `PENDING_LIVE_VALIDATION` | Đã cập nhật đủ 6 tài liệu quản trị + LIVE Smoke Test Plan; LIVE API/TTS giữ trạng thái **`PENDING_LIVE_VALIDATION`**. |

---

## Hotfix ASF-079 · Story LIVE Production Status (`integration/audio-only-v1.1`)

Đã sửa lỗi ánh xạ `production_status` khi Story LIVE đang dừng ở `WAITING_APPROVAL` chờ xác nhận chi phí AI (ví dụ bước `SELECTION` hoặc `P01`):
- Ưu tiên `job_status == "WAITING_APPROVAL"` trong cả `backend/app/audio/service.py:resolve_production_status()` và `backend/app/automation/state_machine.py:resolve_production_status()`, tuân thủ Contract V1.1 (không thêm trạng thái mới ngoài Contract).
- Bổ sung `resolve_production_action()` trả metadata `production_stage`, `waiting_reason`, `next_action`, `action_label` trên `GET /api/v1/stories/{story_id}/audio` và `docs/openapi_v1.1.json`, phân biệt rõ: chờ xác nhận chi phí AI (`AI_COST_CONSENT` / `CONFIRM_AI_COST`), chờ Quality Review (`QUALITY_REVIEW_REQUIRED` / `RUN_QUALITY_CHECK`), và chờ duyệt kịch bản cuối (`FINAL_SCRIPT_APPROVAL` / `APPROVE_FINAL_SCRIPT`).
- Cập nhật UI (`AudioStudioPage.tsx`, `StoryLibraryPage.tsx`, `types/api.ts`) hiển thị đúng bước và hành động cần thực hiện.
- Không hạ Approval Gate, không tự chuyển job chờ consent sang `QUEUED`, không gửi request LIVE khi thiếu consent.

---

## Integration Milestone 04 · Agent D Final Hardening + Agent E Frontend V1.1 (`integration/audio-only-v1.1`)

Hoàn tất **Integration Milestone 03 & 04** trên nhánh tích hợp `integration/audio-only-v1.1` (**chưa merge `main`**, **chưa tuyên bố LIVE production ready**):

- **Agent D (`b4940f5`, ASF-054 → ASF-059):** Đã merge `--no-ff` vào `integration/audio-only-v1.1` (0 conflict), mount `/api/v1/automation/schedules*` và `/api/v1/automation/scheduler/status` vào `backend/app/api.py`, xác minh toàn bộ 21/21 test hardening ASF-043..059 đạt.
- **Agent E Frontend (`feature/frontend-v1.1`, `2585652`):** Đã merge `--no-ff` giữ nguyên lịch sử 6 commits và giữ nguyên file frontend legacy (`Audio.tsx`, `Stories.tsx`, `Quality.tsx`, `Providers.tsx`) chờ xác minh đầy đủ.
- **Đóng API Gaps & Thống nhất Contract:**
  - `FE-GAP-001` (**RESOLVED**): Thống nhất duy nhất đường dẫn `/api/v1/automation/schedules*`; `SchedulerPage.tsx` kết nối thật (create daily/interval, timezone `Asia/Ho_Chi_Minh`, pause/resume/cancel, triggers).
  - `FE-GAP-002` (**RESOLVED**): Bổ sung `GET /api/v1/system/diagnostics` (SQLite integrity/WAL/revision, FFmpeg/FFprobe, dung lượng trống, worker/scheduler status) và nối vào `SettingsPage.tsx`.
  - `FE-GAP-003` (**RESOLVED — Bảo mật Backup/Restore**): Bổ sung `POST /api/v1/system/backup` (SQLite Online Backup API + SHA-256) và `GET /api/v1/system/backups`; khóa `POST /api/v1/system/restore` trả `409 restore_requires_offline_cli` để chống hỏng DB khi worker đang chạy.
  - `FE-GAP-004` (**RESOLVED**): Mở rộng `StoryBatch.mode` hỗ trợ `manual | semi | auto` (giữ `Batch.mode` = `semi` cho hồi quy Phase 1) và mở khóa 3 chế độ nghiệp vụ trong `ProductionStudioPage.tsx`.
  - `FE-GAP-007` (**RESOLVED**): Bổ sung `GET /api/v1/stories/{sid}/export/metadata.json` (P13 Audio-Only) và `GET /api/v1/stories/{sid}/package` (không MP4) nối vào `ExportLibraryPage.tsx`.
  - **OpenAPI thực tế:** Xuất 50 endpoints vào `docs/openapi_v1.1.json` để bàn giao Agent E.
  - **Phân công còn lại (ASF-060..066):** `FE-GAP-005` (P12/P13 editable prompt versioning), `FE-GAP-006` (Voice preview & cost estimate), `FE-GAP-008` (Global logs endpoint), `FE-GAP-009` (Server-side story pagination).
- **Kiểm thử toàn hệ thống:** **208/208** Python tests (unit, contract, integration, ASF-054..059, Milestone 04 APIs, fault/security, benchmarks 5/10/20) + **6/6** Playwright E2E (`test_browser.py`, `test_audio_only_v11_ui.py`, `test_frontend_acceptance.py` FE-T01..FE-T12) = **214/214 PASSED**; `npm run build` (`tsc --noEmit && vite build`) **PASSED**.

---

## Integration Milestone 03 · Full Audio-Only V1.1 & Automation (`integration/audio-only-v1.1`)

Hoàn tất **Integration Milestone 02 & 03** trên nhánh tích hợp chính thức `integration/audio-only-v1.1` (giữ `feature/core-integration` làm nhánh Architecture & Contract; **chưa merge `main`**, **chưa tuyên bố LIVE production ready**):

- **ASF-037 → ASF-042:** Đã xác minh & đóng toàn bộ (Story & Quality LIVE `4a05a6a`, TTS cache key `v2` + `model`, Idempotency theo `story_id + payload`, Unified Approval Gate qua `approved_binding()`, Windows CI `ffmpeg 7.1.1` + `GITHUB_PATH`, full launcher & Playwright regression).
- **ASF-043 → ASF-051 (Automation Integration):** Đã merge `--no-ff` bản hardening của Agent D (`139af8c`, 0 conflict) vào `integration/audio-only-v1.1`, mount `/api/v1/automation/schedules*` vào `backend/app/api.py`, xác minh `RuntimeAudioAdapter` gọi trực tiếp `backend.app.audio.service` (không dùng Audio Fixture trong production runtime), giữ duy nhất một migration `006_audio.py` (Scheduler dùng SQLite WAL riêng tại `DATA/automation/scheduler.sqlite`).
- **ASF-052 (Clean Baseline):** Đã audit và commit sạch 2 thay đổi ASF-038 (`backend/app/tts/contracts.py`, `tests/test_audio_pipeline.py`) tại `2801448`; trạng thái working tree hoàn toàn sạch.
- **ASF-053 (Full Collection & Execution):** `pytest --collect-only -q` thu thập đủ **199 tests** (không mất bất kỳ test nào từ `4a05a6a` hay các phase trước); chạy trọn bộ trong 1 lượt không loại trừ đạt **199/199 PASSED** (`751,61s`). `npm run build` đạt (`5,71s`).
- **Frontend Handoff (Agent E):** Đã ban hành hợp đồng API, schema, state machine và phân định quyền sở hữu Frontend tại `docs/agents/AGENT_E_FRONTEND_HANDOFF.md`.
- **Tuyên bố:** Không gọi API trả phí; không có video (Phase 6 `REMOVED_FROM_SCOPE`); **chưa nghiệm thu LIVE production**.

---

## Integration Milestone 02 · Audio-Only V1.1 (`integration/audio-only-v1.1`)

Hoàn tất xử lý toàn bộ review findings **ASF-037 đến ASF-042** trên nhánh tích hợp `integration/audio-only-v1.1` (chưa merge `main`, chờ Project Owner phê duyệt):

- **ASF-037 (Story & Quality LIVE):** Đã merge `--no-ff` commit `4a05a6a` vào `integration/audio-only-v1.1` (0 conflict); 24/24 test Story & Quality LIVE đạt.
- **ASF-038 (TTS Cache Key):** Bổ sung `model` và `cache_key_version = "v2"` vào cả `TTSRequest.canonical_cache_payload()` và `_voice_settings_sha256()`; đã kiểm thử đổi `model` cùng `provider`/`voice_id`/`text` tạo cache miss.
- **ASF-039 (Audio Idempotency):** Ràng buộc `request_hash` theo `(story_id, payload)` và kiểm tra `existing.story_id != story_id` trả `409 conflict` khi hai truyện dùng cùng `Idempotency-Key`.
- **ASF-040 (Unified Approval Gate):** Thống nhất `verify_approval_gate()` ủy quyền trực tiếp cho `backend/app/story/binding.py:approved_binding()` tại cả 3 điểm (enqueue, worker claim, pre-publish); từ chối mọi mode không xác định cho LIVE (`409 mode_mismatch`).
- **ASF-041 (Windows CI):** Cập nhật `.github/workflows/checks.yml` ghim `ffmpeg 7.1.1`, ghi vào `$env:GITHUB_PATH` và có step xác minh `ffmpeg`/`ffprobe` độc lập.
- **ASF-042 (Full Regression):** Đã đồng bộ `.venv` cô lập trong worktree tích hợp (`uv sync --frozen --python 3.12`) và chạy **toàn bộ pytest một lần duy nhất không loại trừ**: **152/152 PASSED** (gồm Windows Launcher, Playwright Edge Browser, Recovery, Story & Quality LIVE, Contract V1.1, Audio/TTS/Subtitle, E2E Integration). Frontend build (`tsc --noEmit && vite build`) **PASSED**.
- **Trạng thái Agent B & Agent D:** Agent B (`feature/phase-5-audio-engine`) dừng tại `62a5cd2` (đã merge, không có commit mới). Agent D (`feature/automation-qa`) dừng tại `5cdc5d6` (chưa có commit Automation/Scheduler có báo cáo test nên chưa tích hợp theo quy tắc).
- **Tuyên bố:** Không gọi API trả phí; **chưa tuyên bố sản phẩm LIVE sẵn sàng**.

---

## Integration Milestone 01 · Audio-Only V1.1 (`integration/audio-only-v1.1`)

Đã hợp nhất Phase 4 Quality (`b3a0b6e`), Architect Contract V1.1 (`docs/API_CONTRACT.md`, `docs/SCOPE_V1_1.md`, `docs/MODULE_OWNERSHIP.md`, `docs/INTEGRATION_PLAN.md`) và Phase 5 Audio Engine (`62a5cd2`) trên nhánh tích hợp riêng `integration/audio-only-v1.1` (chưa merge `main`, chờ Project Owner phê duyệt).

- **DB Migration 006 (`006_audio.py`):** Thống nhất `voice_profiles`, `audio_runs`, `audio_chunks`, `audio_exports` và `tts_usage` ledger; giữ bất biến `001..005`; đã kiểm thử nâng cấp `005 → 006` có backup/restore, `integrity_check=ok`, `foreign_key_check=[]`.
- **Backend & Worker:** Đã mount `/api/v1/voices*`, `/api/v1/stories/{sid}/audio`, `/api/v1/audio/*`, `/api/v1/tts-usage`; nối `WindowsVault`, lease/fencing token, Tier-2 Approval Gate tại 3 điểm (enqueue, claim, pre-publish), chặn MOCK approval chạy LIVE TTS.
- **SCOPE-001:** Loại bỏ yêu cầu video (`16:9`/`9:16`, `template_id`) ở UI/API V1.1; đánh dấu Phase 6 `REMOVED_FROM_SCOPE`; giữ FFmpeg/FFprobe chỉ cho audio.
- **Frontend tối thiểu:** Thêm `frontend/src/Audio.tsx` (Voice Profiles, tạo audio từ kịch bản đã duyệt, tiến độ, pause/resume/retry/cancel, audio player, download MP3/WAV/SRT/ASS/manifest, hiển thị chi phí và nhãn MOCK/LIVE).
- **Kiểm thử:** 124/124 bài Python đạt (73 hồi quy Phase 1–4 + 24 Contract V1.1 + 7 E2E Integration + 20 Phase 5 Audio/TTS/Subtitle); `npm run build` đạt. Không gọi API trả phí; **chưa tuyên bố sản phẩm LIVE sẵn sàng**.

---

Phase 4 Quality Engine MOCK trên feature/phase-4-quality-engine từ 2b300f87356dbaa792ea2fa0ce5c8bd5a57aa1e4, chờ Project Owner review. Phase 2 được duyệt offline. Phase 2 và 3 chưa merge. Bản nháp riêng trong [PR 2](pr/PHASE_2.md) và [PR 3](pr/PHASE_3.md).

Đã bổ sung kiểm tra chương và toàn truyện, đối chiếu kho cục bộ, sửa có giới hạn và duyệt theo phiên bản. DB 005 đã được sao lưu trước nâng cấp. Xem TEST_REPORT.md và HANDOFF.md. Chưa nghiệm thu LIVE, chưa đánh giá sáng tác hay âm thanh. Dừng trước Phase 5.

### V12-011 · Agent D · 14/12/2026
Đã đối chiếu SHA-256 của 7 tệp PoC trong agent-d-v12. Bản thô ở .runtime/V12-011-D (ngoài Git). Bản lưu script .py.txt chỉ dùng để đối chiếu, chưa có kiểm tra Cloud. JSON trong docs/benchmarks/local_llm chỉ giữ số liệu và mã tác vụ. Pytest Local LLM trước sửa đạt 5/5 MOCK. Agent C cần đối chiếu local_llm.py với d8b28d6 trước tích hợp. Không thay đổi thư mục chung.

### Agent D · P1 · 14/12/2026
Gemma mặc định, Qwen tùy chọn. Chỉ chấp nhận Ollama tắt Cloud với digest khớp. 14/14 test MOCK provider và contract đạt, build đạt. Smoke Gemma thật khớp 1/2 câu, hai lần unload thành công. Chưa chứng minh ngắt mạng vật lý. Xem LOCAL_LLM_POC_REPORT.md mục 9.

### Agent D · P2 và GPU · 14/12/2026
P2 có adapter LocalExecution và test MOCK 7 chương. P3 chờ route Local của Agent C. Chưa đánh giá truyện thật hoặc mở batch.

### Agent D · Đồng bộ d8b28d6 · 14/12/2026
Đã giải quyết xung đột local_llm.py với policy Agent C. 76/76 test provider, policy, gateway và contract đạt. Thử thật Gemma P06 bị cắt ở 16 token đã bị từ chối và unload thành công. P3 vẫn chờ tích hợp route.
