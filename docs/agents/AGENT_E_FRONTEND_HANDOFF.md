# AI Story Factory — Frontend Handoff Contract (Agent E)

- **Phiên bản:** `V1.1 Audio-Only` (Phase 6 Video Render = `REMOVED_FROM_SCOPE`)
- **Nhánh tích hợp nguồn:** `integration/audio-only-v1.1`
- **Nguồn Contract:** `docs/API_CONTRACT.md` + `docs/SCOPE_V1_1.md`
- **Tác giả bàn giao:** Agent C — Architect & Integration

---

## 1. Quy ước Bảo mật & Transport (Bắt buộc trên mọi API call)
- **Origin duy nhất:** `http://127.0.0.1:<port>` (cùng origin với FastAPI static bundle).
- **Bootstrap phiên:** Gọi `GET /api/v1/session` khi khởi động app → nhận `{csrf: string, simulation: bool}` và cookie `HttpOnly; SameSite=Strict` tên `asf`.
- **Mutation headers (`POST`, `PUT`, `DELETE`):**
  - `Content-Type: application/json`
  - `X-CSRF: <csrf>`
  - `Idempotency-Key: <uuid>` (bắt buộc cho `POST /batches`, `POST /story-batches`, `POST /stories/{sid}/audio`, `POST /automation/schedules`).
- **Error Envelope chuẩn:**
  ```json
  { "code": "string", "message": "string", "retryable": false, "correlation_id": "32-hex" }
  ```
  - `401`: hết hạn phiên → gọi lại `GET /api/v1/session`.
  - `409`: xung đột `expected_version`, `approval_gate`, `mode_mismatch` (`MOCK → LIVE` bị chặn), hoặc `Idempotency-Key` dùng lại cho payload/story khác.
  - `402`: `BUDGET_EXCEEDED`.
  - `403`: `live_not_approved` (chưa xác nhận `live_approved=true` hoặc sai CSRF/Origin).
- **Nhãn MOCK/LIVE bắt buộc:** Mọi màn hình phải hiển thị nhãn `MOCK` (chi phí `0 USD`) hoặc `LIVE` (chi phí micro-USD thật) dựa trên `simulation` / `mode` trả về từ backend. **Không bao giờ lưu API key trong `localStorage`, `sessionStorage` hoặc bundle frontend.**

---

## 2. Danh sách Endpoints, Request / Response Schema

### 2.1. Core Jobs & Session
| Method | Endpoint | Request | Response chính |
|---|---|---|---|
| `GET` | `/api/v1/session` | — | `{csrf, simulation}` |
| `POST` | `/api/v1/batches` | Header `Idempotency-Key`; `{quantity, duration, mode:"semi", outputs:["audio"], budget_usd, genre}` | `202`: `{batch_id}` |
| `GET` | `/api/v1/jobs` | — | `Job[]` |
| `GET` | `/api/v1/jobs/{id}` | — | `Job & {steps: Step[]}` |
| `POST` | `/api/v1/jobs/{id}/{pause\|resume\|retry\|cancel}` | — | `JobDetail` |
| `GET` | `/api/v1/jobs/{id}/events` | Header `Last-Event-ID` | `text/event-stream` (SSE) |

### 2.2. AI Gateway & Providers
| Method | Endpoint | Request | Response chính |
|---|---|---|---|
| `GET` | `/api/v1/providers` | — | Danh sách provider, models, routes, budget |
| `POST` | `/api/v1/providers/{kind}` | `{timeout, rpm, budget, enabled, api_key?}` | `{saved: true}` *(input password xóa ngay sau gửi)* |
| `POST` | `/api/v1/providers/test` | `{provider, model?}` | Kết quả test kết nối |
| `GET` | `/api/v1/usage` | — | Sổ chi phí AI (`committed`, `reserved`, `unknown`) |

### 2.3. Story & Quality Engine
| Method | Endpoint | Request | Response chính |
|---|---|---|---|
| `GET` | `/api/v1/story-settings` | — | Catalog, prompts, defaults |
| `POST` | `/api/v1/story-batches` | Header `Idempotency-Key`; `{quantity, duration, seed?, genre?, trope?, mode?}` | `202`: `{batch_id, story_ids, simulation}` |
| `GET` | `/api/v1/stories` | — | `StorySummary[]` (`id, title, version, job_id, status, progress, stage, genre, trope, duration`) |
| `GET` | `/api/v1/stories/{sid}` | — | `StoryDetail` (`chapters`, `bible`, `state`, `quality: {stage, report, history}`, `versions`, `cost`, `approved`, `stale_from`, `simulation`) |
| `PUT` | `/api/v1/chapters/{cid}` | `{text, expected_version}` | `{version}` *(tăng `script_version`, xóa duyệt, gắn `stale_from`)* |
| `POST` | `/api/v1/stories/{sid}/quality` | `{script_version, rewrite: bool}` | `{stage, report, history}` |
| `POST` | `/api/v1/stories/{sid}/approve` | `{script_version}` | `{approved: true}` hoặc `409` |
| `GET` | `/api/v1/stories/{sid}/export/{file}` | Query `version: int` (`full_script.txt\|full_script.json\|manifest.json`) | File download |

### 2.4. Phase 5 Audio Engine & TTS Ledger
| Method | Endpoint | Request | Response chính |
|---|---|---|---|
| `GET` | `/api/v1/voices` | — | `VoiceProfile[]` (`id, name, provider, model, voice_id, language, speaking_rate, pitch, sample_rate, has_credential, simulation, enabled`) |
| `POST` | `/api/v1/voices` | `{name, provider, model, voice_id, language, speaking_rate, pitch, sample_rate, options?, description?, api_key?, enabled}` | `201`: `VoiceProfile` |
| `PUT` | `/api/v1/voices/{voice_id}` | `VoiceProfileInput` | `200`: `VoiceProfile` |
| `DELETE` | `/api/v1/voices/{voice_id}` | — | `200`: `{deleted: true}` (hoặc `409` nếu đang dùng) |
| `POST` | `/api/v1/stories/{sid}/audio` | Header `Idempotency-Key`; `{script_version, voice_profile_id, mode:"MOCK"\|"LIVE", format:"mp3"\|"wav", subtitles:["srt","ass"], live_approved: bool, budget_microusd?}` | `202`: `{audio_run_id, story_id, script_version, approved_script_id, script_sha256, mode, status, simulation}` |
| `GET` | `/api/v1/stories/{sid}/audio` | — | `{story_id, current_script_version, approved_script_id, latest_valid_run_id, audio_stale, production_status, runs: AudioRunSummary[]}` |
| `GET` | `/api/v1/audio/{audio_run_id}` | — | `AudioRunDetail` (`status, progress, stale, duration_ms, cost_microusd, budget_microusd, script_binding, voice_profile, chunks: AudioChunk[], exports, manifest`) |
| `POST` | `/api/v1/audio/{audio_run_id}/{pause\|resume\|retry\|cancel}` | — | `AudioRunDetail` |
| `GET` | `/api/v1/audio/{audio_run_id}/export/{file}` | `file ∈ {master.mp3, master.wav, subtitles.srt, subtitles.ass, audio_manifest.json, normalized_script.json}` | Binary/JSON stream (dùng trực tiếp cho `<audio controls src="...">` và nút tải) |
| `GET` | `/api/v1/tts-usage` | Query `story_id?` | `{committed_live_microusd, unknown_live_microusd, mock_cost_microusd, saved_by_cache_microusd, records}` |

### 2.5. Phase 7 Automation & Scheduler
| Method | Endpoint | Request | Response chính |
|---|---|---|---|
| `GET` | `/api/v1/automation/schedules` | — | `{simulation, mode, schedules: Schedule[]}` |
| `POST` | `/api/v1/automation/schedules` | `{name, kind:"interval"\|"daily", interval_seconds?, daily_hhmm?, timezone:"Asia/Ho_Chi_Minh", quantity:1..20, duration:30..60, genre, trope, voice_profile_id, mode:"MOCK"}` | `201`: `Schedule` |
| `POST` | `/api/v1/automation/schedules/{id}/{pause\|resume\|cancel}` | — | `Schedule` |
| `GET` | `/api/v1/automation/schedules/{id}/triggers` | — | `{schedule_id, triggers: Trigger[]}` |

---

## 3. Trạng thái Job & Production State Machine (`production_status`)
Frontend hiển thị badge theo đúng 16 trạng thái thống nhất:
- **Giai đoạn Story:** `QUEUED`, `WRITING`, `WAITING_RETRY`, `PAUSED`, `FAILED`, `CANCELLED`
- **Giai đoạn Quality & Duyệt:** `NEEDS_QUALITY_CHECK`, `QUALITY_CHECKING`, `REWRITING`, `NEEDS_REVIEW`, `WAITING_APPROVAL`, `APPROVED`
- **Giai đoạn Audio & Hoàn tất:** `AUDIO_QUEUED`, `AUDIO_RUNNING`, `AUDIO_STALE`, `COMPLETED`
- **Trạng thái chi tiết `audio_run.status`:** `QUEUED`, `NORMALIZING`, `SYNTHESIZING`, `MERGING`, `ALIGNING`, `WAITING_RETRY`, `PAUSED`, `COMPLETED`, `FAILED`, `CANCELLED`.
- **Trạng thái từng segment (`audio_chunks[*].status`):** `QUEUED`, `RUNNING`, `COMPLETED`, `FAILED` (kèm `cache_hit`, `duration_ms`, `attempts`).

---

## 4. Phân định Quyền Sở Hữu Frontend cho Agent E
- **Sở hữu độc quyền của Agent E (sau khi được Project Owner kích hoạt):**
  - `frontend/src/*` (`main.tsx`, `Stories.tsx`, `Quality.tsx`, `Providers.tsx`, `Audio.tsx`, các component/CSS mới cho Scheduler/Automation & Production Dashboard Audio-Only).
  - `frontend/package.json` / `package-lock.json` *(chỉ thêm thư viện UI local, không telemetry, cần Agent C duyệt trước khi lock)*.
- **Cấm sửa của Agent E:**
  - Toàn bộ `backend/*`, `migrations/*`, `docs/API_CONTRACT.md`, `docs/SCOPE_V1_1.md`.
  - **Không thêm UI video (16:9, 9:16, render MP4)** — Phase 6 là `REMOVED_FROM_SCOPE`.
- **Điều kiện nghiệm thu bàn giao Frontend Agent E:**
  1. `npm run build` (`tsc --noEmit && vite build`) đạt 0 lỗi.
  2. Playwright regression (`tests/test_browser.py` + `tests/e2e/test_audio_only_v11_ui.py`) đạt 100%, không tràn ngang ở viewport `390px`, 0 lỗi console/pageerror.
  3. Hiển thị rõ nhãn `MOCK`/`LIVE`, chi phí, tiến độ từng segment, audio player, nút tải MP3/WAV/SRT/ASS và cảnh báo `AUDIO_STALE` khi sửa chương.
