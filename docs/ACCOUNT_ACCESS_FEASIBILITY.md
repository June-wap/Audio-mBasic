# AI Story Factory V1.1 — Nghiên Cứu Khả Thi Truy Cập AI Theo Tài Khoản (`ACCOUNT_ACCESS_FEASIBILITY`)

- **Ngày lập:** 2026-12-14
- **Phạm vi nghiên cứu:** Change Request — Account-Based AI Access (ưu tiên sử dụng tài khoản AI đã đăng ký, Local AI và Local TTS tiếng Việt thay vì mua API riêng).
- **Trạng thái:** **RESEARCH ONLY — CHỜ PROJECT OWNER PHÊ DUYỆT** *(không sửa mã nguồn Final RC, không gọi API trả phí, không dùng API nội bộ không công bố, không thu thập cookie/session trái phép)*.
- **Cấu hình máy đích (từ `docs/ENVIRONMENT_REPORT.md`):** Windows 11, Intel Core i5-12450H (8C/12T), RAM 15.73 GiB, **NVIDIA RTX 4050 Laptop (6 GB VRAM)**, FFmpeg/FFprobe sẵn sàng.

---

## 1. Kết Luận Tóm Tắt (Executive Summary)

| Phương thức / Nhà cung cấp | Khả thi chính thức? | Tuân thủ điều khoản (ToS) | Chi phí phát sinh ngoài gói | Mức độ phù hợp 5–20 truyện/ngày |
|---|---|---|---|---|
| **OpenAI — Sign in with ChatGPT (`ACCOUNT_MODE`)** | **CÓ (OAuth 2.0 + PKCE chính thức)** | Hợp lệ (`chatgpt.tokens.use.direct`) | `$0` (dùng quota gói Plus/Pro) | **Trung bình (1–5 truyện/ngày trên Plus; cao hơn trên Pro)** do rolling 5h & weekly cap |
| **Google Gemini — Subscription OAuth (`ACCOUNT_MODE`)** | **HẠN CHẾ (chỉ Pilot Ultra cho đối tác coding agent)** | Không mở OAuth chung cho app tự phát triển | N/A | **Không khả thi ở `ACCOUNT_MODE`**; dùng **`API_MODE` Free Tier (`$0`)** hoặc **Monthly Cloud Credits** của gói Google AI Pro/Ultra |
| **Anthropic Claude — Subscription OAuth (`ACCOUNT_MODE`)** | **KHÔNG (Bị cấm theo ToS)** | **Cấm** dùng OAuth gói Pro/Max ngoài app chính chủ | N/A | **Loại bỏ khỏi `ACCOUNT_MODE`**; chỉ được dùng Claude Console API Key (`API_MODE`) |
| **Local AI — Ollama / `llama.cpp` (`LOCAL_MODE`)** | **CÓ (100% cục bộ, OpenAI-compatible)** | Hoàn toàn hợp lệ | **`$0`** (chỉ tiền điện) | **Cao (5–20 truyện/ngày)** trên RTX 4050 6 GB với model 7B–9B Q4 (hoặc kết hợp hybrid) |
| **Local TTS tiếng Việt — Piper / F5-TTS (`LOCAL_MODE`)** | **CÓ (100% offline mã nguồn mở)** | Hoàn toàn hợp lệ (MIT/GPL/Apache) | **`$0`** | **Rất cao:** Piper ~1–2 phút/truyện 30p (CPU); F5-TTS ~5–12 phút/truyện 30p (RTX 4050) |

**Khuyến nghị chiến lược cho AI Story Factory V1.2:**
Triển khai kiến trúc **4 chế độ (`ACCOUNT_MODE` | `API_MODE` | `LOCAL_MODE` | `MOCK_MODE`)** chọn linh hoạt theo từng công đoạn (`P01–P13` và `TTS`), kết hợp:
- **Giai đoạn cần tư duy/sáng tác cao (`P01–P05` ý tưởng/Bible/dàn ý, `P09` Global QC):** `ACCOUNT_MODE` (Sign in with ChatGPT Plus/Pro) hoặc `API_MODE` (Gemini Free Tier / Monthly Credits).
- **Giai đoạn khối lượng lớn (`P06` viết chương, `P07` memory, `P08` chapter review, `P12/P13`):** `LOCAL_MODE` (Ollama `Qwen2.5-7B/14B` / `Gemma-3`) hoặc `ACCOUNT_MODE` trong giới hạn weekly cap.
- **Giai đoạn TTS (`FR08`):** `LOCAL_MODE` với **Piper TTS** (CPU siêu tốc) hoặc **F5-TTS Vietnamese** (RTX 4050 giọng kể tự nhiên) — **chi phí TTS = `$0`**.

---

## 2. Đánh Giá Chi Tiết Từng Nhà Cung Cấp & Điều Kiện Chính Thức

### 2.1. OpenAI — Sign in with ChatGPT & ChatGPT Plan Scope (`ACCOUNT_MODE`)
- **Cơ chế chính thức:** OpenAI cung cấp chuẩn **OAuth 2.0 + OpenID Connect (OIDC) + PKCE** với scope đặc thù **`chatgpt.tokens.use.direct`** (đi kèm `offline_access` và `resource=https://api.openai.com/v1`).
- **Đăng ký ứng dụng local / mã nguồn mở:** Hỗ trợ luồng đăng ký động **`client_id=dynamic_agent_client`** với loopback redirect URI (`http://127.0.0.1:<port>/api/v1/auth/openai/callback`), không cần lưu client secret cố định. (Các sản phẩm thương mại quy mô lớn cần đăng ký partner với OpenAI).
- **Quyền truy cập & bảo mật:**
  - Chỉ cấp quyền gọi inference theo hạn mức gói **ChatGPT Plus / Pro** (lấy từ hạn mức *ChatGPT Work / Codex*).
  - **Không** truy cập lịch sử chat cá nhân, custom instructions hay memory của tài khoản ChatGPT.
  - Token OAuth (`access_token`, `refresh_token`) lưu độc quyền trong **Windows Credential Manager** (`ASF:oauth:openai`), tự động refresh, không lưu vào SQLite/log/frontend.
  - Người dùng có thể thu hồi quyền bất kỳ lúc nào trong cài đặt tài khoản ChatGPT.
- **Giới hạn & chạy background:**
  - Người dùng tự đặt **weekly per-app cap** (10%–100% hạn mức tuần của gói).
  - Gói **ChatGPT Plus** chịu giới hạn cửa sổ trượt 5 giờ (*5-hour rolling window*) dùng chung với web/app ChatGPT.
  - **Không được phép chạy vòng lặp spam background:** Khi nhận `429` hoặc chạm per-app cap, worker bắt buộc dừng lịch sự (`WAITING_RETRY` / `PAUSED`), không tự mở fallback sang credit trả phí nếu người dùng không bật.

### 2.2. Google Gemini — Tài Khoản Google & Gói Google AI Pro/Ultra
- **Tình trạng OAuth subscription:**
  - Hệ thống hạn mức thuê bao tiêu dùng (Google One AI / Google AI Pro / Ultra) tách biệt với Gemini API.
  - Google có **Pilot giới hạn** cho phép thuê bao **Google AI Ultra** đăng nhập OAuth vào một số coding agent đối tác được duyệt sẵn (Amp, OpenCode, Pi, Hermes Agent) với quyền *inference-only*. **Chưa mở OAuth subscription tự do cho ứng dụng bên thứ 3 tự phát triển** và không áp dụng cho gói Google AI Pro phổ thông.
- **Phương án chính thức thay thế hợp lệ (`API_MODE` — `$0` hoặc dùng quyền lợi gói):**
  1. **Gemini API Free Tier (`$0`):** Tạo API key miễn phí tại Google AI Studio (chịu giới hạn RPM/TPM/RPD theo project; đã hoạt động sẵn trong AI Story Factory với đơn giá `0`).
  2. **Monthly Google Cloud Credits:** Thuê bao **Google AI Pro / Ultra** được nhận gói credit hàng tháng qua Google AI Studio để gắn trực tiếp vào Gemini API key — dùng được 100% hợp lệ trong `API_MODE` hiện tại mà không cần trả thêm tiền.

### 2.3. Anthropic Claude — Gói Claude Pro / Max
- **Điều khoản chính thức:** OAuth của gói tiêu dùng Claude (Free, Pro, Max) **chỉ được phép sử dụng trong phần mềm chính chủ Anthropic** (`claude.ai`, `Claude Code CLI` nguyên bản).
- **Cấm tuyệt đối:** Nghiêm cấm ứng dụng bên thứ 3 triển khai "Login with Claude.ai" hoặc đọc/tái sử dụng `CLAUDE_CODE_OAUTH_TOKEN` / session cookie. Vi phạm sẽ bị chặn kỹ thuật và có nguy cơ khóa tài khoản.
- **Kết luận:** **Không triển khai `ACCOUNT_MODE` cho Claude.** Nếu cần Claude trong tương lai, chỉ tích hợp qua **Claude Console API Key** (`API_MODE`, có thể dùng API credits đi kèm gói Max).

### 2.4. Local AI — Ollama / `llama.cpp` (`LOCAL_MODE`)
- **Giao thức tích hợp:** Cả **Ollama** (`http://127.0.0.1:11434/v1`) và **`llama-server` (`llama.cpp`)** (`http://127.0.0.1:8080/v1`) đều cung cấp chuẩn **OpenAI-compatible `/v1/chat/completions`** và hỗ trợ **Structured Outputs (`response_format: { type: "json_schema" }`)** — khớp trực tiếp với `BaseLLMProvider` và lớp validate Pydantic của AI Gateway hiện tại.
- **Đánh giá trên phần cứng máy đích (RTX 4050 Laptop 6 GB VRAM + 16 GB RAM):**
  - Model tối ưu 100% VRAM (không tràn RAM): **`qwen2.5:7b-instruct-q4_K_M`** (~4.7 GB VRAM, tiếng Việt rất ổn định, JSON schema chính xác, tốc độ ~45–65 tok/s).
  - Model nâng cao (partial GPU+CPU offload): **`qwen2.5:14b-instruct-q4_K_M`** hoặc **`gemma3:12b-it-q4_K_M`** (~8–9 GB tổng, tốc độ ~12–20 tok/s, văn phong tốt hơn cho `P06` viết chương).
- **Bảo mật:** Chỉ cho phép bind loopback (`127.0.0.1` / `localhost`), không gửi dữ liệu ra mạng, `cost_microusd = 0`.

### 2.5. Local Vietnamese TTS Không Mất Phí API (`LOCAL_MODE`)
> **Lưu ý loại trừ bắt buộc:** **Không sử dụng `edge-tts`** vì thư viện này gọi endpoint nội bộ không được Microsoft công bố chính thức, vi phạm điều kiện *"Không sử dụng API nội bộ không được công bố"*.

| Phương án Local TTS (Offline 100%) | Giấy phép | Phần cứng yêu cầu | Tốc độ (truyện 30p ≈ 40k ký tự) | Chất lượng giọng tiếng Việt | Khả năng tích hợp `BaseTTSProvider` |
|---|---|---|---|---|---|
| **1. Piper TTS (VITS ONNX)** — `vi_VN-vais1000-medium.onnx` | MIT / GPL (`piper1-gpl`) | **Chỉ cần CPU** (i5-12450H dư sức, `0 VRAM`) | **~1 – 2 phút** (~15–30x realtime) | Rõ chữ, ổn định, ít lỗi phát âm; ngữ điệu trung bình | **Rất dễ** (gọi `piper.exe` bằng `subprocess` `shell=False`, xuất thẳng PCM WAV 22050Hz) |
| **2. F5-TTS Vietnamese** — `hynt/F5-TTS-Vietnamese-ViVoice` / `Vi-F5-TTS` | MIT / Apache-2.0 | **NVIDIA GPU CUDA** (RTX 4050 6 GB VRAM chạy tốt ở FP16 ~3.5 GB VRAM) | **~6 – 12 phút** (tùy độ dài chunk) | **Rất tự nhiên**, hỗ trợ **zero-shot voice cloning** từ mẫu giọng 5–10s hợp pháp | **Trung bình** (chạy service local HTTP hoặc worker Python riêng; không chạy song song với Ollama GPU để tránh OOM 6 GB VRAM) |

**Khuyến nghị TTS không phí API:** Tích hợp **cả 2 driver trong `LocalTTSProvider`** (chọn qua `voice_profiles.provider = "local_piper"` hoặc `"local_f5tts"`):
- Dùng **Piper TTS** cho kiểm thử nhanh & sản xuất tốc độ cao trên CPU.
- Dùng **F5-TTS Vietnamese** (chạy tuần tự sau khi giải phóng VRAM Ollama) cho thành phẩm truyện audio chất lượng cao không tốn phí TTS API.

---

## 3. Kiến Trúc Tích Hợp 4 Chế Độ Với AI Gateway Hiện Tại

**Nguyên tắc bảo toàn:** Giữ nguyên 100% `AI Gateway` (`backend/app/ai/`), `Story Engine` (`backend/app/story/`), `Quality Engine`, `Approval Gate 3 điểm`, và `Audio Engine` (`backend/app/audio/`). Chỉ mở rộng lớp **Execution Provider & Routing Policy**:

```
Task Route (P01..P13, TTS)
  │
  ├── MOCK_MODE    ──▶ MockProvider / MockTTSProvider (0 USD, simulation=true)
  ├── LOCAL_MODE   ──▶ OllamaProvider / LlamaCppProvider (127.0.0.1) + Piper/F5-TTS (0 USD)
  ├── API_MODE     ──▶ OpenAIProvider / GeminiProvider (API Key trong Windows Vault, budget ledger)
  └── ACCOUNT_MODE ──▶ ChatGPTOAuthProvider (OAuth PKCE `chatgpt.tokens.use.direct` trong Windows Vault,
                       per-app weekly quota guard, 429 cooldown, không fallback ngầm sang API trả phí)
```

### Quy tắc an toàn bắt buộc của kiến trúc 4 chế độ:
1. **Chọn chế độ theo từng công đoạn (Per-Stage Routing):** Bảng `routes` mở rộng cột `execution_mode ∈ {'MOCK','LOCAL','API','ACCOUNT'}` — cho phép ví dụ: `P01–P05, P09` dùng `ACCOUNT_MODE` (ChatGPT Plus) hoặc `API_MODE` (Gemini Free), `P06–P08` dùng `LOCAL_MODE` (Ollama), `TTS` dùng `LOCAL_MODE` (Piper/F5-TTS).
2. **Chống leo thang chế độ (Mode Isolation):**
   - Kịch bản `MOCK` không thể kích hoạt `API_MODE` / `ACCOUNT_MODE` Audio (giữ nguyên luật `409 mode_mismatch`).
   - `ACCOUNT_MODE` hết quota (429 / weekly cap) **tuyệt đối không tự fallback sang `API_MODE` trả phí** trừ khi người dùng bật tường minh `allow_paid_fallback=true` và còn ngân sách.
3. **Quản lý VRAM an toàn (RTX 4050 6 GB):** Khi dùng cả `Ollama` (`LOCAL_MODE` LLM) và `F5-TTS` (`LOCAL_MODE` TTS), worker chạy tuần tự và gửi lệnh unload model Ollama (`keep_alive: 0`) trước khi nạp F5-TTS để tránh tràn 6 GB VRAM.
4. **Hạch toán thống nhất (`usage` & `tts_usage`):** Ghi rõ `execution_mode` (`MOCK | LOCAL | API | ACCOUNT`), `cost_microusd = 0` cho `MOCK` / `LOCAL` / `ACCOUNT` (kèm đếm `input_tokens`, `output_tokens`, `quota_exhausted_events` cho `ACCOUNT_MODE`).

---

## 4. Phân Tích Khả Năng Sản Xuất 5–20 Truyện / Ngày & Chi Phí Dự Kiến

*(Mỗi truyện 30 phút = ~35–55 LLM requests, ~20k–30k output tokens, ~300 TTS segments)*

| Tổ hợp cấu hình | Thời gian / 1 truyện 30p (ước tính trên RTX 4050) | Sản lượng tối đa / 24h | Chi phí API phát sinh | Đánh giá đạt mục tiêu 5–20 truyện/ngày |
|---|---|---|---|---|
| **A. 100% `LOCAL_MODE` (Ollama `Qwen2.5-7B` + Piper TTS)** | ~10–15 phút LLM + ~2 phút Piper = **~15 phút** | **~60–90 truyện/ngày** | **`$0 / tháng`** | **Vượt mục tiêu (5–20/ngày)**; chất lượng văn phong khá (cần tinh chỉnh prompt/QC) |
| **B. 100% `LOCAL_MODE` (Ollama `Qwen2.5-7B` + F5-TTS GPU)** | ~12 phút LLM + ~10 phút F5-TTS = **~22 phút** | **~40–60 truyện/ngày** | **`$0 / tháng`** | **Vượt mục tiêu (5–20/ngày)**; giọng kể rất tự nhiên |
| **C. Hybrid `ACCOUNT_MODE` (ChatGPT Plus cho `P01–P05, P09`) + `LOCAL_MODE` (Ollama `P06–P08` + F5-TTS/Piper)** | ~15–22 phút | **~15–30 truyện/ngày** *(chỉ dùng ~6–8 request ChatGPT/truyện)* | **`$0` ngoài gói Plus ($20/tháng đã có)** | **Tối ưu nhất:** Cốt truyện & QC chất lượng đỉnh từ ChatGPT Plus + không chạm trần quota + `$0` API |
| **D. 100% `ACCOUNT_MODE` (ChatGPT Plus toàn tuyến) + Local TTS** | ~15–25 phút (chịu giới hạn rolling 5h) | **~2–5 truyện/ngày** (trên Plus) | **`$0` ngoài gói Plus** | **Không đủ 20 truyện/ngày** trên gói Plus do 5-hour rolling window & weekly cap |
| **E. `API_MODE` (Gemini Free Tier) + Local TTS** | ~10–15 phút (giới hạn RPM/RPD) | **~1–3 truyện/ngày** *(tùy RPD Free Tier)* | **`$0 / tháng`** | Phù hợp test & sản xuất nhỏ; không đủ 20/ngày nếu RPD thấp |

---

## 5. Danh Sách Module Cần Sửa / Bổ Sung (Khi Được Phê Duyệt)

**Không xóa API Gateway hiện tại, không làm lại Story Engine hay Quality Engine.**

| Nhóm | File / Module | Thay đổi tối thiểu cần thiết |
|---|---|---|
| **AI Gateway — OAuth (`ACCOUNT_MODE`)** | `backend/app/ai/oauth_openai.py` *(mới)* | OAuth 2.0 + PKCE loopback (`dynamic_agent_client`, scope `chatgpt.tokens.use.direct`), lưu/refresh/thu hồi token trong `WindowsVault`. |
| **AI Gateway — Local (`LOCAL_MODE`)** | `backend/app/ai/providers.py` | Thêm `LocalOpenAIProvider` (Ollama / `llama-server`, chỉ cho phép `127.0.0.1`/`localhost`, hỗ trợ `json_schema` và `keep_alive: 0`) và `ChatGPTOAuthProvider`. |
| **AI Gateway — Contracts & Registry** | `backend/app/ai/contracts.py`, `registry.py`, `api.py` | Mở rộng `Provider.kind` thêm `"local_ollama"`, `"local_llamacpp"`, `"openai_account"`; thêm endpoint OAuth start/callback/disconnect (`/api/v1/auth/openai/*`). |
| **Local Vietnamese TTS** | `backend/app/tts/local_piper.py` *(mới)*, `backend/app/tts/local_f5tts.py` *(mới)*, `backend/app/audio/service.py` | Triển khai `PiperTTSProvider` (CPU ONNX, `shell=False`) và `F5TTSLocalProvider` (CUDA local), nối vào `_build_provider()` khi `provider in ("local_piper", "local_f5tts")`. |
| **Database Migration** | `backend/migrations/versions/007_account_local_modes.py` *(mới — chỉ Agent C cấp số)* | Thêm cột `auth_mode` / `base_url` cho `providers` và `execution_mode` cho `routes` (không sửa `001..006`). |
| **Frontend UI** | `frontend/src/pages/ProvidersPage.tsx`, `VoicesPage.tsx`, `ProductionStudioPage.tsx` | Thêm nút **"Đăng nhập với ChatGPT"** (OAuth loopback), cấu hình endpoint Ollama/llama.cpp, chọn giọng **Piper / F5-TTS Local**, và chọn chế độ kết nối theo công đoạn. |
| **Kiểm thử** | `tests/test_account_oauth.py`, `tests/test_local_llm.py`, `tests/test_local_tts.py` | Kiểm thử OAuth PKCE mock, chặn non-loopback local URL, chặn auto-fallback sang API trả phí, Piper/F5-TTS offline + FFprobe. |

---

## 6. Lộ Trình & Thời Gian Triển Khai Đề Xuất (Sau Khi Project Owner Phê Duyệt)

| Giai đoạn | Hạng mục | Thời gian ước tính | Rủi ro chính |
|---|---|---|---|
| **Giai đoạn 1 — `LOCAL_MODE` LLM (Ollama / `llama.cpp`)** | `LocalOpenAIProvider`, JSON schema test, VRAM unload, UI cấu hình | **2 – 3 ngày** | Chất lượng JSON schema tiếng Việt của model 7B (cần test 10 mẫu QC). |
| **Giai đoạn 2 — `LOCAL_MODE` Vietnamese TTS (Piper + F5-TTS)** | `PiperTTSProvider` (CPU) trước, sau đó `F5TTSLocalProvider` (RTX 4050) + FFprobe | **3 – 4 ngày** | Quản lý VRAM 6 GB khi chạy nối tiếp Ollama → F5-TTS; bộ cài model nặng (~1–2 GB). |
| **Giai đoạn 3 — `ACCOUNT_MODE` (Sign in with ChatGPT OAuth)** | OAuth 2.0 PKCE loopback, WindowsVault token refresh, weekly cap / 429 cooldown, UI đăng nhập | **3 – 5 ngày** | Phụ thuộc điều kiện & giới hạn động của `dynamic_agent_client` / rolling window từ OpenAI. |
| **Giai đoạn 4 — Per-Stage Routing UI & Regression QA** | Chọn chế độ theo từng công đoạn (`P01–P13`, `TTS`), migration `007`, full regression + benchmark 5/20 truyện Hybrid | **2 – 3 ngày** | Đảm bảo không làm hồi quy 230 test hiện hữu của V1.1. |
| **Tổng cộng** | **4 giai đoạn hoàn chỉnh (tách PR theo từng giai đoạn)** | **10 – 15 ngày làm việc** | — |

---

## 7. Đề Xuất Quyết Định Cho Project Owner

Trước khi viết bất kỳ dòng code nào, đề nghị Project Owner xác nhận hướng ưu tiên:
1. **Phương án ưu tiên đề xuất (Nhanh nhất & `$0` hoàn toàn):** Triển khai **Giai đoạn 1 (Ollama Local LLM) + Giai đoạn 2 (Piper & F5-TTS Local Vietnamese)** trước (5–7 ngày) để đạt ngay dây chuyền `$0` đạt 5–20 truyện/ngày trên RTX 4050.
2. **Song song hoặc kế tiếp:** Triển khai **Giai đoạn 3 (`ACCOUNT_MODE` — Sign in with ChatGPT OAuth PKCE)** để nâng chất lượng sáng tác/QC bằng gói ChatGPT Plus/Pro sẵn có, kết hợp Hybrid với Local LLM/TTS.
3. **Xác nhận nguyên tắc:** Không triển khai `ACCOUNT_MODE` cho Claude (bị cấm ToS) và không dùng `edge-tts` (API nội bộ không công bố).
