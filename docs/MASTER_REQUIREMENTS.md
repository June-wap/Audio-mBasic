# AI Story Factory — Yêu cầu V1.0
Trạng thái: bản nền tảng để triển khai, chưa nghiệm thu.

## Phạm vi
Local web Windows, một người dùng, tiếng Việt, 5–20 truyện/ngày, 30–60 phút/truyện. Mặc định 45 phút, bán tự động, xuất ngang và dọc. Không tự đăng video. API cloud cần internet và tài khoản riêng.

## Yêu cầu chức năng
| ID | Yêu cầu | Nghiệm thu |
|---|---|---|
| FR01 | Quản lý GPT/Gemini và model theo nhiệm vụ | Test kết nối, lỗi rõ ràng, không lộ key |
| FR02 | Chọn thể loại có trọng số và lịch sử | Không chọn mục bị khóa; lưu seed và cấu hình |
| FR03 | Sinh 3 ý tưởng, lọc tương đồng | Lưu cả ý tưởng bị loại và lý do |
| FR04 | Story Bible và dàn ý | ID nhân vật ổn định; mỗi nút thắt có kế hoạch giải quyết |
| FR05 | Viết tuần tự theo phân đoạn | Lưu từng đoạn, trạng thái và phiên bản prompt |
| FR06 | Kiểm duyệt và sửa | Tối đa 2 vòng; lỗi nghiêm trọng chặn duyệt |
| FR07 | Duyệt và sửa thủ công | Sửa bản đã duyệt làm mất hiệu lực audio/video liên quan |
| FR08 | TTS tiếng Việt | Tạo theo đoạn, cùng voice profile, tiếp tục đoạn lỗi |
| FR09 | Phụ đề | Timestamp từ TTS hoặc alignment; không vượt thời lượng |
| FR10 | Video | MP4 H264/AAC, 1080p ngang/dọc, tài nguyên có quyền |
| FR11 | Batch và lịch | 5–20 job; pause/resume/cancel; không nhân đôi job lịch |
| FR12 | Ngân sách | Dự trù trước request; dừng khi không đủ; ghi usage thực tế |
| FR13 | Xuất | TXT, JSON, MP3, SRT, MP4, metadata, manifest |
| FR14 | Quản trị | Dashboard, logs, backup, prompt versioning |

## Quy tắc nghiệp vụ
- Thể loại chính, mô típ, bối cảnh, ngôi kể và kết thúc là các chiều riêng. Chọn có trọng số, giảm trọng số tổ hợp vừa dùng, loại tổ hợp không hợp lệ.
- Không sao chép truyện nguồn; so sánh hook, tiền đề, twist và kết thúc với kho nội bộ. Không coi kiểm tra nội bộ là chứng nhận bản quyền.
- Tốc độ đọc khởi điểm 230 đơn vị phân tách khoảng trắng/phút; 45 phút khoảng 10.350 đơn vị. Hiệu chỉnh theo mẫu TTS thật; không kéo dài bằng nội dung thừa.
- Bán tự động: duyệt script trước TTS. Full-auto: qua QC và ngân sách mới chuyển bước. Lỗi nghiêm trọng luôn cần người duyệt.
- Không đổi giọng giữa truyện tự động. Không dùng key khác để né hạn mức.
- Chỉ sử dụng tài nguyên có quyền phù hợp; lưu nguồn và giấy phép.

## Nghiệm thu và kiểm thử
1. Chạy mock end-to-end không cần key; sau đó chạy một truyện thật 30 phút với key người dùng.
2. Kiểm tra 10–20 truyện đa thể loại bằng người đọc; hiệu chỉnh rubric trước khi bật full-auto.
3. Tắt worker giữa lúc viết/TTS/render; khôi phục checkpoint; kiểm tra không ghi đè thành phẩm.
4. Giả lập 401, 429, timeout, JSON lỗi, hết ngân sách, đầy đĩa.
5. FFprobe xác nhận codec, thời lượng, stream; nghe mẫu đầu/giữa/cuối, kiểm tra phụ đề.
6. Benchmark 5 rồi 20 job trong 24 giờ trên máy đích. Sản lượng chưa được cam kết trước benchmark.

## Ngoài phạm vi
Đăng tự động, huấn luyện model, thu thập dữ liệu đối thủ, tạo ảnh AI hàng loạt. Giá API, TTS và cấu hình máy cần xác minh khi triển khai.
