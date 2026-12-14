# Truyện LOCAL 30 phút · Wave 3 · 14/12/2026

**V12-037 CLOSED (Ollama Local Only)** · **V12-038 PARTIAL (Chạy thật 7 chương, dừng trung thực tại Quality Gate 67/100)**.

## 1. Xác minh Ollama Local Only (`V12-037`)

- Tiến trình `ollama serve` (v0.40.22) chạy với `OLLAMA_NO_CLOUD=1` và `OLLAMA_CONTEXT_LENGTH=32768` tại `http://127.0.0.1:11434`.
- `/api/status` xác nhận `{"cloud":{"disabled":true}}`.
- `/api/tags` xác nhận duy nhất `gemma3:4b` digest `68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7`, không có `remote_host`/`remote_model`.
- Chi phí API: **$0** (`cost_microusd=0`, `simulation=false`, `is_mock=false`, không fallback Paid API).

## 2. Kết quả chạy truyện thật 30 phút (`benchmark_local_story.py --run-one`)

- **Story ID:** `a9b92f549a3e420aa7ef319d5b8006fc`
- **Tên truyện:** *Gốm Vong Sinh*
- **Thể loại:** `Linh dị/quy tắc`
- **Số chương:** `7/7` chương hoàn chỉnh
- **Độ dài thực tế:** `6.545` đơn vị khoảng trắng (`29.376` ký tự)
- **Thời lượng đọc ước tính (230 đơn vị/phút):** `28,46` phút *(chỉ là ước tính theo tốc độ đọc cấu hình, không phải thời lượng audio)*
- **Số liệu đo lường (cộng dồn 121 lượt gọi có usage hợp lệ):**
  - Tổng input tokens: `469.659`
  - Tổng output tokens: `163.222`
  - Tốc độ trung bình: `45,9` output token/giây (một số pha `P01–P07` đạt `50,8–51,9` token/giây)
  - TTFT: `null` (provider JSON non-streaming)
  - Peak RAM hệ thống: `16,87 GB` (`16.871.223.296` bytes)
  - Peak VRAM model: `2,90 GB` (`2.895.065.906` bytes)
  - Số lần retry: `24` (tính cả các lượt trước khi vá lỗi 4B) · Số vòng rewrite `P10`: `2` (tối đa cho phép)
- **Chất lượng & Similarity:**
  - `reviewer_scores` (`P09`): `100/100` (`hook:15, logic:20, character:10, pacing:15, originality:15, emotion:10, audio_prose:10, ending:5`)
  - `total` (sau trừ điểm lỗi từ `P08` & `validators`): **`67/100`** (`critical: 11, high: 15, medium: 7, low: 14`, gồm thiếu tên nhân vật `'Lão Phó Thôn'` ở Chương 6–7 và các nhận xét logic/văn phong từ `P08`)
  - `similarity_matches`: `0`
  - **Trạng thái cuối:** **`BLOCKED`** tại Quality Gate (không hạ chuẩn `<85`, không bỏ qua lỗi `high/critical`, không xuất ZIP).

## 3. Tệp bàn giao cho Owner đọc thử

- Bản thảo đầy đủ 7 chương: `.runtime/local-story-30/sample_preview/gom_vong_sinh_30m_draft.txt`
- Báo cáo chất lượng chi tiết: `.runtime/local-story-30/sample_preview/quality_report.json`
- Benchmark JSON: [real_story_30.json](benchmarks/local_llm/real_story_30.json)
