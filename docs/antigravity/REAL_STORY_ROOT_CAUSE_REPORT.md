# Real Story Root Cause Report — Gốm Vong Sinh (47 Findings Audit)

- **Ngày phân tích:** 2026-12-14
- **Phạm vi:** Đối chiếu kỹ thuật `docs/QUALITY_CALIBRATION_REPORT.md`, `docs/HYBRID_STORY_QUALITY_REPORT.md`, `backend/app/story/live_review.py`, `backend/app/story/validators.py`, và metadata chỉ-đọc từ `quality_report.json` (Local `gemma3:4b`, 7 chương, `version=3`, `mode=LOCAL`, `simulation=false`).
- **Chính sách bảo mật dữ liệu:** Tuyệt đối **không sao chép văn bản truyện gốc (raw prose)** vào Git; chỉ ghi nhận ID, mã quy tắc, phân loại kỹ thuật, thống kê và cơ chế lỗi.
- **Nguyên tắc điểm số:** Giữ nguyên baseline gốc **67/100** (`BLOCKED_AT_QC`), **11 Critical, 15 High, 7 Medium, 14 Low**; không hiệu chỉnh ngược để ép đạt ngưỡng 85.

---

## 1. Tổng hợp phân loại 47 Findings

| Phân loại | Tổng (47) | Critical (11) | High (15) | Medium (7) | Low (14) | Ghi chú kỹ thuật |
|---|---:|---:|---:|---:|---:|---|
| `TRUE_POSITIVE` | **6** | 1 (`6-32`) | 2 (`3-14`, `6-31`) | 1 (`5-27`) | 2 (`2-10`, `7-42`) | Xác nhận hiện tượng có thật; không tự xác nhận mức severity của AI |
| `FALSE_POSITIVE` | **16** | 7 (`1-0`, `2-5`, `3-11`, `3-13`, `4-17`, `5-25`, `7-37`) | 4 (`3-12`, `6-36`, `7-39`, `7-43`) | 1 (`3-15`) | 4 (`1-3`, `4-23`, `5-29`, `7-44`) | Gồm 5 lỗi deterministic (2 `C01` hoa/thường + 3 `U19` dấu câu trong ngoặc) và 11 lỗi semantic hiểu sai ngữ cảnh |
| `DUPLICATE_FINDING` | **4** | 1 (`2-7`) | 2 (`2-8`, `0-46`) | 0 | 1 (`6-35`) | Trùng root cause cùng chương (`2-7`↔`2-5`, `2-8`↔`2-6`, `6-35`↔`6-31`) hoặc cờ tổng hợp gate (`0-46`↔`1-45`) |
| `UNVERIFIED` | **21** | 2 (`4-19`, `6-30`) | 7 (`2-6`, `4-18`, `5-24`, `5-26`, `6-33`, `7-38`, `1-45`) | 5 (`1-1`, `2-9`, `4-20`, `6-34`, `7-40`) | 7 (`1-2`, `1-4`, `3-16`, `4-21`, `4-22`, `5-28`, `7-41`) | Vẫn cần human review; 9 finding mức C/H tiếp tục **chặn xuất bản** |
| **Tổng cộng** | **47** | **11** | **15** | **7** | **14** | 26 Critical/High gồm 3 TP, 11 FP, 3 Dup, 9 Unverified |

---

## 2. Giải phẫu cơ chế lệch điểm: P09 = 100 vs Final QC = 67

Metadata `quality_report.json` ghi nhận:
- `reviewer_scores` (P09 thô): `hook=15, logic=20, character=10, pacing=15, originality=15, emotion=10, audio_prose=10, ending=5` → **100/100**.
- `scores` (Final QC sau `validators.scoring()`): `hook=15, logic=0, character=0, pacing=15, originality=15, emotion=10, audio_prose=7, ending=5` → **67/100** (gap = **+33 điểm**).

5 cơ chế kỹ thuật tạo ra khoảng cách 33 điểm này:

1. **Reviewer Over-scoring (`REVIEWER_OVERSCORING`):**
   - P09 (`gemma3:4b`, `input_tokens=14955`, `output_tokens=283`) tự trả về 100/100 trong khi chính P09 phát sinh `1-45` mức `high` (và thậm chí chuyển ngôn ngữ sang tiếng Anh).
   - Vì `rules.passed(review.scores, review.issues)` trả `False` do còn issue `high`, `live_review.py` chèn thêm finding tổng hợp `0-46` (`P09 chưa đạt`, `evidence="100"`, `severity="high"`).

2. **Category Collapse vào bucket `"logic"` (`SEVERITY_OR_CATEGORY_MISMATCH`):**
   - Trong `live_review.py:issue()`, mọi `kind` không nằm trong `rules.LIMITS` hoặc danh sách whitelist (`narrative`, `narrative_voice`, `style`, `repetition`, `knowledge`, `logic_error`, `writing_style`...) đều bị fallback về `kind = "logic"`.
   - Kết quả: **42/47 finding** bị gom vào `type="logic"` (mỗi finding trừ 10 điểm theo `validators.scoring`), đánh sập `logic` từ `20 → 0` ngay sau 2 finding đầu tiên bất kể thực chất là lỗi văn phong, lặp từ hay ngôi kể.

3. **Trừ điểm độc lập không deduplicate (`DUPLICATE_FINDING_DOUBLE_PENALTY`):**
   - `validators.scoring()` duyệt tuyến tính toàn bộ 47 issues mà không nhóm theo `(chapter_id, root_cause)`.
   - Các cặp trùng (`2-5`/`2-7`, `2-6`/`2-8`, `6-31`/`6-35`) và cờ tổng hợp (`0-46` lặp lại `1-45`) bị trừ điểm nhiều lần cho cùng một nguyên nhân gốc.

4. **Deterministic False Positives đánh sập `character` và `audio_prose` (`FALSE_POSITIVE_PENALTY`):**
   - `character` tụt `10 → 0` hoàn toàn do 2 finding `C01` (`6-36`, `7-43`, mức `high`, mỗi lỗi trừ 10 điểm) bắt sai lỗi phân biệt chữ hoa/thường (`Lão Phó Thôn` vs `lão phó Thôn`).
   - `audio_prose` tụt `10 → 7` hoàn toàn do 3 finding `U19` (`4-23`, `5-29`, `7-44`, mức `low`, mỗi lỗi trừ 1 điểm) từ validator cũ không chấp nhận dấu chấm nằm trước ngoặc kép đóng `.”`.

5. **Evidence cắt cụt / không grounded & trộn trạng thái `UNVERIFIED` (`UNGROUNDED_OR_UNVERIFIED_EVIDENCE`):**
   - Nhiều finding từ P08 (21/47 `UNVERIFIED`) trích dẫn bị cắt ở 180 ký tự (`evidence[:180]`), nhầm chủ thể lời thoại (`5-25`, `7-39`), hoặc nhận xét cảm thụ chủ quan (`1-1`, `2-6`, `4-20`, `5-26`, `7-40`) nhưng vẫn bị hệ thống trừ điểm cứng ngang lỗi đã xác nhận.

---

## 3. Các lỗi thực sự bị bộ chấm bỏ sót (Missed Defects)

Theo đối chiếu `docs/QUALITY_CALIBRATION_REPORT.md` và state snapshots trong `quality_report.json`:
1. **Lệch ngôi kể toàn cục (POV Drift):** Hồ sơ chốt ngôi thứ nhất, nhưng lời kể ngoài thoại ở nhiều chương chuyển sang ngôi thứ ba; chỉ bắt được một phần ở `3-14`, bỏ sót ở các chương còn lại.
2. **Lặp trạng thái/câu hỏi liên chương (Cross-Chapter Repetition):** Chuyển từ Chương 5 sang Chương 6 lặp lại câu hỏi và trạng thái cảm xúc; trong `states`, `known_facts` bị lặp dòng giống hệt nhau ở các snapshot Chương 4–7.
3. **Thiếu cầu nối nhân vật xuất hiện lại:** Giữa Chương 6 và Chương 7 thiếu giải thích rõ cho sự trở lại của nhân vật đã rời cảnh.
4. **Quy tắc thể loại quá chung chung:** `world_rules` trong state chỉ có 1 câu mô tả tiêu chí thể loại (`Linh dị/quy tắc: quy tắc có thể suy luận...`), thiếu bảng điều kiện kích hoạt và hệ quả cụ thể.

---

## 4. Bảng ánh xạ Root Cause → Giải pháp Q1–Q5

| Nhóm Root Cause | Findings điển hình | Tác động lên QC | Module chịu trách nhiệm & Giải pháp |
|---|---|---|---|
| **RC-1: Quy tắc thể loại mơ hồ, thiếu bảng điều kiện/hệ quả** | `1-2`, `2-9`, `5-24`, `6-34`, `7-41` | P08/P09 thiếu chuẩn đối chiếu `LD03`/`LD09`/`LD11`, sinh nhiều `UNVERIFIED` | **Q1 (Genre Rules & Subcriteria):** Chuẩn hóa rule-pack Linh dị/quy tắc với điều kiện kích hoạt & hệ quả cụ thể; **Q5** bổ sung `GenreRubricExtension` giữ nguyên 100 điểm chính thức. |
| **RC-2: Lỗi đối chiếu thực thể & state phình/trùng lặp** | `6-36`, `7-43`, `known_facts` trùng ở state Ch.4–7 | Trừ oan `character` 10→0; P07/P08 mất ngữ cảnh liên chương | **Q2 (Story Bible & State Memory):** Chuẩn hóa Unicode/casefold khi đối chiếu tên (`validators.mentions`), deduplicate `known_facts` và kiểm tra continuity khi nhân vật rời/trở lại cảnh. |
| **RC-3: Thiếu gieo manh mối (foreshadowing) & nhân quả đột ngột** | `5-27` (TP), `6-32` (TP), `3-15` (FP báo sớm) | Twist thân thế & công dụng vật hỗ trợ bị đột ngột (deus ex machina) | **Q3 (Outline, Causality & Foreshadowing Ledger):** Khóa lịch gieo manh mối (`setup_chapter` < `payoff_chapter`), đồng thời cung cấp cho reviewer biết tiết lộ đã được lên lịch ở chương sau để tránh FP như `3-15`. |
| **RC-4: Lệch ngôi kể ngoài thoại, lặp tag thoại & dấu câu thoại** | `3-14` (TP), `2-10` (TP), `7-42` (TP), `6-31` (TP), `3-12` (FP), `4-23`/`5-29`/`7-44` (FP) | Giảm chất lượng đọc thành tiếng; FP `U19` trừ 3 điểm `audio_prose` | **Q4 (Prose, POV & Dialogue Guard):** Tách rạch ròi lời kể ngoài thoại với đại từ trong thoại; giới hạn lặp tag thoại (`A04`); chấp nhận dấu câu trong ngoặc thoại (`U19`). |
| **RC-5: Category collapse, double-penalty, P09 over-scoring & thiếu Targeted Rewrite** | `2-7`, `2-8`, `6-35`, `0-46`, `1-45`, toàn bộ gap 100→67 | Điểm Final QC méo mó; hết 2 lượt rewrite mà không sửa trúng gốc | **Q5 (Quality Calibration & Rewrite):** `aggregate_findings()` nhóm theo `(chapter_id, root_cause)` chống trừ điểm lặp; giữ `UNVERIFIED` H/C ở trạng thái chặn + `requires_human_review=True`; `diagnose_score_divergence()` giải trình gap; `build_batched_review_prompt()` gộp 6 góc nhìn vào 1 call; `build_targeted_rewrite_plan()` + `RewriteStateTracker` bảo toàn bộ đếm `MAX_REWRITE_ROUNDS=2` xuyên model switch; `merge_ai_and_human_assessment()` tách điểm AI/Human và cấm auto-approve. |
