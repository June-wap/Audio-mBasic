# Kết quả khắc phục V1.2 ngày 18/12/2026

Phạm vi gồm nhánh `codex/audit-local-v12-no-ci`, [báo cáo ban đầu](SYSTEM_AUDIT_2026-12-18.md) và bản mã kiểm tra `93a3ae5`. Chỉ kiểm thử tại máy. Không bật Actions, không gửi nội dung cho dịch vụ suy luận, không tải model hoặc mua credit.

Bản mã 93a3ae5 đạt 320/320 pytest với -W error trong 1.350,47 giây theo pytest, gồm 9/9 Playwright, 0 lỗi, 0 bỏ qua, 0 cảnh báo. Build TypeScript và Vite 7.3.8 đạt, 1.687 module. Ruff 0.13.2 và git diff --check đạt.

## Đối chiếu các phát hiện

| Vấn đề | Kết quả và bằng chứng |
|---|---|
| Nhánh thiếu 5 commit | Merge `3a60345` có đủ `d8b28d6`, `7e725cb`, `2314600`, `d4dc817`, `ffe8ceb`. Kiểm tra từng mã bằng git merge-base --is-ancestor. Giữ UI và OAuth của nhánh kiểm tra. |
| Model Cloud lọt qua bộ lọc | LocalOpenAIProvider kiểm tra tên, loopback, cùng root, trạng thái tắt Cloud, digest và metadata trước khi gửi prompt hoặc unload. Chỉ hai digest đã duyệt của gemma3:4b và qwen2.5:7b-instruct-q4_K_M được phép. Không tự tải hoặc đổi sang API trả phí. |
| Thiếu API | OpenAPI từ 50 lên 66 đường dẫn. Sáu đường dẫn đọc trạng thái dưới đây đều trả 200 với phiên hợp lệ trên ứng dụng chính. Phản hồi mô tả cả trạng thái chưa sẵn sàng của runtime. |
| Danh tính OIDC | Áp dụng mã xác minh từ nhánh dự án tại `786824b` cho OAuth. Kiểm tra chữ ký RS256 với JWKS, issuer, audience, azp, sub, thời gian và nonce. State dùng một lần và cookie gắn với callback. Kiểm thử bằng khóa tạm sinh trong RAM, gồm trường hợp chữ ký bị sửa. Không trả token cho frontend. Tài khoản cũ chưa xác minh phải đăng nhập lại. |
| UI chỉ thử bằng phản hồi giả | Bài Playwright chính mở Account & Local, chờ đủ 6 phản hồi, kiểm tra trạng thái, lưu 14 công đoạn và kiểm tra trên màn hình 390 px. Hai bài riêng vẫn dùng MOCK để thử các trạng thái hạn mức, đăng xuất, thiết bị và phát WAV. |
| Cảnh báo Starlette | Dùng HTTPX ASGITransport và AnyIO để thử API trong tiến trình, giữ session, cookie, header và lifespan. Không tắt cảnh báo. |
| Chất lượng và công suất | Đã gắn kiểm tra chương thiếu độ dài hoặc câu kết, P07, P08, P09 vào bộ thực thi local. Đã bổ sung phép đo bản xuất thực tế. Chưa đủ dữ liệu để nghiệm thu giọng đọc và sản lượng. |

## Khả năng sử dụng sau tích hợp

| API dưới /api/v1 | Phạm vi |
|---|---|
| GET /auth/openai/status | Trạng thái phiên, quyền và thời hạn. Có start, callback và logout. Suy luận Account LIVE vẫn khóa vì chưa xác minh được giới hạn chỉ dùng gói. |
| GET /local-ai/status | Kiểm tra trạng thái Ollama trên loopback. Có lưu cấu hình, thử kết nối và giải phóng model. |
| GET /local-tts/status | Phát hiện Piper và các cặp ONNX/JSON. Dùng chung bộ kiểm tra tệp cho preview và Audio Service. Kiểm tra thay đổi tệp khi dùng cache. |
| GET /local-models/downloads | Danh sách rỗng, enabled=false. Yêu cầu tải hoặc cài từ Internet bị chặn với HTTP 403. Không có tác vụ tải cần hủy. |
| GET /routes/stages | Lưu bằng PUT, kiểm tra đủ P01–P13 và TTS, từ chối API trả phí và fallback. Đây là cấu hình V1.2. Job V1.1 vẫn dùng cấu hình riêng. |
| GET /system/resources | CPU và RAM qua Windows, GPU và VRAM qua NVML nếu có. Không suy đoán trạng thái lease GPU khi chưa có dữ liệu. |

Tệp cấu hình lưu tại thư mục dữ liệu local, ngoài Git. Giao diện Voice Profile dùng mã provider `local`. Piper đọc `data/tools/piper/piper.exe` và cặp `data/models/piper/<voice_id>.onnx`, `<voice_id>.onnx.json`. Phiên bản này chưa hỗ trợ F5-TTS hay llama.cpp. Không thay đổi phê duyệt kịch bản và phê duyệt chạy LIVE.

## Chất lượng và sản lượng

- Bộ thử MOCK xử lý 5/10/20 lượt. Lô 20 hoàn tất 20 lượt xuất, dùng lại kịch bản tham chiếu, có 0 truyện độc lập được duyệt. Bài FFmpeg ngắn dùng âm thanh dài 2,5 giây, có 180 lần trúng cache trên 200 đoạn ở lô 20.
- FFprobe xác nhận MP3 mono 24 kHz dài 30/45/60 phút với sai lệch 0 ms. Nguồn âm thanh mô phỏng không đo phát âm hay ngữ điệu tiếng Việt.
- Chạy `.venv\Scripts\python.exe backend/app/local_capacity.py` trên SQLite ở chế độ chỉ đọc. Trong 24 giờ gần nhất có **0 bản xuất local đủ điều kiện**. Công cụ đếm các lượt bắt đầu và kết thúc trong cửa sổ đo, tối thiểu 30 phút, được duyệt, có manifest LIVE, dùng giọng local, chi phí bằng 0, có cờ xác minh FFprobe và phụ đề trong thời lượng. Đối chiếu SHA-256 của manifest, MP3, SRT và ASS. Loại trùng truyện và mã băm kịch bản.
- Máy chưa có binary Piper và cặp tệp giọng trong dự án. Chưa kiểm chứng toàn tuyến từ viết kịch bản bằng model thật đến nghe giọng thật. Để nghiệm thu cần nguồn giọng được phép dùng, kiểm duyệt nội dung, nghe đầu/giữa/cuối, kiểm tra phát âm và đo 5 rồi 20 truyện độc lập trong 24 giờ. Vẫn giữ duyệt thủ công.

## Kiểm tra lại tại máy

```powershell
npm.cmd --prefix frontend run build
.venv\Scripts\python.exe -m pytest -q -W error --tb=short --durations=10
.venv\Scripts\python.exe backend/app/local_capacity.py
git diff --check e9e9bbd..HEAD
```

Playwright chạy qua pytest với Edge headless. Ruff 0.13.2 từ bộ nhớ đệm dự án kiểm tra backend, tests và manage.py. Không đưa log, XML, dữ liệu dự án, token hay mã định danh cá nhân vào báo cáo.
