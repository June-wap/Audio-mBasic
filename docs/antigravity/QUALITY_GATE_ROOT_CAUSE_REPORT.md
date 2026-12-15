# QUALITY GATE ROOT CAUSE REPORT (Tasks A & G)

- **Tested Base SHA:** `3f3f4877057c2dd20c11b89f89e731b295e10afd`
- **Antigravity Branch / Worktree:** `antigravity/wave-semantic-verification` · `D:/ASF-Antigravity-Worktrees/wave-semantic-verification`
- **Models & Digests:** `gemma3:4b` (`68ceab7e...`), `qwen2.5:7b-instruct-q4_K_M` (`845dbda0...`)

---

## 1. Root Cause of Unverified High (`QA-WAVE-01` & `U09` Truncated Quote)

1. **Nguyên nhân 1 — Trích dẫn bị cụt/dịch sai từ Reviewer Qwen 7B (`evidence_not_anchored`):**
   - Trong bản nháp 864 từ (`aff7a633...`), đoạn 3 (`span_hash=5378cbd27b99f8ed`, offset `1201..1373`) chứa cụm nguyên văn `"...và ông đang giữ chìa."` (Gemma 4B viết thiếu chữ *"khóa"*). Ở cả lượt `1f63449` và Task E replay (`3f3f487`), Qwen 7B cắt cụt thêm thành `"...và ông đang giữ chì."` (khớp 35/36 từ), khiến `evidence.anchored()` trả `False` → `UNVERIFIED` → `BLOCKED`.
   - Trong Gate H4 (`3702d274...`), phát hiện thêm lỗi mới **`QA-QWEN-ZH-01`**: Qwen 7B chuyển sang tiếng Trung trong `required_action` và **dịch một phần/toàn bộ câu trích tiếng Việt sang tiếng Trung** (ví dụ `1-1` `U10` bắt được `candidate_unique` ở đoạn 4 `120a543bbe3ae16a` do nửa đầu tiếng Việt khớp nguyên văn, nửa sau bị Qwen dịch sang tiếng Trung; `1-0` `high` `GD_LD_01` bị paraphrase không khớp `evidence_present=False`).
   - **Giải pháp đã triển khai (`evidence.ground_evidence`):** Định vị chính xác `chapter_id`, `paragraph_index`, `sentence_index`, `start_offset`, `end_offset`, `span_hash`, phân biệt `exact` / `candidate_unique` / `candidate_ambiguous` / `missing`. **Tuyệt đối không tự nâng fuzzy/ambiguous match lên `VERIFIED`.**
2. **Nguyên nhân 2 — Deadlock cấu trúc giữa `verify_finding()` và `reject_draft()` trên `3f3f487`:**
   - Trên `3f3f487`, mọi finding `high`/`critical` từ LLM không thuộc `mechanical_findings()` đều nhận `UNVERIFIED (semantic_verification_needed)` dù `evidence_present=True` và `rule_applicable=True`, khiến `reject_draft()` chặn thẳng `BLOCKED` mà không thể thẩm định hay chuyển `P10`.
   - **Giải pháp đã triển khai:** Bổ sung `gates.adjudicate_findings()` (tối đa 1 lượt thẩm định có giới hạn, xác minh căn cứ ở backend). Đã chứng minh phá vỡ deadlock trên Gate H1 (`before_blocked=True → after_blocked=False`).

---

## 2. Qwen 7B Performance & Timeout Audit (Task G · `300,55s` trên cổng `11443`)

| Thông số | Codex Replay `11443` (Timeout) | Task E Replay `11442` (Pass) | Task G `11442` (Pass) | Gate H1 `11444` (Pass) | Gate H2 `11444` (Pass) |
|---|---|---|---|---|---|
| Model & Digest | `qwen2.5:7b-instruct-q4_K_M` (`845dbda0...`) | Giống hệt | Giống hệt | Giống hệt | Giống hệt |
| `num_ctx` / `max_tokens` | `8192` / `4096` | `8192` / `4096` | `8192` / `4096` | `8192` / `4096` | `8192` / `4096` |
| Prompt tokens | ~`3.278` (không ghi do timeout) | `3.278` | `3.413` | **`3.191`** (`-87` tok) | **`3.326`** (`-87` tok) |
| Output tokens | `NULL` (`p08-raw.json` = 0 byte) | `881` | `847` | `654` (+`172` adj) | `552` |
| Wall-clock time | **`300,55s` (`timeout`)** | `75,83s` | `73,91s` | `50,80s` (+`11,13s` adj) | `43,78s` |
| VRAM | `4.097 MiB` / `6.141 MiB` | `4.075 MiB` | `4.075 MiB` | `4.075 MiB` | `4.075 MiB` |
| Tốc độ sinh ước tính | `~0` (kẹt hoặc loop GBNF) | `~11,6` tok/s | `~11,5` tok/s | `~12,9` tok/s | `~12,6` tok/s |

**Kết luận nguyên nhân timeout `300,55s`:**
- Không phải do khác model digest, `num_ctx` hay VRAM thiếu (`4.097 MiB` vừa khít RTX 4050 6 GB).
- Với tốc độ thực đo `~11,5–12,9 tok/s` của Qwen 7B Q4_K_M trên RTX 4050 (có phần KV/layer offload nhẹ), một phản hồi bình thường (`550–880` tokens) chỉ mất `43–76s`. Timeout `300,55s` xảy ra khi Qwen 7B rơi vào **vòng lặp sinh JSON dài gần trần `4.096` tokens** trong schema `LocalChapterReview` (`4.096 / 12 tok/s ≈ 341s > 300s`), khiến `httpx` ngắt trước khi hoàn tất JSON (nên `p08-raw.json` 0 byte).
- **Khuyến nghị (không chỉ tăng timeout):** Đặt `max_tokens` riêng cho `P08` khoảng `1.536–2.048` tokens (thay vì `4.096`), giữ prompt `P08` gọn bằng lọc rule theo `chapter_scope` (đã giảm `87` tokens và hạ thời gian từ `73,91s` xuống `43,78s` ở H2!), và ép ràng buộc ngôn ngữ tiếng Việt cho Qwen 7B.
