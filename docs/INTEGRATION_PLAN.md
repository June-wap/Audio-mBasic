## 14/12/2026 · V1.2 Hybrid và Antigravity

Master Execution Plan V1.2. Wave 3B phân tích baseline. Wave 3C–3D triển khai và kiểm thử offline, tích hợp Q0–Q6, chạy regression và CI. Wave 3E–3F chờ xác minh quyền, quota và nghiệm thu mẫu thật theo GENRE_RULE_BENCHMARK_REPORT.md. Wave 4 chỉ mở sau QC và Owner duyệt. Wave 5 cần cài mới, khôi phục, QA độc lập và Windows CI chính xác trên HEAD. Không thay đổi lịch sử V1.1 bên dưới.

# AI Story Factory — Kế Hoạch Tích Hợp V1.1 (`INTEGRATION_PLAN`)

- **Phạm vi tích hợp:** Audio-Only V1.1 (Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5). **Phase 6 là `REMOVED_FROM_SCOPE`.**
- **Người điều phối:** Agent C — Architect
- **Điều kiện kích hoạt:** Chỉ bắt đầu merge/tích hợp sau khi Agent A (Phase 4) và Agent B (Phase 5) bàn giao đầy đủ báo cáo, test pass cục bộ và Project Owner phê duyệt. **Tuyệt đối không tự ý merge hoặc force push.**

---

## 1. Cấu trúc nhánh & Thứ tự hợp nhất (Merge Topology)

Hiện tại chuỗi nhánh phụ thuộc tuyến tính:
```
main (7460c03)
  └── feature/phase-2-ai-gateway (e41e8a0)         [PR 2: docs/pr/PHASE_2.md]
        └── feature/phase-3-story-engine (2b300f8) [PR 3: docs/pr/PHASE_3.md]
              └── feature/phase-4-quality-engine (b3a0b6e)  [Agent A]
                    └── feature/phase-5-audio-engine        [Agent B]
```

**Thứ tự tích hợp đề xuất:**
1. Project Owner duyệt và merge PR 2 (`feature/phase-2-ai-gateway` → `main`).
2. Project Owner duyệt và merge PR 3 (`feature/phase-3-story-engine` → `main`).
3. Review và chốt nhánh Agent A (`feature/phase-4-quality-engine`).
4. Tạo nhánh tích hợp `integration/v1-1-audio-pipeline` từ HEAD đã chốt của Agent A.
5. Đưa module `backend/app/audio/`, `frontend/src/Audio.tsx`, `tests/test_audio.py` của Agent B vào nhánh tích hợp.
6. Hợp nhất migration, routes, worker loop, UI shell và chạy toàn bộ bộ kiểm thử trước khi mở PR cho Project Owner.

---

## 2. Quy trình Tích hợp 10 Bước (Integration Checklist)

### Bước 1 — Review Diff (Agent A & Agent B)
- [ ] Kiểm tra `git diff --stat` của Agent A: chỉ nằm trong vùng sở hữu Story/Quality (`backend/app/story/`, `004/005`, `Stories.tsx`, `Quality.tsx`, `test_story.py`, `test_quality.py`).
- [ ] Kiểm tra `git diff --stat` của Agent B: chỉ nằm trong vùng sở hữu Audio (`backend/app/audio/`, `Audio.tsx`, `test_audio.py`).
- [ ] Xác nhận không có sửa đổi ngoài phạm vi trên `MASTER_REQUIREMENTS.md`, `SYSTEM_ARCHITECTURE.md`, `MASTER_PROMPT_LIBRARY.md`, hoặc `backend/app/ai/`.
- [ ] Xác nhận không còn code hoặc dependency video render (Phase 6 `REMOVED_FROM_SCOPE`).

### Bước 2 — Kiểm tra Dependency (`pyproject.toml`, `uv.lock`, `frontend/package.json`)
- [ ] Kiểm tra mọi package Python/Node mới do Agent B đề xuất: chỉ chấp nhận thư viện chạy cục bộ, có license rõ ràng, không gửi telemetry/dữ liệu ra ngoài.
- [ ] Xác nhận `ffmpeg` và `ffprobe` khả dụng cục bộ trên Windows cho xử lý audio (không yêu cầu H264 GPU).
- [ ] Chạy `uv lock --check` (hoặc lock lại có kiểm soát) và `npm ci` / `npm run build`.

### Bước 3 — Hợp nhất Database Migration (`001 → 005 → 006`)
- [ ] Backup DB hiện tại bằng SQLite Backup API (`BACKUP.bat` hoặc `manage.py`) trước mọi thử nghiệm nâng cấp.
- [ ] Tạo `backend/migrations/versions/006_audio.py` (`down_revision = "005"`) theo đúng thiết kế trong `docs/API_CONTRACT.md` §7.
- [ ] Kiểm tra upgrade sạch từ DB rỗng (`001 → 006`) và upgrade từ DB có dữ liệu thật/mẫu tại `005 → 006`.
- [ ] Cập nhật `tests/conftest.py` bổ sung `audio_exports`, `audio_chunks`, `audio_runs`, `voice_profiles` vào danh sách dọn bảng giữa các test.

### Bước 4 — Đăng ký API Routes (`backend/app/api.py`)
- [ ] Mount `audio_router` vào `app` dưới prefix `/api/v1`:
  `app.include_router(audio_router, prefix=prefix)`
- [ ] Xác nhận middleware `guard` (Host `127.0.0.1`, Origin, cookie `asf`, `X-CSRF`, `Cache-Control: no-store`, CSP) bao phủ toàn bộ route `/api/v1/voices*`, `/api/v1/stories/{sid}/audio`, `/api/v1/audio/*`.
- [ ] Xác nhận `Fault` và `queue.Conflict` trả đúng chuẩn Error Envelope `{code, message, retryable, correlation_id}`.

### Bước 5 — Tích hợp Queue & Worker (`backend/app/queue.py`, `backend/app/worker.py`)
- [ ] Tích hợp vòng xử lý Audio vào `worker.tick()` với cùng nguyên tắc `LEASE`, `heartbeat`, `fencing_token` và transaction ngắn `BEGIN IMMEDIATE` (không giữ khóa SQLite khi đang gọi TTS hoặc chạy subprocess `ffmpeg`/`ffprobe`).
- [ ] Thứ tự ưu tiên trong `worker.tick()`:
  1. `queue.claim(WORKER)` (Story steps)
  2. `quality.resume()` (Quality CHECK/REWRITE steps)
  3. `audio.resume(WORKER)` (Audio NORMALIZING/SYNTHESIZING/MERGING/ALIGNING steps)
- [ ] Kiểm tra phục hồi sau khi tắt worker giữa lúc đang tạo chunk TTS: chunk đã hoàn tất được giữ nguyên (hoặc cache hit), chunk đang dở được claim lại khi hết lease.

### Bước 6 — Tích hợp End-to-End `Story → Quality → Approval Gate → Audio`
- [ ] Kiểm tra luồng chuẩn:
  1. `POST /api/v1/story-batches` → chạy worker hoàn tất `EXPORT` (`v1`).
  2. `POST /api/v1/stories/{sid}/audio` trước khi approve → **bị chặn `409 approval_gate`**.
  3. `POST /api/v1/stories/{sid}/quality` → đạt `READY` (điểm ≥ 85, 0 critical/high, `state_valid=true`, dedup distinct).
  4. `POST /api/v1/stories/{sid}/approve` → gắn `approved_script_id`.
  5. `POST /api/v1/stories/{sid}/audio` (MOCK TTS) → tạo `audio_run`, chạy worker sinh `normalized_script.json`, chunks, `master.mp3`, `subtitles.srt`, `subtitles.ass`, `audio_manifest.json`.
  6. Sửa 1 chương qua `PUT /api/v1/chapters/{cid}` → `script_version` lên `v2`, `approved_script_id = NULL`, `GET /api/v1/stories/{sid}/audio` báo `audio_stale: true` và chặn tạo audio cho `v2` cho đến khi kiểm duyệt + duyệt lại.
- [ ] Gắn giao diện `Audio.tsx` vào `frontend/src/main.tsx` kèm nhãn `MOCK` rõ ràng.

### Bước 7 — Chạy Bộ Kiểm Thử Hồi Quy (Regression Tests)
- [ ] `pytest tests/test_core.py tests/test_gateway.py tests/test_story.py tests/test_quality.py tests/test_restore.py` — 100% pass, không giảm độ phủ.

### Bước 8 — Chạy Bộ Kiểm Thử Contract & Integration
- [ ] `pytest tests/contract/ tests/test_audio.py` — 100% pass.
- [ ] `npm run build` trong `frontend/` — build TypeScript + Vite sạch lỗi.
- [ ] `pytest tests/test_browser.py` (Playwright) — xác minh luồng UI end-to-end (Story → Quality → Approve → Audio MOCK).

### Bước 9 — Kiểm tra Bảo mật (Security Gate)
- [ ] Kiểm tra không có API key/credential trong Git, SQLite, `audio_manifest.json`, logs, hoặc bundle frontend.
- [ ] Kiểm tra chống path traversal trên `/api/v1/audio/{id}/export/{file}` (mọi đường dẫn phải `is_relative_to(DATA)`).
- [ ] Kiểm tra subprocess `ffmpeg`/`ffprobe` luôn chạy với `shell=False` và tham số mảng.
- [ ] Kiểm tra kiểm soát Host/Origin/CSRF/Session trên mọi endpoint Audio mới.
- [ ] Kiểm tra nhãn `MOCK` hiển thị rõ trên API response, manifest và giao diện.

### Bước 10 — Báo cáo Project Owner & Bàn giao
- [ ] Tổng hợp kết quả test (pytest, `npm run build`, Playwright, restore DB, security audit) vào `docs/TEST_REPORT.md`, `docs/PROJECT_STATUS.md`, `docs/CHANGELOG.md`, `docs/HANDOFF.md` (chỉ thực hiện ở bước Integration sau khi hoàn tất hợp nhất).
- [ ] Bàn giao nhánh tích hợp cho Project Owner duyệt trước khi merge vào `main`.
