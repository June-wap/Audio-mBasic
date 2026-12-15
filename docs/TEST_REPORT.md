## 15/12/2026 · P07 Story Memory và accounting P08

Full pytest đạt 569/569 trong 833,26 giây, một cảnh báo Starlette về httpx trong TestClient. npm run build đạt. Playwright V1.2 đạt 2/2. SHA-256 của 27 tệp Run 1 và Run 2 không đổi. [Báo cáo bản vá](P07_P08_FIX_REPORT.md)

## 15/12/2026 · Gemini Free Run 2

HEAD 017aa9f · npm run build PASS. Playwright V1.2 đạt 2/2 (Script Only và Hybrid MOCK). Full pytest đạt 564/564 trong 892,86 giây, một cảnh báo Starlette về httpx trong TestClient. Benchmark Gemini LIVE dừng tại P07-01, 0/7 chương commit, 13/32 request. [Báo cáo Run 2](GEMINI_RUN2_017AA9F.md)

## 15/12/2026 · Windows CI (`49442030155`) PASS & First Gemini Free 30m LIVE (`d0fd6761...`)

- **Windows CI (`codex/integration-v12-script-only` @ `fa39e1e`):** Run `49442030155` (`ASF checks`) — **`SUCCESS`**.
- **First Gemini Free 30m LIVE (`story_id=d0fd6761...`, `gemini-3.1-flash-lite`, `QUALITY_FIRST`, `request_cap=32`):**
  - `P01–P05` + `CONTEXT-01`: **PASS** (`0` LLM calls, `0,50s`).
  - `P06-01`: 2 lượt đầu `FAULT schema` (sai `ordinal`, `7,20s` & `7,53s`), lượt 3 **PASS** (`6,84s`, `863` từ, 1 đoạn gộp, đúng POV, 0 lặp đoạn).
  - `P08-01`: **`BLOCKED`** (`8,38s`, `2` findings `UNVERIFIED`, không gọi Adjudication do `local.py:317` chỉ bật cho `LOCAL`).
  - **Tổng tiêu thụ:** `6/32` request (`8.759` in / `3.818` out / `thinking=null`, `29,95s` LLM, `cost_microusd=0`; quota ledger `10/500` RPD tính cả `3` rows cũ + `1` discovery pre-check). Accepted chapters: `0/7`, `P07=0`, `P10=0`.

## 15/12/2026 · Phase A Final Integration Full Regression (`codex/integration-v12-script-only` @ `67af0007`)

Trên nhánh tích hợp `codex/integration-v12-script-only` sau merge `--no-ff` `aeafb95` vào `3f3f487` (`67af0007`, 0 conflict):
- **Full Backend Regression (`pytest --ignore=tests/frontend -q`):** **`558/558 PASSED`** (`1080,55s` / `18m00s`, 0 fail, 0 skipped, 1 `StarletteDeprecationWarning`).
- **Frontend Production Build (`npm --prefix frontend run build`):** **`PASSED`** (`6,82s`, `tsc --noEmit && vite build`, 1667 modules, 0 lỗi).
- **Playwright E2E V1.2 SCRIPT ONLY (`tests/frontend/test_script_only.py`, `test_hybrid_ui.py`):** **`2/2 PASSED`** (`17,59s`). Ghi nhận `tests/frontend/test_frontend_acceptance.py` là bộ kiểm thử legacy V1.1 (`tests/legacy_launcher.py`), tách riêng khỏi bundle V1.2 `/src/script.tsx`.
- **LIVE / Cost:** `$0` API spend; không chạy lại Local LIVE theo Strategy Freeze; không chạy Gemini LIVE vì `BLOCKED_NEEDS_OWNER_ACTION`.

## 15/12/2026 · Validator Safety Audit (`VAL-SAFE-01`) & Final Readiness (`antigravity/wave-semantic-verification`)

Sau khi siết miễn trừ `classify_duplicate_scenes()` ở ngưỡng `<= 30` từ và thêm ca kiểm tra vòng lặp hội thoại dài (`> 30` từ): **79/79 MOCK pytest PASSED** (`18,66s`, 1 `StarletteDeprecationWarning`), `npm --prefix frontend run build` **PASSED** (`1,64s`), **2/2 Playwright E2E PASSED** (`7,98s`). Không chạy lại Local LIVE theo Strategy Freeze; không chạy Gemini LIVE vì `BLOCKED_NEEDS_OWNER_ACTION`.

## 15/12/2026 · Wave Chapter 2 Recovery & Hybrid Acceptance (`antigravity/wave-semantic-verification`)

MOCK Pytest mục tiêu (10 file, gồm `test_chapter2_recovery_qa.py` phủ đủ 11 kịch bản Task I, `test_wave_semantic_verification.py`, `test_story_live.py`, `test_local_patch_validation.py`): **79/79 PASSED** (`17,92s`, 1 `StarletteDeprecationWarning`). Frontend build (`npm --prefix frontend run build`): **PASSED** (`1,69s`, 0 lỗi). Playwright E2E (`test_script_only.py`, `test_hybrid_ui.py`): **2/2 PASSED** (`7,95s`). Chưa chạy full regression toàn repo hoặc Gemini LIVE trên mốc này; bằng chứng LIVE Local gần nhất là Job `43c8f5d3...` (`1/7` chương chấp nhận, `P07-01` committed, `BLOCKED` tại `P08-02`).

## 15/12/2026 · Vá đoạn và đối chứng Qwen Local

Build frontend PASS. 198 test có mục tiêu đạt trong 19,34 giây, gồm bộ Antigravity và Playwright SCRIPT ONLY/Hybrid, một cảnh báo Starlette. Test mô phỏng kiểm tra timeline, tên, vá đúng đoạn, routing Qwen 8192 và phân tầng nhận xét với verdict do backend xác định. Chưa chạy full regression. Lượt thật chạy trước khi tách schema P08 và sửa nhãn usage, cả hai thay đổi sau đó đã qua test có mục tiêu.

## 15/12/2026 · Kiểm soát P06, P08 và P10

Build frontend đạt. 195/195 ca pytest có mục tiêu đạt trong 25,41 giây, gồm Playwright SCRIPT ONLY và Hybrid MOCK. Một cảnh báo Starlette. Ca mới xác nhận hai lần echo giữ nguyên artifact và kết thúc BLOCKED, sửa nhỏ gần bằng chứng vẫn được đưa sang P08, lỗi độ dài P06 phân biệt với sai ordinal, prompt P08 nhận planned_reveals. Không chạy full regression hoặc suy luận thật tại mốc này.

## 14/12/2026 · Tiếp nhận benchmark Local Antigravity

Nhánh tích hợp đạt 68/68 test có mục tiêu, gồm Playwright, với một cảnh báo Starlette. npm --prefix frontend run build đạt. Kế hoạch hiệu chỉnh qua preflight 7 chương, 6.900 đơn vị. Hash tệp d96d6e5a5004df32837f5c8c105887993f899e6fd36dd0b3c021999dae53758a. Hash snapshot quy tắc giữ 7965cd24bb95dc2fb15c2979db99f6516761bd7ed9910e13eda715951c8ee427. Chưa chạy full regression trên mốc này.

## V1.2 · Chuẩn bị benchmark Local

Build đạt. Bộ mục tiêu 17 ca đạt, gồm Playwright. Ca bổ sung xác minh nhập kế hoạch Local đi qua P01–P05 đến P06-01 mà không gọi provider đạt 1/1. Mốc chưa chạy hồi quy đầy đủ hoặc benchmark Local thật.

## 14/12/2026 · Kết quả Hybrid LIVE

Owner đã duyệt một truyện Biên bản chuông thứ ba, 30 phút, Quality First, cap 26. Tại mã bb63dde, kế hoạch P01–P05 và CONTEXT-01 qua kiểm tra. Hai phản hồi Gemini hoàn tất ở tầng HTTP nhưng đều bị chặn khi xác thực chương P06-01. Điều kiện trả cùng mã lỗi gồm ordinal chương và độ dài 800–1.200 đơn vị. Phản hồi bị loại không lưu văn bản, nên chưa xác định điều kiện nào sai. Ledger ghi 3/26 request gồm 1 discovery và 2 lượt P06, 3.700 input và 2.538 output token. Hai lượt viết mất 6,66 và 9,22 giây theo usage. Thinking, RAM/VRAM, số dư thực phía Google và phí thực trên báo cáo Google chưa đo. Chưa có chương đạt, QC, review, duyệt hay ZIP. Giữ checkpoint để đối chiếu hợp đồng P06 trước khi chạy tiếp.

## V1.2 · Phiên cục bộ

Build đạt. 32 test có mục tiêu đạt, gồm Playwright. Tái hiện HTTP 401 khi hai bản dùng cùng cookie. Sau sửa, gọi /session ở 8765 rồi đọc Gemini ở 8766 bằng cùng cookie jar nhận HTTP 200. Chưa có request Gemini LIVE.

## V1.2 · Gemini auth key

Build và 31 test có mục tiêu đạt, gồm Playwright và auth key giả qua Vault/MockTransport. Hồi quy đầy đủ 516 ca thuộc mốc trước bản vá. Chưa gửi request LIVE.

## 14/12/2026 · Hybrid LIVE readiness

- HEAD nguồn local và origin 58c35357f18cdfec397c87ae61f5c752afbe16c9. Windows CI 49300228142 xác nhận SUCCESS trên mốc nguồn.
- Mã readiness 625440e chạy full pytest một lượt trên Windows đạt 516/516 trong 829,77 giây. Một cảnh báo Starlette TestClient. npm --prefix frontend run build đạt. Đợt mục tiêu 36/36 gồm Playwright SCRIPT ONLY và Hybrid MOCK. Kiểm thử chặn hồ sơ chưa duyệt hoặc đã đổi, tính discovery chung cap và chặn xuất trước khi Owner duyệt.
- Gói kế hoạch Biên bản chuông thứ ba qua ManualPlan và preflight với 7 chương và 6.900 đơn vị mục tiêu. Bản nguồn Gốm Vong Sinh đọc SQLite read-only. 8/9 trích dẫn không khớp đúng chương. 1/9 trích dẫn khớp chữ nhưng chưa đủ để kết luận về cơ chế hóa giải. Giữ điểm gốc QC 67, P09 100.
- Gemini chưa có hồ sơ project đã xác nhận trong worktree này. GPT LIVE disabled. Chưa chạy benchmark LIVE hoặc batch sản xuất. Windows CI cho mã readiness chưa được kích hoạt.

## 14/12/2026 · Tích hợp Antigravity Q0–Q6 và Hybrid

- Nền Codex 625c97a đạt 407/407 trước khi nhận bàn giao. Không cộng dồn các lượt test.
- Review 625c97a..99e8afd. Merge 9f3b447 và 04d1254. Bổ sung kiểm tra snapshot và chữ ký Q2. Đợt đầu 140 đạt, 1 lỗi do kiểm tra phạm vi so nhầm c6e64fb..HEAD. Đã sửa để so 625c97a..99e8afd và xác minh 99e8afd là tổ tiên của HEAD. Yêu cầu checkout đủ lịch sử trong CI.
- Mã f84a90e77f26ee877e90fb2134b9f042d13b6888 trên Windows. npm --prefix frontend run build đạt, TypeScript và Vite 1.667 module. Pytest toàn repo một lượt đạt **515/515** trong **896,84 giây**. Một cảnh báo Starlette TestClient với httpx. Log cục bộ .runtime/antigravity-f84a90e.txt không đưa vào Git.
- Playwright Edge trong bộ đầy đủ đạt cả SCRIPT ONLY, Hybrid MOCK và các bài hồi quy UI trước đây. Chạy riêng thêm 3/3 đạt trong 21,20 giây gồm test_script_only, test_hybrid_ui và smoke tạm dùng backend cục bộ, 244 quy tắc, màn hình 390 px, Linh dị/quy tắc + Báo thù, hợp đồng 7 chương và nút quota bị khóa khi chưa xác minh.
- Kiểm tra diff, lịch sử tệp, khóa và dữ liệu nhạy cảm trước push. Ba JSON trong quality_ext/data là quy tắc và ma trận tương thích. Không gọi Hybrid LIVE. Không chạy batch sản xuất hay tạo benchmark mới. Các bài kiểm thử V1.1 là fixture có sẵn.
- Windows CI 49234223448 tại d75bc42 có 350 đạt và 1 lỗi chờ phần tử audio. Bài đó đạt local sau tích hợp. Run mới phải đối chiếu theo SHA commit push trên nhánh codex/integration-v12-script-only. Tài liệu này chốt trước khi kích hoạt run mới.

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

# Kiểm thử
## Milestone 05 · Final Offline Release Candidate V1.1 (ASF-072..ASF-081) · 14/12/2026

- **Frontend Production Build (`npm --prefix frontend run build`):** **PASSED** (`tsc --noEmit && vite build`, `3.08s`, 0 lỗi, 0 warning).
- **Test Collection & Single-Pass Full Regression (`ASF-078`):** **230 tests collected**, **`230 passed, 1 warning in 1368.87s (0:22:48)`** trong **một lượt chạy đơn duy nhất** (`0` fail, `0` error, `0` skipped — không cộng dồn kết quả).
- **Khắc phục `ASF-080` & `ASF-081`:** Ephemeral port cho `test_audio_only_v11_ui.py` và phân biệt hành vi thực tế `manual` (pause sau `P04`) vs `semi` (chạy liền mạch đến `EXPORT`) vs `auto` (MOCK-only qua đủ 11 điều kiện Quality Gate).
- **Bảng Benchmark thực tế & Báo cáo đầy đủ:** `docs/RELEASE_CANDIDATE_REPORT.md`.

## Integration Milestone 04 & 05 Final · Clean-Room Verification · 13/12/2026

- **Clean-Room Baseline (`ASF-070`):** Worktree sạch `D:\ASF-Worktrees\verify-m04-05` tại commit `90e70cf4a8275dc8232d96feac052902fa4bfecc` (0 file dirty).
- **Build & Env:** `uv sync --frozen --python 3.12` (35 packages, `489ms`), `npm --prefix frontend ci --no-audit --no-fund` (`16s`), `npm --prefix frontend run build` (`tsc --noEmit && vite build`, **`3.17s`**, 0 lỗi).
- **Test Collection Audit (`ASF-067`):** **`220 tests collected`** trong `4.95s` (≥ 212 dự kiến, bảo toàn 100% tên test).
- **Full Clean-Room Execution:** `219/220` PASS trong lượt tải nặng (`843.78s`), 1 timeout 10s tại `test_e2e_audio_only_v11_ui.py` sau cụm benchmark FFmpeg; chạy lại riêng `tests/e2e/test_audio_only_v11_ui.py` đạt **`1/1 PASSED`** (`12.85s`) và đã gia cố wait button `timeout=20000`.
- **Phân loại Benchmark (Offline MOCK):** Fixture benchmark (`5/10/20`), Short audio FFmpeg benchmark (`5/10/20`), Full-duration 30/45/60 phút benchmark (FFprobe), Independent story + SchedulerRuntime auto-dispatch + Multi-DB Backup/Restore (`asf.sqlite` + `scheduler.sqlite` + `limits.sqlite`) đều đạt (`VERIFIED_OFFLINE`). **LIVE = `PENDING_LIVE_VALIDATION`**.

## Hotfix ASF-079 · Story LIVE Production Status · 13/12/2026

- **Bộ hồi quy ASF-079 + Story LIVE + Story + Quality + Contract V1.1 + Automation Core:** **83/83 PASSED** (75/75 `test_asf079_live_production_status.py`, `test_story_live.py`, `test_story_handoff.py`, `test_story.py`, `test_quality.py`, `tests/contract/` trong 133,10s + 8/8 `test_automation_core.py` trong 1,90s; 0 fail, 0 skipped, 0 cuộc gọi API trả phí).
- **Kịch bản đã xác minh:**
  1. LIVE P01 thiếu consent: `jobs.status == WAITING_APPROVAL`, `jobs.stage == P01`, `production_status == WAITING_APPROVAL` (không còn `NEEDS_QUALITY_CHECK`), `waiting_reason == AI_COST_CONSENT`, `next_action == CONFIRM_AI_COST`, 0 provider usage, 0 HTTP request, `worker.tick()` không tự chạy.
  2. LIVE P01 đã consent nhưng provider tắt: bị chặn sạch (0 HTTP request), job giữ `WAITING_APPROVAL`.
  3. LIVE P01 thành công qua HTTPX `MockTransport`: tiến sang `P02`, cursor cũ bị từ chối `409` (cursor fencing nguyên vẹn).
  4. Story ở `NEEDS_QUALITY_CHECK`, `NEEDS_REVIEW`, `WAITING_APPROVAL` (`FINAL_SCRIPT_APPROVAL`), `APPROVED`, sửa chương làm `APPROVAL_STALE`, và vòng đời MOCK Story giữ nguyên 100%.
- **Frontend build:** `npm.cmd --prefix frontend run build` (`tsc --noEmit && vite build`) **PASSED** (3,05s).

## Integration Milestone 04 · Full Audio-Only V1.1 + Agent D (ASF-054..059) + Agent E Frontend · 13/12/2026

- **Backend, Contract, Integration, Hardening, Security & Benchmarks (5/10/20):** **208/208 PASSED**
  - Hồi quy Phase 1–4 (`test_core.py`, `test_gateway.py`, `test_story.py`, `test_quality.py`, `test_restore.py`): **PASSED**.
  - Story & Quality LIVE (`test_story_handoff.py`, `test_story_live.py`, `test_story_similarity.py`): **24/24 PASSED**.
  - Contract V1.1 (`tests/contract/test_story_quality_audio_contract.py`): **24/24 PASSED**.
  - Phase 5 Audio/TTS/Subtitle + Integration E2E Audio: **28/28 PASSED**.
  - Phase 7 Automation + Final Hardening ASF-054..059 (`test_final_hardening_asf054_059.py`, `test_phase7_hardening.py`) + Fault/Security + Benchmarks 5/10/20 & Full Duration: **PASSED**.
  - Milestone 04 APIs (`tests/integration/test_milestone04_apis.py` — diagnostics, online backup, HTTP restore 409 block, `manual|semi|auto` StoryBatch, P13 metadata & audio-only package): **2/2 PASSED**.
- **Playwright E2E trên Frontend V1.1 mới:** **6/6 PASSED**
  - `tests/test_browser.py` (`test_studio`, `test_story_editor`): **2/2 PASSED**.
  - `tests/e2e/test_audio_only_v11_ui.py`: **1/1 PASSED**.
  - `tests/frontend/test_frontend_acceptance.py` (`FE-T01`..`FE-T12`, gồm Scheduler thật create/pause/resume/cancel, 300-segment Audio MOCK, Stale Audio, LIVE safety, responsive `1920/1366/768/390`, Audio-Only scope): **3/3 PASSED**.
- **Frontend Production Build (`npm --prefix frontend run build`):** **PASSED** (`tsc --noEmit && vite build`, `2,39s`, 0 lỗi).
- **OpenAPI Export (`docs/openapi_v1.1.json`):** 50 endpoints thực tế.
- **Tuyên bố:** Không gọi API trả phí; không có video (Phase 6 `REMOVED_FROM_SCOPE`); **chưa nghiệm thu LIVE production**.

## Integration Milestone 03 · Audio-Only V1.1 + Automation + QA · 13/12/2026

- **Test Collection (`pytest --collect-only -q`):** **199 tests collected** trong `1,28s` (0 test bị mất sau merge `4a05a6a` và `139af8c` — đóng ASF-053).
- **Full Pytest Execution (1 lượt duy nhất, không loại trừ test):** **199/199 PASSED** trong `751,61s` (`0` fail, `0` error, `0` skipped; còn 1 cảnh báo `StarletteDeprecationWarning` đã biết):
  - Hồi quy Phase 1–4 (`test_core.py` gồm `BACKUP.bat`, `test_gateway.py`, `test_story.py`, `test_quality.py`, `test_restore.py`, `test_browser.py` Playwright Edge qua `START.bat`/`STOP.bat`): **76/76 PASSED**.
  - Story & Quality LIVE (`test_story_handoff.py`, `test_story_live.py`, `test_story_similarity.py` từ `4a05a6a`): **24/24 PASSED**.
  - Contract V1.1 (`tests/contract/test_story_quality_audio_contract.py`): **24/24 PASSED**.
  - Phase 5 Audio/TTS/Subtitle (`test_tts_providers.py`, `test_audio_pipeline.py`, `test_subtitles.py`): **20/20 PASSED**.
  - Integration E2E Audio (`tests/test_audio_integration_e2e.py`, gồm ASF-038/039/040): **8/8 PASSED**.
  - Phase 7 Automation, Hardening ASF-043–051, Fault Injection, Security, Backup/Restore, Benchmarks 5/10/20 & E2E UI (`tests/integration/`, `tests/benchmarks/`, `tests/e2e/`): **47/47 PASSED** (gồm `test_asf043_default_orchestrator_does_not_fallback_to_mock_fixture` và `test_asf043_automation_router_mounted_on_app`).
- **Benchmark Runtime (Offline MOCK):** Cụm `tests/integration/ + tests/benchmarks/ + tests/e2e/` (gồm 6 bài benchmark batch 5/10/20 + FFmpeg runtime 5/10/20) chạy hoàn tất trong `122,30s`.
- **Frontend build (`npm --prefix frontend run build`):** **PASSED** (`tsc --noEmit && vite build`, `5,71s`, 0 lỗi).
- **Tuyên bố:** Không gọi API trả phí; không có video (Phase 6 `REMOVED_FROM_SCOPE`); **chưa tuyên bố LIVE production ready**.

## Integration Milestone 02 · Audio-Only V1.1 · 13/12/2026

- **Chạy FULL pytest trong một lần duy nhất (`.\.venv\Scripts\python.exe -m pytest -q --tb=short`) tại worktree cô lập `D:\Tool Tao Audio-integration-v1.1`:**
  - **Kết quả:** **152/152 PASSED** trong 792,63s (13m12s), 0 fail, 0 skipped, còn 1 `StarletteDeprecationWarning` đã ghi nhận từ Phase 1.
  - Bao phủ toàn bộ không loại trừ:
    - Windows Launcher (`START.bat`, `STOP.bat`, `BACKUP.bat`) + Recovery (`tests/test_core.py::test_kill_recovery_sse_backup`): **PASSED**.
    - Playwright Edge Browser (`tests/test_browser.py::test_studio`, `test_story_editor`, viewport 390px): **PASSED**.
    - Story & Quality LIVE (`tests/test_story_handoff.py`, `tests/test_story_live.py`, `tests/test_story_similarity.py` — 24 bài): **24/24 PASSED**.
    - Contract V1.1 (`tests/contract/test_story_quality_audio_contract.py` — 24 bài): **24/24 PASSED**.
    - Phase 5 Audio/TTS/Subtitle (`test_tts_providers.py`, `test_audio_pipeline.py`, `test_subtitles.py` — 20 bài, gồm kiểm thử đổi `model` tạo cache miss ASF-038): **20/20 PASSED**.
    - End-to-End Integration (`tests/test_audio_integration_e2e.py` — 8 bài, bổ sung `test_asf038_cache_model_change_asf039_idempotency_and_asf040_unified_gate`): **8/8 PASSED**.
    - Hồi quy Phase 1–4 (`test_core.py`, `test_gateway.py`, `test_story.py`, `test_quality.py`, `test_restore.py`): **100% PASSED**.
- **Frontend build:** `npm.cmd --prefix frontend run build` (`tsc --noEmit && vite build`) **PASSED**.
- **Tuyên bố MOCK/LIVE:** Không gọi bất kỳ API trả phí nào; không tuyên bố sản phẩm LIVE đã sẵn sàng.

## Integration Milestone 01 · Audio-Only V1.1 · 13/12/2026

- **Tổng hợp kiểm thử Python trên nhánh `integration/audio-only-v1.1` (chạy trọn bộ trong 1 lượt):** **127/127 PASSED** trong `727,86s` (0 fail, 0 error, còn 1 cảnh báo `StarletteDeprecationWarning` đã ghi nhận từ Phase 1):
  - Hồi quy Phase 1–4 (`test_core.py` gồm `test_kill_recovery_sse_backup` + `BACKUP.bat`, `test_gateway.py`, `test_story.py`, `test_quality.py`, `test_restore.py`, `test_browser.py` Playwright Edge qua `START.bat`/`STOP.bat`): **76/76 PASSED**.
  - Contract V1.1 (`tests/contract/test_story_quality_audio_contract.py`): **24/24 PASSED** (Story ↔ Quality ↔ Audio entry gate, AudioManifestV11, Unified Production Status, DDL 006, SCOPE V1.1).
  - Phase 5 Unit/Pipeline (`test_tts_providers.py`, `test_audio_pipeline.py`, `test_subtitles.py`): **20/20 PASSED**.
  - End-to-End Integration (`tests/test_audio_integration_e2e.py`): **7/7 PASSED**:
    1. Toàn tuyến MOCK `Story → Quality (READY ≥ 85) → Approval → Audio → Subtitle → Export` (không bỏ qua Quality Gate), xác thực `AudioManifestV11`, FFprobe kiểm tra MP3/WAV, parse ngược SRT/ASS, chặn `mode_mismatch` (MOCK → LIVE), sửa chương làm `AUDIO_STALE`.
    2. Segment hỏng (`corrupted_audio`) tự phát hiện bằng FFprobe và retry thành công; cache hit 100% ở lượt chạy 2 và tự evict/tái tạo khi file cache hỏng.
    3. Pause / Resume / Cancel và chặn publish khi kịch bản bị sửa trước lúc worker claim.
    4. `BUDGET_EXCEEDED` trên persistent `tts_usage` ledger.
    5. Concurrent audio runs (2 giọng chạy song song trong hàng đợi) + SCOPE-001 (`/api/v1/batches` không yêu cầu video).
    6. CRUD `VoiceProfile` (`/api/v1/voices`).
    7. Migration `005 → 006` trên DB có sẵn truyện/job kèm SQLite Online Backup API, `PRAGMA integrity_check == ok`, `PRAGMA foreign_key_check == []`, và xác minh bản backup khôi phục sạch.
- **Frontend build:** `npm run build` (`tsc --noEmit && vite build`) **PASSED** (`2,62s`, 0 lỗi; đã tích hợp `Audio.tsx` kèm tiến độ từng segment, audio player, tải MP3/WAV/SRT/ASS, nhãn MOCK/LIVE, chi phí).
- **CI Windows:** Đã bổ sung bước cài đặt & xác minh `ffmpeg`/`ffprobe` vào `.github/workflows/checks.yml` để khắc phục lỗi CI Windows run `49108128587`.
- **Tuyên bố MOCK/LIVE:** Không gọi bất kỳ API trả phí nào; kết quả kiểm thử dùng `MockTTSProvider` cục bộ (`cost_microusd=0`, `simulation=true`) — **không tuyên bố sản phẩm LIVE đã sẵn sàng**.

## Phase 4 · Quality Engine MOCK · 13/12/2026

- Lượt cuối .venv/Scripts/python.exe -m pytest -q --tb=short --durations=6 đạt **76/76** trong 139,20 giây, gồm 62 bài hồi quy và 14 bài mới. Còn một cảnh báo Starlette TestClient dùng httpx. Ruff đã đạt sau khi sửa trùng tên fixture. npm.cmd --prefix frontend run build đạt TypeScript và Vite. Playwright Edge kiểm tra duyệt bản đủ điều kiện, sửa, khóa duyệt và kiểm tra lại ở màn hình hẹp.
- Kiểm tra tên, timeline, luật mở kho, nút thắt, lặp đoạn, ngưỡng, high/critical, SHA-256, sai phiên bản, kho thay đổi, state lỗi thời, rollback, hai vòng sửa và lịch sử. Worker tiếp tục từ CHECK sau khi dừng giữa hai bước. Bài Phase 3 ngắt tiến trình thật tại P07.
- Sao lưu DB chính 004 trước khi lên 005. Cả hai trống dữ liệu truyện, integrity_check OK, không lỗi FK. Thử riêng với mã nguồn trích từ 2b300f8, tạo một truyện hoàn tất và một truyện đang chờ P07-01. Sau migration 005 còn 8 chương, kiểm tra được truyện cũ và worker tiếp tục thành 14 chương, hai job COMPLETED, không lỗi FK.
- Bộ đánh giá cục bộ gồm 10 mẫu 30 phút mục tiêu, theo thứ tự Trọng sinh, Xuyên không, Xuyên sách, Hệ thống, Mạt thế. Mỗi nhóm i từ 0 đến 4 dùng seed 401+i và 501+i. mock/fixture, P01–P11 v1, 0 USD, chưa có đánh giá người đọc. Tệp TXT, báo cáo JSON và index.json nằm trong outputs/quality-MOCK-b9978a1e ở máy thử, không đưa dữ liệu vào Git. Test test_evaluation_ten_scripts tái tạo bộ đầu vào và thêm một bản đối chứng lặp seed 401.
- 10/10 mẫu cục bộ bị chặn NEEDS_REVIEW ở 85 điểm vì similarity. Jaccard cao nhất của từng mẫu từ 0,923 đến 1,0 do bộ sinh dùng chung khuôn. Điểm chỉ kiểm tra cơ chế chặn. Chưa kiểm thử LIVE, chất lượng sáng tác hay độ chính xác trên văn bản thực tế.

## Phase 3 · Story Engine MOCK · 13/12/2026

- Chạy .venv/Scripts/python.exe -m pytest -q --tb=short --durations=6 đạt **62/62** trong 83,30 giây. Giữ 51 bài hồi quy, thêm 10 bài unit và tích hợp Story Engine cùng một bài Playwright Edge. Còn một StarletteDeprecationWarning đã ghi nhận ở Phase 2.
- Build npm.cmd --prefix frontend run build qua TypeScript và Vite 7.3.8. Ruff đạt trên các module story, queue, worker, API, gateway, migration 004 và hai tệp test story, browser. Đã sửa tên biến khó đọc và import thừa. Playwright ban đầu thấy hai nhãn thời lượng trùng nhau, đã chuyển sang chọn spinbutton hiển thị.
- Kiểm tra phân bố 1.000 seed, mục khóa, trọng số 0, giảm trọng số lịch sử, ba ý tưởng, lựa chọn tốt nhất theo điểm MOCK, hồ sơ, dàn ý, tên, quan hệ, timeline, bằng chứng bộ nhớ, biến prompt và ghim phiên bản. Không cho luồng truyện dùng registry LIVE.
- Kịch bản 30, 45 và 60 phút theo độ dài mục tiêu. Bản thử ban đầu có 29 bước ở 30 phút. Sau bổ sung P08, bản cuối lần lượt có 36, 48 và 64 bước. Mẫu 45 phút seed 20261213 được xuất vào thư mục riêng, 10 chương, 10.268 đơn vị, 35 lượt MOCK và 0 USD.
- Ngắt tiến trình thật khi P07-01 đã nhận việc, kiểm tra chặn nhận lại trước khi giả lập lease hết hạn, pause/resume và retry. P06-01 chạy một lần, P07-01 nhận hai lần, đủ 7 chương duy nhất. Bài Phase 1 vẫn chờ lease hết hạn thật.
- Lô 5 và 20 truyện 30 phút MOCK hoàn tất trong 4,98 và 20,44 giây ở bài test cục bộ. Kiểm tra 26 lượt theo từng story_id, 7 chương mỗi truyện, không lỗi FK. Đây là kiểm thử dữ liệu mẫu, không phải benchmark sản xuất thật.
- Edge chạy qua START/STOP, tạo danh mục, xem prompt, tạo truyện, sửa chương thứ hai, tải và đọc lại TXT, kiểm tra trang rộng 390 px. API kiểm tra xung đột phiên bản, hủy duyệt, giữ bản cũ, SHA-256 và từ chối tệp sai checksum.
- BACKUP.bat thành công trước khi nâng DB máy 003 lên 004. integrity_check trả ok, foreign_key_check không có dòng lỗi. Không gửi yêu cầu tới nhà cung cấp LIVE.
## Rà soát Phase 2 từ 797eba1 · 13/12/2026

- Microsoft Windows, Python 3.12. Chạy .venv/Scripts/python.exe -m pytest -q --tb=short lần cuối đạt 51/51 trong 35,53 giây. 36 bài Gateway, 14 hồi quy gồm Edge, 1 phục hồi backup. Vẫn có một cảnh báo Starlette TestClient dùng HTTPX.
- npm.cmd --prefix frontend run build đạt TypeScript và Vite 7.3.8. Ruff đạt cho module AI, migration 003 và hai file test đã sửa sau khi bỏ import sys thừa.
- Hai yêu cầu song song qua HTTPX MockTransport cùng ghi 4.000 micro-USD mỗi lượt trên hạn mức 5.000. Tổng 8.000, vượt 3.000, không mất phí và chặn lượt tiếp theo. Kiểm tra vượt dự trù khi sai schema, đối soát timeout và tăng ngân sách.
- Gemini giả lập kiểm tra token có ký tự đặc biệt, nhiều trang, loại trùng, chu kỳ và trần trang. Kiểm thử fixture theo task/schema và bốn chế độ lỗi. Windows Credential Manager dùng giá trị thử ngẫu nhiên, xóa hai lần rồi kiểm tra đọc lại thất bại. Đã kiểm tra khóa mới, tắt, xóa, xóa lỗi, đang bận và không gửi sau xóa.
- Playwright chọn cả hai mẫu LIVE trên cấu hình bị tắt, không có khóa. Hủy cả hai hộp xác nhận và xác minh không có POST generate. Kiểm tra một lượt giả lập 429 không retry hay chuyển nhà cung cấp. Không gọi API LIVE, không đánh giá sáng tác.
- BACKUP.bat thành công trước khi nâng DB máy từ 002 lên 003. Bản CI được review trước thay đổi là [797eba1](https://github.com/June-wap/Audio-mBasic/actions/runs/49060202502).

## Phase 2 · Windows 11 · 13/12/2026

- npm.cmd --prefix frontend run build đạt TypeScript và Vite 7.3.8. uv lock --check và Ruff cho module AI cùng test gateway, restore đạt.
- .venv/Scripts/python.exe -m pytest -q --tb=short đạt 37/37 trong 35,09 giây, gồm 14 bài Phase 1, 22 bài Gateway và 1 bài phục hồi. Playwright Edge chạy cả luồng sản xuất cũ và màn hình AI trên viewport 390 px, lưu model, tuyến, chạy MOCK, xem lịch sử và kiểm tra localStorage.
- HTTPX MockTransport kiểm tra payload, header, schema, 400/401/403/429/500/503, redirect, Retry-After, timeout, JSON lỗi, đơn giá, hạn mức song song, fallback cần hai lớp đồng ý, khóa tắt, phục hồi dự trù và đối soát. Soát dữ liệu thử trong response, log, SQLite và WAL. Kiểm tra Windows Credential Manager thật với giá trị ngẫu nhiên, xóa mục thử sau khi đọc. Lần đầu pywin32 từ chối bytes, đã sửa sang chuỗi Unicode và chạy lại thành công.
- Còn 1 StarletteDeprecationWarning do TestClient dùng HTTPX. Không tắt cảnh báo. Đánh giá HTTPX2 cho test khi cập nhật stack, giữ HTTPX cho adapter.
- Đã sao lưu DB cục bộ và nâng từ 001 lên 002. Không gọi API LIVE hoặc dùng khóa thật. Kết quả trên máy không xác nhận trạng thái GitHub Actions.

Phase 2 chạy tests/test_restore.py thành công trong 2,46 giây sau khi đóng tường minh kết nối SQLite trên Windows. DB mới hoàn tất bước 2 và 3, DB gốc giữ tiến độ 33%.
Trước commit đầu tiên ngày 13/12/2026, build Vite đạt, pytest gồm Playwright trên Edge đạt 14/14 trong 31,64 giây. Vẫn còn cảnh báo TestClient.
Phase 0 đạt kiểm kê, phiên bản và mã hóa ngắn theo ENVIRONMENT_REPORT.md. Lần đầu truyền tham số PowerShell sai, đã chạy lại bằng subprocess và kiểm tra mã thoát. So sánh byte của cả ba bản nguồn với docs đều khớp.

## Phase 1 · 13/12/2026 · Windows 11

- INSTALL.bat chạy thành công. Alembic 001 head. npm.cmd --prefix frontend run build qua tsc và Vite 7.3.8. BACKUP.bat chạy được trên DB cục bộ và DB test có kết quả.
- .venv/Scripts/python.exe -m pytest -q --tb=short kết thúc mã 0, **14 passed, 1 warning in 30.16s**. Starlette cảnh báo sẽ bỏ hỗ trợ HTTPX hiện tại trong TestClient. Theo dõi khi nâng phụ thuộc. npm cảnh báo script postinstall của esbuild chưa được duyệt rõ, build vẫn đạt.
- Bài API kiểm tra phiên, Host/Origin/CSRF, năm trường hợp đầu vào sai, WAL, FK, năm lần gửi đồng thời cùng khóa chỉ tạo một lô 20 nhiệm vụ. Kiểm tra thao tác, lease, heartbeat, thử lại tự động và thủ công, từ chối kết quả cũ. Làm hỏng tệp trong DB tạm dẫn tới FAILED như yêu cầu.
- Ngắt tiến trình khi đang chạy bước thứ hai. Sau khi lease hết, số lần nhận ba bước là 1, 2, 1. Đọc lại SSE từ Last-Event-ID, tải manifest, sao lưu và kiểm checksum thành công. Ba luồng xử lý lô 20 mô phỏng ghi 60 artifact, không có lỗi FK.
- Playwright chạy Edge headless qua START.bat và STOP.bat trên cổng tạm. Tạo hai nhiệm vụ, tạm dừng, tiếp tục, xem sự kiện hoàn tất, tải JSON và kiểm tra trang không tràn chiều ngang ở 390px.
- Các lần đầu gặp DNS, quyền ghi npm, loopback bị sandbox chặn. Đã chạy ngoài sandbox theo phê duyệt. Khắc phục kiểu batch_id, tách thông điệp nhật ký khỏi thời gian để kiểm tra đúng nội dung, sửa truy cập SQLAlchemy mapping theo tên cột. Giữ nguyên yêu cầu kiểm tra.

Phase 3–9 chưa chạy. Chưa thử phục hồi bản sao trên máy sạch, tắt nguồn vật lý, API trả phí, TTS, render dài hoặc tải sản xuất thật.

### V12-011 · Agent D · 14/12/2026
Đã đối chiếu SHA-256 của 7 tệp PoC trong agent-d-v12. Bản thô ở .runtime/V12-011-D (ngoài Git). Bản lưu script .py.txt chỉ dùng để đối chiếu, chưa có kiểm tra Cloud. JSON trong docs/benchmarks/local_llm chỉ giữ số liệu và mã tác vụ. Pytest Local LLM trước sửa đạt 5/5 MOCK. Agent C cần đối chiếu local_llm.py với d8b28d6 trước tích hợp. Không thay đổi thư mục chung.

### Agent D · P1 · 14/12/2026
Gemma mặc định, Qwen tùy chọn. Chỉ chấp nhận Ollama tắt Cloud với digest khớp. 14/14 test MOCK provider và contract đạt, build đạt. Smoke Gemma thật khớp 1/2 câu, hai lần unload thành công. Chưa chứng minh ngắt mạng vật lý. Xem LOCAL_LLM_POC_REPORT.md mục 9.

### Agent D · P2 và GPU · 14/12/2026
Pytest provider và contract 24/24 (MOCK, gồm 7 chương, 84 bị chặn, 85 đạt và khóa GPU qua process), Playwright 6/6 trong 110,25 s. Build đạt. Không thay ngưỡng QC.

### Agent D · Đồng bộ d8b28d6 · 14/12/2026
Đã giải quyết xung đột local_llm.py với policy Agent C. 76/76 test provider, policy, gateway và contract đạt. Thử thật Gemma P06 bị cắt ở 16 token đã bị từ chối và unload thành công. P3 vẫn chờ tích hợp route.
