# Giao Việc — Agent A: Story & Quality Engine LIVE (`feature/story-quality-live`)

## 1. Thông tin Baseline & Môi trường
- **Contract Baseline SHA:** `5cdc5d60b58bb824773518361401fd013a0dd566` (`origin/feature/core-integration`)
- **Branch:** `feature/story-quality-live` (hiện đang ở `b3a0b6e` — giữ nguyên không reset; kéo/merge `origin/feature/core-integration` khi sẵn sàng đồng bộ contract)
- **Worktree thực tế:** `C:/Users/GIGABUYTE/.codex/worktrees/story-quality-live/Audio-mBasic` *(đã tồn tại sẵn, được bảo toàn nguyên vẹn)*
- **Môi trường cách ly khuyến nghị:**
  - `ASF_DATA`: `D:/ASF-Worktrees/runtime/agent-a/data` (DB, workspace riêng; **không dùng chung `D:/Tool Tạo Audio/data`**)
  - `ASF_PORT`: `8001` (bind `127.0.0.1:8001`)
  - Outputs / Logs: `D:/ASF-Worktrees/runtime/agent-a/outputs`, `D:/ASF-Worktrees/runtime/agent-a/logs`
  - **Cấm:** Không sao chép API key thật hoặc production DB vào môi trường test; không chạy LIVE API trả phí khi chưa có lệnh tường minh của Project Owner.

---

## 2. Phạm vi & Quyền sở hữu Module
**Sở hữu độc quyền (Exclusive Write):**
- `backend/app/ai/`
- `backend/app/story/`
- `frontend/src/Stories.tsx`, `frontend/src/Quality.tsx`, `frontend/src/stories.css`
- `tests/test_story.py`, `tests/test_quality.py`, `tests/test_gateway.py`

**Cấm sửa (thuộc Agent khác / Core Frozen):**
- `backend/app/audio/` (Agent B), `tests/integration/` & `tests/e2e/` (Agent D)
- `backend/app/api.py`, `db.py`, `queue.py`, `worker.py`, `tests/conftest.py` (Agent C)
- **Migration `004_story.py` và `005_quality.py` giữ bất biến.** Không tự tạo migration mới nếu chưa thống nhất với Agent C.
- Không sửa `docs/API_CONTRACT.md`, `docs/SCOPE_V1_1.md`, `docs/MODULE_OWNERSHIP.md`, `docs/INTEGRATION_PLAN.md` hay 3 tài liệu gốc.

---

## 3. Ràng buộc Contract V1.1 bắt buộc (`docs/API_CONTRACT.md`)
1. **Script Version & Checksum (§2):** Mọi phiên bản `script_version >= 1` xuất đủ 3 artifact bất biến (`full_script.txt`, `full_script.json`, `manifest.json`) với SHA-256 khớp `"\n\n".join(chapters).encode("utf-8")`.
2. **Approval Gate Tầng 1 (§3.1):**
   - Giữ đủ 11 điều kiện kiểm tra trong `quality.gate()` (điểm ≥ 85, 0 critical/high, `state_valid=True`, checksum khớp đĩa, kho truyện không đổi, dedup không `review`/`reject`).
   - Khi mở đường LIVE trong Story/Quality: `report["mode"]` phải khớp `story_mode` (`MOCK` hoặc `LIVE`); `full_script.json` bắt buộc ghi rõ `simulation: bool` và `mode: "MOCK" | "LIVE"`.
   - Tuyệt đối đảm bảo **Approval của bản MOCK không bao giờ mang nhãn `mode: "LIVE"`**.
3. **Invalidation Cascade (§2.3):** Sửa chương qua `PUT /api/v1/chapters/{cid}` luôn tăng `script_version`, cập nhật `stale_from` và xóa `approved_script_id = NULL`.
4. **SQLite Lock Safety (§1.4):** Không giữ giao dịch ghi `BEGIN IMMEDIATE` trong lúc gọi OpenAI/Gemini HTTP.

---

## 4. Yêu cầu Kiểm thử & Điều kiện Nghiệm thu (Acceptance Criteria)
- [ ] Toàn bộ `pytest tests/test_gateway.py tests/test_story.py tests/test_quality.py tests/contract/test_story_quality_audio_contract.py` đạt 100% ở chế độ offline/MOCK (không cần API key).
- [ ] Không phát sinh chi phí hoặc gọi mạng ngoài trong test mặc định.
- [ ] `npm run build` trong `frontend/` sạch lỗi TypeScript & Vite.
- [ ] Kiểm tra bảo mật: không lộ API key trong log, SQLite, manifest hoặc response; dùng Windows Credential Manager đúng namespace.
- [ ] Ghi báo cáo bàn giao vào `docs/agents/AGENT_A_REPORT.md` và không tự merge vào `main`.
