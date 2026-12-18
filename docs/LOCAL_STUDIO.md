# Xưởng Local trên Windows x64

## Khởi động

- Với gói ZIP, giải nén vào thư mục mới. Cần Python 3.12 x64 và trình khởi chạy py có sẵn. Chạy SETUP_KIT.bat để kiểm tra SHA-256 và dựng môi trường từ các thư viện kèm theo. Không ghi đè môi trường có sẵn.
- Với mã nguồn, dùng môi trường dự án đã cài hoặc INSTALL_OFFLINE.bat khi đã có uv, bộ nhớ đệm và Python 3.12. Để dựng lại giao diện và chạy pytest gồm Playwright, dùng CHECK_LOCAL.bat trong mã nguồn với Node, Edge và các phụ thuộc đã có tại máy.
- Mở STUDIO.bat và chọn Xưởng Local. START.bat hiển thị lỗi khởi động. STOP.bat dừng dịch vụ. Địa chỉ mặc định là http://127.0.0.1:8765. Giữ dịch vụ chạy trong thời gian hẹn lịch.
- Trước khi mở dữ liệu cũ, dừng phiên cũ và giữ nguyên bản gốc. Khi đổi phiên bản schema, trình khởi động sao lưu SQLite và workspace vào data/backups, kiểm tra toàn vẹn rồi mới nâng cấp. Nếu không kiểm tra được, dừng và xem lỗi qua START.bat.

## Tài nguyên do chủ dự án cung cấp

- Dùng Ollama trên máy với Cloud tắt và model khớp digest được duyệt trong backend/app/ai/local_llm.py. Xưởng chặn tạo tác vụ nếu chưa xác minh. Chọn model phụ đã xác minh cho P08 và P10 nếu có. Hồ sơ lưu chỉ dùng khi đủ 14 bước LOCAL.
- Đặt Piper và các thư viện đi kèm ở data/tools/piper/piper.exe. Đặt cặp data/models/piper/ten-giong.onnx và ten-giong.onnx.json có quyền sử dụng. Cần FFmpeg và FFprobe trên máy để xuất audio.
- Tùy chọn nhận dạng tiếng Việt bằng data/tools/whisper/whisper-cli.exe và data/models/whisper/ggml-base.bin. Chỉ số so khớp từ hỗ trợ nghe soát, chưa đo chất lượng giọng. Các công cụ và model trên không kèm trong ZIP.

## Kiểm tra giọng và khôi phục

Chọn giọng mặc định trong cấu hình, sau đó chạy CHECK_VOICE.bat. Lệnh thử một câu tiếng Việt cố định và tạo thư mục mới trong outputs. Mở report.json để xem tín hiệu và nghe sample.wav nếu tạo thành công. Khi có Whisper và FFmpeg, báo cáo có thêm phần trăm giống nhau giữa hai chuỗi từ. WAV_OK chỉ xác nhận dạng sóng qua kiểm tra tự động.

Để sao lưu đầy đủ, dừng ứng dụng rồi chạy BACKUP.bat. Để thử khôi phục, chạy `.venv\Scripts\python.exe manage.py restore-copy TEN_THU_MUC` với tên thư mục con của data/backups có checksums.json. Lệnh kiểm tra tệp, SQLite và liên kết dữ liệu rồi in đường dẫn bản sao ở data/recovered. Dữ liệu đang dùng vẫn giữ nguyên. Khi thử bản sao bằng biến ASF_DATA, kiểm tra lịch hẹn trước khi bật worker.

## Nghiệm thu

1. Chọn chủ đề, thể loại và một truyện 30 phút. Có thể nhập kế hoạch P01–P05 theo cấu trúc JSON hoặc dùng model viết tại máy. Duyệt từng bước hoặc để worker chạy đến lúc cần duyệt.
2. Kiểm tra trạng thái nhân vật, diễn biến, lỗi dẫn chứng và điểm chất lượng. Chỉ duyệt bản đúng phiên bản. Xuất ZIP kịch bản rồi chủ động tạo audio bằng giọng đã chọn.
3. Nghe đầu, giữa, cuối và mọi đoạn có cảnh báo. Đối chiếu văn bản, dạng sóng, phụ đề và âm lượng. Ghi nhận lỗi phát âm, tên riêng và cảm xúc. Tạm dừng tăng tải nếu có lỗi nghiêm trọng.
4. Khi bản đầu đạt, chạy lô 5, 10, 20 theo thứ tự. Đếm truyện khác nhau trong 24 giờ có MP3 từ 30 phút, phụ đề đúng thời lượng, checksum khớp và chi phí bằng 0. Chạy .venv\Scripts\python.exe -m backend.app.local_capacity để xem kết quả. Số tác vụ đã đặt và dữ liệu MOCK không chứng minh năng suất.
