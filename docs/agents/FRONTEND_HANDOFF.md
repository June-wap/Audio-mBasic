# AI Story Factory V1.1 — Frontend Integration Handoff (`FRONTEND_HANDOFF`)

- **Người bàn giao:** Agent E (Frontend & UI/UX)
- **Người tiếp nhận:** Agent C (Architect & Integration)
- **Branch:** `feature/frontend-v1.1`
- **Baseline:** `a3325f000e470d7cb344f1ec04ac182b0d6b814a` (`integration/audio-only-v1.1`)
- **Commit SHA:** Xem HEAD mới nhất trên `origin/feature/frontend-v1.1`

---

## 1. Dependencies mới

**Không thêm bất kỳ dependency mới nào.** Giữ nguyên 100% `frontend/package.json` và `frontend/package-lock.json` (React 19, TypeScript 5.9, Vite 7, Tailwind CSS 4, Lucide React). Không phụ thuộc CDN.

---

## 2. Cấu trúc mã nguồn bàn giao

- `frontend/index.html`
- `frontend/src/main.tsx`, `frontend/src/App.tsx`
- `frontend/src/types/api.ts`, `frontend/src/services/apiClient.ts`, `frontend/src/utils/format.ts`
- `frontend/src/styles/studio.css`
- `frontend/src/components/{ui,AudioPlayer,AppShell}.tsx`
- `frontend/src/pages/{Dashboard,ProductionStudio,Queue,StoryLibrary,QualityDashboard,AudioStudio,Scheduler,GenreManager,PromptLibrary,Providers,Voices,CostBudget,ExportLibrary,SystemLogs,Settings}Page.tsx`
- `tests/frontend/test_frontend_acceptance.py`
- `docs/agents/{FRONTEND_REPORT,FRONTEND_API_GAPS,FRONTEND_HANDOFF}.md`

> Các file cũ `frontend/src/Audio.tsx`, `Stories.tsx`, `Quality.tsx`, `Providers.tsx`, `style.css`, `stories.css`, `providers.css` được giữ nguyên không xóa để tránh mất mát hoặc xung đột merge bất ngờ; `main.tsx` hiện trỏ hoàn toàn sang kiến trúc mới `App.tsx`. Agent C có thể dọn file legacy sau khi duyệt merge.

---

## 3. API Contract sử dụng & API Gaps

- Bám sát `docs/API_CONTRACT.md` v1.1.0 và mã nguồn thực tế trên `integration/audio-only-v1.1`.
- Danh sách 9 API Gaps (`FE-GAP-001`..`FE-GAP-009`) được mô tả đầy đủ tại `docs/agents/FRONTEND_API_GAPS.md`.
- **Ưu tiên tích hợp cho Agent C:** Mount Automation Router (`FE-GAP-001`) từ Agent D để mở khóa E08 Scheduler; sau đó bổ sung Diagnostics (`FE-GAP-002`) và Backup/Restore HTTP API (`FE-GAP-003`).

---

## 4. Hướng dẫn Build & Kiểm thử

```powershell
# 1. Cài đặt & Build Frontend
cd frontend
npm ci
npm run build

# 2. Chạy kiểm thử hồi quy + chấp nhận Playwright (dùng ASF_DATA riêng)
cd ..
$env:ASF_DATA = "D:/ASF-Worktrees/runtime/agent-e/data/verify"
.\.venv\Scripts\python.exe -m pytest tests/test_browser.py tests/frontend/test_frontend_acceptance.py -v
```

---

## 5. Khả năng Merge Conflict & Lưu ý tích hợp

- **File có thể chạm nhau khi merge:** `frontend/src/main.tsx` và `frontend/index.html` (nếu có chỉnh sửa đồng thời trên nhánh tích hợp). Toàn bộ phần còn lại là file mới trong `frontend/src/{types,services,utils,styles,components,pages}/` và `tests/frontend/`.
- **Không sửa Backend/Migration/CI:** Zero conflict với `backend/`, `alembic/`, `.github/workflows/`.

---

## 6. Giới hạn MOCK/LIVE & Blocker còn lại

- Toàn bộ luồng Story → Quality Gate → Approval → Audio Synthesis → Export đã được kiểm thử **VERIFIED_OFFLINE (MOCK)** qua Backend thật và FFmpeg thật.
- Chế độ LIVE (OpenAI / Gemini / TTS trả phí) đã có lớp xác nhận chi phí, chặn hủy modal không gửi request và xử lý `mode_mismatch` từ Backend, nhưng **chưa nghiệm thu với API key thật** (`PENDING_LIVE_VALIDATION`).
- E08 Scheduler ở trạng thái `BLOCKED_BY_API` cho đến khi Agent C/D mount Automation Router.
