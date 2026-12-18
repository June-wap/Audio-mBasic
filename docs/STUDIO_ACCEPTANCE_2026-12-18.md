# Báo cáo nghiệm thu Xưởng Local ngày 18/12/2026

## Kiểm thử cuối

CHECK_LOCAL.bat đã build 1.688 module và chạy 497/497 ca đạt trong 980,89 giây, gồm 10 ca Playwright. Hai ca mới cho công cụ thử giọng chạy riêng đạt 2/2. Tổng cộng 499 ca khác nhau, Ruff và git diff --check đạt. Không chạy Git CI. Đã thử cài ZIP Windows vào thư mục riêng. Chưa có giọng Piper, Whisper hoặc model viết đã xác minh, chưa nghiệm thu sản lượng.

## Kết luận

Đã kiểm tra tích hợp phần mềm trên Windows. Chưa nghiệm thu giọng đọc, chất lượng truyện do model thật viết hay năng suất thực tế. Chưa chuyển sang sản xuất hàng loạt. Dữ liệu gốc của người dùng không dùng làm dữ liệu thử.

| Hạng mục | Phần có thể sử dụng | Giới hạn còn lại |
|---|---|---|
| Điều phối AI | Kiểm tra model Ollama theo digest, có thể chọn model phụ cho P08/P10. Có thể nhập thủ công kế hoạch P01–P05 | Chưa xác minh được Cloud đã tắt. Xưởng từ chối cấu hình có bước dùng tài khoản, MOCK hoặc dịch vụ ngoài máy |
| Kịch bản | Chín thể loại, mô típ, dàn ý, bộ nhớ, kiểm tra chương, dẫn chứng, sửa có giới hạn, duyệt phiên bản và xuất ZIP | Cần một truyện thật trọn vẹn để thẩm định ngữ nghĩa. Bộ quy tắc tự động chưa chứng minh chất lượng nghệ thuật |
| Audio | Sau khi duyệt mới cho tạo audio Piper, kiểm tra checksum, nghe từng đoạn, hiển thị dạng sóng, cảnh báo im lặng, âm nhỏ và vỡ tiếng | Chưa có Piper và cặp tệp giọng. F5-TTS và VietTTS chưa hỗ trợ suy luận trong Xưởng. Chưa nghe thử giọng thật |
| Nhận dạng | Tùy chọn Whisper cục bộ, so sánh từng nhóm từ khác biệt | Chưa có chương trình và model Whisper. Tỷ lệ tương đồng không thay thế thẩm định phát âm |
| Tài nguyên | Theo dõi RAM, GPU nếu có số liệu, điều phối lượt dùng GPU và kiểm tra dung lượng | Chưa đo bàn giao GPU trên phiên suy luận thật |
| Tự động hóa | Hẹn giờ, lô 1/5/10/20, tạm dừng, thử lại và khôi phục checkpoint | Worker cần hoạt động. Duyệt và khởi tạo giọng vẫn cần người vận hành |
| Năng suất | Đếm bản xuất cục bộ khác nhau có âm thanh từ 30 phút, phụ đề và checksum đạt trong 24 giờ | Kiểm tra được 0 bản đủ điều kiện. Chưa có cơ sở cam kết 5, 10 hoặc 20 truyện/ngày |
| Dữ liệu | Sao lưu trước nâng cấp, lọc nhật ký trong bản sao, kiểm tra toàn vẹn, khôi phục ra thư mục riêng | Bản sao tạo bởi giao diện chỉ lưu các cơ sở dữ liệu. Dùng BACKUP.bat để sao lưu cả workspace |
| Windows | ZIP có frontend đã build và thư viện Python, tách riêng khỏi dữ liệu cá nhân. Cài thử, mở giao diện, gọi API, dừng thành công | Cần Python 3.12 x64 và py launcher, FFmpeg, FFprobe cùng tài nguyên do chủ dự án cung cấp |
| Kiểm thử | CHECK_LOCAL.bat chạy build và pytest gồm Playwright. CHECK_VOICE.bat thử một câu tiếng Việt cố định | Không có Git CI. Mọi kiểm tra được chạy cục bộ |

## Lỗi phát hiện và cách kiểm tra lại

1. Playwright không chọn được ô quy trình bằng nhãn khớp tuyệt đối. Đã dùng vai trò combobox với tên hiển thị, kiểm tra cả khung rộng 390 px.
2. Lượt đầu có 491 ca đạt, một lỗi ở kiểm tra bản sao SQLite có chuỗi giống khóa. Đã bổ sung lọc thông điệp sự kiện, VACUUM trên bản sao và kiểm tra tính toàn vẹn. Ca này đã đạt trong lượt chạy lại cùng nhóm tích hợp. Thử độc lập xác nhận lọc bản sao giữ nguyên bản nguồn.
3. Đã tách điều khiển hàng đợi Xưởng khỏi hàng đợi chung. Thử lại một tác vụ thủ công không tự khởi động worker. Tác vụ thủ công hoàn tất được đánh dấu kết thúc.
4. Tự động nâng cấp đã thử trên bản 006 riêng. Đã kiểm tra bản gốc sao lưu ở 006, cơ sở dữ liệu mới ở 009, hai cơ sở dữ liệu phụ, từ chối khôi phục nếu checksum tệp sai.

## Phạm vi bằng chứng

Bài tích hợp MOCK thay phản hồi của model viết và chương trình Piper bằng dữ liệu dựng sẵn. Bài này chạy kiểm tra checkpoint, duyệt, ghép âm thanh và đọc lại dạng sóng. Bài nhập kế hoạch có hợp đồng sáng tác kiểm tra đến đầu P06. Không dùng các bài này làm bằng chứng model thật đã đáp ứng toàn bộ quy tắc viết.

Gói Windows đã kiểm tra có SHA-256 `1590fc766b364ee9662527ddc267229a52fb85f6978cb65681cd37936d755c2f`. Xem [hướng dẫn cài đặt và nghiệm thu](LOCAL_STUDIO.md).
