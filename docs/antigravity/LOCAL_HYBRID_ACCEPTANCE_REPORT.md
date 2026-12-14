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

## 3. Blocker còn lại duy nhất trước Gate H4/H5 (`QA-QWEN-ZH-01`)

- **Root Cause:** `qwen2.5:7b-instruct-q4_K_M` ở `P08` có xu hướng **trôi ngôn ngữ sang tiếng Trung** khi sinh JSON `LocalChapterReview` (xảy ra ở cả H1 và H4), dẫn tới việc model **dịch hoặc paraphrase trường `evidence` thay vì sao chép nguyên văn tiếng Việt**, gây `evidence_not_anchored` và chặn Gate H4 trước khi tới được `adjudicate_findings()` hoặc `P10`.
- **Đề xuất bản vá kế tiếp cho Codex Lead:**
  1. Ép chỉ dẫn ngôn ngữ tiếng Việt tường minh đầu prompt `P08` + cấm tuyệt đối tiếng Trung và cấm sửa đổi bất kỳ ký tự nào trong trường `evidence` (hoặc yêu cầu trả `paragraph_index` + trích nguyên văn trong đoạn đó).
  2. Đặt `max_tokens=1536` cho `P08` để triệt tiêu nguy cơ timeout `300s` (Task G).
  3. Tích hợp 4 thay đổi sạch từ nhánh `antigravity/wave-semantic-verification` (`ground_evidence`, lọc `chapter_scope` cho `P08`, `classify_sentence_modality`, và `adjudicate_findings`).
