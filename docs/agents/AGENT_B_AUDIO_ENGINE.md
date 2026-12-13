# Giao Việc — Agent B: Phase 5 Audio Engine (`feature/phase-5-audio-engine`)

## 1. Thông tin Baseline & Môi trường
- **Contract Baseline SHA:** `5cdc5d60b58bb824773518361401fd013a0dd566` (`origin/feature/core-integration`)
- **Branch:** `feature/phase-5-audio-engine` (hiện đang ở `62a5cd2`, đã push lên `origin/feature/phase-5-audio-engine` — giữ nguyên không reset; đối chiếu và đồng bộ với `origin/feature/core-integration` khi kiểm tra tương thích Contract V1.1)
- **Worktree thực tế:** `D:/Tool Tao Audio-phase5-audio` *(đã tồn tại sẵn, được bảo toàn nguyên vẹn)*
- **Môi trường cách ly khuyến nghị:**
  - `ASF_DATA`: `D:/ASF-Worktrees/runtime/agent-b/data` (DB, workspace, audio cache riêng; **không dùng chung `D:/Tool Tạo Audio/data`**)
  - `ASF_PORT`: `8002` (bind `127.0.0.1:8002`)
  - Outputs / Logs: `D:/ASF-Worktrees/runtime/agent-b/outputs`, `D:/ASF-Worktrees/runtime/agent-b/logs`
  - **Cấm:** Không sao chép API key hoặc production DB sang môi trường test; Phase 6 Video Render là **`REMOVED_FROM_SCOPE`** (chỉ dùng FFmpeg/FFprobe cho audio).

---

## 2. Phạm vi & Quyền sở hữu Module
**Sở hữu độc quyền (Exclusive Write):**
- `backend/app/audio/` (TTS providers + Mock TTS, P12 normalizer, chunker, cache, FFmpeg/FFprobe audio mixer, SRT/ASS subtitle alignment, audio manifest & storage, FastAPI `APIRouter`)
- `tests/test_audio.py` (và `tests/audio/` nếu cần)
- `frontend/src/Audio.tsx`, `frontend/src/audio.css` *(nếu triển khai UI Audio; không tự sửa `frontend/src/main.tsx` trong lúc song song — Agent C sẽ gắn route lúc tích hợp)*

**Cấm sửa (thuộc Agent khác / Core Frozen):**
- `backend/app/story/`, `backend/app/ai/` (Agent A)
- `backend/app/api.py`, `db.py`, `queue.py`, `worker.py`, `tests/conftest.py` (Agent C sẽ đăng ký router & worker hook ở bước tích hợp)
- **Không tự tạo hoặc sửa migration `001..005`**; chỉ Agent C cấp số migration `006_audio.py` sau khi thống nhất schema theo `docs/API_CONTRACT.md` §7.

---

## 3. Ràng buộc Contract V1.1 bắt buộc (`docs/API_CONTRACT.md`)
1. **Approval Gate Tầng 2 — 3 điểm kiểm tra (§3.2):**
   - Kiểm tra bắt buộc tại: **(i) Enqueue (`POST /api/v1/stories/{sid}/audio`)**, **(ii) Worker Claim**, và **(iii) Pre-Publish Commit** trong `BEGIN IMMEDIATE`.
   - **Cấm leo thang MOCK → LIVE:** Nếu kịch bản đã duyệt có `mode == "MOCK"` hoặc `simulation == true` thì từ chối `mode == "LIVE"` bằng `409 Conflict` (`code = "mode_mismatch"`).
   - **Chống race condition khi script đổi giữa lúc TTS đang chạy:** Nếu tại claim/pre-publish thấy `stories.approved_script_id` thay đổi, `stale_from IS NOT NULL`, hoặc SHA-256 lệch → tuyệt đối không công bố audio cũ là sản phẩm hợp lệ (`COMPLETED`); giữ audit trail và đánh dấu stale.
2. **Audio Manifest V1.1 (§5):**
   - Khớp 100% schema `AudioManifestV11`: `schema_version == "1.1"`, `script_binding`, `voice_profile` snapshot bất biến, `normalization` (P12), `chunks` liên tục không gối đè, `audio` có `ffprobe_verified`, `subtitles.max_end_ms <= audio.duration_ms` & `within_duration == true`.
   - `cache_key` tính đủ `(text_sha256, provider, voice_id, settings_sha256)` với `settings_sha256` bao gồm đầy đủ tham số ảnh hưởng kết quả TTS.
   - **Chống path traversal:** `chunks[*].path` chỉ là đường dẫn tương đối trong `DATA`; `files[*]` chỉ là tên file đơn (không `/`, `\`, `..`).
3. **SQLite Lock & Subprocess Safety (§1.4):**
   - Không giữ `BEGIN IMMEDIATE` khi gọi TTS HTTP hoặc chạy `ffmpeg`/`ffprobe`.
   - Mọi subprocess `ffmpeg`/`ffprobe` chạy `shell=False` với danh sách tham số an toàn.
4. **Nhãn MOCK:** Chế độ Mock TTS bắt buộc trả `simulation: true`, `mode: "MOCK"`, `cost_microusd: 0`.

---

## 4. Yêu cầu Kiểm thử & Điều kiện Nghiệm thu (Acceptance Criteria)
- [ ] `pytest tests/test_audio.py tests/contract/test_story_quality_audio_contract.py` đạt 100% ở chế độ offline/MOCK.
- [ ] Kiểm thử đầy đủ: chặn tạo audio khi chưa approve (`409`), chặn MOCK→LIVE (`409`), cache hit theo `cache_key`, resume chunk lỗi, invalidation khi sửa chương giữa lúc TTS chạy, `ffprobe` xác nhận MP3, phụ đề SRT/ASS không vượt thời lượng, chống path traversal.
- [ ] Không có dependency video render (Phase 6 `REMOVED_FROM_SCOPE`).
- [ ] Ghi báo cáo đối chiếu Contract & danh sách dependency mới (nếu có) vào `docs/agents/AGENT_B_REPORT.md` và không tự merge vào `main`.
