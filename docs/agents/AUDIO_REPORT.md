# AI Story Factory — Phase 5 Audio Engine Report (Parallel Agent B)

## 1. Phạm vi, Worktree & Branch

- **Branch:** `feature/phase-5-audio-engine`
- **Base commit xác nhận:** `2b300f8` (`feature/phase-3-story-engine` — bản đã review, hoàn toàn độc lập với workspace đang chạy Phase 4 Quality Engine).
- **Git Worktree riêng:** `D:\Tool Tao Audio-phase5-audio` (không dùng chung database, output directory hay port thử nghiệm với workspace Phase 4).
- **Phạm vi sản phẩm:** Audio-only (MP3, WAV, SRT, ASS, Audio Manifest). **Loại bỏ hoàn toàn chức năng tạo video** (`-vn` được áp dụng cứng trong mọi lệnh FFmpeg).
- **Quyền sở hữu file (tuân thủ 100%):**
  - `backend/app/tts/`
  - `backend/app/audio/`
  - `backend/app/subtitles/`
  - `tests/test_tts_providers.py`, `tests/test_audio_pipeline.py`, `tests/test_subtitles.py`
  - `docs/agents/AUDIO_REPORT.md`
  - Không sửa bất kỳ file nào thuộc Story, Quality, Core API, Queue, DB Migration dùng chung hoặc Frontend.

---

## 2. Ánh xạ 20 nhiệm vụ đã triển khai

| # | Nhiệm vụ | Module triển khai | Ghi chú kỹ thuật |
|---|---|---|---|
| 1 | `BaseTTSProvider` | `backend/app/tts/base.py`, `contracts.py` | ABC chuẩn, validate request/format/sample rate/char limit, HTTPS allowlist, chặn paid LIVE khi `live_approved=False`. |
| 2 | `MockTTSProvider` | `backend/app/tts/mock_provider.py` | Sinh tín hiệu WAV/PCM cục bộ deterministic (có điều chế theo từ tiếng Việt & dấu câu), `cost=0`, `is_mock=True`, hỗ trợ `MockFaultPlan` test retry/corruption. |
| 3 | Adapter OpenAI TTS | `backend/app/tts/openai_provider.py` | `httpx.Client(follow_redirects=False, trust_env=False)`, allowlist `api.openai.com`, `SecretStr`/credential loader, chuẩn hóa 401/403/429/5xx/timeout, tính phí theo ký tự. |
| 4 | Adapter Google Cloud TTS | `backend/app/tts/google_cloud_provider.py` | Allowlist `texttospeech.googleapis.com`, hỗ trợ giọng `vi-VN-*`, giải mã base64 `audioContent`, tính phí theo UTF-8 bytes. |
| 5 | Interface mở rộng FPT.AI, Viettel AI, Azure, Local TTS | `backend/app/tts/extensions.py` | `FptAiTTSProvider`, `ViettelAiTTSProvider`, `AzureSpeechTTSProvider` (SSML builder), `LocalTTSProvider` (chặn chặt chỉ cho loopback `127.0.0.1`/`localhost`) + `TTSProviderRegistry`. |
| 6 | Voice Profile Manager | `backend/app/tts/voice_profiles.py` | CRUD profile, lock, lưu JSON nguyên tử, `bind_story_profile()` chặn tự động đổi giọng giữa cùng một truyện (`VOICE_CONSISTENCY_VIOLATION`). |
| 7 | Text Normalizer tiếng Việt | `backend/app/audio/normalizer.py` | Chuẩn hóa NFC, số nguyên/thập phân/nghìn, ngày (`DD/MM/YYYY`), giờ (`HH:MM`), VND/USD, %, đơn vị (`km/kg/cm/m`), số La Mã, viết tắt (`TP.HCM`, `BS.`, `VN`...), `pronunciation_dict`, bỏ `[nhạc nền]`. |
| 8 | Audio Segmenter | `backend/app/audio/segmenter.py` | Cắt theo ranh giới đoạn -> câu -> mệnh đề -> từ (không cắt giữa từ), tôn trọng giới hạn ký tự provider, gắn pause câu/đoạn/chương, ước lượng mục tiêu 30–60 phút (~230 từ/phút). |
| 9 | TTS Segment Processor | `backend/app/audio/processor.py` | Kết hợp Checkpoint -> Cache -> Retry -> Budget/CostTracker -> FFprobe validation -> Atomic write -> `ExecutionControl` (pause/cancel). |
| 10 | Audio Cache | `backend/app/audio/cache.py` | Content-addressed SHA-256 theo `(text, provider, model, voice_id, language, speaking_rate, pitch, sample_rate_hz, output_format, execution_mode, extra_options)`; kiểm tra SHA-256 thực tế mỗi lần đọc và tự evict file hỏng. |
| 11 | Retry và Checkpoint | `backend/app/audio/checkpoint.py` | `RetryPolicy` (backoff + jitter, không retry 401/403/validation); `PipelineCheckpoint` lưu nguyên tử, verify `script_version` + `script_checksum` + SHA-256 từng segment khi khôi phục. |
| 12 | Audio Assembly | `backend/app/audio/assembler.py` | Xác thực đủ thứ tự & checksum từng segment, chèn silence WAV chính xác từng ms, ghép PCM lossless, dựng `SegmentTimelineEntry` đo từ audio thật. |
| 13 | Loudness Normalization | `backend/app/audio/ffmpeg_processor.py` | Two-pass EBU R128 (`loudnorm`) bằng FFmpeg (`I=-16.0 LUFS`, `TP=-1.5 dBTP`, `LRA=11.0`), đo lại `LoudnessMetrics` sau xử lý. |
| 14 | FFmpeg Audio Processing | `backend/app/audio/ffmpeg_processor.py` | Chuẩn hóa `pcm_s16le`, `shell=False`, kiểm soát đường dẫn nằm trong `allowed_root`, `-vn` (không video). |
| 15 | FFprobe Validation | `backend/app/audio/ffmpeg_processor.py` | Xác thực codec, sample rate, channels, duration, size, SHA-256; phát hiện file rỗng/hỏng/thiếu audio stream (`CorruptedAudioError`). |
| 16 | Subtitle Engine | `backend/app/subtitles/engine.py` | Sinh cue từ timeline đo thực tế (ưu tiên `word_timings`, fallback phân bổ theo trọng số ký tự), kiểm định chặt không chồng lấn & không vượt `total_audio_duration_ms`. |
| 17 | MP3/WAV Export | `backend/app/audio/ffmpeg_processor.py` | Xuất WAV (`pcm_s16le`) và MP3 (`libmp3lame`, ID3 metadata), đổi tên nguyên tử, xác thực lại bằng FFprobe. |
| 18 | SRT/ASS Export | `backend/app/subtitles/exporters.py` | Xuất UTF-8 chuẩn SubRip (`.srt`) và ASS v4.00+ (`.ass`, xuống dòng `\N`), atomic write + SHA-256 + parser kiểm chứng ngược. |
| 19 | TTS Cost Tracking | `backend/app/tts/cost_tracker.py` | Pre-request `reserve()`, `commit()`, `mark_unknown()` khi timeout, `release()` khi lỗi sớm, chặn vượt ngân sách (`BUDGET_EXCEEDED` 402), tách bạch `MOCK` (= 0) và `LIVE`, ghi nhận tiết kiệm từ cache. |
| 20 | Audio Manifest | `backend/app/audio/manifest.py`, `pipeline.py` | Snapshot toàn bộ metadata, contract approval, voice profile, loudness, segments, exports (WAV/MP3/SRT/ASS + SHA-256), cost summary, cache stats, `is_mock`, `mock_notice`, tự ký `manifest_sha256`. |

---

## 3. Contract tạm thời với Phase 4 Quality Engine (`ApprovedScriptContract`)

Định nghĩa tại `backend/app/audio/contracts.py` (`contract_version = "phase5-provisional-v1"`):

```json
{
  "story_id": "story-vn-fixture-01",
  "script_version": 1,
  "script_checksum": "<sha256-hex-64>",
  "quality_report_id": "qr-20261213-001",
  "approval_status": "APPROVED",
  "approved_at": "2026-12-13T12:00:00+00:00",
  "execution_mode": "MOCK",
  "title": "Bí Mật Căn Nhà Bên Sông",
  "chapters": [
    { "ordinal": 1, "title": "Chương I", "text": "..." }
  ],
  "is_fixture": false,
  "contract_version": "phase5-provisional-v1"
}
```

### Quy tắc bảo vệ Quality Gate (`QualityGateGuard`)
- Chỉ cho phép chạy khi `approval_status == "APPROVED"`, có `quality_report_id`, `approved_at` ISO-8601 hợp lệ.
- Tính lại SHA-256 nội dung `chapters` và đối chiếu với `script_checksum` (`SCRIPT_CHECKSUM_MISMATCH`).
- Kiểm tra `expected_script_version` / `expected_script_checksum` và ràng buộc vào `PipelineCheckpoint` (`SCRIPT_VERSION_MISMATCH`).
- **Chặn cứng fixture trong production/LIVE:** Nếu `is_fixture=True` khi `runtime_env == "production"` hoặc `execution_mode == "LIVE"`, từ chối ngay với mã lỗi `FIXTURE_FORBIDDEN_IN_PRODUCTION` (HTTP 403).

---

## 4. Đề xuất API, Schema, Dependency & Migration cho Architect

> Các mục dưới đây nằm ngoài quyền sở hữu của Agent B; Architect sẽ tích hợp vào Core API, Queue, DB và Frontend.

### 4.1. Dependencies
- **Không cần thêm thư viện Python mới.** Toàn bộ Phase 5 sử dụng đúng các dependency hiện có trong `pyproject.toml` (`pydantic`, `httpx`, `pytest`) + thư viện chuẩn Python (`wave`, `struct`, `hashlib`, `subprocess`, `unicodedata`).
- **Binary hệ thống:** `ffmpeg` và `ffprobe` (đã xác nhận có sẵn trên máy tại `C:\ffv2\bin\ffmpeg.exe` và `ffprobe.exe`).

### 4.2. Đề xuất Alembic Migration (`006_audio_engine.py`)
1. Bảng `voice_profiles`:
   - `id (TEXT PK)`, `name (TEXT)`, `provider (TEXT)`, `model (TEXT)`, `voice_id (TEXT)`, `language (TEXT)`, `config_json (TEXT)`, `locked (INTEGER)`, `created_at (INTEGER)`, `updated_at (INTEGER)`.
2. Bảng `audio_jobs`:
   - `id (TEXT PK)`, `story_id (TEXT FK -> stories.id)`, `script_version (INTEGER)`, `script_checksum (TEXT)`, `quality_report_id (TEXT)`, `voice_profile_id (TEXT FK -> voice_profiles.id)`, `execution_mode (TEXT)`, `status (TEXT)`, `manifest_path (TEXT)`, `manifest_sha256 (TEXT)`, `total_duration_ms (INTEGER)`, `created_at (INTEGER)`, `updated_at (INTEGER)`.
   - Index: `(story_id, script_version)`.
3. Bảng `audio_segments`:
   - `id (TEXT PK)`, `audio_job_id (TEXT FK -> audio_jobs.id)`, `segment_index (INTEGER)`, `chapter_ordinal (INTEGER)`, `text_sha256 (TEXT)`, `cache_key (TEXT)`, `status (TEXT)`, `audio_path (TEXT)`, `audio_sha256 (TEXT)`, `duration_ms (INTEGER)`, `attempts (INTEGER)`, `cache_hit (INTEGER)`, `updated_at (INTEGER)`.
   - Unique: `(audio_job_id, segment_index)`.
4. Bảng `tts_usage`:
   - `id (TEXT PK)`, `audio_job_id (TEXT)`, `story_id (TEXT)`, `segment_index (INTEGER)`, `provider (TEXT)`, `model (TEXT)`, `execution_mode (TEXT)`, `characters (INTEGER)`, `billable_units (INTEGER)`, `cost_microusd (INTEGER)`, `saved_microusd (INTEGER)`, `cache_hit (INTEGER)`, `status (TEXT)`, `created_at (INTEGER)`.

### 4.3. Đề xuất Core API Endpoints (Router `audio`)
- `GET /api/v1/voices`, `POST /api/v1/voices`, `PUT /api/v1/voices/{profile_id}`, `DELETE /api/v1/voices/{profile_id}`
- `POST /api/v1/stories/{story_id}/audio`: nhận `script_version`, `voice_profile_id`, `execution_mode` (`MOCK`|`LIVE`), `live_approved` (bắt buộc xác nhận tường minh từ người dùng nếu `LIVE`), `budget_microusd`; trả `202 Accepted` + `audio_job_id`.
- `GET /api/v1/audio-jobs/{job_id}`: trạng thái tiến độ segment, loudness, chi phí, đường dẫn xuất.
- `POST /api/v1/audio-jobs/{job_id}/{pause|resume|cancel}`: nối trực tiếp tới `ExecutionControl` & cơ chế lease/fencing của `backend/app/queue.py`.
- `GET /api/v1/audio-jobs/{job_id}/manifest`: trả `AudioManifest` JSON.

### 4.4. Hướng dẫn tích hợp với Phase 4 Quality Engine & Core Queue
1. **Thống nhất `compute_script_checksum`:** Architect và Quality Agent xác nhận hàm băm SHA-256 trên danh sách chương đã duyệt của Phase 4 (`stories.approved_script_id` / `quality_reports`) khớp với `compute_script_checksum()` trong `backend/app/audio/contracts.py`, hoặc truyền adapter chuyển đổi từ record DB Phase 4 sang `ApprovedScriptContract(is_fixture=False)`.
2. **Nối Windows Credential Manager:** Truyền `credential_loader=lambda: vault.get_secret("tts_openai")` (hoặc `"tts_google_cloud"`) vào `OpenAITTSProvider` / `GoogleCloudTTSProvider`. Tuyệt đối không lưu key vào DB, Git, log hay frontend.
3. **Nối Worker & Queue:** Trong `backend/app/worker.py`, tạo `ExecutionControl` gắn với trạng thái `paused`/`cancelled` của job trong SQLite WAL và gọi `AudioPipeline.run(..., control=control)`. Khi worker bị kill giữa chừng, `PipelineCheckpoint` tự động bỏ qua các segment đã hoàn thành và kiểm tra lại SHA-256.

---

## 5. Kết quả kiểm thử & Bảo mật

### 5.1. Kiểm thử Phase 5 (`pytest tests/test_tts_providers.py tests/test_audio_pipeline.py tests/test_subtitles.py -v`)
- **Kết quả:** **20/20 PASSED** (10.72s).
- **Bao phủ đầy đủ 13 hạng mục yêu cầu:**
  1. TTS request validation (text rỗng, sample rate, speaking rate, char limit).
  2. Segment splitting (ranh giới câu/đoạn, không cắt giữa từ, ước lượng 30–60 phút).
  3. Segment retry (429, timeout, corrupted audio tự phục hồi; 401 dừng ngay).
  4. Cache invalidation (hit/miss theo voice & rate, tự evict khi file cache hỏng checksum, `invalidate_by_voice`).
  5. Audio assembly (ghép PCM WAV đúng thứ tự + khoảng lặng).
  6. Audio duration (đo thực tế bằng FFprobe, khớp WAV & MP3).
  7. Loudness normalization (two-pass FFmpeg EBU R128 thực tế đưa về vùng `-16.0 LUFS`, `TP <= -0.5 dBTP`).
  8. Subtitle timestamps (đơn điệu tăng, không chồng lấn, không vượt thời lượng WAV thực tế, hỗ trợ `word_timings`).
  9. Corrupted audio detection (file 0 byte, file rác bị FFprobe chặn `CorruptedAudioError`).
  10. Script version & checksum mismatch (từ chối chạy và từ chối resume checkpoint sai phiên bản).
  11. Quality Gate rejection (`PENDING`, `REJECTED`, `NEEDS_REVIEW`, chặn `is_fixture=True` ở `production`/`LIVE`).
  12. Worker interruption (pause giữa chừng và resume từ checkpoint, xác nhận 0 lần gọi TTS lại cho segment đã xong).
  13. Export MP3 / WAV / SRT / ASS + AudioManifest checksum.

### 5.2. Kiểm thử hồi quy toàn repo trong worktree
- 79/79 test Python độc lập (Phase 1–3 + Phase 5) **PASSED**.
- 3 test gọi trực tiếp `START.bat`/`STOP.bat`/`BACKUP.bat` (`test_browser.py`, `test_kill_recovery_sse_backup`) không chạy trong worktree cô lập do worktree không khởi động server hay chia sẻ `.venv`/port với workspace Phase 4.

### 5.3. Kiểm tra bảo mật & Tuyên bố MOCK/LIVE
- Quét tĩnh trên toàn bộ `backend/app/{tts,audio,subtitles}/`: **0** sử dụng `shell=True`, **0** API key cứng, **0** mã nguồn video (`mp4`/`libx264`).
- Mọi lời gọi HTTP LIVE đều dùng `follow_redirects=False`, `trust_env=False`, kiểm tra HTTPS host allowlist, và bị chặn cứng nếu `live_approved=False`.
- **Tuyên bố MOCK:** Toàn bộ kiểm thử kỹ thuật sử dụng tín hiệu âm thanh tổng hợp cục bộ từ `MockTTSProvider` (`is_mock=True`, `cost_microusd=0`). Kết quả này xác minh tính đúng đắn của pipeline, FFmpeg/FFprobe, loudness, checkpoint, cache và phụ đề — **không tuyên bố chất lượng giọng đọc thật dựa trên MOCK**.
