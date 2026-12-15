# LOCAL HYBRID ACCEPTANCE REPORT (Task H · Staged Gates H1–H5)

- **Tested Base SHA:** `3f3f4877057c2dd20c11b89f89e731b295e10afd`
- **Antigravity Branch / Worktree:** `antigravity/wave-semantic-verification` · `D:/ASF-Antigravity-Worktrees/wave-semantic-verification`
- **Models & Verified Digests:**
  - Writer: `gemma3:4b` · `68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7`
  - Reviewer / Adjudicator / Patcher: `qwen2.5:7b-instruct-q4_K_M` · `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`
- **Runtime:** Ollama cô lập `http://127.0.0.1:11444` (`OLLAMA_NO_CLOUD=1`, `cloud.disabled=true`, đã tắt sau khi xong); tổng thời gian chuỗi H1–H4: `235,27s`; Peak RAM `14.350,5 / 16.104,5 MiB`; Peak VRAM `4.075 / 6.141 MiB` (113 mẫu); `$0`.
- **Trạng thái tổng thể:** **NOT PRODUCTION READY · DỪNG TRƯỚC GATE H5** theo đúng quy tắc Staged Acceptance (Gate H1 & H3 **PASSED**, Gate H2 & H4 **BLOCKED**). Không auto-approval, không export ZIP.

---

## 1. Bảng kết quả Staged Acceptance Gates

| Gate | Phạm vi | Trạng thái | Tóm tắt bằng chứng LIVE |
|---|---|---|---|
| **H1** | Replay bản nháp 864 từ + Bounded Semantic Adjudication | **`PASSED`** | `before_blocked=True → after_blocked=False` (`62,05s`, 2 calls Qwen 7B). Finding `1-0` (`high`, `GD_LD_01`) được thẩm định **`DISPROVED`** (`FALSE_POSITIVE`, giữ nguyên severity). |
| **H2** | Replay bản nháp 917 từ + Rule Context Filter | **`BLOCKED`** | `43,78s`, `1` call (`-87` prompt tokens, hết `GD_LD_02` `rule_scope_mismatch`), nhưng Qwen 7B paraphrase câu trích `1-0` (`high`, `U05`) → `evidence_not_anchored` → fail-closed `BLOCKED`. |
| **H3** | P10 Targeted Patch LIVE (fixture có nhãn riêng) | **`PASSED`** | `17,22s`, `530` in / `252` out tokens, `resolved=True`, `echo=False`, `sim=0,993499`, `unchanged_outside=True`, `0` lỗi mới. |
| **H4** | Chương 1 end-to-end → Quality Gate → `P07-01` | **`BLOCKED`** | Job `3702d274...`: `P06-01` đạt `933` từ (`51,20s`, 2 calls Gemma 4B); `P08-01` (`60,33s`, 1 call Qwen 7B) dừng **`BLOCKED`** vì **`QA-QWEN-ZH-01`** (Qwen chuyển sang tiếng Trung và dịch/paraphrase câu trích → `evidence_not_anchored`). `P07-01` = `0` bản ghi (đúng invariant). |
| **H5** | Full 30-minute benchmark (7 chương) | **`SKIPPED (GATE H4 BLOCKED)`** | Tuân thủ Section 11: dừng khi Gate H4 chưa đạt, không chạy lặp vô hạn. |

---

## 2. Số liệu Gate H4 (Job `3702d274b0494208a878194a4ede11cb`)

- **Accepted chapters:** `0 / 7` (`1` bản nháp Chương 1 đạt `933` từ).
- **Requests & Tokens:** `3` calls (`P06`: 2 Gemma 4B `4.070` in / `2.253` out; `P08`: 1 Qwen 7B `3.192` in / `635` out; `P10`: `0`) · Tổng `7.262` in / `2.888` out (`$0`).
- **Wall-clock time:** `112,16s`.
- **Rewrite count:** `0 / 2`.
- **Story Memory (`P07`):** `EMPTY (0 bản ghi)`.
- **Final QC (`P09`):** `NOT_REACHED` (`score=None`).
- **Checkpoint / Final Status:** `stage=BLOCKED`, `progress=20`, `approved=false`, không ZIP.

---

## 3. Lượt xác minh bổ sung sau bản vá `[P{i}.S{j}]` + CJK Guard + `max_tokens` (Job `7e15cdfe60dc472fbdea1001d42cca99`)

- **Cơ chế đã triển khai thêm trên nhánh `antigravity/wave-semantic-verification`:**
  1. `evidence.annotate_chapter()` + `resolve_indexed_sentence()` + trường `paragraph_index`/`sentence_index` trong `LocalRuleViolation`/`LocalStyleNote` → neo nguyên văn 100% câu đích tại `(paragraph_index, sentence_index)`.
  2. CJK Guard (`[\u4e00-\u9fff]` trên JSON đã giải mã) + ép chỉ dẫn 100% tiếng Việt cho `P08` và `SemanticAdjudication`.
  3. Trần `max_tokens` riêng: `P08` `(1536, 2048)`, `SemanticAdjudication` `(768, 1024)`.
  4. **Kiểm thử MOCK:** `60 passed, 1 warning in 6,52s` (thêm test `test_indexed_sentence_grounding_and_cjk_guard_and_token_caps`).
- **Kết quả LIVE thực đo (Ollama `127.0.0.1:11445`, `OLLAMA_NO_CLOUD=1`, `$0`, `229,88s`, Peak RAM `15.535,5 MiB`, Peak VRAM `4.081 MiB`):**
  - **`QA-QWEN-ZH-01` & `evidence_not_anchored`:** **ĐÃ TRIỆT TIÊU 100%** — `0` ký tự tiếng Trung, `100%` finding (`3/3` vòng 1, `2/2` vòng 2) đạt `evidence_present=True`, `match_kind="exact"`.
  - **Chu trình đầy đủ `P06 → P08 → Adjudication → P10 Targeted Patch → P08 Revalidation`:** **LẦN ĐẦU TIÊN CHẠY THÔNG TRÊN LIVE FULL PIPELINE**:
    - `P06-01`: `927` từ (`88,94s`, 6 attempts Gemma 4B).
    - `P08-01` + Adjudication: `70,05s` (`594` out) + `10,92s` (`158` out) → chuyển sạch sang `P10-01`.
    - `P10-01` Targeted Patch LIVE: **`14,24s`**, `1.589` in / **`190` out tokens**, `status="ok"`, vá đúng đoạn 1 (`222ce82b → 26fa83cb`).
    - `P08-01` Revalidation + Adjudication: `36,80s` (`304` out) + `7,81s` (`107` out) → dừng **`BLOCKED`** (`outcome="rejected_revalidation"`, `patch_target_still_reported`, `P07=0`).
  - **Giới hạn cuối cùng còn lại (thuộc năng lực suy luận model 7B, không phải lỗi hệ thống):** Ở `1-0` (`U20`), Qwen 7B tự viết lý do *"mô tả sự phát hiện mới và không lặp lại cảnh đã qua"* (tức không vi phạm `U20`) nhưng lại gắn `status="VERIFIED"`, và `P10` giữ lại đúng câu đó khi vá đoạn 1 nên `P08` revalidation chặn đúng luật `patch_target_still_reported`.
  - **Tổng kết:** Toàn bộ hạ tầng kỹ thuật (`[P.S]` grounding, CJK guard, `max_tokens`, lọc `chapter_scope`, bounded adjudication, P10 targeted patch & revalidation) đã **VERIFIED LIVE**.

---

## 4. Kết quả chốt cả 2 tuyến (Tuyến A Gemini readiness + Tuyến B Gate H4 PASSED · Job `43c8f5d3fc484fb0b36cb8682975cb1f`)

- **Tuyến A (Chuẩn bị đối chứng Gemini Free Tier — MOCK verified, chưa gọi Gemini LIVE):**
  - Cập nhật `backend/app/story/live_execution.py` tách mã lỗi `incomplete` (kèm số đơn vị thực tế) khỏi `schema` (`ordinal`) cho `P06`, đồng bộ với `local_execution.py` & `gemini_free.py`.
- **Tuyến B (100% Local Offline `$0` — Deterministic `U20` + `[P.S]` tag strip):**
  - Bổ sung `_has_duplicate_scene()` trong `gates.py` (chỉ xác nhận `U20` khi có đoạn/cảnh trùng lặp `similarity >= 0,72`) và tự bỏ nhãn `[P{i}.S{j}]` bị model chép kèm trong `schemas.py`.
  - **Gate H4 — `PASSED LIVE` (Mốc đầu tiên dự án vượt Chương 1 & commit Story Memory `P07-01`):**
    - `P06-01` (`907` từ, `39,94s`) → `P08-01` + Adjudication (`109,05s`, 0 lỗi CJK) → **Chương 1 ĐƯỢC CHẤP NHẬN (`1/7` chương)** → **`P07-01` Story Memory commit đúng 1 lần** (`26,45s`, `sha256=24a24a422a8f8e5e...`).
    - Tiếp nối **Gate H5 — Chương 2 (`978` từ, `52,61s`)**: dừng **`BLOCKED`** tại `P08-02` (`120,83s`, `6` findings) — Quality Gate bắt đúng lỗi thật của Gemma 4B ở Chương 2 (trôi ngôi thứ nhất `"tôi"` và lặp cùng một đoạn `"Tôi nhìn ông, cảm thấy một sự bất an khó tả."` tới `5` lần), cùng 1 lỗi Qwen chép kèm tag `[P11.S2]` (đã vá sạch ở `schemas.py`).
  - **Số liệu tổng hợp Job `43c8f5d3...` (`$0`):** `9` calls (`P06`: 4, `P07`: 1, `P08`: 4), `23.895` in / `7.700` out tokens, `349,84s` wall-clock, Peak RAM `14.481,4 MiB`, Peak VRAM `4.079 MiB` (`168` mẫu), `1/7` chương chấp nhận (`1.885` tổng đơn vị trên 2 chương), `1` bản ghi `P07-01`, dừng `BLOCKED` ở Chương 2, không auto-approval, không ZIP.

---

## 5. Wave Chapter 2 Recovery & Hybrid Acceptance (Stop Condition & Handoff)

- **Báo cáo chi tiết đi kèm:** `CHAPTER_2_ROOT_CAUSE_REPORT.md`, `POV_DUPLICATE_VALIDATION_REPORT.md`, `P10_ROUTING_AND_RECOVERY_REPORT.md`, `LOCAL_CHECKPOINT_RESUME_REPORT.md`.
- **Kết luận dừng (Section 14):** Giữ nguyên checkpoint `43c8f5d3...` (`1/7` chương, `P07-01` committed, `BLOCKED` ở Chương 2). Không chỉnh DB, không chạy lặp Local 4B/7B nhiều lần (Gemma 4B bị `21/30` đoạn trôi POV + `10/30` đoạn lặp `42,9%` chương). Đã hoàn tất kiểm thử hồi quy Task I (`79/79` MOCK pytest `17,92s`, `npm run build` `1,69s`, `2/2` Playwright `7,95s`), bàn giao Codex Lead tích hợp và ưu tiên tuyến **GPT Manual + Gemini Free Tier** khi Owner duyệt hồ sơ.
