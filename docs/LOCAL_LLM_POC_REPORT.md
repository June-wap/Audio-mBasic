# LOCAL LLM REAL HARDWARE POC REPORT (`V12-006`)

- **Ngày thực hiện:** 2026-12-14
- **Agent:** Agent D — Local LLM Real Hardware Benchmark
- **Baseline:** `f0cd762` (`feat(v1.2-poc): bootstrap Account Mode OAuth PKCE, Local LLM, Local Piper TTS, and GPU coordinator`)
- **Branch:** `feature/v1.2-local-llm`
- **Runtime cục bộ:** `Ollama v0.40.22` (`http://127.0.0.1:11434`, 100% loopback, `$0` chi phí API)
- **Phê duyệt tải model:** Đã xin và nhận phê duyệt tường minh từ Project Owner trước khi cài `Ollama` và tải 2 model (`qwen2.5:7b-instruct-q4_K_M` 4.7 GB, `gemma3:4b` 3.4 GB).

---

## 1. Kết Luận Tóm Tắt (Executive Verdict)

> [!IMPORTANT]
> - **Bác bỏ giả định lý thuyết `45–65 tok/s` cho Qwen 7B Q4 trên máy đích:** Trên `RTX 4050 Laptop 6 GB` chạy Windows 11 WDDM, `qwen2.5:7b-instruct-q4_K_M` **không vừa 100% VRAM** (chỉ offload `81.5%` ở 4K và giảm còn `70.2%` ở 16K). Tốc độ sinh thực tế chỉ đạt **`9.91 tok/s` (4K) → `7.91 tok/s` (8K) → `2.49 tok/s` (16K)**, kèm lỗi trộn tiếng Trung/Anh khi viết truyện tiếng Việt và chỉ đạt **1/4** bài kiểm tra JSON Schema.
> - **Model thay thế `gemma3:4b` đạt PoC kỹ thuật trên phần cứng thật:** Nằm gọn **100% VRAM** ở cả `4K / 8K / 16K` (`2748.9–2760.9 MiB` Ollama VRAM), đạt **`55.68 / 54.45 / 52.48 tok/s`**, vượt qua **4/4 JSON Schema (`P01/P03/P06/P07`)** qua bộ `wire()`/`unpack()` chuẩn Story Engine, viết **100% tiếng Việt thuần** và đạt **7/7** tiêu chí nhất quán cơ bản (`P03 → Ch1 → P07 → Ch2`). Tuy nhiên vẫn có lỗi nhỏ về diễn đạt/kết thúc hụt nên **chưa đủ chất lượng chạy full-auto độc lập** (cần Quality Engine `P08/P09` hoặc kiến trúc Hybrid).
> - **KHÔNG tuyên bố đạt 20 truyện/ngày:** Chưa chạy benchmark toàn tuyến (1 truyện 30 phút đầy đủ = 15–20 chương + `P08/P09/P10/P11` + Local TTS Piper/F5-TTS + FFmpeg + Quality Gate).

| Hạng mục kiểm chứng | `qwen2.5:7b-instruct-q4_K_M` | `gemma3:4b` | Trạng thái |
|---|---:|---:|---|
| GPU Offload (4K / 8K / 16K) | `81.5% / 75.9% / 70.2%` | **`100.0% / 100.0% / 100.0%`** | Thực đo `/api/ps` |
| Tốc độ sinh (4K / 8K / 16K) | `9.91 / 7.91 / 2.49 tok/s` | **`55.68 / 54.45 / 52.48 tok/s`** | Thực đo stream |
| Unload VRAM (`keep_alive: 0`) | `0.828s` (`4088 → 17 MiB`) | `0.683s` (`4016 → 17 MiB`) | **PASS** |
| JSON Schema ASF (`P01/P03/P06/P07`) | `1/4` (`P07` pass; 3 lỗi cắt chuỗi) | **`4/4` (100% PASS)** | Thực đo Pydantic `strict=True` |
| Viết truyện tiếng Việt | **KHÔNG ĐẠT** (lẫn tiếng Trung & Anh) | **ĐẠT PoC** (100% tiếng Việt, cần QC) | Đánh giá văn bản thật |
| Nhất quán đa lượt (`P03→Ch1→P07→Ch2`) | **FAIL** (lỗi JSON ở `P07`, Ch1 lẫn Trung) | **7/7 checks** (có cắt hụt cuối Ch2) | Thực đo 4 bước |
| Faults (`model_unavailable`, `timeout`, `recover`) | **PASS** | **PASS** | Thực đo trên Ollama thật |
| GPU Lease Handoff (`GPUCoordinator` Agent C) | **`0.395s`** (`4110 → 17 MiB`, `/api/ps = 0`) | — | **PASS** |

---

## 2. Xác Minh Cấu Hình Phần Cứng Thực Tế

Đo trực tiếp trước khi chạy benchmark (2026-12-14 08:35–08:51):

| Thành phần | Thông số đo thực tế | Ghi chú kỹ thuật |
|---|---|---|
| **GPU** | `NVIDIA GeForce RTX 4050 Laptop GPU` | **6141 MiB VRAM** (baseline dùng `17 MiB`), TGP `75W`, Driver `591.59`, CUDA `13.1`, chế độ **WDDM** |
| **CPU** | `12th Gen Intel(R) Core(TM) i5-12450H` | 8 cores / 12 logical processors |
| **RAM** | `15.73 GiB` (`16104.5 MiB`) tổng | **Baseline chỉ trống `3.24–3.35 GiB`** (`~12.48 GiB` đang bị Edge/TiWorker/Defender/nền chiếm) — rủi ro swap/OOM cao khi model tràn CPU |
| **Ổ đĩa** | `C:` trống `94.07 GB` / `D:` trống `17.68 GB` | Ollama lưu model tại `%USERPROFILE%\.ollama\models` trên ổ `C:` |
| **OS** | Windows 11 Home Single Language `10.0.26300` | WDDM giới hạn VRAM khả dụng cho Ollama ở mức ~`4.0–4.1 GiB` thực tế |

---

## 3. Benchmark Context `4K / 8K / 16K`, `tok/s`, `TTFT`, `RAM`, `VRAM` và `Unload`

Đo qua Ollama native `/api/chat` (`stream: true`, `num_predict: 256`, `temperature: 0.7`), kết hợp `/api/ps` và `nvidia-smi`:

### 3.1. `qwen2.5:7b-instruct-q4_K_M` (4.7 GB)

| Context (`num_ctx`) | Prompt tok | Output tok | Load (s) | TTFT (s) | Prompt eval (tok/s) | Gen (tok/s) | Ollama VRAM / Tổng (MiB) | GPU Offload | `nvidia-smi` VRAM (MiB) | RAM Used / Free (MiB) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **4096** *(cold)* | 2,482 | 183 | 57.50 | 147.20 | 27.81 | **9.91** | 3,994.8 / 4,903.5 | **81.5%** | 4,124 | 14,779 / 1,326 |
| **8192** | 5,650 | 167 | 14.73 | 31.92 | 348.67 | **7.91** | 3,907.6 / 5,151.5 | **75.9%** | 4,040 | 14,360 / 1,745 |
| **16384** | 11,492 | 173 | 14.97 | 25.57 | 1,135.18 | **2.49** | 3,952.8 / 5,631.5 | **70.2%** | 4,088 | 14,462 / 1,642 |

- **Phân tích:** Trên Windows WDDM với RTX 4050 6 GB, Ollama chỉ giữ được tối đa ~`3.9–4.0 GiB` VRAM cho trọng số + KV-cache của Qwen 7B. Phần tràn `0.9–1.7 GiB` bị đẩy sang CPU/RAM (làm RAM trống tụt xuống chỉ còn `1.3–1.7 GiB`) → nghẽn băng thông PCIe/RAM làm tốc độ tụt xuống `2.49–9.91 tok/s`.
- **Unload (`keep_alive: 0`):** `0.828s` (Pass 1) và `0.676s` (Pass 2), VRAM thu hồi từ `4,088 MiB → 17 MiB` (giải phóng `4,071 MiB`), RAM giảm từ `14,458 → 11,863 MiB`, `/api/ps = 0`.

### 3.2. `gemma3:4b` (3.4 GB)

| Context (`num_ctx`) | Prompt tok | Output tok | Load (s) | TTFT (s) | Prompt eval (tok/s) | Gen (tok/s) | Ollama VRAM / Tổng (MiB) | GPU Offload | `nvidia-smi` VRAM (MiB) | RAM Used / Free (MiB) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **4096** *(cold)* | 2,341 | 256 | 52.20 | 68.20 | 149.31 | **55.68** | 2,748.9 / 2,748.9 | **100.0%** | 3,764 | 13,190 / 2,915 |
| **8192** | 5,349 | 256 | 7.56 | 9.58 | 3,108.71 | **54.45** | 2,752.9 / 2,752.9 | **100.0%** | 3,848 | 13,092 / 3,013 |
| **16384** | 10,896 | 256 | 7.15 | 10.73 | 3,411.67 | **52.48** | 2,760.9 / 2,760.9 | **100.0%** | 4,016 | 13,046 / 3,059 |

- **Phân tích:** `gemma3:4b` nằm gọn **100% trong GPU** ở cả 3 mốc `4K / 8K / 16K`, không tràn RAM hệ thống (RAM trống giữ ổn định ~`3.0 GiB`), duy trì tốc độ sinh **`52.48–55.68 tok/s`** và prompt prefill **`3,109–3,412 tok/s`** khi warm.
- **Unload (`keep_alive: 0`):** `0.683s` (Pass 1) và `0.655s` (Pass 2), VRAM thu hồi từ `4,016 MiB → 17 MiB` (giải phóng `3,999 MiB`), `/api/ps = 0`.

---

## 4. Kiểm Tra JSON Schema Thực Tế (Story Engine `P01`, `P03`, `P06`, `P07`)

Sử dụng đúng đường dẫn chuyển đổi schema của AI Story Factory (`backend/app/story/live_execution.py`: `wire(spec, defs)` → `LocalOpenAIProvider.generate()` với `response_format: {type: "json_schema", strict: true}` → `unpack()` → `Pydantic.model_validate(..., strict=True)`):

| Task | `gemma3:4b` | `qwen2.5:7b-instruct-q4_K_M` |
|---|---|---|
| **P01 (`Ideas` — 3 ý tưởng)** | **PASS** (`29.69s`, `1,008` out tok, `33.96 tok/s`) | **FAIL** (`JSONDecodeError: Unterminated string` tại char 4673 — chạm `max_tokens=1400`) |
| **P03 (`Bible` — Fixed + State)** | **PASS** (`22.50s`, `966` out tok, `42.94 tok/s`) | **FAIL** (`JSONDecodeError: Unterminated string` tại char 1715 — chạm `max_tokens=1600`) |
| **P06 (`Chapter` — Chương truyện)** | **PASS** (`15.11s`, `722` out tok, `47.79 tok/s`) | **FAIL** (`JSONDecodeError: Unterminated string` tại char 28 — chạm `max_tokens=2048`) |
| **P07 (`Memory` — State Delta)** | **PASS** (`16.00s`, `569` out tok, `35.56 tok/s`) | **PASS** (`34.17s`, `770` out tok, `22.53 tok/s`) |

**Lưu ý kỹ thuật phát hiện khi test schema:**
- `Pydantic.model_json_schema()` sinh `$defs`/`$ref` sẽ bị `backend/app/ai/contracts.py:local_schema()` từ chối (`Only inline schemas supported`). Khi tích hợp `LocalOpenAIProvider` vào Story Engine, **bắt buộc đi qua `wire()`/`unpack()`** tương tự `LiveExecution` của V1.1.

---

## 5. Đánh Giá Viết Truyện Tiếng Việt & Tính Nhất Quán Nhân Vật / Cốt Truyện Dài

Kịch bản kiểm thử đa lượt (`P03 Bible` → `P06 Chương 1` → `P07 Memory` → `P06 Chương 2`) với 7 ràng buộc cố định (*Minh An mang máy ghi âm Sony màu bạc, sợ độ cao; Ông Toàn 62 tuổi khập khiễng chân trái; đảo Hòn Sương không có sóng điện thoại; hộp sắt khóa mật mã 4 chữ số*):

### 5.1. `qwen2.5:7b-instruct-q4_K_M` — **KHÔNG ĐẠT**
- **Lỗi trộn ngôn ngữ nghiêm trọng (Code-switching):**
  - Ở context sweep 4K/16K: lẫn từ tiếng Anh giữa câu tiếng Việt (`"reverberating qua sương mù dày đặc"`, `"Cánh cửa nặng nề creaking"`).
  - Ở `P06 Chương 1` (khi ép JSON Schema): ngay câu mở đầu **chuyển hẳn sang tiếng Trung** (`"Trời đêm buông xuống, mây厚重的夜幕已经垂落，乌云密布..."`) và chèn ghi chú meta tiếng Trung ở cuối chuỗi.
- **Nhất quán đa lượt:** Gãy chuỗi ở bước `P07` (`JSONDecodeError: Unterminated string`).

### 5.2. `gemma3:4b` — **ĐẠT PoC (Cần QC / Hybrid)**
- **Tiếng Việt thuần:** `Ch1` (`435` từ, `24.36s`) và `Ch2` (`371` từ, `13.87s`) viết **100% tiếng Việt**, không lẫn tiếng Trung hay tiếng Anh trong lời kể; nhịp câu khá tự nhiên, phù hợp đọc audio.
- **Nhất quán 7/7 tiêu chí:** Giữ đúng `Minh An`, `Ông Toàn`, `máy ghi âm Sony màu bạc`, `sợ độ cao`, `hộp sắt mật mã`, `khập khiễng chân trái`, và `mất sóng điện thoại`.
- **Hạn chế chất lượng thực tế cần khắc phục trước khi sản xuất:**
  1. **Cắt hụt ở cuối Ch2:** Kết câu bỏ lửng (`"...một chi tiết nhỏ mà thuyền trưởng Phong đã nói: "`) và trường `summary` chỉ trả về `", "`.
  2. **Lỗi diễn đạt / logic nhẹ:** Một số cụm từ gượng (`"cô cô đơn"`, `"Minh An hờn dại"`, `"thử các số theo thứ tự ABC"` cho khóa 4 chữ số), và vài giá trị kỹ thuật tiếng Anh (`"no keys"`, `"key_7"`) trong trường `P07`.
  3. **Độ dài chương:** Mới đạt ~`371–435` từ/chương (dưới mục tiêu ~1,000 từ/chương của truyện 30 phút); cần tinh chỉnh prompt và giữ `P08/P09` QC hoặc dùng mô hình **Hybrid** (`ACCOUNT_MODE`/`API_MODE` cho `P01–P05, P09`; `gemma3:4b` cho nháp/khối lượng lớn có kiểm duyệt).

---

## 6. Kiểm Tra Lỗi Thực Tế (`Timeout`, `OOM`, `Model Unavailable`, `Recovery`) & GPU Lease (Agent C)

### 6.1. Kết quả kiểm thử trên Ollama thật
- **`model_unavailable`:** Gọi `asf-nonexistent-model:99b` → trả đúng `Fault(code="model_unavailable", status=404)`.
- **`timeout`:** Đặt `timeout=0.05s` khi sinh văn bản dài → trả đúng `Fault(code="timeout", status=504)`.
- **`recovery`:** Gọi `prov.recover(model)` ngay sau lỗi timeout → `unloaded=True`, `recovered=True`, health check loopback bình thường.
- **`OOM`:** Trên phần cứng thật, `qwen2.5:7b` không crash OOM nhờ Ollama tự động spill 18.5%–29.8% sang RAM, nhưng làm RAM trống tụt còn `1.3 GiB` (tiệm cận OOM hệ thống). Logic phân loại `Fault(code="local_oom", status=507)` khi runtime trả lỗi `out of memory` / `requires more system memory` / `cudaMalloc` đã được kiểm thử đơn vị trong `tests/test_local_llm.py`.

### 6.2. Phối hợp Agent C kiểm tra GPU Lease (`GPUCoordinator`)
Kiểm thử thực tế trên `RTX 4050 6 GB` bằng `LocalOpenAIProvider(..., gpu_coordinator=GPUCoordinator())`:
1. `LocalOpenAIProvider.generate()` tự giữ slot `llm_local` → VRAM tăng lên **`4,110 MiB`**; yêu cầu `coord.acquire("tts_f5", blocking=False)` bị chặn bằng `GPUBusyError` (đã xác minh ở unit test đa luồng).
2. Khi LLM nhả slot và `coord.acquire("tts_f5")` chạy → unload hook tự động gửi `keep_alive: 0` mất **`0.395s`** → `nvidia-smi` xác nhận VRAM giảm về **`17.0 MiB`**, `/api/ps = 0` trước khi `tts_f5` chiếm GPU.

**Kiến nghị chuyển cho Agent C (`backend/app/core/gpu_coordinator.py`):**
- `GPUCoordinator` hiện dùng `threading.Lock` (chỉ khóa trong cùng 1 tiến trình Python). Vì API Server và Worker trong AI Story Factory có thể chạy ở 2 process riêng, đề nghị Agent C nâng cấp sang **cross-process file lock + lease TTL** và gọi `unload_model(..., verify_evicted=True)` trước khi cấp GPU cho `tts_f5`.

---

## 7. Xử Lý `V12-006` & Các Finding Tích Hợp

### Đã hoàn tất trong phạm vi Agent D
1. **Hardening [local_llm.py](file:///d:/Tool%20T%E1%BA%A1o%20Audio/backend/app/ai/local_llm.py):**
   - Bắt và phân loại đầy đủ `httpx.TimeoutException` (`timeout`, 504), `httpx.HTTPError` (`local_unavailable`, 503), HTTP 404/missing (`model_unavailable`, 404), OOM (`local_oom`, 507), HTTP 503 (`local_busy`, 503), JSON hỏng (`invalid_response`, 502).
   - Bổ sung `health()`, `loaded_models()` (`/api/ps`), `unload_model(..., verify_evicted=True)`, `recover()`, và tích hợp tùy chọn `GPUCoordinator` (Agent C).
   - **Bảo mật `LOCAL_MODE`:** Phát hiện Ollama `0.40.22` mặc định liệt kê model `glm-5.3-flash:cloud` trong `/v1/models` — đã bổ sung bộ lọc loại bỏ và chặn mọi model hậu tố `:cloud` để đảm bảo 100% không gửi dữ liệu ra mạng.
2. **Kiểm thử [test_local_llm.py](file:///d:/Tool%20T%E1%BA%A1o%20Audio/tests/test_local_llm.py):** Đủ 5 nhóm test offline (`loopback`, `timeout/unavailable/oom/missing/busy/invalid_json`, `JSON schema + unload + recover`, `GPUCoordinator lease handoff`, `block :cloud`).

### Finding chuyển Agent C (Migration `007` & AI Gateway)
- **Model Name Regex (`contracts.py` & `providers.py:discover`):** Pattern `Name` hiện tại (`^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,119}$`) **từ chối dấu `:`**, trong khi toàn bộ tag model Ollama đều chứa dấu `:` (`gemma3:4b`, `qwen2.5:7b-instruct-q4_K_M`). Cần mở rộng regex chấp nhận `:` cho `LOCAL_MODE` khi nối vào AI Gateway.

---

## 8. Đề Xuất Bước Tiếp Theo (Trước Khi Tuyên Bố Sản Lượng)

1. **Chọn `gemma3:4b` làm model mặc định PoC cho RTX 4050 6 GB** (thay vì `qwen2.5:7b-instruct-q4_K_M`).
2. **Thử nghiệm thêm model trung gian (nếu được phê duyệt sau):** Ví dụ `qwen3:4b` (tắt thinking) hoặc `gemma3:4b` bản Q6_K/Q8_0 (nếu vừa ≤ 4.0 GiB WDDM) để cải thiện độ chặt ngôn từ và khắc phục lỗi hụt câu cuối.
3. **Chưa tuyên bố đạt 20 truyện/ngày** cho đến khi tích hợp hoàn chỉnh và chạy benchmark toàn tuyến 1 truyện 30 phút + 5 truyện liên tiếp (Local LLM + Quality Gate + Local Piper/F5-TTS + FFmpeg).
## 9. Cập nhật 14/12/2026 · V12-011 và P1

Chọn gemma3:4b mặc định cho RTX 4050 6 GB. Qwen 2.5 7B là tùy chọn. Không tải model. Theo [Ollama FAQ](https://docs.ollama.com/faq), đặt OLLAMA_NO_CLOUD=1 cho tiến trình serve hoặc disable_ollama_cloud=true trong ~/.ollama/server.json rồi khởi động lại. Lọc hậu tố trong PoC cũ không đủ. Cổng mặc định khi đo báo Cloud chưa tắt, provider từ chối gửi prompt. Chỉ dùng cùng máy chủ loopback, kiểm tra /api/status và digest đã ghim từ hai bản cài được duyệt trong /api/tags mỗi lần sinh hoặc unload. Máy chủ thiếu bằng chứng bị chặn, kể cả llama.cpp chưa có cơ chế xác minh tương ứng.

Ollama 0.40.22 chạy riêng với Cloud tắt bằng env và HTTP(S) proxy trỏ cổng đóng. Hai lượt Gemma hoàn tất và xác nhận unload. Lượt 1 mất 7,38 s (23/5 token), không khớp câu mong đợi. Lượt 2 đổi chỉ dẫn lặp nguyên văn, 7,23 s (29/3), khớp Xin chào. Chưa cách ly mạng ở cấp hệ điều hành. Máy chủ mặc định không bị sửa. Dữ liệu PoC rút gọn ở benchmarks/local_llm, bản gốc lưu riêng ngoài Git.

## 10. P2 và bàn giao Agent C · 14/12/2026

- LocalExecution trong backend/app/story/local_execution.py triển khai Execution cho P01–P11. Không cấu hình gateway hoặc fallback. P06 bị giới hạn token được thử lại một lần (4.096 → 8.192). Nếu có câu hoàn chỉnh, bắt buộc giữ nguyên đoạn đầu và trả lại cả JSON. Không lưu bản dang dở. Sai schema, sai trạng thái, hụt câu hoặc cắt lần hai đều chặn. attempts ghi task, số lần thử từ 0, token vào/ra, giây và lý do dừng khi stop hoặc length.
- Giữ điều kiện P06 từ 800 đến 1.200 đơn vị, kiểm tra P07 theo timeline, nhân vật, quy luật và nút thắt cuối. P08 dùng cả validators.validate(live=True). P09 áp dụng validators.passed, ngưỡng 85 và chặn high/critical. Đây là kiểm thử cấu trúc MOCK 7 chương. Không suy ra chất lượng sáng tác.
- Agent C cần nối LocalExecution vào route LOCAL duy nhất, tách khỏi MOCK/LIVE, gọi P09 trước duyệt và giữ giới hạn hai vòng P10. Khi hợp nhất d8b28d6 cần giữ policy cấm fallback của Agent C cùng kiểm tra phía server và digest của D. Test discovery cũ chỉ giả lập /v1/models cần chuyển sang /api/status và /api/tags.
- GPUCoordinator(lease_path=...) phải dùng cùng một đường dẫn tuyệt đối trong runtime của dự án cho mọi worker. Mỗi tiến trình cần đăng ký hook thu hồi của cả hai slot. Thiếu hook khi đổi slot hoặc /api/ps lỗi sẽ chặn. Cấu hình không truyền đường dẫn vẫn chỉ khóa trong tiến trình. Đã thử bằng hai tiến trình Windows, chưa thử với F5 thật.
- Pytest provider và contract 24/24, Playwright 6/6, npm run build đạt. Chưa chạy truyện thật 30 phút vì Agent C chưa nối route. Chưa có điểm QC thật, đánh giá người đọc, số liệu toàn tuyến hoặc batch 5/10/20. Không công bố năng suất.

## 11. Đồng bộ với Agent C · 14/12/2026

Đã tích hợp commit d8b28d6 của Agent C trên nhánh D và xử lý xung đột provider nêu ở mục 10. Giữ policy cấm fallback trong registry, mã lỗi cloud_model_forbidden, kiểm tra Cloud và digest trước khi gọi model. Kiểm thử policy, gateway, provider và contract đạt 76/76. Trên Gemma thật, ép P06 dừng ở 16 token đã nhận TruncatedOutput sau 10,98 giây và xác minh unload. Xem [số đo](benchmarks/local_llm/smoke_20261214.json). Việc nối route, kiểm tra khi ngắt mạng hoàn toàn và benchmark P3 vẫn còn mở.
