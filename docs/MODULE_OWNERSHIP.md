# AI Story Factory — Phân định Quyền Sở Hữu Module & Git Worktree (`MODULE_OWNERSHIP`)

- **Ngày cập nhật:** 2026-12-13
- **Vai trò chịu trách nhiệm:** Agent C — Architect
- **Mục tiêu:** Đảm bảo Agent A (Phase 4), Agent B (Phase 5) và Agent C (Architect/Integration) phát triển song song **không xung đột file**, **không phá schema dùng chung**, và có ranh giới tích hợp rõ ràng.

---

## 1. Hiện trạng Git Branch & Worktree (Kiểm kê ngày 2026-12-13)

### 1.1. Danh sách Branch & Commit
| Branch | Commit HEAD | Quan hệ nhánh | Trạng thái |
|---|---|---|---|
| `main` | `7460c03` | Gốc Phase 1 | Ổn định |
| `feature/phase-2-ai-gateway` | `e41e8a0` | Từ `main` (`7460c03` → `797eba1` → `e41e8a0`) | Đã duyệt offline, chưa merge (PR draft: `docs/pr/PHASE_2.md`) |
| `feature/phase-3-story-engine` | `2b300f8` | Từ `feature/phase-2-ai-gateway` (`e41e8a0`) | Đã review offline, chưa merge (PR draft: `docs/pr/PHASE_3.md`) |
| `feature/phase-4-quality-engine` | `b3a0b6e` | Từ `feature/phase-3-story-engine` (`2b300f8`) | **HEAD hiện tại** — Agent A đang phụ trách |
| `feature/phase-5-audio-engine` *(dự kiến)* | *(chưa push lên origin)* | Khuyến nghị tách từ `b3a0b6e` | Agent B phụ trách |

### 1.2. Hiện trạng Git Worktree
Kết quả `git worktree list`:
- `D:/Tool Tạo Audio` → `b3a0b6e [feature/phase-4-quality-engine]` (chỉ có 1 worktree chính đang hoạt động).

### 1.3. Quy hoạch Worktree chuẩn cho phát triển song song
Mỗi Agent hoạt động trên một Git Worktree độc lập, có `ASF_DATA`, database, output, log và port riêng (không sao chép API Key hay production DB sang môi trường test):

| Agent | Vai trò | Nhánh làm việc | Thư mục Worktree | Port | `ASF_DATA` riêng |
|---|---|---|---|---|---|
| **Agent C** | Architect & Integration | `feature/core-integration` | `D:/Tool Tạo Audio` | `8000` | `D:/Tool Tạo Audio/data` |
| **Agent A** | Story & Quality LIVE | `feature/story-quality-live` | `D:/ASF-Worktrees/agent-a-story` | `8001` | `D:/ASF-Worktrees/agent-a-story/.runtime/data` |
| **Agent B** | Phase 5 Audio Engine | `feature/phase-5-audio-engine` | `D:/ASF-Worktrees/agent-b-audio` | `8002` | `D:/ASF-Worktrees/agent-b-audio/.runtime/data` |
| **Agent D** | Automation & QA | `feature/automation-qa` | `D:/ASF-Worktrees/agent-d-automation` | `8003` | `D:/ASF-Worktrees/agent-d-automation/.runtime/data` |

> **Cảnh báo kỹ thuật:** Không chạy nhiều tiến trình `pytest` hoặc `worker.py` trỏ cùng một `ASF_DATA` cùng lúc. Mỗi worktree bắt buộc dùng `ASF_DATA` và port riêng.

---

## 2. Bản đồ Quyền Sở Hữu Mã Nguồn (Code Ownership Matrix)

### 2.1. Agent A — Story Engine, Quality Engine & AI Gateway LIVE (`feature/story-quality-live`)
**Sở hữu độc quyền (Exclusive Write):**
- `backend/app/ai/` (tích hợp LIVE an toàn theo ngân sách & vault)
- `backend/app/story/` (toàn bộ module Story & Quality)
- `frontend/src/Stories.tsx`, `frontend/src/Quality.tsx`, `frontend/src/stories.css`
- `tests/test_story.py`, `tests/test_quality.py`, `tests/test_gateway.py`

**Bất biến:** Migration `004_story.py` và `005_quality.py` đã áp dụng phải được giữ nguyên bất biến; không tự tạo migration mới nếu chưa thống nhất với Agent C.
**Không được sửa trong giai đoạn song song:** `backend/app/audio/`, `backend/app/api.py`, `db.py`, `queue.py`, `worker.py`, `docs/API_CONTRACT.md`, `docs/MODULE_OWNERSHIP.md`, `docs/INTEGRATION_PLAN.md`, `docs/SCOPE_V1_1.md`.

### 2.2. Agent B — Audio Engine (Phase 5)
**Sở hữu độc quyền (Exclusive Write):**
- `backend/app/audio/` *(thư mục mới do Agent B tạo)*:
  - `api.py` (FastAPI `APIRouter` cho Audio endpoints — **không tự đăng ký vào `backend/app/api.py` trong lúc song song**; Agent C sẽ mount khi tích hợp hoặc theo thống nhất)
  - `schemas.py` (Pydantic models bám sát `docs/API_CONTRACT.md`)
  - `normalizer.py` (P12 Audio Edit & mapping văn bản gốc)
  - `chunker.py` (ngắt đoạn theo ranh giới câu & giới hạn provider)
  - `tts.py` / `providers.py` (Mock TTS + Adapter TTS được phép, cache theo hash)
  - `mixer.py` / `ffmpeg.py` (chuẩn hóa PCM, ghép chunk, xuất MP3/WAV, kiểm tra `ffprobe`)
  - `subtitles.py` (sinh SRT/ASS từ alignment thực tế)
  - `storage.py` / `pipeline.py` (lưu `audio_manifest.json`, kiểm tra Approval Gate)
- `frontend/src/Audio.tsx` và `frontend/src/audio.css` *(file mới, không tự sửa `main.tsx` cho đến bước tích hợp)*
- `tests/test_audio.py` *(và thư mục `tests/audio/` nếu cần)*
- Bản nháp migration đề xuất: `docs/agents/AUDIO_MIGRATION_PROPOSAL.md` hoặc file migration độc lập chờ Agent C hợp nhất vào `backend/migrations/versions/006_audio.py`.

**Không được sửa trong giai đoạn song song:** `backend/app/story/`, `backend/app/ai/`, `backend/app/queue.py`, `backend/app/worker.py`, `backend/app/api.py`, `backend/app/db.py`, `backend/migrations/versions/001..005`.

### 2.3. Agent D — Automation & QA (`feature/automation-qa`)
**Sở hữu độc quyền (Exclusive Write):**
- Automation module (scheduling / orchestration tests & helpers theo phạm vi audio-only V1.1)
- Integration tests (`tests/integration/`)
- E2E tests (`tests/e2e/` và mở rộng kịch bản Playwright audio-only)
- Benchmark fixtures (`tests/fixtures/` hoặc `tests/benchmarks/`)

**Không được sửa trong giai đoạn song song:** `backend/app/story/`, `backend/app/audio/`, `backend/app/ai/`, `backend/app/api.py`, `db.py`, `queue.py`, `worker.py`, `backend/migrations/versions/*`.

### 2.4. Agent C — Architect, Contract & Integration (`feature/core-integration`)
**Sở hữu độc quyền (Exclusive Write):**
- `docs/SCOPE_V1_1.md`
- `docs/MODULE_OWNERSHIP.md`
- `docs/API_CONTRACT.md`
- `docs/INTEGRATION_PLAN.md`
- `docs/agents/ARCHITECT_REPORT.md`, `docs/agents/AGENT_*.md`
- `tests/contract/` (bộ kiểm thử hợp đồng liên module)

**Sở hữu tích hợp (Chỉ sửa ở Giai đoạn Integration sau khi A, B & D bàn giao):**
- Shared Core: `backend/app/api.py`, `db.py`, `queue.py`, `worker.py`
- Database migrations: chỉ Agent C cấp số migration mới (`006_audio.py`, ...) sau khi thống nhất schema; giữ bất biến `001..005`
- Contract versioning & tích hợp các branch
- `frontend/src/main.tsx`, `pyproject.toml`, `uv.lock`, `tests/conftest.py`

---

## 3. Vùng Đóng Băng Trong Giai Đoạn Song Song (Shared Frozen Zones)

Các file sau **bị khóa sửa đổi đồng thời** trong khi Agent A và Agent B đang chạy song song. Mọi thay đổi cần thiết phải ghi yêu cầu trong báo cáo agent và chuyển cho Agent C xử lý ở bước tích hợp:

| Nhóm file | Đường dẫn | Lý do khóa |
|---|---|---|
| Core Runtime | `backend/app/api.py`, `db.py`, `queue.py`, `worker.py`, `mock.py` | Điểm chạm chung của cả Story, Quality và Audio |
| AI Gateway | `backend/app/ai/*` | Đã duyệt offline tại Phase 2 (`e41e8a0`) |
| Schema & Migrations | `backend/migrations/versions/001..005*.py`, `alembic.ini` | Tránh phân nhánh revision Alembic |
| Tiến độ tổng hợp | `docs/PROJECT_STATUS.md`, `docs/TASKS.md`, `docs/DECISIONS.md`, `docs/CHANGELOG.md`, `docs/HANDOFF.md`, `docs/TEST_REPORT.md` | Tránh xung đột merge tài liệu quản trị |
| Tài liệu nguồn gốc | `MASTER_REQUIREMENTS.md`, `SYSTEM_ARCHITECTURE.md`, `MASTER_PROMPT_LIBRARY.md` (root & `docs/`) | Quy tắc bất biến trong `AGENTS.md` |
| Frontend Shell | `frontend/src/main.tsx`, `frontend/package.json` | Điểm ghép route & dependency |
| Test Harness | `tests/conftest.py`, `tests/test_core.py`, `tests/test_gateway.py`, `tests/test_browser.py` | Giữ ổn định regression baseline |

---

## 4. Quy tắc Giao tiếp & Bàn giao Giữa Các Agent

1. **Contract-first:** Mọi API, schema JSON, checksum và state transition giữa Story/Quality (Agent A) và Audio (Agent B) tuân thủ `docs/API_CONTRACT.md` là nguồn chân lý duy nhất (Single Source of Truth).
2. **Read-only Cross-boundary:** Agent B chỉ đọc dữ liệu Story/Quality qua hàm/contract đã công bố (`stories`, `chapters`, `artifacts`, `quality_reports`, `quality_runs`) — **tuyệt đối không ghi đè** cột của Story/Quality.
3. **Báo cáo riêng từng Agent:** Mỗi Agent ghi báo cáo trạng thái vào `docs/agents/<AGENT>_REPORT.md` thay vì sửa chung `docs/PROJECT_STATUS.md`.
4. **Cấm tự ý merge / force push:** Mọi thao tác merge nhánh hoặc nâng revision DB phải chờ Project Owner phê duyệt theo `docs/INTEGRATION_PLAN.md`.
