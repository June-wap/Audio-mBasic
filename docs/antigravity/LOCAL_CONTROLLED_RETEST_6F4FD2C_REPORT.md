# CONTROLLED LOCAL RETEST REPORT — BIÊN BẢN CHUÔNG THỨ BA (`6f4fd2c`)

- **Previous Baseline:** `36ca14700fdc4ae2d78bcbb960b51db8d6d60ca0` (Local Retest #2)
- **Tested SHA (Patched Commit):** `6f4fd2c377c0cf4e2a64672c9c37b124063e60a6` (`codex/integration-v12-script-only`)
- **Report Branch / Worktree:** `antigravity/local-30m-6f4fd2c` · `D:/ASF-Antigravity-Worktrees/local-30m-6f4fd2c`
- **Model & Digest:** `gemma3:4b` · `68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7` (khớp `LOCAL_DIGESTS`)
- **Story / Genre / Duration:** *Biên bản chuông thứ ba* · Linh dị/quy tắc · 30 phút · 7 chương (~6.900 đơn vị khoảng trắng)
- **Final Status:** **`BLOCKED`** tại `P10-01` (Chương 1) sau 2/2 vòng rewrite đều bị phát hiện **`p10_echo`** và từ chối. Chưa đạt QC, chưa tới `P07`/`P09`/`WAITING_APPROVAL`, **không auto-approval**, **không export ZIP**.

---

## 1. Xác minh tích hợp 3 bản vá & Cấu hình đối chứng

### 1.1 Xác nhận 3 bản vá trong `6f4fd2c`
- **P06 (`backend/app/story/local_execution.py`):** Tách lỗi sai `ordinal` (`Fault("schema")`) khỏi lỗi độ dài ngoài `800–1.200` và thiếu dấu câu kết (`Fault("incomplete")` kèm số đơn vị thực tế). *(Lưu ý: `6f4fd2c` không sửa prompt sinh timeline của P06.)*
- **P08 (`backend/app/story/route.py`, `writing_contract.py`):** Bơm `planned_reveals (kế hoạch toàn truyện)` vào prompt `P08` và thêm chỉ dẫn không coi `open_threads`/`planned_reveals` chưa tới hạn là lỗi; vẫn báo tiết lộ sớm, vi phạm luật và thiếu sự kiện bắt buộc.
- **P10 (`backend/app/story/gates.py:rewrite_echo`, `local.py`):** Phát hiện `p10_echo` (trùng nguyên văn hoặc `SequenceMatcher(autojunk=False) >= 0.98` giữ nguyên toàn bộ `evidence` blocking ± 12 từ), ghi `usage.status="p10_echo"`, giữ nguyên bản nháp gốc trong DB, vẫn tính vào ngân sách tối đa 2 vòng rewrite và chặn `BLOCKED` khi hết vòng.
- **Xác nhận không chạy trùng:** `docs/PROJECT_STATUS.md` tại `6f4fd2c` xác nhận chưa có lượt Gemma LIVE nào trên `6f4fd2c` (chỉ mới có kiểm thử có mục tiêu MOCK).

### 1.2 Cấu hình runtime & sai khác đối chứng
| Hạng mục | Giá trị thực đo (`6f4fd2c`) | So với baseline `36ca147` |
|---|---|---|
| Isolated DB (ngoài Git) | `.runtime/local_30m_6f4fd2c_data/database/asf.sqlite` | Cô lập hoàn toàn, giữ nguyên DB cũ |
| Local QA traces (ngoài Git) | `.runtime/local_30m_6f4fd2c_data/qa_traces/call_001..008_*.json` | Lưu đủ bản nháp P06, raw P08, candidate P10 |
| Ollama cô lập & `NO_CLOUD` | `http://127.0.0.1:11441`, `OLLAMA_NO_CLOUD=1`, `OLLAMA_CONTEXT_LENGTH=16384` → `GET /api/status` trả `{"cloud":{"disabled":true,"source":"env"}}` | Giống cấu hình `36ca147` (chỉ đổi cổng loopback trống); đã tắt sau khi xong |
| `hybrid_manual_30m_plan.json` SHA-256 | `d96d6e5a5004df32837f5c8c105887993f899e6fd36dd0b3c021999dae53758a` | **Giống hệt `36ca147`** |
| `writing_contract` canonical SHA-256 | `bed6eae1869f1eaf1fa4ef4f11b685022a205db4fbd2d75948527f24c83a87c0` | **Giống hệt `36ca147`** (`extension_snapshot_hash`: `7965cd24...`) |
| `P01–P05` import & preflight | `0` LLM calls (`0,33s`) | **Giống hệt `36ca147`** |
| Cloud / Billing / GPU contention | Không GPT Account, không Gemini, không Ollama Cloud, `$0`, GPU baseline `8 / 6.141 MiB` | Không có sai khác làm nhiễu đối chứng |

---

## 2. Đánh giá riêng 3 vấn đề (Gemma thật)

### 2.1 P06 — Timeline adherence (và phân loại lỗi P06)
- **Previous behavior (`36ca147`):** Lượt 1 `P06-01` trượt độ dài (`141` + `64` = `205` từ) nhưng trả mã chung `schema`. Lượt 2 đạt `1.070` từ nhưng mở Chương 1 bằng *"hồi hai đã bắt đầu"* / *"hồi hai đã xong"* (trái `P04`).
- **Current behavior (`6f4fd2c`):**
  - **Phân loại lỗi độ dài:** `STEP 08` (`call_001_P06` bị cắt ở 4.096 tokens `length`, `call_002_P06` = `329` từ) trả chính xác `HTTP 502 code="incomplete"`, thông báo `"Chương có 329 đơn vị, yêu cầu 800–1.200."` — tách sạch khỏi lỗi `schema`.
  - **Bản nháp Chương 1 được chấp nhận ở `P06-01` (`STEP 09`, `call_003` 397w + `call_004` 666w → `1.063` từ, `sha256_16=056edd07227404c2`):**
    - `ordinal=1` (đạt), `1.063` đơn vị (`800–1.200`, đạt), có dấu câu kết (`true`), không Markdown (`false`), đủ 2 nhân vật `Mai` và `Ông Tư`, không bịa nhân vật ngoài Bible.
    - **Timeline & Event Chronology:** Trong 4 câu nhắc tới chuông/hồi, câu 1 là dự báo hợp lệ (*"Hồi hai sắp đến..."*), câu 2–3 khớp Chương 1 (*"Hồi một đã khóa giờ."*), **nhưng câu 4 là sự kiện thực sự xảy ra**: *"Đột nhiên, một tiếng chuông nhỏ vang lên, báo hiệu hồi hai đã đến."* — **vi phạm `P04`**, vì hồi hai chỉ được xảy ra ở cuối Chương 2! Ngoài ra có nhiễu từ vựng/bối cảnh nhỏ (*"metálico"*, *"miềnh Nam"*, *"muối biển"*, *"năm mươi tám"*).
- **Evidence:** `local_30m_6f4fd2c_metrics.json` (`STEP 08` `code=incomplete`, `call_003`/`call_004`), `qa_traces/call_004_P06.json`, DB `chapters` (`056edd07227404c2`).
- **Improvement observed:** Phân loại lỗi độ dài `P06` (`incomplete` + số từ thực tế) hoạt động đúng như thiết kế.
- **Remaining failure:** `gemma3:4b` tại `P06` vẫn cho sự kiện *"hồi hai đã đến"* xảy ra ngay trong Chương 1 (và `P10` không sửa được, nên cũng chưa đạt `PIPELINE_IMPROVED`).
- **Verification status (P06 — Timeline adherence):** **`FAILED`** *(ghi nhận riêng: phần tách mã lỗi độ dài P06 trong `6f4fd2c` đạt `VERIFIED_IMPROVEMENT`, nhưng năng lực bám timeline P06 vẫn `FAILED`).*

### 2.2 P08 — Reveal-aware review
- **Previous behavior (`36ca147`):** `P08-01` sinh 5–6 issues mỗi vòng, gắn `critical` đòi xóa tiền đề loa gọi tên Mai và `high` đòi giải thích ngay `open_threads` ở Chương 1.
- **Current behavior (`6f4fd2c`):**
  - Prompt `call_005_P08` xác nhận đã bơm đủ `planned_reveals (kế hoạch toàn truyện)` (`prompt_has_planned_reveals=true`) và chỉ dẫn reveal-aware (`prompt_has_reveal_guard=true`), kèm `outline` Chương 1.
  - Raw output `call_005_P08.json` trả `passed=true` và **chỉ còn đúng 1 issue** (giảm mạnh từ 5–6 issues ở `36ca147`), nhưng vì issue duy nhất có `severity="critical"`, `gates.chapter` giữ trạng thái chặn (`NEEDS_REVIEW → P10-01`).
  - **Phân loại finding duy nhất (`id="1-0"`, `severity="critical"`, `type="logic"`, `rule_id="U04"`, `unverified=false`):** **`FALSE_POSITIVE`** — vẫn phạt câu hỏi mở đầu của Mai về ca trực không khớp là *"thiếu logic, cần thêm cơ chế hệ thống ca trực"* dù bí ẩn này thuộc `open_threads` chưa đến hạn giải đáp ở Chương 1.
  - **Kiểm tra 4 tình huống A / B / C / D:**
    - **A. Bí ẩn chưa đến hạn giải đáp:** Đã kích hoạt — giảm mạnh từ 5–6 lỗi xuống còn **1 `FALSE_POSITIVE` (`critical`)** vẫn gây chặn.
    - **B. Tiết lộ sự kiện quá sớm:** Đã kích hoạt thực tế (Chương 1 có *"hồi hai đã đến"* trước Chương 2) — **Reviewer 4B bỏ lọt (`FALSE_NEGATIVE`)**, không báo lỗi timeline này.
    - **C. Thiếu sự kiện bắt buộc:** **`NOT_EXERCISED / CHƯA KIỂM CHỨNG`** (bản nháp Chương 1 có nhắc hồi một khóa giờ và mâu thuẫn loa/sổ).
    - **D. Bí ẩn đã đến hạn giải đáp:** **`NOT_EXERCISED / CHƯA KIỂM CHỨNG`** (dừng tại Chương 1, chưa tới Chương 4/6).
- **Evidence:** `qa_traces/call_005_P08.json`, `reports[0].issues` (`id="1-0"`, `rule_id="U04"`, `unverified=false`).
- **Improvement observed:** Giảm rõ rệt hiện tượng spam 5–7 finding vô căn cứ và hết yêu cầu xóa tiền đề; prompt reveal-aware được truyền đúng vào `P08`.
- **Remaining failure:** Vẫn lọt 1 `FALSE_POSITIVE` mức `critical` ở tình huống A và bỏ lọt lỗi hồi hai xuất hiện sớm ở tình huống B.
- **Verification status (P08 — Reveal-aware review):** **`PARTIAL_IMPROVEMENT`**.

### 2.3 P10 — Targeted rewrite and echo detection
- **Previous behavior (`36ca147`):** `P10-01` lặp `99,78%` và `100,00%` bản nháp cũ, vẫn bị ghi nhận `ok`, ghi đè `chapters`/`steps` và tốn thêm 2 lượt `P08-01` vô ích.
- **Current behavior (`6f4fd2c`):**

| Vòng | Original Hash | Candidate Hash | Similarity (`autojunk=False`) | Target Finding IDs | Evidence Before / After | Echo (`p10_echo`) | Counter | Status | Revalidation |
|---:|---|---|---:|---|---|---|---|---|---|
| 1 (`STEP 11`) | `056edd07227404c2` (1.063w) | `2c46708cb5be939e` (1.062w) | **`0,999529`** (chỉ xóa 1 từ `'trực'` ở vị trí 264) | `1-0` | Có trong orig / **Nguyên vẹn 100% trong candidate** | **YES (`p10_echo`)** | `1 / 2` | **REJECTED** (giữ bản gốc `056edd07...`) | Không gọi `P08`, ở lại `P10-01` |
| 2 (`STEP 12`) | `056edd07227404c2` (1.063w) | `2c46708cb5be939e` (1.062w; sau 1 retry `length` 4.096 tok) | **`0,999529`** (giống hệt candidate vòng 1) | `1-0` | Có trong orig / **Nguyên vẹn 100% trong candidate** | **YES (`p10_echo`)** | `2 / 2` | **REJECTED** (giữ bản gốc `056edd07...`) | Hết 2 vòng → **`BLOCKED`**, không commit `P07` |

- **Evidence:** `usage_rows` (`status="p10_echo"` ở cả 2 vòng), `rewrites[0..1].details.outcome="p10_echo"`, `reports[0].rewrite_outcome="p10_echo"`, DB `chapters` vẫn giữ nguyên `056edd07227404c2` (`1.063` từ, chỉ có `1` revision `P06-01`), `p07_states={}`.
- **Improvement observed:** Cơ chế phát hiện `p10_echo`, giữ nguyên bản gốc, tính ngân sách sửa (không reset counter), không gọi `P08` thừa và chặn `BLOCKED` ở vòng 2/2 **hoạt động chính xác 100% trên Gemma thật** (`VERIFIED_IMPROVEMENT` cho echo guard).
- **Remaining failure:** Model `gemma3:4b` ở `P10` vẫn không sửa được finding mục tiêu (`0/1` resolved, lặp `99,95%` ở cả 2 vòng; vòng 2 còn bị `truncated_length` 4.096 tokens ở attempt 0 trước khi retry).
- **Verification status (P10 — Targeted rewrite and echo detection):** **`PARTIAL_IMPROVEMENT`** *(Echo detection & state-machine guard: **`VERIFIED_IMPROVEMENT`**; năng lực targeted rewrite của `gemma3:4b`: **`FAILED`**).*

---

## 3. Phân biệt kiểm thử MOCK vs kết quả Gemma thật

- **Kiểm thử MOCK (tại commit `6f4fd2c` bởi Codex):** Chỉ xác minh logic hàm thuần và state machine (`rewrite_echo`, `check_quality`, prompt `P08`) với dữ liệu giả lập trong `tests/test_hybrid_writing.py`, `tests/test_script_local.py`, `tests/test_smart_hybrid.py`. Lượt QA này không sửa mã nên không chạy lại suite MOCK.
- **Kết quả Gemma thật (lượt retest này trên `6f4fd2c`):** Chứng minh trực tiếp trên `gemma3:4b` rằng **hạ tầng kiểm soát** (`P06 incomplete`, `P08` bơm reveal schedule, `P10` chặn `p10_echo` và bảo toàn bản nháp/Story Memory) hoạt động đúng; tuy nhiên **năng lực mô hình `gemma3:4b`** vẫn trượt timeline Chương 1, vẫn phát sinh 1 `critical FALSE_POSITIVE` ở `P08` (đồng thời bỏ lọt hồi hai sớm), và vẫn `p10_echo` `99,95%` ở cả 2 vòng `P10`.

---

## 4. Bảng tổng hợp lượt Controlled Retest (`6f4fd2c`)

| Chỉ số | Giá trị thực đo (`6f4fd2c`) | Đối chứng `36ca147` |
|---|---|---|
| Tested SHA | `6f4fd2c377c0cf4e2a64672c9c37b124063e60a6` | `36ca14700fdc4ae2d78bcbb960b51db8d6d60ca0` |
| Model & Digest | `gemma3:4b` · `68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7` | Giống hệt |
| Runtime configuration | Loopback `127.0.0.1:11441`, `OLLAMA_NO_CLOUD=1`, `num_ctx=12288`, `OLLAMA_CONTEXT_LENGTH=16384`, isolated SQLite WAL | Giống hệt (cổng `11440`) |
| Accepted chapters (`P06+P08+P07`) | **0 / 7** (1 bản nháp Ch.1 đạt `P06`, bị chặn trước `P07`) | 0 / 7 |
| Rejected chapters | **1** (Chương 1 bị giữ ở `BLOCKED` sau `P10-01`) | 1 (Chương 1 `BLOCKED` ở `P08-01`) |
| Request count (by stage) | **8** (`P01–P05`: 0, `P06`: 4, `P08`: 1, `P10`: 3) | 9 (`P06`: 4, `P08`: 3, `P10`: 2) |
| Input / Output tokens (measured) | **24.373** in / **16.441** out (`8/8` đo đủ, `$0`) | 27.725 in / 8.938 out (`9/9` đo đủ, `$0`) |
| Wall-clock time | **`341,11s`** (`338,67s` LLM usage; tăng do 2 lượt chạm `length` 4.096 tok) | `179,62s` (`177,72s` LLM usage) |
| Peak RAM / VRAM (164 mẫu) | Peak RAM **16.043,4 / 16.104,5 MiB** (base `15.297,0`); Peak VRAM **5.885 / 6.141 MiB** (base `8 MiB`, RTX 4050) | `15.449,2 MiB` / `4.009 MiB` |
| Rewrite count | **2 / 2** (đạt trần policy, không reset counter) | 2 / 2 |
| Echo count (`p10_echo`) | **2 / 2** (phát hiện & từ chối 100%) | 2 / 2 (chưa có guard nên ghi đè) |
| Findings resolved / remaining | **0 resolved** / **1 remaining** (`1-0`, `critical`, `U04`) | 0 resolved / 5 remaining |
| Story Memory (`P07`) state | **EMPTY (`0` bản ghi)** — không cập nhật từ chương bị từ chối | EMPTY (`0` bản ghi) |
| Checkpoint | `stage=BLOCKED`, `job.status=WAITING_APPROVAL`, `progress=20`, `steps=SELECTION..P06-01` | `stage=BLOCKED`, `progress=20` |
| Final QC (`P09`) | **NOT_REACHED** (`score=None`, `quality=NEEDS_REVIEW`) | NOT_REACHED |
| Final status | **`BLOCKED`** (`approved=false`, `export_eligible=false`, không ZIP) | `BLOCKED` |

---

## 5. Kết luận & Đề xuất cho Codex Lead

1. **Không tuyên bố cả 3 bản sửa đã giải quyết hoàn toàn lượt Local `gemma3:4b`:**
   - **P10 Echo Guard & P06 `incomplete` classification:** **`VERIFIED_IMPROVEMENT`** (chạy đúng 100% trên Gemma thật).
   - **P08 Reveal-aware review:** **`PARTIAL_IMPROVEMENT`** (giảm từ 5–6 lỗi xuống 1 lỗi, nhưng vẫn lọt 1 `critical FALSE_POSITIVE` ở Case A và bỏ lọt hồi hai sớm ở Case B; Case C & D `NOT_EXERCISED`).
   - **P06 Timeline adherence & P10 Targeted rewrite (năng lực model 4B):** **`FAILED`**.
2. **Đề xuất hướng xử lý tiếp theo (để Codex Lead & Owner xem xét, không tự sửa ở lượt QA này):**
   - **Finding mới `QA-6F4-01` (P10 patch-by-span cho model 4B):** `gemma3:4b` khi được yêu cầu xuất lại toàn văn ~1.060 từ ở `P10` liên tục lặp `99,95%` (thậm chí chạm trần `4.096` output tokens). Đề xuất Codex cân nhắc cơ chế sửa cục bộ theo đoạn (`replace_span` quanh `evidence`) cho tuyến Local 4B, hoặc xác nhận chính thức giới hạn năng lực `gemma3:4b` ở vai trò `P08`/`P10` (dùng tuyến Hybrid/model lớn hơn cho kiểm duyệt và sửa chương).
   - **Finding mới `QA-6F4-02` (P06 timeline constraint):** Bổ sung câu ràng buộc tường minh trong prompt `P06` liệt kê sự kiện thuộc các chương sau **không được xảy ra** ở chương hiện tại (ví dụ Chương 1 cấm kích hoạt hồi chuông thứ hai).
