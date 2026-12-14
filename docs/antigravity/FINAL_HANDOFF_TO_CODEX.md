# Final Handoff to Codex Lead — AI Story Factory V1.2 (Story Quality Extensions & CR Integration)

- **Ngày bàn giao:** 2026-12-14
- **Trạng thái bàn giao:** **`READY_FOR_CODEX_INTEGRATION`** *(Xác minh đầy đủ OFFLINE/MOCK + chạy thử thực tế có kiểm soát trên Ollama Local `gemma3:4b` `$0`; KHÔNG tuyên bố `RELEASE_READY` / `PRODUCTION_READY` cho tới khi Codex chạy full Windows CI và Owner nghiệm thu benchmark Hybrid LIVE).*

---

## 1. Repository & Branches (Local — Chưa push, chưa merge `main` / `codex/*`)

- **Repository URL:** `https://github.com/June-wap/Audio-mBasic`
- **Codex Baseline đã audit ban đầu:** `c6e64fb1488b0b9d62c26688cfe02f5d651b9907` (`codex/integration-v12-script-only`)
- **Codex HEAD mới nhất đã đồng bộ & tích hợp:** `625c97a5d68739ce56b707937968b1664858657a` (`codex/integration-v12-script-only`)
- **Hai nhánh Antigravity sẵn sàng cho Codex Lead lựa chọn:**
  1. **Nhánh Tích hợp Đầy đủ (Khuyến nghị — đã nối đủ 6 CR + bản vá thực tế 4B):**
     - Branch: **`antigravity/v1.2-integrated-story-quality`**
     - Worktree: `D:/ASF-Antigravity-Worktrees/integration-v12-quality`
     - Commits trên nền `625c97a`:
       - Merge `02dd748` (Antigravity Q0–Q6 extensions, 0 conflicts)
       - `a007478`: `feat(story-quality): integrate CR-Q1..Q6 hooks onto Codex 625c97a (229/229 offline PASS)`
       - `75066e2`: `fix(cr-q1-001): deduplicate extended rules in render_contract to prevent gemma3:4b repeat loop`
       - *(+ commit tài liệu handoff này — xem `git rev-parse HEAD`)*
  2. **Nhánh Extension Cô lập Tuyệt đối (0 thay đổi file Codex):**
     - Branch: **`antigravity/v1.2-story-quality`**
     - Worktree: `D:/ASF-Antigravity-Worktrees/lead-story-quality`
     - SHA: `02dd7489ed4b2f6dce2f6069f31c292607cfe6ae` (`git merge-tree 625c97a 02dd748` = 0 conflicts)
- **Các nhánh Subagent nguồn (đều đã merge `--no-ff`):**
  - `antigravity/v1.2-q1-genre-rules` (`9e83d006552cf797cfede9f8810a8075e99a78b8`)
  - `antigravity/v1.2-q2-creative-design` (`e6d29b79d850c04a3ec662335d38d40d5d6bbba1`)
  - `antigravity/v1.2-q3-story-memory` (`dfbcfcf3ed9f7f6c635e120927c9e5c1c9105aa1`)
  - `antigravity/v1.2-q4-writing-style` (`72d119a6485ea48582287ff357947e5fb1a1839c`)
  - `antigravity/v1.2-q5-quality-review` (`3abd1e313525453758702c69222d708a7e6f32cd`)
  - `antigravity/v1.2-q6-independent-qa` (`45ee2bdbb88f31c8f483b3a39152dd5f54dbfbe1`)
- **Worktree Codex (`C:/Users/GIGABUYTE/.codex/worktrees/`):** Hoàn toàn **KHÔNG BỊ CHỈNH SỬA**.

---

## 2. Thành phần đã hoàn thiện & Tái sử dụng

### A. Gói mở rộng mới (`backend/app/story/quality_ext/`) — 0 dependency mới
- **Q0 (`contracts.py`, `__init__.py`):** `StoryWritingContractExt`, `ExtendedFinding`, `ModelProvenance`, `build_story_writing_contract()` (khóa ngưỡng `>=85`, `sum(rubric)==100`, `MAX_REWRITE_ROUNDS=2`, SHA-256 snapshot).
- **Q1 (`genre_rules_ext.py`, `data/{trope_rule_packs,genre_depth_packs,compatibility_matrix}.json`):** Mở rộng 173 quy tắc nền của Codex lên **244 quy tắc duy nhất** (0 trùng ID): `+36` quy tắc cho đủ 8 mô típ, `+35` quy tắc chuyên sâu 9 thể loại (ưu tiên Linh dị/quy tắc, Trọng sinh, Mạt thế đạt 21 quy tắc/thể loại), 5 hard conflicts đồng bộ, 9 conditional rules, 8 synergies, lọc quy tắc theo pha chương (`opening|middle|climax|ending`).
- **Q2 (`creative_design.py`):** Chọn 5–10 ý tưởng ứng viên (rubric 100 điểm + tái sử dụng `similarity.py` chống lặp premise), `CharacterDNA` + `validate_character_decision()` (chấp nhận chuyển biến tính cách có chất xúc tác), `PlotCausalityGraph` DAG (phát hiện plot hole, unsupported event, deus ex machina, lạm dụng trùng hợp, xung đột yếu, kết thiếu nền tảng), `validate_prewriting_package()`, và prompt fragments P01–P04.
- **Q3 (`structured_memory.py`):** Bộ nhớ 4 lớp (`ImmutableBibleView`, `DynamicStoryStateExt`, `ChapterSummaryRecord`, `PendingStateDelta`), 10 nhóm dữ liệu kích hoạt theo thể loại, `KnowledgeEntry` + `detect_knowledge_leakage()`, `ForeshadowingLedger` (hỗ trợ `intentional_open`), `commit_delta()` atomic/idempotent (chặn commit chương chưa duyệt), `find_affected_chapters()` khi rewrite chương cũ, `build_chapter_context()` theo token budget, và `CrossModelHandoffEnvelope` (Gemini ↔ Local).
- **Q4 (`writing_style.py`):** 9 style profile thể loại + 8 trope modifiers (không trùng Q1), `ChapterEmotionPlan` (không ép cliffhanger mọi chương), `EngagementPlan` (gắn nhãn `structural_engagement_assessment`, không tuyên bố retention thật), bộ kiểm tra văn phong/hội thoại tiếng Việt theo tần suất & ngữ cảnh (bảo toàn cảnh lắng cảm xúc, tách lỗi nhiễm bẩn Markdown/AI boilerplate khỏi gợi ý văn phong), và `build_writing_style_fragment()` giống hệt từng byte trên GPT/Gemini/Local.
- **Q5 (`quality_calibration.py`, `golden_dataset.py`):** Subcriteria theo thể loại giữ nguyên trọng số 100 điểm, `aggregate_findings()` chống trừ điểm lặp theo `(chapter_id, root_cause)` đồng thời vẫn chặn `UNVERIFIED` High/Critical, `diagnose_score_divergence()` (giải thích chênh lệch P09=100 vs QC=67), `build_batched_review_prompt()` (đủ 6 góc độ trong 1 request), `RewriteStateTracker` (tối đa 2 vòng, không reset khi đổi model), `HumanFeedbackRecord` + `merge_ai_and_human_assessment()` (`auto_approved=False`), `GoldenDatasetStore` (tách cứng `prompt_example` vs `holdout_eval`), và [REAL_STORY_ROOT_CAUSE_REPORT.md](REAL_STORY_ROOT_CAUSE_REPORT.md) (đối chiếu chỉ-đọc 47/47 finding *Gốm Vong Sinh*).
- **Q6 (`tests/antigravity/{fixtures_vn,test_q6_independent_qa,test_q6_compatibility,test_q6_safety,test_cr_integration}.py`):** 14 kịch bản fixture tiếng Việt độc lập (TP=9, TN=5, FP=0, FN=0, Precision=100%, Recall=100%), kiểm thử tương thích ngược Codex, kiểm thử tích hợp 6 CR, và kiểm toán an toàn/diff.

### B. 6 Change Request đã tích hợp trên `antigravity/v1.2-integrated-story-quality` (đều `IMPLEMENTED_VERIFIED_OFFLINE`, 100% opt-in / backward-compatible)

| CR ID | Tệp Codex được nối hook | Nội dung tích hợp |
|---|---|---|
| `CR-Q1-001` | `backend/app/story/genre_rules.py` | Thêm `build_extended_contract()` & render tối đa 6 quy tắc mở rộng không trùng (`r.source != "codex"`) trong `render_contract()`. |
| `CR-Q2-001` | `backend/app/story/gates.py` | Thêm tham số tùy chọn `quality_ext_inputs` trong `preflight()` gọi `validate_prewriting_package()`. |
| `CR-Q3-001` | `backend/app/story/context.py` | Thêm `build_budgeted_context()` bọc `build_chapter_context()`, trả về `schemas.Context` hợp lệ. |
| `CR-Q4-001` | `backend/app/story/writing_contract.py`, `gates.py` | Thêm `style_direction()`; nối `validate_vietnamese_prose()` vào `gates.chapter()` để chặn `Q4-PROSE-CONTAMINATION` (`A02`, `high`). |
| `CR-Q5-001` | `backend/app/story/live_review.py` | Thêm `_ISSUE_CATEGORY_ALIASES` chống gộp lỗi về `"logic"`; đính kèm `divergence_diagnostics` vào báo cáo P11 của script mode. |
| `CR-Q6-001` | `backend/app/story/validators.py` | Đồng nhất `mentions()` (NFC + casefold) cho cả `script=True` và `script=False`. |

---

## 3. Bằng chứng Kiểm thử & Chạy thử Thực tế

### A. Kiểm thử Offline (Single-Pass)
- **Integrated Offline Regression (`a007478`):**
  - Command: `D:\Tool Tạo Audio\.venv\Scripts\python.exe -m pytest tests/antigravity/ tests/test_genre_rules.py tests/test_hybrid_writing.py tests/test_hybrid_independent_qa.py tests/test_quality.py tests/test_script_local.py tests/test_script_export_b14.py tests/test_script_queue.py tests/test_production_profile.py tests/test_smart_hybrid.py tests/test_gemini_free.py tests/test_story.py tests/test_story_live.py tests/test_story_similarity.py tests/test_zero_surprise_billing.py -q`
  - Kết quả: **`229 passed, 0 failed, 0 skipped`** (`72.95s`, Python 3.12.10, 1 `StarletteDeprecationWarning` sẵn có).
- **Post-fix Verification (`75066e2`):**
  - `tests/antigravity/` + `tests/test_genre_rules.py`: **`113 passed, 0 failed`** (`1.56s`).
- **Q6 Independent 14-Scenario QA:** TP=`9`, TN=`5`, FP=`0`, FN=`0` (**Precision `100%`**, **Recall `100%`**).

### B. Chạy thử thực tế trên Ollama Local (`gemma3:4b`, `$0`, DB cô lập `.runtime/trial-run`)
- Xác minh `gemma3:4b` khớp digest `68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7`, chi phí **`$0`**, GPU tự động unload sạch sau mỗi lượt.
- **`SELECTION` → `P01` (`46.6s`, `719/1.665` tok) → `P02` (`13.6s`, `2.258/559` tok) → `P03` (`140.2s`):** **PASS** sau khi phát hiện & vá lỗi lặp quy tắc trong `CR-Q1-001` (`75066e2`) từng khiến Ollama trả `HTTP 500: prediction aborted, token repeat limit reached`.
- **`P04` (Outline 7 chương):** `gemma3:4b` dừng an toàn tại `Fault: JSON không khớp hợp đồng truyện` (checkpoint giữ nguyên tại `P04`, không hỏng `P01–P03`).
- **Kết luận kỹ thuật cho Codex Lead:** Xác nhận thực tế rằng model 4B gặp khó ở khâu lập kế hoạch đa ràng buộc (`P03–P04`), củng cố đúng kiến trúc Hybrid (GPT Account cho `P01–P05/P09`, Gemini Free cho `P06–P08/P10`, `gemma3:4b` Local cho fallback/draft).

---

## 4. An toàn, Phạm vi & Rollback

- **Zero-Billing:** `VERIFIED` (`$0`, 0 import network/Paid API trong `quality_ext/`, `test_zero_surprise_billing.py` PASS).
- **Protected Core & V1.1:** `CLEAN` — **0** sửa đổi tại `backend/app/ai/*`, `backend/app/core/*`, `backend/app/db.py`, `backend/app/api.py`, `backend/app/script_api.py`, `backend/app/script_queue.py`, `backend/app/audio/*`, `backend/app/tts/*`, `backend/app/subtitles/*`, `frontend/*`, `alembic*`, `.github/*` (đã khóa bằng `test_q6_safety.py`).
- **Secret Scan:** `CLEAN` (0 API key, 0 OAuth token, 0 `.env`, 0 văn bản truyện riêng tư trong Git).
- **SCRIPT ONLY:** `VERIFIED` (0 TTS/Audio/Video runtime).
- **Rollback an toàn:**
  - Mỗi mốc là một commit/merge rạch ròi trên `antigravity/v1.2-integrated-story-quality`.
  - Codex có thể merge trực tiếp `antigravity/v1.2-integrated-story-quality` vào `codex/integration-v12-script-only`, hoặc chỉ merge `antigravity/v1.2-story-quality` (`02dd748`) nếu muốn tự gắn từng hook.
  - Mọi hook CR đều opt-in/backward-compatible; có thể tắt từng hook hoặc `git revert` mà không ảnh hưởng truyện/DB/V1.1 cũ.

## 5. Việc còn lại dành cho Codex Lead & Owner
1. Codex Lead review & merge `antigravity/v1.2-integrated-story-quality` vào `codex/integration-v12-script-only`.
2. Chạy full regression toàn repo (kèm `npm --prefix frontend run build`, Playwright UI E2E) và kích hoạt Windows CI sau khi Owner duyệt push.
3. Khi Owner phê duyệt chạy LIVE Hybrid (GPT Account + Gemini Free Tier), thực thi kế hoạch benchmark đối chứng A/B/C/D/E (30 phút Linh dị/quy tắc, Trọng sinh, thể loại thứ 3) và nghiệm thu chất lượng bởi người đọc.
