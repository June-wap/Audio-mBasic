# Bàn giao Kiểm soát Retest Local 30 phút (QA Lead) · Biên bản chuông thứ ba

- **Vai trò:** QA Lead · AI Story Factory V1.2 SCRIPT ONLY
- **Nhánh Antigravity:** `antigravity/local-30m-retest` (worktree riêng `D:/ASF-Antigravity-Worktrees/local-30m-retest`)
- **Mốc Codex tham chiếu (Base SHA):** `36ca14700fdc4ae2d78bcbb960b51db8d6d60ca0` (đã tích hợp bản vá `evidence` tại `18868e8` và hiệu chỉnh hook Chương 1 tại `36ca147`)
- **Tác phẩm:** *Biên bản chuông thứ ba* (Linh dị/quy tắc, 30 phút, 7 chương, mục tiêu ~6.900 đơn vị khoảng trắng)
- **Trạng thái kết thúc:** **`BLOCKED`** tại `P08-01` (Chương 1) sau đủ 2/2 vòng sửa `P10-01` (cả 2 vòng bị `P10-ECHO`). Chưa đạt QC, chưa chạy `P07`/`P09`/`WAITING_APPROVAL`, **chưa duyệt xuất**, **không tạo ZIP**.
- **Tuân thủ phạm vi:** Chỉ chạy đúng **1 job mới** (`d958b31f8dce419094d00970e694de5c`). Không sửa mã nguồn ngoài phạm vi QA (chỉ ghi Change Request cho Codex). Giữ nguyên 2 lượt đối chứng cũ (Gemini `bb63dde` và Local #1 `de78323d...`) cùng Ollama mặc định (`11434`) của Owner. Không dùng cloud API, batch, TTS, Audio hoặc Video.

---

## 1. Kiểm soát trước khi viết (Preflight & Snapshot)

| Hạng mục | Kết quả xác minh |
|---|---|
| Git Base SHA | `36ca14700fdc4ae2d78bcbb960b51db8d6d60ca0` (working tree sạch trước khi chạy) |
| Story ID (Job mới duy nhất) | `d958b31f8dce419094d00970e694de5c` |
| Ollama cô lập & `NO_CLOUD` | `http://127.0.0.1:11440` (`OLLAMA_NO_CLOUD=1`, `ASF_SCRIPT_OLLAMA_URL=http://127.0.0.1:11440`) → `GET /api/status` trả `{"cloud":{"disabled":true,"source":"env"}}` trước suy luận; đã dừng tiến trình cô lập sau khi xong |
| Model & Digest | `gemma3:4b` · `68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7` (khớp `LOCAL_DIGESTS`) |
| DB cô lập (tương đối) | `.runtime/local_30m_retest_data/database/asf.sqlite` (nằm trong `.gitignore`, giữ cục bộ) |
| SHA-256 `hybrid_manual_30m_plan.json` | `d96d6e5a5004df32837f5c8c105887993f899e6fd36dd0b3c021999dae53758a` (bản đã hiệu chỉnh hook tại `36ca147`) |
| `extension_snapshot_hash` | `7965cd24bb95dc2fb15c2979db99f6516761bd7ed9910e13eda715951c8ee427` (khớp bất biến với 2 lượt trước) |
| SHA-256 canonical `writing_contract` | `bed6eae1869f1eaf1fa4ef4f11b685022a205db4fbd2d75948527f24c83a87c0` (43 base rules `1.0.0` + 6 extension rules `1.2.0`) |
| Đối chiếu Hook / Bible / Outline | **ĐẠT:** `P01.ideas[0].hook` và `P05.hooks[0].text` đã đồng bộ *"Sau hồi chuông thứ nhất..."*, khớp `P04` Chương 1 (*"Hồi một đã khóa giờ"*) và `P04` Chương 2 (*"Hồi hai khóa tên đã ghi"*). |
| Preflight & Import `P01–P05` | **ĐẠT (0 LLM calls):** `POST /api/v1/system/plan` PASS; `SELECTION → P01 → P02 → P03 → P04 → P05 → CONTEXT-01 → P06-01` hoàn tất trong `0,28s` không gọi LLM. |
| Thời gian chạy | `2026-12-14T22:37:19+07:00` → `2026-12-14T22:40:18+07:00` (`179,62s` wall-clock; `177,72s` tổng `elapsed_ms` LLM) |

---

## 2. Kiểm soát từng chương & Checkpoint

### 2.1 Stage `P06-01` (Chương 1)

| Lượt `advance` | Attempt nội bộ | Tokens (in / out) | Thời gian | Đo thực tế | Kết quả & Điều kiện trượt |
|---|---:|---:|---:|---|---|
| Lượt 1 (`STEP 08`, HTTP 502 `schema`) | 0 | 1.859 / 341 | `12,74s` | `ordinal=1`, **`141` từ**, có dấu câu kết, JSON hợp lệ | **TRƯỢT độ dài** (`141 < 800`); hệ thống trả mã `schema` do `verify("P06")` kiểm tra độ dài trước `check_quality` |
| Lượt 1 (`STEP 08`, HTTP 502 `schema`) | 1 (nối tiếp) | 1.931 / 293 | `6,01s` | `ordinal=1`, **`64` từ** (ghép `141+64 = 205` từ), có dấu câu kết | **TRƯỢT độ dài** (`205 < 800`); giữ checkpoint `P06-01` |
| Lượt 2 (`STEP 09`, `P06-01 → P08-01`) | 0 | 1.859 / 739 | `13,70s` | `ordinal=1`, **`384` từ**, có dấu câu kết, JSON hợp lệ | **TRƯỢT độ dài** (`384 < 800`), kích hoạt nhánh nối tiếp |
| Lượt 2 (`STEP 09`, `P06-01 → P08-01`) | 1 (nối tiếp) | 1.931 / 1.375 | `24,99s` | `ordinal=1`, **`686` từ** → ghép `384+686` = **`1.070` từ** (`4.815` ký tự, 16 đoạn), có dấu câu kết, JSON hợp lệ | **ĐẠT `P06-01`** (nằm trong khung `800–1.200`, không Markdown) |

**Đối chiếu nội dung Chương 1 với Bible & Outline (sau `P06-01`):**
- **Nhân vật:** Giữ đúng `Mai` và `Ông Tư`, **không bịa nhân vật ngoài Bible** (cải thiện so với Local #1 từng bịa `Lý Hùng`). Tuy nhiên mô tả sai vai trò/bối cảnh (*phu hồ*, *tủ sổ kế toán*, *mồ hôi lính gác*, *muối biển* thay vì nhân viên trạm phà sông miền Nam).
- **Timeline (`U06` / `LD03` · Lỗi thuộc Model viết):** Dù hook đã sửa về hồi một, `gemma3:4b` **vẫn tự viết hồi hai đã bắt đầu/đã xong ngay Chương 1** (`has_hoi1=true`, `has_hoi2=true`), vi phạm `P04` (hồi hai chỉ xảy ra ở cuối Chương 2). Ngoài ra model đảo chiều dữ kiện (*sổ cũ hơn loa* thay vì *loa cũ hơn sổ*).

### 2.2 Stage `P08-01` (Đối chiếu từng finding High/Critical qua 3 vòng)

Toàn bộ finding ở cả 3 vòng đều neo câu trích (`unverified=false`), nhưng phân loại QA cho thấy reviewer 4B **over-flag và mâu thuẫn với dàn ý**:

| Vòng `P08-01` | Finding ID | Severity / Rule | Phân loại QA | Đối chiếu Bible / Outline |
|---|---|---|---|---|
| Vòng 1 (6 issues) | `1-0` | `critical` / `U04` | **CÓ BẰNG CHỨNG MỘT PHẦN** | Câu trích thực sự có lỗi timeline *"hồi hai đã bắt đầu"* (trái `P04` Chương 1), nhưng yêu cầu sửa trộn với góp ý ẩn dụ văn phong. |
| Vòng 1 (6 issues) | `1-1` | `high` / `U04` | **NHẬN XÉT SAI MỨC ĐỘ** | Gắn `high` cho cách miêu tả giọng nói dài; không vi phạm Bible/Outline hay luật thế giới. |
| Vòng 2 (5 issues) | `1-0` | `critical` / `U04` | **NHẬN XÉT SAI (ĐÒI XÓA TIỀN ĐỀ)** | Yêu cầu xóa yếu tố loa gọi tên Mai; **trái trực tiếp `P01`/`P04`/`P05`** (tiền đề cốt lõi Chương 1). |
| Vòng 2 (5 issues) | `1-1` | `high` / `U04` | **NHẬN XÉT SAI (ĐÒI GIẢI ĐÁP SỚM)** | Yêu cầu giải thích nguyên nhân loa gọi tên ngay Chương 1; theo `P04`, bí ẩn thuộc `open_threads` và chỉ lộ dần ở Chương 4, khép ở Chương 6. |
| Vòng 3 (5 issues → `BLOCKED`) | `1-0` | `critical` / `U04` | **NHẬN XÉT SAI (MÂU THUẪN NỘI TẠI)** | Đòi sửa ca đêm 1998 thành ca đêm thực tế 1998; không chỉ đúng lỗi timeline hồi hai ở Chương 1. |

### 2.3 Stage `P07` (Story Memory)
- **Trạng thái:** Chưa thực thi (`0` bản ghi `P07`). Đúng quy tắc kiểm soát: không cập nhật Story Memory khi Chương 1 chưa qua `P08-01`.

---

## 3. Kiểm soát sửa chương (`P10-01`) & Xác nhận `P10-ECHO`

| Vòng sửa | Artifact trước → sau | Độ dài (từ / ký tự) | Tương đồng (`SequenceMatcher`) | Diff thực tế | Finding đã xử lý | Kết luận QA |
|---|---|---:|---:|---|---:|---|
| Vòng 1 (`STEP 11`) | `rev1` (`20459ba452b485b5`) → `rev2` (`de65e6219a02747a`) | `1.070 / 4.815` → `1.065 / 4.794` | **`0,9978` (99,78%)** | Chỉ xóa đúng `5` từ tại vị trí nối `[384:389]` | **0 / 6** | **`P10-ECHO`** (tính 1/2 ngân sách sửa) |
| Vòng 2 (`STEP 13`) | `rev2` (`de65e6219a02747a`) → `rev3` (`de65e6219a02747a`) | `1.065 / 4.794` → `1.065 / 4.794` | **`1,0000` (100,00%)** | `0` từ thay đổi (giống hệt từng byte) | **0 / 5** | **`P10-ECHO`** (hết 2/2 ngân sách sửa → **`BLOCKED`**) |

Hệ thống dừng đúng tại checkpoint `BLOCKED` (`progress=20`). Không hạ ngưỡng QC, không tự bỏ finding, không chạy job thứ hai.

---

## 4. Số liệu thực đo (Gemma thật) & Đối chứng 3 lượt

| Chỉ số | Baseline Gemini (`bb63dde`) | Local #1 (`935dd8d` + patch) | **Local Retest #2 (`36ca147`, lượt này)** |
|---|---|---|---|
| Số chương chấp nhận | 0/7 (dừng `P06-01`) | 0/7 (`BLOCKED` ở `P08-01`) | **0/7 (`BLOCKED` ở `P08-01`)** |
| Độ dài Chương 1 (đơn vị) | 0 (bị loại) | 1.007 | **1.065** (`rev1`: 1.070; ~4,63 phút) |
| Request theo stage | `disc`: 1, `P06`: 2 · **Tổng 3/26** | `P06`: 2, `P08`: 5, `P10`: 2 · **Tổng 9** | `P01–P05`: 0, `P06`: **4**, `P08`: **3**, `P10`: **2** · **Tổng 9** |
| Token (in / out có usage) | 3.700 / 2.538 | 26.548 / 10.808 (`8/9` đo) | **27.725 / 8.938** (`9/9` đo đầy đủ) |
| Thời gian thực | `6,66s` + `9,22s` (wall: `UNKNOWN`) | `225,27s` LLM (`~235,4s` wall) | **`177,72s` LLM (`179,62s` wall)** |
| Peak RAM / VRAM | `UNKNOWN` | `15.246,4 MiB` / `4.007 MiB` | **`15.449,2 / 16.104,5 MiB`** (base `12.561,8`) / **`4.009 / 6.141 MiB`** (base `8 MiB`, 87 mẫu) |
| Runtime crash / HTTP 500 | Không ghi nhận | 1 `NameError` (`evidence`), 1 HTTP 500 | **0 crash, 0 HTTP 500** (`36ca147` ổn định) |
| `P10-ECHO` | Không tới `P10` | Có (`99,99%` & `100,00%`) | **Tái diễn (`99,78%` & `100,00%`)** |
| QC / Trạng thái duyệt | Chưa tới QC / Chưa duyệt | `NEEDS_REVIEW` / `BLOCKED` | **`NEEDS_REVIEW` / `BLOCKED` (chưa duyệt, không ZIP)** |
| Chi phí API | `UNKNOWN` | `$0` | **`$0`** (`cost_microusd=0`) |

### Phân bổ theo stage (Local Retest #2 · Gemma thật — tách biệt hoàn toàn với test MOCK)

| Stage | Attempts | Measured | Input tokens | Output tokens | Elapsed (ms) | Retries |
|---|---:|---:|---:|---:|---:|---:|
| `P06-01` | 4 | 4 | 7.580 | 2.748 | 57.438 | 2 |
| `P08-01` | 3 | 3 | 9.503 | 3.055 | 58.765 | 0 |
| `P10-01` | 2 | 2 | 10.642 | 3.135 | 61.515 | 0 |
| **Tổng** | **9** | **9** | **27.725** | **8.938** | **177.718** | **2** |

*Ghi chú kiểm thử MOCK:* Lượt QA này không sửa mã nguồn nên không chạy lại suite MOCK; bằng chứng MOCK gần nhất thuộc mốc `18868e8` / `36ca147` đã được Codex tích hợp.

---

## 5. Phân loại nguyên nhân chặn & Change Requests cho Codex

### Phân định nguyên nhân gốc
- **Kế hoạch (`P01–P05`):** **KHÔNG PHẢI NGUYÊN NHÂN CHẶN** — hook đã đồng bộ sau `36ca147`, preflight đạt sạch với 0 LLM calls.
- **Runtime (`36ca147`):** **KHÔNG PHẢI NGUYÊN NHÂN CHẶN** — bản vá `evidence` chạy ổn định (0 crash, 0 HTTP 500), checkpoint và giới hạn 2 vòng sửa hoạt động đúng.
- **Model viết (`gemma3:4b` ở `P06`):** **NGUYÊN NHÂN PHỤ** — viết quá ngắn ở attempt đầu (`141` / `64` / `384` từ) và tự đưa *"hồi hai"* vào Chương 1 dù hook đã sửa.
- **Reviewer (`gemma3:4b` ở `P08`):** **NGUYÊN NHÂN CHÍNH (1/2)** — over-flagging, gắn `critical` đòi xóa tiền đề Chương 1 và đòi giải đáp sớm `open_threads`.
- **Bước sửa (`gemma3:4b` ở `P10`):** **NGUYÊN NHÂN CHÍNH (2/2 · BLOCKER)** — lặp lại `P10-ECHO` (`99,78%` và `100,00%`), đốt hết 2/2 ngân sách sửa mà không khắc phục finding nào.

### Change Requests đề xuất cho Codex (chưa sửa mã ở nhánh QA này)

| CR ID | Phạm vi đề xuất | Bằng chứng thực đo | Test đề xuất |
|---|---|---|---|
| `CR-QA-001` | `backend/app/story/local_execution.py` & `gates.py` (Chống `P10-ECHO`) | Cả 2 lượt Local (`de78323d`, `d958b31f`) đều ghi nhận `P10-01` lặp `99,78%–100,00%` nguyên văn bản nháp. Đề xuất phát hiện `similarity >= 0.98` ở `P10` (mã lỗi `p10_echo`) hoặc chuyển `P10` sang sửa cục bộ theo đoạn có finding thay vì xuất lại toàn bộ 1.000 từ trên model 4B. | Unit test MOCK kiểm tra `P10` trả text trùng `>= 98%` bị phân loại `p10_echo` và không ghi đè im lặng như bản sửa hợp lệ. |
| `CR-QA-002` | `backend/app/story/local_execution.py` (Tách mã lỗi độ dài `P06`) | `STEP 08` trượt vì `141` / `205` từ (`< 800`), nhưng `check_quality()` gọi `verify("P06")` trước nên trả `Fault("schema")` chung với lỗi JSON/ordinal. Đề xuất tách kiểm tra độ dài `800–1.200` sang `Fault("incomplete")` kèm số từ thực tế. | Unit test MOCK kiểm tra `P06` có `ordinal` đúng nhưng `word_count=141` trả `code="incomplete"` thay vì `code="schema"`. |
| `CR-QA-003` | Prompt `P08` (`writing_contract.py` / `gates.py`) | `P08-01` vòng 2 gắn `critical`/`high` yêu cầu xóa tiền đề loa gọi tên và đòi giải đáp ngay `open_threads` ở Chương 1. Đề xuất thêm chỉ dẫn tường minh trong `P08`: không phạt `high`/`critical` vì chưa giải đáp câu hỏi đang nằm trong `open_threads` / `planned_reveals` chưa tới chương tiết lộ theo `P04`. | Regression test kiểm tra prompt `P08` có chứa ràng buộc bảo vệ `open_threads` / `planned_reveals` theo `P04`. |
