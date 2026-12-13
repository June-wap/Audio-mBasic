# AI Story Factory — Phạm vi chuẩn hóa Audio-Only V1.1 (`SCOPE_V1_1`)

- **Phiên bản đặc tả:** `V1.1-audio-only`
- **Ngày ban hành:** 2026-12-13
- **Vai trò chịu trách nhiệm:** Agent C — Architect
- **Nguyên tắc bảo toàn:** Tài liệu này chuẩn hóa phạm vi triển khai V1.1 trên nền tảng `docs/MASTER_REQUIREMENTS.md` và `docs/SYSTEM_ARCHITECTURE.md` (V1.0). **Không chỉnh sửa** ba tài liệu gốc tại thư mục root và `docs/`.

---

## 1. Tóm tắt thay đổi phạm vi (V1.0 → V1.1)

V1.1 tập trung hoàn toàn vào dây chuyền sản xuất **Truyện Audio tiếng Việt (Audio-Only)** chạy cục bộ trên Windows, tối ưu chất lượng kịch bản, kiểm duyệt, giọng đọc TTS và phụ đề chuẩn thời gian thực:

```
Batch → Job → Story Engine (P01–P08) → Quality Engine (P09–P11 + Dedup) → Approval Gate → Audio Engine (P12 + TTS Chunks + Merge + Alignment + SRT/ASS + MP3) → Export Package
```

Mọi thành phần dựng video (FFmpeg video render, 16:9 / 9:16 video layout, overlay hình ảnh, intro/outro video, GPU H264 encode, asset thư viện video) được loại bỏ khỏi phạm vi V1.1.

---

## 2. Trạng thái các Phase trong V1.1

| Phase | Tên Phase | Trạng thái V1.1 | Sở hữu | Ghi chú phạm vi |
|---|---|---|---|---|
| Phase 0 | Kiểm kê môi trường, repo, tài liệu | `COMPLETED` | Core / PO | Python 3.12, Windows local, SQLite WAL |
| Phase 1 | Core Queue, Worker, Backup, UI nền | `COMPLETED` (`main`) | Core / PO | Persistent queue, lease/fencing, SSE |
| Phase 2 | AI Gateway, Vault, Budget, Accounting | `APPROVED_OFFLINE` (`feature/phase-2-ai-gateway`) | Core / PO | Chờ merge PR 2 vào `main` |
| Phase 3 | Story Engine (FR02–05, FR07, P01–P08) | `IN_REVIEW` (`feature/phase-3-story-engine`) | Agent A | Chờ merge PR 3 |
| Phase 4 | Quality Engine (FR06, P09–P11, Dedup, Gate) | `ACTIVE_PARALLEL` (`feature/phase-4-quality-engine`) | Agent A | Đang hoàn thiện & chờ review |
| Phase 5 | Audio Engine (FR08–09, P12, TTS, SRT/ASS, MP3) | `ACTIVE_PARALLEL` (Audio Engine) | Agent B | Chuẩn hóa theo `docs/API_CONTRACT.md` |
| **Phase 6** | **Video Render Engine (FR10, FFmpeg Video, 16:9/9:16)** | **`REMOVED_FROM_SCOPE`** | **N/A** | **Loại bỏ khỏi V1.1; không phát triển, không cài dependency video render** |
| Phase 7 | Export Package Audio-Only, Schedule, P13 Metadata, Settings | `IN_SCOPE_V1_1` (Audio-only) | Integration | Gói xuất bỏ `MP4`; giữ `TXT, JSON, MP3, SRT, ASS, metadata, manifest` |
| Phase 8 | Tích hợp End-to-End & Benchmark Audio-Only | `IN_SCOPE_V1_1` | Agent C + PO | Benchmark 5 → 20 audio jobs/24h |
| Phase 9 | Đóng gói Windows, Backup/Restore, Hồi quy | `IN_SCOPE_V1_1` | Agent C + PO | Cài sạch Windows 10/11 |

---

## 3. Đánh dấu chính thức `Phase 6: REMOVED_FROM_SCOPE`

- **Mã trạng thái chuẩn:** `REMOVED_FROM_SCOPE`
- **Yêu cầu V1.0 bị loại bỏ:**
  - `FR10` (Video MP4 H264/AAC, 1080p ngang/dọc, overlay, intro/outro video, quản lý asset hình/video nền).
  - Các trường cấu hình video (`outputs: ["16:9", "9:16"]`, `template_id` cho video layout) trên `/api/v1/batches` cũ **chỉ được giữ lại để tương thích ngược với Phase 1 mock probe** (`backend/app/mock.py`) và **không được dùng** trong Story/Quality/Audio pipeline V1.1.
  - Không tạo bảng hoặc migration mới cho video template / video render queue. Bảng `assets` từ `001_core.py` giữ nguyên schema lịch sử (không DROP để tránh phá migration cũ), nhưng không mở rộng cho video trong V1.1.
- **Công cụ media giữ lại cho Phase 5:**
  - `FFmpeg` / `FFprobe` **chỉ sử dụng cho xử lý âm thanh** (chuẩn hóa PCM, ghép chunk, mã hóa MP3/WAV, kiểm tra thời lượng/sample rate/bitrate/channel bằng `ffprobe`). Không yêu cầu kiểm tra H264 GPU encoder trong V1.1.

---

## 4. Ma trận Yêu cầu Chức năng V1.1 (Audio-Only)

| ID | Yêu cầu | Trạng thái V1.1 | Ràng buộc V1.1 |
|---|---|---|---|
| FR01 | Quản lý GPT/Gemini & model theo nhiệm vụ | `IN_SCOPE` | Local loopback, Windows Credential Manager |
| FR02 | Chọn thể loại có trọng số & lịch sử | `IN_SCOPE` | Reproducible seed |
| FR03 | Sinh 3 ý tưởng, xếp hạng | `IN_SCOPE` | Lưu ý tưởng bị loại + lý do |
| FR04 | Story Bible & dàn ý | `IN_SCOPE` | Tách `fixed` và `initial_state` |
| FR05 | Viết tuần tự theo chương | `IN_SCOPE` | Resumable checkpoint, prompt versioning |
| FR06 | Kiểm duyệt toàn truyện, so trùng, sửa có giới hạn | `IN_SCOPE` | Tối đa 2 vòng rewrite, ngưỡng ≥ 85, 0 critical/high |
| FR07 | Duyệt & sửa thủ công | `IN_SCOPE` | Sửa chương tăng `script_version`, xóa duyệt, đánh dấu audio cũ `STALE` |
| FR08 | TTS tiếng Việt & Voice Profile | `IN_SCOPE` | 1 voice profile/truyện, chunking, cache hash, resume chunk lỗi |
| FR09 | Phụ đề SRT / ASS | `IN_SCOPE` | Timestamp từ audio thật (TTS timing/alignment), không vượt duration |
| FR10 | Video Render (MP4 16:9 / 9:16) | `REMOVED_FROM_SCOPE` | Không triển khai ở V1.1 |
| FR11 | Batch & Schedule | `IN_SCOPE` | 5–20 job, pause/resume/retry/cancel, idempotency |
| FR12 | Ngân sách & Accounting | `IN_SCOPE` | Dự trù trước gọi API, hạch toán cả AI + TTS |
| FR13 | Gói xuất thành phẩm | `IN_SCOPE` (Audio-only) | `full_script.txt`, `full_script.json`, `manifest.json`, `master.mp3`, `subtitles.srt`, `subtitles.ass`, `audio_manifest.json`, `metadata.json` |
| FR14 | Quản trị local | `IN_SCOPE` | Dashboard, logs, SQLite backup API, prompt versioning |

---

## 5. Ràng buộc an toàn & vận hành bắt buộc (V1.1)

1. **Local-only:** Chỉ bind `127.0.0.1`, bảo vệ Host/Origin/Session cookie/CSRF.
2. **Mock labeling:** Mọi kết quả từ chế độ `MOCK` (Story, Quality, TTS/Audio) bắt buộc mang cờ `simulation: true` và `mode: "MOCK"` trong DB, API response, manifest và hiển thị nhãn rõ trên UI.
3. **Zero secret leakage:** Không lưu API key (OpenAI, Gemini, TTS provider) trong Git, SQLite, log, manifest hoặc frontend.
4. **Immutability:** Không ghi đè artifact đã xuất. Mọi phiên bản kịch bản (`v1`, `v2`, ...) và mọi lần tạo audio (`audio_run_id`) lưu trong thư mục bất biến có checksum SHA-256.
5. **No auto-publish:** Không tự đăng tải lên nền tảng ngoài.
