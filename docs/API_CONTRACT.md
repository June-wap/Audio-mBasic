# AI Story Factory — API & Data Contract V1.1 (`Story ↔ Quality ↔ Audio`)

- **Phiên bản Contract:** `1.1.0` (Audio-Only)
- **Ngày ban hành:** 2026-12-13
- **Tác giả:** Agent C — Architect
- **Đối tượng áp dụng:** Agent A (Story & Quality Engine), Agent B (Audio Engine), Agent C (Integration & Contract Tests).

---

## 1. Quy ước chung (Transport, Security & Error Envelope)

1. **Origin & Auth:** Mọi API nằm dưới prefix `/api/v1`, chỉ bind `127.0.0.1`.
   - Yêu cầu cookie `asf` (khởi tạo qua `GET /api/v1/session`).
   - Mọi request mutation (`POST`, `PUT`, `DELETE`) bắt buộc có header `Origin: http://127.0.0.1:<port>` và `X-CSRF: <csrf>`.
   - Các lệnh tạo tác vụ bất đồng bộ (`POST /api/v1/batches`, `POST /api/v1/story-batches`, `POST /api/v1/stories/{sid}/audio`) bắt buộc có header `Idempotency-Key` (1–128 ký tự).
2. **Định dạng lỗi chuẩn (Error Envelope):**
   ```json
   {
     "code": "string",
     "message": "string",
     "retryable": false,
     "correlation_id": "32-char-hex"
   }
   ```
   - `401`: thiếu/hết hạn session.
   - `403`: sai Host/Origin/CSRF.
   - `404`: không tìm thấy tài nguyên.
   - `409`: xung đột trạng thái, sai `expected_version` / `script_version`, chưa đạt Approval Gate, checksum lệch, hoặc `Idempotency-Key` dùng lại với payload khác.
   - `422`: lỗi validation Pydantic (`extra="forbid"`).
3. **Nhãn MOCK bắt buộc & Chống trộn chế độ:** Mọi response và manifest sinh ở chế độ mô phỏng bắt buộc trả `simulation: true` và `mode: "MOCK"`. **Approval của kịch bản `MOCK` tuyệt đối không được phép kích hoạt Audio `LIVE`** (`409 Conflict`, `code = "mode_mismatch"`).
4. **Không giữ khóa ghi SQLite khi gọi mạng / subprocess:** Mọi giao dịch `BEGIN IMMEDIATE` chỉ dùng để đọc/claim, kiểm tra binding, hoặc ghi kết quả ngắn hạn. **Tuyệt đối không giữ transaction SQLite** trong khi gọi AI API, TTS API hay chạy subprocess `ffmpeg`/`ffprobe`.

---

## 2. Chuẩn hóa Script Version & Checksum

### 2.1. Quy tắc phiên bản (`script_version`)
- `stories.script_version` là số nguyên tăng đơn điệu (`0` khi đang viết; `1` sau lần `EXPORT` đầu tiên; tăng `+1` sau mỗi lần `PUT /api/v1/chapters/{cid}` hoặc mỗi vòng `REWRITE` tạo thay đổi).
- Mỗi `script_version >= 1` tạo **đúng 3 artifact bất biến** trong bảng `artifacts` với khóa duy nhất `(story_id, kind, version)`:
  1. `full_script.txt` — UTF-8 nguyên bản của toàn truyện, ghép bằng `"\n\n".join(chapter.text for chapter in chapters_ordered_by_ordinal)`.
  2. `full_script.json` — JSON chứa `simulation`, `mode`, `story_id`, `version`, `title`, `chapters`, `full_script`, `bible`, `state` (`null` nếu `stale_from` khác `null`), `prompts`, `manifest`.
  3. `manifest.json` — Ảnh chụp manifest kịch bản tại thời điểm xuất.
- Mỗi phiên bản được neo trong `script_versions(story_id, version, manifest_id, created_at)`. Không bao giờ ghi đè file trong thư mục phiên bản cũ (`data/workspace/<story_id>/v<N>-<uuid>/`).

### 2.2. Quy tắc Checksum & Canonical Digest
- **File Checksum (`sha256`):** `hashlib.sha256(raw_bytes).hexdigest()` (64 ký tự hex chữ thường).
- **Script Content Checksum (`script_sha256`):** Phải khớp đồng thời:
  - `sha256(full_script.txt bytes)` trong `artifacts`
  - `sha256("\n\n".join(chapters).encode("utf-8"))`
  - `quality_reports.report.fingerprint.sha256`
- **Canonical NFC Digest (cho so trùng):**
  `canonical(text) = " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold()))`
- **Ràng buộc bất biến sang Audio (`script_binding`):**
  Mọi `audio_run` bắt buộc khóa chặt vào bộ 4 định danh (Immutable Script Binding):
  ```json
  {
    "story_id": "string",
    "script_version": 1,
    "approved_script_id": "artifact-id-of-full_script.json",
    "script_sha256": "64-hex-sha256-of-full_script.txt",
    "full_script_json_sha256": "64-hex-sha256-of-full_script.json"
  }
  ```

### 2.3. Quy tắc mất hiệu lực (`stale_from` & Invalidation Cascade)
- Khi người dùng sửa chương `ordinal = k` qua `PUT /api/v1/chapters/{cid}` (với `expected_version`):
  1. `chapters.version` tăng `+1`.
  2. `stories.stale_from = min(stale_from or k, k)`.
  3. Xuất phiên bản kịch bản mới `script_version + 1`.
  4. `stories.approved_script_id` bị đặt về `NULL`.
  5. Mọi `audio_runs` trước đó của `story_id` (gắn với `script_version` cũ hoặc `approved_script_id` cũ) tự động trở thành **`AUDIO_STALE`** khi truy vấn (không xóa file cũ).

---

## 3. Thiết kế Approval Gate (Cổng Duyệt Hai Tầng)

Approval Gate đảm bảo không có kịch bản lỗi, lệch phiên bản, bị sửa lén trên đĩa hoặc chưa qua kiểm duyệt được đưa vào TTS tốn chi phí.

### 3.1. Tầng 1: Quality → Approve Gate (`POST /api/v1/stories/{sid}/approve`)
Triển khai hiện tại tại `backend/app/story/quality.py:gate()` — yêu cầu thỏa mãn **tất cả 11 điều kiện** trong cùng giao dịch `BEGIN IMMEDIATE`:
1. `story.version == request.script_version >= 1`.
2. `story.stale_from IS NULL`.
3. `quality_runs.stage == "READY"` và `quality_runs.version == request.script_version`.
4. Tồn tại `quality_reports` cho `(story_id, script_version)`.
5. `report.version == request.script_version`, `report.passed is True`, `report.state_valid is True`.
6. `report.total == sum(report.scores.values()) >= 85` (thang điểm: `hook 15, logic 20, characters 10, pacing 15, originality 15, emotion 10, audio_style 10, ending 5`).
7. Không có lỗi `severity in ("critical", "high")` và `report.scores == validators.scoring(issues)` (backend tự tính lại).
8. `report.states[-1] == story.state`.
9. Đủ 3 tệp xuất (`full_script.txt`, `full_script.json`, `manifest.json`) tồn tại trong `DATA`, khớp SHA-256, và `full_script.txt` khớp nội dung các chương hiện hành.
10. `report.fingerprint.sha256 == sha256(full_script.txt)`.
11. Kho truyện không đổi kể từ lúc kiểm tra: tập `(id, script_version)` của các truyện khác khớp chính xác tập `(m.story_id, m.version)` trong `report.matches`, và không có match nào mang `decision in ("review", "reject")`.

Khi đạt cổng, backend cập nhật `stories.approved_script_id = artifacts.id(kind='full_script.json', version=script_version)`.

> **Ghi chú tương thích LIVE sau này:** Hiện tại Phase 4 MOCK kiểm tra `report["mode"] == "MOCK"`. Khi mở LIVE ở giai đoạn sau, điều kiện `mode` sẽ so khớp `report["mode"] == story_mode` (`MOCK` hoặc `LIVE`).

### 3.2. Tầng 2: Approve → Audio Entry Gate (3 điểm kiểm tra bắt buộc)
Audio Engine (Agent B) **bắt buộc kiểm tra** cổng này tại **3 thời điểm**: (i) khi enqueue (`POST /api/v1/stories/{sid}/audio`), (ii) khi worker `claim` bước thực thi, và (iii) **ngay trước khi công bố (publish) artifact cuối cùng trong giao dịch `BEGIN IMMEDIATE`**:
1. `stories.approved_script_id IS NOT NULL`.
2. `stories.stale_from IS NULL`.
3. `stories.script_version == request.script_version` (và khớp `audio_run.script_version` lúc claim/publish).
4. **Chống leo thang MOCK → LIVE:** Đọc `mode` / `simulation` từ `full_script.json` đã duyệt; nếu `script.mode == "MOCK"` (hoặc `simulation == true`) và `audio_request.mode == "LIVE"` → **từ chối ngay `409 Conflict` (`code = "mode_mismatch"`)**.
5. Bản ghi `artifacts` ứng với `stories.approved_script_id` có `story_id == sid`, `version == script_version`, `kind == "full_script.json"`, tồn tại trong `DATA`, khớp `sha256`.
6. Bản ghi `artifacts` ứng với `(sid, "full_script.txt", script_version)` tồn tại trong `DATA`, khớp `sha256` (khớp `audio_run.script_sha256` lúc claim/publish).
7. `quality_runs.stage == "READY"` và `quality_runs.version == script_version`.
8. **Xử lý khi kịch bản thay đổi trong lúc TTS đang chạy:** Nếu tại thời điểm `claim` hoặc `pre-publish` phát hiện `stories.approved_script_id != audio_run.approved_script_id`, `stories.stale_from IS NOT NULL`, hoặc checksum lệch:
   - Worker **không được công bố** `audio_run` này là thành phẩm hợp lệ cho kịch bản hiện hành (`audio_exports` không gắn thành phẩm active, không chuyển `production_status` sang `COMPLETED`).
   - Chuyển `audio_run.status` sang `FAILED` (hoặc `CANCELLED` với lý do `"Script approval invalidated during synthesis"`), giữ nguyên dữ liệu cũ làm dấu vết kiểm toán (audit trail) và hiển thị `audio_stale: true`.

---

## 4. Hợp đồng API (Endpoints)

### 4.1. Story & Quality Endpoints (Hiện hành — Agent A sở hữu)
| Method | Path | Request / Query | Response chính |
|---|---|---|---|
| `GET` | `/api/v1/story-settings` | — | Catalog, prompts, defaults |
| `POST` | `/api/v1/story-catalog` | `{kind, name, weight, locked}` | `{saved: true}` |
| `POST` | `/api/v1/story-prompts` | `{task, template, expected_version}` | `{version}` |
| `POST` | `/api/v1/story-batches` | Header `Idempotency-Key`, `StoryBatch` | `202`: `{batch_id, story_ids, simulation: true}` |
| `GET` | `/api/v1/stories` | — | Danh sách truyện + `version`, `status`, `stage`, `progress` |
| `GET` | `/api/v1/stories/{sid}` | — | Chi tiết truyện, `chapters`, `bible`, `state`, `quality`, `versions`, `cost`, `simulation` |
| `PUT` | `/api/v1/chapters/{cid}` | `{text, expected_version}` | `{version}` (tăng `script_version`, xóa duyệt) |
| `POST` | `/api/v1/stories/{sid}/quality` | `{script_version, rewrite: bool}` | `{stage, report, history}` |
| `POST` | `/api/v1/stories/{sid}/approve` | `{script_version}` | `{approved: true}` (hoặc `409`) |
| `GET` | `/api/v1/stories/{sid}/export/{file}` | Query `version: int` (`full_script.txt\|full_script.json\|manifest.json`) | File download có kiểm tra SHA-256 |

### 4.2. Audio Engine Endpoints (Chuẩn V1.1 — Agent B triển khai)
| Method | Path | Request / Query | Response chính |
|---|---|---|---|
| `GET` | `/api/v1/voices` | — | Danh sách `VoiceProfile` |
| `POST` | `/api/v1/voices` | `VoiceProfileInput` | `201`: `VoiceProfile` |
| `PUT` | `/api/v1/voices/{voice_id}` | `VoiceProfileInput` | `200`: `VoiceProfile` |
| `DELETE` | `/api/v1/voices/{voice_id}` | — | `200`: `{deleted: true}` (chặn `409` nếu đang có `audio_run` hoạt động) |
| `POST` | `/api/v1/stories/{sid}/audio` | Header `Idempotency-Key`; Body `{script_version: int, voice_profile_id: str, mode: "MOCK"\|"LIVE" = "MOCK", format: "mp3" = "mp3", subtitles: list["srt"\|"ass"] = ["srt","ass"]}` | `202`: `{audio_run_id, story_id, script_version, approved_script_id, script_sha256, status, simulation}` |
| `GET` | `/api/v1/stories/{sid}/audio` | — | `{story_id, current_script_version, approved_script_id, latest_valid_run_id, audio_stale: bool, runs: [...]}` |
| `GET` | `/api/v1/audio/{audio_run_id}` | — | Chi tiết `audio_run`, `script_binding`, `voice_profile`, `progress`, `chunks`, `cost_microusd`, `stale: bool`, `manifest` |
| `POST` | `/api/v1/audio/{audio_run_id}/{action}` | `action ∈ {pause, resume, retry, cancel}` | Chi tiết `audio_run` sau chuyển trạng thái |
| `GET` | `/api/v1/audio/{audio_run_id}/export/{file}` | `file ∈ {master.mp3, subtitles.srt, subtitles.ass, audio_manifest.json, normalized_script.json}` | File download có kiểm tra SHA-256 và đường dẫn trong `DATA` |

---

## 5. Chuẩn hóa Audio Manifest (`audio_manifest.json`)

Mỗi `audio_run` hoàn tất bắt buộc xuất file `audio_manifest.json` bất biến tại `data/workspace/<story_id>/audio/<audio_run_id>/audio_manifest.json` và lưu bản ghi `artifacts(kind='audio_manifest.json', version=<audio_run_seq>)`.

```json
{
  "schema_version": "1.1",
  "simulation": true,
  "mode": "MOCK",
  "audio_run_id": "32-char-hex",
  "story_id": "32-char-hex",
  "script_binding": {
    "script_version": 1,
    "approved_script_id": "32-char-hex",
    "script_sha256": "64-char-hex",
    "full_script_json_sha256": "64-char-hex"
  },
  "voice_profile": {
    "id": "voice-id",
    "name": "Giọng kể chuyện nam trầm",
    "provider": "mock_tts",
    "voice_id": "vi-VN-mock-01",
    "speaking_rate": 1.0,
    "pitch": 0.0,
    "sample_rate": 24000,
    "settings_sha256": "64-char-hex"
  },
  "normalization": {
    "task": "P12",
    "prompt_version": 1,
    "normalized_sha256": "64-char-hex",
    "mapping_count": 42,
    "uncertain_pronunciations": []
  },
  "chunks": [
    {
      "ordinal": 1,
      "chapter_ordinal": 1,
      "text_sha256": "64-char-hex",
      "cache_key": "64-char-hex",
      "cache_hit": false,
      "start_ms": 0,
      "end_ms": 4820,
      "duration_ms": 4820,
      "sample_rate": 24000,
      "channels": 1,
      "sha256": "64-char-hex",
      "path": "workspace/<story_id>/audio/<audio_run_id>/chunks/0001.wav",
      "status": "COMPLETED"
    }
  ],
  "audio": {
    "format": "mp3",
    "codec": "mp3",
    "bitrate_kbps": 192,
    "sample_rate": 24000,
    "channels": 1,
    "duration_ms": 1824500,
    "size_bytes": 43788000,
    "sha256": "64-char-hex",
    "ffprobe_verified": true
  },
  "subtitles": {
    "alignment_source": "tts_timing",
    "srt_sha256": "64-char-hex",
    "ass_sha256": "64-char-hex",
    "cue_count": 312,
    "max_end_ms": 1824100,
    "within_duration": true
  },
  "files": [
    "normalized_script.json",
    "master.mp3",
    "subtitles.srt",
    "subtitles.ass",
    "audio_manifest.json"
  ],
  "usage": [],
  "cost_microusd": 0,
  "created_at": 1797163406.0
}
```

### Quy tắc bất biến của Audio Manifest:
1. `subtitles.max_end_ms <= audio.duration_ms` và `subtitles.within_duration === true`.
2. Tổng `chunks` phải liên tục (`ordinal` từ `1..N`), không gối đè thời gian (`chunk[i].start_ms >= chunk[i-1].end_ms`), và `chunks[-1].end_ms <= audio.duration_ms`.
3. `voice_profile` là ảnh chụp bất biến (không đổi giọng giữa chừng).
4. `settings_sha256 = sha256(canonical_json({language, speaking_rate, pitch, sample_rate, format, options, normalizer_version}))` và `cache_key = sha256(f"{text_sha256}:{voice_profile.provider}:{voice_profile.voice_id}:{voice_profile.settings_sha256}")` — bao gồm đầy đủ mọi tham số ảnh hưởng đến kết quả TTS.
5. **Chống path traversal:** Mọi `chunks[*].path` bắt buộc là đường dẫn tương đối nằm trong `DATA` (không bắt đầu bằng `/`, ổ đĩa Windows `C:\`, không chứa `..`), và mọi phần tử trong `files` bắt buộc là tên tệp đơn (không chứa `/`, `\`, `..`). Không chứa bất kỳ credential hay API key nào.

---

## 6. Máy trạng thái Production Job Thống Nhất

Để giữ tương thích ngược hoàn toàn với bảng `jobs` (Phase 1–3) và `quality_runs` (Phase 4), mỗi tầng giữ trạng thái nội bộ của mình và ánh xạ đơn trị sang **Unified Production Status**:

### 6.1. Trạng thái thành phần
- **`jobs.status` (Story / Queue):** `QUEUED`, `RUNNING`, `WAITING_RETRY`, `PAUSED`, `COMPLETED`, `FAILED`, `CANCELLED`.
- **`quality_runs.stage` (Quality):** `UNCHECKED`, `CHECK`, `REWRITE`, `READY`, `NEEDS_REVIEW`, `SUPERSEDED`.
- **`audio_runs.status` (Audio):** `QUEUED`, `NORMALIZING`, `SYNTHESIZING`, `MERGING`, `ALIGNING`, `WAITING_RETRY`, `PAUSED`, `COMPLETED`, `FAILED`, `CANCELLED`.

### 6.2. Bảng ánh xạ Unified Production Status (`production_status`)
| `production_status` | Điều kiện xác định |
|---|---|
| `CANCELLED` | `jobs.status == 'CANCELLED'` |
| `FAILED` | `jobs.status == 'FAILED'` hoặc (`audio_run.status == 'FAILED'` trên bản đã duyệt) |
| `PAUSED` | `jobs.status == 'PAUSED'` hoặc `audio_run.status == 'PAUSED'` |
| `WAITING_RETRY` | `jobs.status == 'WAITING_RETRY'` hoặc `audio_run.status == 'WAITING_RETRY'` |
| `QUEUED` | `jobs.status == 'QUEUED'` |
| `WRITING` | `jobs.status == 'RUNNING'` |
| `NEEDS_QUALITY_CHECK` | `jobs.status == 'COMPLETED'` và (`quality_runs.stage == 'UNCHECKED'` hoặc `stale_from IS NOT NULL`) |
| `QUALITY_CHECKING` | `quality_runs.stage == 'CHECK'` |
| `REWRITING` | `quality_runs.stage == 'REWRITE'` |
| `NEEDS_REVIEW` | `quality_runs.stage == 'NEEDS_REVIEW'` |
| `WAITING_APPROVAL` | `quality_runs.stage == 'READY'` và `stories.approved_script_id IS NULL` |
| `APPROVED` | `stories.approved_script_id IS NOT NULL` và chưa có `audio_run` khớp `approved_script_id` |
| `AUDIO_QUEUED` | Có `audio_run` khớp `approved_script_id` với `status == 'QUEUED'` |
| `AUDIO_RUNNING` | Có `audio_run` khớp `approved_script_id` với `status ∈ {'NORMALIZING','SYNTHESIZING','MERGING','ALIGNING'}` |
| `AUDIO_STALE` | Có `audio_run` `COMPLETED` cũ nhưng `stories.approved_script_id` khác `audio_run.approved_script_id` (hoặc `NULL`) |
| `COMPLETED` | Có `audio_run` `COMPLETED` khớp chính xác `(script_version, approved_script_id)` và `stale_from IS NULL` |

### 6.3. Quy tắc chuyển trạng thái hợp lệ
- Không thể nhảy từ `WRITING` hoặc `NEEDS_REVIEW` sang `AUDIO_QUEUED` nếu chưa qua `APPROVED`.
- `CANCELLED` là trạng thái kết thúc của `job` / `audio_run` (không `resume` được).
- `FAILED` chỉ chuyển về `QUEUED` qua thao tác `retry` tường minh.
- Mọi thao tác sửa chương trên trạng thái `APPROVED` hoặc `COMPLETED` bắt buộc đưa truyện về `NEEDS_QUALITY_CHECK` (và gắn cờ `audio_stale: true` cho các audio cũ).

---

## 7. Thiết kế Database Migration `006_audio.py` (Đề xuất — Chưa áp dụng trong giai đoạn song song)

> **Lưu ý:** Trong giai đoạn phát triển song song, **chưa tạo hoặc chạy `006_audio.py` trên nhánh chính**. Agent C sẽ hợp nhất và áp dụng ở bước Integration sau khi thống nhất với Agent A & B.

- **Revision:** `006`
- **Down revision:** `005`
- **Nguyên tắc:** Chỉ `CREATE TABLE` và `CREATE INDEX` mới; **không `ALTER` hoặc `DROP`** cột của bảng Story/Quality (`001..005`).

```sql
-- 1. Hồ sơ giọng đọc (1 voice profile cố định cho mỗi audio_run)
CREATE TABLE voice_profiles (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    provider TEXT NOT NULL,          -- 'mock_tts' | allowed live TTS provider
    voice_id TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'vi-VN',
    speaking_rate REAL NOT NULL DEFAULT 1.0 CHECK(speaking_rate BETWEEN 0.5 AND 2.0),
    pitch REAL NOT NULL DEFAULT 0.0 CHECK(pitch BETWEEN -12.0 AND 12.0),
    sample_rate INTEGER NOT NULL DEFAULT 24000,
    options_json TEXT NOT NULL DEFAULT '{}',
    credential_ref TEXT,             -- chỉ tham chiếu namespace Windows Credential Manager, không lưu secret
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

-- 2. Phiên tạo Audio gắn chặt vào (story_id, script_version, approved_script_id, script_sha256)
CREATE TABLE audio_runs (
    id TEXT PRIMARY KEY,
    request_key TEXT NOT NULL UNIQUE,
    story_id TEXT NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
    script_version INTEGER NOT NULL CHECK(script_version >= 1),
    approved_script_id TEXT NOT NULL REFERENCES artifacts(id),
    script_sha256 TEXT NOT NULL,
    voice_profile_id TEXT NOT NULL REFERENCES voice_profiles(id),
    voice_snapshot_json TEXT NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('MOCK', 'LIVE')),
    status TEXT NOT NULL CHECK(status IN (
        'QUEUED', 'NORMALIZING', 'SYNTHESIZING', 'MERGING', 'ALIGNING',
        'WAITING_RETRY', 'PAUSED', 'COMPLETED', 'FAILED', 'CANCELLED'
    )),
    progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
    attempts INTEGER NOT NULL DEFAULT 0,
    lease_until REAL,
    heartbeat REAL,
    worker_id TEXT,
    fencing_token INTEGER NOT NULL DEFAULT 0,
    next_retry_at REAL NOT NULL DEFAULT 0,
    manifest_artifact_id TEXT REFERENCES artifacts(id),
    duration_ms INTEGER,
    cost_microusd INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX audio_runs_story ON audio_runs(story_id, created_at DESC);
CREATE INDEX audio_runs_ready ON audio_runs(status, next_retry_at);

-- 3. Từng đoạn TTS (hỗ trợ cache theo cache_key và resume từng đoạn lỗi)
CREATE TABLE audio_chunks (
    id TEXT PRIMARY KEY,
    audio_run_id TEXT NOT NULL REFERENCES audio_runs(id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL CHECK(ordinal >= 1),
    chapter_ordinal INTEGER NOT NULL CHECK(chapter_ordinal >= 1),
    text TEXT NOT NULL,
    text_sha256 TEXT NOT NULL,
    cache_key TEXT NOT NULL,
    cache_hit INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK(status IN ('QUEUED', 'RUNNING', 'COMPLETED', 'FAILED')),
    attempts INTEGER NOT NULL DEFAULT 0,
    path TEXT,
    sha256 TEXT,
    start_ms INTEGER,
    end_ms INTEGER,
    duration_ms INTEGER,
    error TEXT,
    updated_at REAL NOT NULL,
    UNIQUE(audio_run_id, ordinal)
);
CREATE INDEX audio_chunks_cache ON audio_chunks(cache_key, status);

-- 4. Thành phẩm Audio xuất bất biến
CREATE TABLE audio_exports (
    id TEXT PRIMARY KEY,
    audio_run_id TEXT NOT NULL REFERENCES audio_runs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK(kind IN (
        'normalized_script.json', 'master.mp3', 'subtitles.srt', 'subtitles.ass', 'audio_manifest.json'
    )),
    artifact_id TEXT NOT NULL REFERENCES artifacts(id),
    created_at REAL NOT NULL,
    UNIQUE(audio_run_id, kind)
);
```
