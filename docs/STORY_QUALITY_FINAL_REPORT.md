# Báo cáo Kiểm định Story Engine & Quality Gate (V1.2 Script-Only)

- **Nhánh:** `codex/v12-final-b`
- **Phạm vi:** Kiểm định `backend/app/story/` (`catalog.py`, `pipeline.py`, `quality.py`, `similarity.py`, `validators.py`, `live_review.py`, `live_execution.py`, `local_execution.py`, `local.py`, `schemas.py`) và `docs/MASTER_PROMPT_LIBRARY.md`.

## 1. Prompt P01–P13 & Độ bền Schema (Gemma 3 4B / Account)

- **P01–P13:** Đầy đủ 13 tác vụ trong `docs/MASTER_PROMPT_LIBRARY.md`, nạp và quản lý phiên bản qua `catalog.init()` và `catalog.revise()` (bắt buộc giữ nguyên biến `{{...}}` và kiểm soát `expected_version`).
- **Schema resilience:** `live_execution.wire()` và `live_execution.unpack()` chuyển đổi các `dict` động (`additionalProperties`) sang mảng `{key, value}` tương thích `response_format: {type: "json_schema", strict: True}` trên Ollama (`gemma3:4b`) và Account/OpenAI.
- **Xác thực đầu ra Local:** `LocalOpenAIProvider._execute_generate()` kiểm tra khóa trùng (`_unique_keys`), từ chối `NaN`/`Infinity` (`_invalid_number`), và đối chiếu `Draft202012Validator`. `LocalExecution.run()` xác thực Pydantic `strict=True`, chỉ thử lại tối đa 1 lần khi `TruncatedOutput` (`4096 -> 8192` token) và giữ `_prefix` câu hoàn chỉnh cho `P06`.

## 2. Chống trùng lặp (Anti-Duplication)

- `similarity.py` triển khai đầy đủ:
  - Chuẩn hóa NFC + casefold (`canonical()`).
  - 5-gram Jaccard (`review >= 0.80`, `reject >= 0.95`).
  - SimHash 64-bit kết hợp Jaccard (`simhash_max <= 3` khi `overlap >= 0.65`).
  - `plot()` + `plot_events()` trích xuất dấu vân tay cốt truyện (`premise`, `conflict`, `motive`, `twist`, `events`, `ending`).
  - `compare_library()` đối chiếu toàn bộ truyện đã có trong SQLite và `quality.gate()` chặn xuất nếu kho truyện thay đổi hoặc có `decision != "distinct"`.

## 3. Quality Gate & Chuẩn hóa NFC

- **Ngưỡng đạt:** `validators.THRESHOLD = 85`, chặn tuyệt đối mọi lỗi `high` và `critical` (`validators.BLOCK`).
- **Chặn thiếu/cắt chương:** `local_execution.check_quality()` kiểm tra `P04` đủ số chương theo `count(duration)`, `P06`/`P10` đạt `800–1200` đơn vị khoảng trắng và kết thúc bằng dấu câu `[.!?…][”’"]?\s*$`. `local.final_step()` kiểm tra đủ `ordinal` liên tiếp từ `1..N`.
- **P08–P11 & P12–P13:** `live_review.evaluate()` chạy tuần tự `CHECK -> P08 -> P07 -> P09 -> P11` (tối đa 2 vòng sửa `P10`). `local.final_step()` thực hiện `P12` chuẩn hóa NFC + xóa khoảng trắng cuối dòng, yêu cầu Owner duyệt `WAITING_APPROVAL -> approve()` trước khi chạy `P13`.

## 4. Khoảng trống phát hiện & Xử lý

- **Finding `V12-E01` (HIGH):** `local.py` trước đây chỉ đóng gói 3 tệp (`full_script.txt`, `full_script.json`, `metadata.json`), thiếu `story_bible.json`, `outline.json`, `chapters/`, `quality_report.json`, `manifest.json` và `checksums.json`. Đã đóng bằng module mới `backend/app/story/script_export.py`.
