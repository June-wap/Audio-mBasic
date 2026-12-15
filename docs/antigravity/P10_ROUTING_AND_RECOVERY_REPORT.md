# P10 ROUTING, RECOVERY & GEMINI FREE TRACK REPORT (Tasks E & H)

- **Branch:** `antigravity/wave-semantic-verification`
- **Job đối chứng:** `43c8f5d3fc484fb0b36cb8682975cb1f` (Local) và baseline `bb63dde` (Gemini Free).

---

## 1. Audit P10 Routing & Recovery Limitation trên Chương 2 (Task E)

- **Xác nhận P10 Routing hoạt động đúng policy:**
  - `test_06_07_08_09_routing_blocking_budget_and_blocked_checkpoint_resume` xác nhận:
    - Finding `VERIFIED` (`unverified=False`) chuyển thẳng sang `P10-02`.
    - Finding `UNVERIFIED` (`unverified=True`) chặn ngay `BLOCKED`, `0` call `P10`.
    - Trần ngân sách `2/2` vòng rewrite không bao giờ reset counter.
  - Trên LIVE (`Gate H3` và job `7e15cdfe...`), `P10` Targeted Patch đã chạy thành công trên Qwen 7B (`14,24s–17,22s`, `190–252` out tokens, bảo toàn `100%` các đoạn ngoài target span).
- **Giới hạn khôi phục Chương 2 bằng Targeted Patch (`LIMITATION`):**
  - Dù đã vá lỗi chép tag `[P.S]` ở `schemas.py` (`582cd2a`), bản nháp Chương 2 của job `43c8f5d3...` bị **21/30 đoạn lệch POV** và **10/30 đoạn lặp nguyên văn (`420/978` từ)** — vượt xa phạm vi sửa cục bộ 1 đoạn trong tối đa 2 vòng của `P10`.
  - Theo Section 7 & 14: **không mở rộng rewrite budget, không dựng rewrite engine mới, giữ nguyên checkpoint `BLOCKED` và báo cáo limitation rõ ràng.**

---

## 2. Gemini Free Tier Track Audit (Task H)

- **Tính nhất quán `P06` trên cả 3 executor (đã kiểm chứng code & MOCK):**
  - `backend/app/story/local_execution.py:check_quality()`: tách `ordinal` (`Fault("schema")`), độ dài `800–1.200` (`Fault("incomplete")` kèm số đơn vị), và dấu câu kết (`Fault("incomplete")`).
  - `backend/app/ai/gemini_free.py:GeminiFreeExecution.run()`: gọi trực tiếp `check_quality()` → đã đồng bộ 100%.
  - `backend/app/story/live_execution.py:LiveExecution.run()`: đã bổ sung tách `ordinal` (`schema`), độ dài `800–1.200` (`incomplete` kèm số đơn vị) và dấu câu kết (`incomplete`) → **đồng bộ 100% với 2 executor còn lại** (`test_track_a_live_execution_separates_p06_length_from_ordinal` PASS).
- **Trạng thái Gemini Free Tier LIVE Readiness:** **`BLOCKED_NEEDS_OWNER_ACTION`** (chưa có API key trong Windows Vault tại worktree cô lập, chưa có xác nhận project/billing/quota 24h của Owner). **Không suy ra Gemini LIVE ready từ MOCK PASS.** Khi Owner duyệt và cấu hình hồ sơ trong UI, tuyến **GPT Manual (P01–P05) + Gemini Free Tier (P06–P10)** là tuyến ưu tiên cho sản xuất chính 30 phút (7/7 chương).
