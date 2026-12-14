# Q5 Quality Calibration & Rewrite Engineer — Completion Report

- **Agent:** Q5 (Wave 2 — Quality Calibration & Rewrite Engineer)
- **Branch:** `antigravity/v1.2-q5-quality-review`
- **Worktree:** `D:/ASF-Antigravity-Worktrees/q5-quality-review`
- **Codex Baseline SHA:** `c6e64fb1488b0b9d62c26688cfe02f5d651b9907`
- **Wave 0 Base SHA:** `258924725bfb7567515729013eca5cd0d49e0ccb`
- **Execution Mode:** 100% OFFLINE / MOCK (zero billing, zero LIVE calls, SCRIPT ONLY)

---

## 1. Files Created (Strict Allowed Ownership)

1. `backend/app/story/quality_ext/quality_calibration.py`
   - `GenreRubricExtension`, `SubCriterion`, `get_genre_rubric_subcriteria`: mở rộng subcriteria theo thể loại (Linh dị/quy tắc, Trọng sinh, Mạt thế, mặc định) nhưng **bảo toàn tuyệt đối** `OFFICIAL_RUBRIC_WEIGHTS` (`sum == 100`, never > 100).
   - `aggregate_findings`, `FindingCluster`, `CalibratedScoreReport`: gom nhóm/deduplicate theo `(chapter_id, root_cause)`, `(chapter_id, rule_id, overlapping evidence)` và `related_findings` để **không bao giờ trừ điểm lặp** cùng một root cause; giữ nguyên `UNVERIFIED` (không auto-promote thành `CONFIRMED`); chặn xuất bản và bật `requires_human_review=True` với mọi `UNVERIFIED` mức `high`/`critical`; không bao giờ inflate điểm vượt trần reviewer hoặc vượt 100; giữ ngưỡng Quality Gate `>= 85`.
   - `diagnose_score_divergence`, `ScoreDivergenceReport`, `DivergenceFactor`: chẩn đoán tường minh 5 nguyên nhân gây lệch điểm giữa Reviewer thô (P09=100) và Final QC (67).
   - `MultiPerspectiveReviewRequest`, `BatchedReviewPrompt`, `build_batched_review_prompt`: đóng gói đủ 6 góc nhìn (`logic`, `character`, `genre`, `creativity`, `audience_experience`, `language`) vào **1 request duy nhất** (`call_count == 1`).
   - `RewriteInstruction`, `RewriteStateTracker`, `RewritePlan`, `build_targeted_rewrite_plan`: tạo hướng dẫn sửa có mục tiêu theo chương (`finding_id`, `rule_id`, `affected_chapter`, `evidence`, `expected_correction`, `content_to_preserve`, `related_dependencies`), khóa `MAX_REWRITE_ROUNDS = 2` và **bảo toàn `rounds_used` xuyên suốt khi đổi model/provider**.
   - `HumanFeedbackRecord`, `MergedAssessment`, `merge_ai_and_human_assessment`: tách biệt tuyệt đối `ai_score` và `human_score`, luôn đặt `auto_approved=False`, và cấm human approve vượt qua AI Quality Gate đang fail.
2. `backend/app/story/quality_ext/golden_dataset.py`
   - `GoldenSpecimen`, `GoldenDatasetStore`: quản lý kho mẫu chuẩn cục bộ (JSONL/JSON) cho đủ 6 loại (`golden_story`, `hook`, `plot_twist`, `dialogue`, `ending`, `negative_example`).
   - Tách biệt cứng `split="prompt_example"` và `split="holdout_eval"` (`get_prompt_examples()` không bao giờ trả `holdout_eval`, chặn content-hash leakage giữa 2 split).
   - Bắt buộc `owner_approved=True` và `license_or_rights` hợp lệ trước khi nhập kho.
3. `tests/antigravity/test_q5_quality_calibration.py`
   - 12 unit tests offline bao phủ toàn bộ invariant của Q5.
4. `docs/antigravity/REAL_STORY_ROOT_CAUSE_REPORT.md`
   - Phân tích root-cause đầy đủ 47 findings Gốm Vong Sinh, giải phẫu gap P09=100 vs Final QC=67 và ánh xạ Q1–Q5.
5. `docs/antigravity/Q5_QUALITY_CALIBRATION_REPORT.md`
   - Báo cáo này và đặc tả `CR-Q5-001`.

---

## 2. Verification Results

- **Command:** `D:\Tool Tạo Audio\.venv\Scripts\python.exe -m pytest tests/antigravity/test_q5_quality_calibration.py -v`
- **Result:** `12 passed in 1.75s` (0 failed, 0 skipped).
- **Protected files check:** Zero edits to Codex-owned files (`validators.py`, `live_review.py`, `quality.py`, `review.py`, `gates.py`, `contracts.py`, etc.).

---

## 3. Proposed Change Request for Codex (`CR-Q5-001`)

### CR-Q5-001: Integrate Calibrated Finding Aggregation, Category Mapping & Cross-Model Rewrite Counter into `live_review.py` / `validators.py`

- **Target Codex Files (Codex-owned, NOT touched by Q5):**
  - `backend/app/story/live_review.py`
  - `backend/app/story/validators.py`
  - `backend/app/story/quality.py` (nếu hiển thị báo cáo human feedback / divergence)
- **Problem Statement:**
  1. `live_review.py:issue()` hiện fallback mọi `kind` ngoài whitelist (như `narrative_voice`, `style`, `repetition`, `knowledge`) về `"logic"`, khiến bucket `logic` tụt 20→0 bất cân xứng.
  2. `validators.scoring()` trừ điểm tuyến tính trên danh sách findings chưa deduplicate, gây trừ điểm lặp cho cùng một `(chapter_id, root_cause)` và coi cờ tổng hợp `0-46` như một lỗi độc lập.
  3. Khi mở rộng Hybrid / chuyển đổi provider giữa Local / Account, cần đảm bảo bộ đếm `rounds` trong bảng `quality_runs` (tối đa 2 vòng) không bị reset theo provider/model.
  4. P09 hiện chạy 1 prompt tổng quát dễ chấm 100/100 dù còn lỗi `high`; cần thay bằng cấu trúc batched 6-perspective single call và lưu kèm `ScoreDivergenceReport`.
- **Proposed Integration (Non-breaking, Optional Adapter):**
  1. Map tường minh các sub-type từ P08/P09 (`narrative_voice`/`style` → `audio_prose`, `repetition` → `pacing`, `knowledge` → `logic`) thay vì fallback mù về `"logic"`.
  2. Gọi `quality_calibration.aggregate_findings()` làm lớp tổng hợp/deduplication trước khi chốt `scores`, bảo toàn nguyên tắc: `sum == 100`, `threshold == 85`, `UNVERIFIED` High/Critical vẫn chặn `passed=False` và bật `requires_human_review=True`.
  3. Lưu thêm `divergence_report = diagnose_score_divergence(...)` vào `quality_report.json` để người duyệt thấy rõ nguyên nhân chênh lệch giữa điểm reviewer thô và Final QC.
  4. Gắn `RewriteStateTracker` vào metadata `quality_runs` để ghi nhận `provider_history` và bảo toàn `rounds_used` (cap = 2) khi đổi model.
  5. Bổ sung endpoint/storage tùy chọn cho `HumanFeedbackRecord` + `merge_ai_and_human_assessment()`, đảm bảo `auto_approved=False` luôn được giữ cứng.
- **Risk & Compatibility:**
  - Hoàn toàn backward-compatible với schema `Finding` và ngưỡng `THRESHOLD = 85` hiện có của Codex.
  - Không thay đổi điểm các bản ghi lịch sử (Gốm Vong Sinh vẫn giữ 67/100 `BLOCKED_AT_QC`).
