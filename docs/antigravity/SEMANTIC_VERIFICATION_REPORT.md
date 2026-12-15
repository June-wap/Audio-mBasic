# SEMANTIC VERIFICATION REPORT (Task C & Gates H1–H2)

- **Branch:** `antigravity/wave-semantic-verification` (base `3f3f487`)
- **Schema mới (trong `P08`, không thêm `P14`):** `FindingVerdict` & `SemanticAdjudication` (`VERIFIED`, `DISPROVED`, `NOT_APPLICABLE`, `DUPLICATE`, `UNRESOLVED`), tối đa **1 lượt** trong `gates.adjudicate_findings()`.
- **Nguyên tắc an toàn backend:** Chỉ chạy cho finding `high`/`critical` có `evidence_present=True`, `rule_applicable is not False`, `verification_reason="semantic_verification_needed"`. Không tự hạ `severity`. Finding `evidence_not_anchored` không gửi sang thẩm định (`0` call).

---

## 1. Gate H1 — Replay bản nháp 864 từ (`aff7a633...`)

- **Kết quả:** **`PASSED`** (`before_blocked=True` → **`after_blocked=False`**)
- **Usage Qwen 7B:** `2` calls (`P08`: `3.191` in / `654` out, `50,80s`; `P08` Adjudication: `1.247` in / `172` out, **`11,13s`**; tổng `62,05s`, `$0`).
- **Thẩm định finding `1-0` (`high`, `GD_LD_01`, `evidence_present=True`, đoạn 1 `b7fec881933e8063`):**
  - Reviewer `P08` ban đầu gắn `high` `GD_LD_01` đòi giải thích vì sao loa gọi tên người đã mất sau hồi một.
  - Bounded Semantic Adjudication kết luận **`DISPROVED`** (`verification_status="FALSE_POSITIVE"`, giữ nguyên `severity="high"`, `unverified=False`) với căn cứ đối chiếu đúng định nghĩa `GD_LD_01` (luật cấm kỵ bất biến, không phải lỗi hệ thống gọi tên cũ).
  - Các finding còn lại (`1-1` `medium` `LD13`, `1-2`/`1-3` `low` `evidence_not_anchored`, `1-4` `low`) không phải blocking → **Gate H1 mở khóa sạch sẽ.**

## 2. Gate H2 — Replay bản nháp 917 từ (`7d0493ea...`)

- **Kết quả:** **`BLOCKED`** (`before_blocked=True` → `after_blocked=True`)
- **Usage Qwen 7B:** `1` call (`P08`: `3.326` in / `552` out, `43,78s`; `0` adjudication calls, `$0`).
- **Phân tích:**
  - `GD_LD_02` (`rule_scope_mismatch`) đã biến mất nhờ tối ưu `render_contract` Task D.
  - Finding duy nhất mức `high` (`1-0`, `U05`) bị Qwen 7B paraphrase câu trích không khớp nguyên văn (`evidence_present=False`, `match_kind="missing"`).
  - Backend giữ đúng nguyên tắc fail-closed: không gửi finding chưa neo sang thẩm định (`0` call thừa), giữ `UNVERIFIED` và `BLOCKED`.

## 3. Kiểm thử MOCK (tách biệt với LIVE)
- `tests/antigravity/test_wave_semantic_verification.py::test_task_c_bounded_semantic_adjudication_statuses`: xác minh đủ 5 nhánh (`NOT_APPLICABLE`, `DISPROVED → FALSE_POSITIVE`, `VERIFIED`, `UNRESOLVED`, và chặn `evidence_not_anchored` 0 calls) — **PASS**.
