# Báo cáo B14 Script Export (`V12-E01`)

- **Module mới:** `backend/app/story/script_export.py`
- **Kiểm thử:** `tests/test_script_export_b14.py`

## 1. Cấu trúc gói xuất B14

`build_b14_package()` và `build_b14_from_story()` tạo gói ZIP (`ZIP_DEFLATED`) gồm đầy đủ các thành phần Script-Only:

- `full_script.txt` (chuẩn hóa NFC bằng `normalize_nfc()`)
- `full_script.json` (chứa `chapters`, `full_script` khớp `full_script.txt`, `units`, `sha256`)
- `story_bible.json`
- `outline.json`
- `chapters/chapter_01.txt` .. `chapters/chapter_NN.txt` (mỗi chương chuẩn hóa NFC)
- `quality_report.json`
- `metadata.json` (`package_version: "V1.2-B14"`, `score`, `units`, `sha256`, `attempts`, `cost`)
- `manifest.json` (danh sách tệp, `prompt_versions`, `cost_microusd`)
- `checksums.json` (SHA-256 của toàn bộ tệp nội dung trong gói)

## 2. Cơ chế chặn & Xác minh (`verify_b14_package`)

- **Pre-export gates (`validate_export_inputs`):**
  - Chặn nếu chưa duyệt (`approval_gate`, HTTP `409`) hoặc có chương bị sửa chưa kiểm lại (`stale_from`).
  - Chặn thiếu chương, sai thứ tự `ordinal`, chương rỗng hoặc bị cắt dở câu (`incomplete`, HTTP `409`).
  - Chặn thiếu `story_bible` hoặc `outline` không khớp số chương (`missing`, HTTP `409`).
  - Chặn điểm chất lượng `< 85`, `passed != True`, `state_valid != True`, hoặc còn lỗi `high`/`critical` (`quality`, HTTP `409`).
- **ZIP Verifier (`verify_b14_package`):**
  - Kiểm tra CRC (`testzip()`), chặn path traversal (`..`, `/`, `\`, `:`), chặn tệp media ngoài phạm vi (`.mp3`, `.wav`, `.srt`, `.ass`, `.mp4`).
  - Đối chiếu SHA-256 từng tệp với `checksums.json`, khớp `full_script.json` với `full_script.txt`, và xác minh lại Quality Gate `>= 85`.

## 3. Tích hợp vào `local.py`

`script_export.py` được tách mô-đun độc lập với adapter `build_b14_from_story(q, story, outline=..., quality_report=..., prompts=..., model=..., normalized_bytes=...)` để Lead đấu nối trực tiếp vào `local.final_step(..., "P13")`.

## 4. Kết quả kiểm thử

- `tests/test_script_export_b14.py` + `tests/test_script_local.py`: **9/9 passed** (Python 3.12.10, `pytest-9.2.0`, 5.92s).
- Baseline hồi quy trước đó (`test_script_local.py`, `test_quality.py`, `test_story_similarity.py`, `test_story.py`): **29/29 passed**.
