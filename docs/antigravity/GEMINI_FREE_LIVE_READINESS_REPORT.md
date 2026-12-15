# GEMINI FREE LIVE READINESS REPORT (Tasks D, E, F & G)

- **Trạng thái tổng thể:** **`BLOCKED` (`BLOCKED_NEEDS_OWNER_ACTION`)**
- **Chính sách:** Không đưa API key vào chat/log/Git; không gọi paid API; không tự bật billing; không coi MOCK PASS là quyền chạy Gemini LIVE; không suy ra Gemini tốt hơn Local khi chưa chạy LIVE.

---

## 1. Kết quả kiểm tra hồ sơ Gemini Free Tier (Task D · Read-Only)

| Hạng mục kiểm tra | Trạng thái | Bằng chứng thực tế (không lộ secret) |
|---|---|---|
| Hồ sơ trong worktree Antigravity | **`BLOCKED`** | `D:/ASF-Antigravity-Worktrees/wave-semantic-verification/data/database/gemini-profile.json` không tồn tại. |
| Hồ sơ cũ trong worktree Codex (`data/database/gemini-profile.json`) | **`PARTIAL` (Đã dùng cho lượt `bb63dde`)** | `project=gen-lang-client-0176379389`, `model=gemini-3.1-flash-lite`, `evidence=AI_STUDIO`, `free_confirmed=true`, `owner_approved=true`, `billing_disabled=true`, `rpm=15`, `tpm=250000`, `rpd=500`, `request_cap=26`, `has_credential_ref=true`, còn hạn `~53.052s` tại thời điểm kiểm tra. |
| Quy tắc 1 lượt duyệt = 1 truyện (`local.py:81-83`) | **`BLOCKED`** | Profile ID cũ đã gắn với job `bb63dde` (3/26 request) → cần Owner duyệt hồ sơ mới cho lượt benchmark mới trên SHA tích hợp. |
| Windows Credential Manager / Model discovery / Billing thực tế trên Google Cloud Console | **`BLOCKED_NEEDS_OWNER_ACTION`** | Không thể xác minh từ cục bộ; cần Owner xác nhận trực tiếp trên Google Cloud Console & AI Studio. |
| Data processing consent & Stop conditions | **`BLOCKED_NEEDS_OWNER_ACTION`** | Cần Owner xác nhận lại quyền chia sẻ dữ liệu Free Tier và stop conditions trước khi bấm duyệt trong UI. |

---

## 2. Kiểm tra GPT Manual Import P01–P05 (Task E)
- **Trạng thái:** **`MOCK_VERIFIED`** (`ManualPlan.model_validate(plan).check(30, contract)` **PASS**, 0 LLM calls).
- **Thông số gói kế hoạch:** `docs/benchmarks/hybrid_manual_30m_plan.json` (`d96d6e5a...`), 7 chương, tổng mục tiêu `6.900` đơn vị khoảng trắng, `extension_snapshot_hash = 7965cd24bb95dc2fb15c2979db99f6516761bd7ed9910e13eda715951c8ee427`, đồng bộ Character DNA, POV (*Ngôi thứ ba giới hạn theo Mai*), timeline (hồi 1 Chương 1, hồi 2 cuối Chương 2), reveal schedule.
- **GPT Account API:** Vẫn khóa (`LIVE_INFERENCE_ENABLED = False`) → dùng **GPT Manual Import** cho `P01–P05` và **GPT Manual Review** cho `P09`.

---

## 3. Trạng thái First Gemini LIVE Benchmark (Task F) & Đối chứng (Task G)
- **Task F (`GEMINI_30M_ACCEPTANCE_REPORT.md`):** **`NOT_EXERCISED` / `BLOCKED_NEEDS_OWNER_ACTION`** (chưa được phép chạy LIVE; chưa tạo báo cáo nghiệm thu Gemini LIVE khi chưa chạy).
- **Task G (So sánh Local vs Gemini):** Chưa thể đối chứng 7/7 chương vì Local dừng ở `1/7` (`43c8f5d3...`, `BLOCKED` ở `P08-02`) và Gemini mới có baseline cũ `bb63dde` (`0/7`, dừng `P06-01`, `3/26` request, billing thực `UNKNOWN`).

---

## 4. Danh sách chính xác Owner cần xác nhận để mở khóa Gemini LIVE (Phase C → Phase D)
1. **Phase A (Đã tích hợp cục bộ trên `codex/integration-v12-script-only` @ `67af0007`):** `558/558` backend PASS + `2/2` Playwright V1.2 PASS + `npm run build` PASS. Nếu Owner cho phép push nhánh tích hợp, sẽ xác minh thêm Windows CI đúng SHA tích hợp.
2. **Owner xác nhận trong UI SCRIPT ONLY** (trên SHA tích hợp, profile cũ `b4ae8ca0fd204b3e91d2b6186029b42b` đã gắn lượt `bb63dde` với `3` rows trong `gemini_free_usage` nên không tái sử dụng):
   - Project Google Cloud (`gen-lang-client-0176379389` hoặc project Free Tier khác) đã **tắt Billing** trên Google Cloud Console.
   - API key lưu qua Windows Credential Manager (không đưa vào chat/log/Git) và model Standard Free Tier hợp lệ (`gemini-3.1-flash-lite` qua live discovery).
   - Mức trần RPM / TPM / RPD, remaining quota thực tế và `request_cap` (khuyến nghị `26–32` request cho 1 truyện 30 phút, 7 chương; không paid fallback, không tự fallback Local).
   - Chấp nhận điều khoản dữ liệu Free Tier (`free_confirmed=true`, `owner_approved=true`, `billing_disabled=true`, verification expiry) và bấm **Duyệt quota và tạo một truyện** cho *Biên bản chuông thứ ba* (kết thúc `WAITING_APPROVAL`, không auto-approval, không xuất ZIP chính thức).
