# AI Story Factory — Báo Cáo Kiến Trúc & Hợp Đồng (`ARCHITECT_REPORT`)

- **Agent:** Agent C — Architect
- **Ngày báo cáo:** 2026-12-13
- **Trạng thái:** Hoàn tất giai đoạn chuẩn hóa Contract, Phạm vi V1.1, Quyền sở hữu Module, Kế hoạch Tích hợp và Bộ Kiểm thử Hợp đồng. Sẵn sàng cho Agent A & Agent B tiếp tục phát triển song song không bị chặn.

---

## 1. Kết quả kiểm kê Git Branch, Commit & Worktree

- **Repository:** `https://github.com/June-wap/Audio-mBasic`
- **Các nhánh hiện hữu:**
  - `main` (`7460c03`): Phase 1 Core (queue, worker, backup, UI nền)
  - `feature/phase-2-ai-gateway` (`e41e8a0`): Phase 2 AI Gateway (đã duyệt offline, chưa merge)
  - `feature/phase-3-story-engine` (`2b300f8`): Phase 3 Story Engine MOCK (chưa merge)
  - `feature/phase-4-quality-engine` (`b3a0b6e`, **HEAD hiện tại**): Phase 4 Quality Engine MOCK (Agent A)
  - Nhánh Phase 5 Audio Engine (Agent B): chưa thấy trên `origin`; khuyến nghị tách `feature/phase-5-audio-engine` từ `b3a0b6e` trên worktree riêng.
- **Worktree hiện tại:** Chỉ có 1 worktree tại `D:/Tool Tạo Audio` (`b3a0b6e [feature/phase-4-quality-engine]`). Đã quy hoạch mô hình 3 worktree độc lập trong `docs/MODULE_OWNERSHIP.md` kèm cảnh báo tách `ASF_DATA` khi chạy test/worker song song.

---

## 2. Hoàn thành 13 Nhiệm vụ Ưu tiên & Tài liệu Đầu ra

| # | Nhiệm vụ | Trạng thái | Tài liệu / Mã nguồn tương ứng |
|---|---|---|---|
| 1 | Kiểm tra tất cả branch và commit hiện tại | Hoàn tất | `docs/MODULE_OWNERSHIP.md` §1.1 |
| 2 | Kiểm tra Git Worktree và quyền sở hữu module | Hoàn tất | `docs/MODULE_OWNERSHIP.md` §1.2–§3 |
| 3 | Chuẩn hóa phạm vi audio-only V1.1 | Hoàn tất | `docs/SCOPE_V1_1.md` |
| 4 | Đánh dấu Phase 6 là `REMOVED_FROM_SCOPE` | Hoàn tất | `docs/SCOPE_V1_1.md` §2–§3 |
| 5 | Thiết kế API Contract giữa Story, Quality và Audio | Hoàn tất | `docs/API_CONTRACT.md` §1, §4 |
| 6 | Thống nhất script version và checksum | Hoàn tất | `docs/API_CONTRACT.md` §2 |
| 7 | Thiết kế Approval Gate (2 tầng) | Hoàn tất | `docs/API_CONTRACT.md` §3 |
| 8 | Thống nhất Audio Manifest (`1.1`) | Hoàn tất | `docs/API_CONTRACT.md` §5 |
| 9 | Thống nhất trạng thái Production Job | Hoàn tất | `docs/API_CONTRACT.md` §6 |
| 10 | Thiết kế database migration `006_audio.py` (chưa áp dụng) | Hoàn tất | `docs/API_CONTRACT.md` §7 |
| 11 | Chuẩn bị Integration Plan (10 bước) | Hoàn tất | `docs/INTEGRATION_PLAN.md` |
| 12 | Phân định quyền sở hữu mã nguồn & vùng đóng băng | Hoàn tất | `docs/MODULE_OWNERSHIP.md` §2–§3 |
| 13 | Chuẩn bị bộ kiểm thử contract | Hoàn tất | `tests/contract/test_story_quality_audio_contract.py` |

---

## 3. Xác minh Tuân thủ Giới hạn Phát triển Song Song

- **Không sửa** `backend/app/story/` (Agent A) và không tạo/sửa `backend/app/audio/` (Agent B).
- **Không sửa** `backend/app/api.py`, `db.py`, `queue.py`, `worker.py`, `backend/app/ai/*`, hay các migration `001..005`.
- **Không sửa** các tài liệu tiến độ tổng hợp (`docs/PROJECT_STATUS.md`, `docs/TASKS.md`, `docs/DECISIONS.md`, `docs/CHANGELOG.md`, `docs/HANDOFF.md`) và không sửa 3 tài liệu gốc.
- **Không merge, không force push.**

---

## 4. Kết quả Kiểm thử

1. **Toàn bộ bộ kiểm thử (`pytest -q` trong một lượt chạy):** **`100 passed, 1 warning`** (`142.09s`), gồm `76` regression tests + `24` contract tests (cảnh báo `StarletteDeprecationWarning` đã ghi nhận từ Phase 1–2).
2. **Frontend build (`npm run build`):** Đạt (`tsc --noEmit && vite build`, `3.72s`).
3. **Bảo mật:** `0` mẫu secret/API key trong 6 file Architect; kiểm thử chống path traversal cho cả `chunks[*].path` và `files[*]`, chống leo thang `MOCK → LIVE`, và kiểm tra pre-publish binding.
4. **Chi tiết 24 Contract Tests (`tests/contract/test_story_quality_audio_contract.py`):**
   - **Runtime Contract (`test_runtime_*`):** Luồng live `Story → Quality → Approval Gate Tier 1 → MOCK→LIVE rejection → Audio Entry Gate Tier 2 (enqueue & pre-publish) → Chapter Edit Invalidation` (`409` standard error envelope).
   - **Spec Contract (`test_spec_*`):** Xác thực schema `AudioManifestV11` (valid, reject subtitle overflow, reject absolute chunk path, reject manifest `files` traversal, reject `simulation`/`mode` mismatch), 16 trạng thái `Unified Production Status Machine`, DDL đề xuất `006_audio` trên SQLite in-memory với `PRAGMA foreign_keys=ON`, và bất biến `Phase 6 = REMOVED_FROM_SCOPE`.

---

## 5. Khuyến nghị cho Bước Tiếp Theo

- **Agent A (Phase 4):** Tiếp tục hoàn thiện/review trên `feature/phase-4-quality-engine`; giữ ổn định `quality.gate()`, `stories.approved_script_id`, `script_version`, và 3 artifact xuất bất biến theo `docs/API_CONTRACT.md` §2–§3.
- **Agent B (Phase 5):** Triển khai `backend/app/audio/` bám sát `docs/API_CONTRACT.md` §3.2, §4.2, §5, §6 và đề xuất schema `006_audio` (§7); không tự sửa `backend/app/api.py`, `worker.py` hay `migrations/versions/001..005` trong giai đoạn song song.
- **Agent C (Giai đoạn Integration):** Sẵn sàng kích hoạt quy trình 10 bước trong `docs/INTEGRATION_PLAN.md` ngay khi Agent A và Agent B bàn giao.
