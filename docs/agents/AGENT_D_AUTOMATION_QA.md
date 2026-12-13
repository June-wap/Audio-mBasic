# Giao Việc — Agent D: Automation, Integration & QA (`feature/automation-qa`)

## 1. Thông tin Baseline & Môi trường
- **Contract Baseline SHA:** `5cdc5d60b58bb824773518361401fd013a0dd566` (`origin/feature/core-integration`)
- **Branch:** `feature/automation-qa` (đã tạo mới từ `5cdc5d60b58bb824773518361401fd013a0dd566`)
- **Worktree thực tế:** `D:/ASF-Worktrees/agent-d-automation`
- **Môi trường cách ly đã khởi tạo:**
  - `ASF_DATA`: `D:/ASF-Worktrees/agent-d-automation/.runtime/data`
  - `ASF_PORT`: `8003` (bind `127.0.0.1:8003`)
  - Outputs: `D:/ASF-Worktrees/agent-d-automation/.runtime/outputs`
  - Logs: `D:/ASF-Worktrees/agent-d-automation/.runtime/logs`
  - **Cấm:** Không sao chép API key thật hoặc production DB sang worktree; chỉ chạy offline/MOCK và local benchmark.

---

## 2. Phạm vi & Quyền sở hữu Module
**Sở hữu độc quyền (Exclusive Write):**
- Automation module (lịch chạy / batch orchestration test harness & helper theo phạm vi audio-only V1.1, không trùng job lịch)
- `tests/integration/` (kiểm thử tích hợp end-to-end `Story → Quality → Approval Gate → Audio`)
- `tests/e2e/` (mở rộng kịch bản Playwright UI cho luồng Audio-Only V1.1)
- `tests/benchmarks/` hoặc `tests/fixtures/` (benchmark fixtures cho 5 → 20 audio jobs/24h, fault injection: 401/429/timeout/invalid JSON/out-of-budget/disk-full/worker-kill)

**Cấm sửa (thuộc Agent khác / Core Frozen):**
- `backend/app/story/`, `backend/app/ai/` (Agent A)
- `backend/app/audio/` (Agent B)
- `backend/app/api.py`, `db.py`, `queue.py`, `worker.py`, `backend/migrations/versions/*` (Agent C)
- `docs/API_CONTRACT.md`, `docs/SCOPE_V1_1.md`, `docs/MODULE_OWNERSHIP.md`, `docs/INTEGRATION_PLAN.md` và 3 tài liệu gốc.

---

## 3. Ràng buộc Contract V1.1 bắt buộc (`docs/API_CONTRACT.md` & `docs/SCOPE_V1_1.md`)
1. **Phạm vi Audio-Only V1.1:** Mọi kịch bản Integration/E2E/Benchmark kiểm tra gói xuất audio-only (`full_script.txt`, `full_script.json`, `manifest.json`, `master.mp3`, `subtitles.srt`, `subtitles.ass`, `audio_manifest.json`); **không tạo test hay fixture cho Phase 6 Video MP4 (`REMOVED_FROM_SCOPE`)**.
2. **Phân biệt rõ kiểm thử:** Tách rõ test chạy trên runtime hiện tại (`Story + Quality`) và test integration đầy đủ (`Story + Quality + Audio`, gắn mark `integration_audio` để chạy ngay khi Agent C hợp nhất nhánh tích hợp).
3. **Kịch bản Fault & Recovery bắt buộc:**
   - Tắt worker giữa lúc viết chương / kiểm duyệt / tạo chunk TTS → khôi phục checkpoint không ghi đè thành phẩm.
   - Sửa chương sau khi approve hoặc trong lúc TTS đang chạy → xác nhận `audio_stale: true` và chặn công bố thành phẩm cũ.
   - Giả lập 401, 429, timeout, JSON lỗi, hết ngân sách, đầy đĩa.
   - Chống nhân đôi job lịch khi restart.

---

## 4. Yêu cầu Kiểm thử & Điều kiện Nghiệm thu (Acceptance Criteria)
- [ ] `pytest tests/contract/ tests/integration/` đạt 100% trên môi trường MOCK/offline với `ASF_DATA` riêng.
- [ ] Kịch bản Playwright E2E chạy ổn định trên `127.0.0.1:8003`, xác nhận hiển thị nhãn `MOCK` rõ ràng.
- [ ] Benchmark fixtures tái lập được (deterministic seed), đo được thời gian & dung lượng cho 5 job và cấu hình sẵn cho 20 job/24h.
- [ ] Không gọi API trả phí, không lưu secret trong fixture/log.
- [ ] Ghi báo cáo bàn giao vào `docs/agents/AGENT_D_REPORT.md` và không tự merge vào `main`.
