# Hợp đồng sáng tác V1.2

## Cách chốt hợp đồng

Chọn một hoặc nhiều thể loại và mô típ phù hợp ở màn hình tạo truyện. Xem trước bằng POST `/api/v1/system/contract` với genres, tropes, duration và disabled. Trường disabled chỉ nhận ID khuyến nghị đang áp dụng. Các xung đột cứng và yêu cầu tắt quy tắc bắt buộc đều bị từ chối. Xem GET `/api/v1/system/rules` để đối chiếu 173 quy tắc nền và 71 quy tắc mở rộng.

Khi tạo truyện có lựa chọn quy tắc, backend tự dựng lại hợp đồng. Không nhận hợp đồng đã sửa trực tiếp từ frontend. Bản JSON nằm trong jobs.config_snapshot.writing_contract. Đọc lại qua GET `/api/v1/scripts/{sid}/report`. Hợp đồng giữ các ID và phiên bản, cấu trúc, mục tiêu 230 đơn vị/phút, trọng số rubric, luật thế giới, nhân vật, phong cách, mô típ, tương thích và chỉ dẫn mở rộng theo bước. extension_snapshot_hash do Q1 tính từ danh sách ID, lựa chọn và version. Bản thân mã này không chứng thực nội dung từng quy tắc. Job lưu cả nội dung và chỉ dẫn đã chọn để dựng lại prompt khi registry thay đổi.

## Nhập kế hoạch và kiểm duyệt

1. Chọn GPT thủ công + Gemini Free khi chưa có quyền Account. Lấy JSON Schema ở `/api/v1/system/plan-schema`. Dùng hợp đồng đã xem trước khi tạo kế hoạch thủ công. Chỉ đưa vào dịch vụ ngoài những nội dung được phép chia sẻ.
2. Tệp JSON là một object có P01 gồm ba ý tưởng, P02 xếp hạng và ID được chọn, P03 Bible, P04 dàn ý, P05 ba hook. Gửi vào `/api/v1/system/plan` dưới trường plan kèm duration để kiểm tra ngoại tuyến. Chỉ có P03 và P04 sẽ thiếu các ràng buộc chọn ý tưởng và hook. Sửa kế hoạch bị từ chối trước khi tạo job.
3. P06 dùng nhân vật trong dàn ý, đoạn cuối và dữ kiện liên quan. P08 kiểm tra trước P07. Chương bị chặn không được cập nhật bộ nhớ. Chỉ P06–P08 được chuyển Local sau lỗi quota trong hai chế độ cho phép. P10 đợi Gemini. Dùng chung giới hạn hai vòng cho cả bản nháp và kiểm duyệt cuối.
4. Đến P09, nhập đánh giá theo review_schema cho đúng cursor của phiên bản. Không tự duyệt. P11 đối chiếu nội bộ. P12 tạo văn bản chuẩn hóa cho người đọc. Sau khi đạt QC tối thiểu 85, không còn High/Critical, không thiếu chương, vượt qua kiểm tra tương đồng và được Owner duyệt đúng phiên bản, P13 mới được tạo ZIP.

Tham khảo [giao diện giữa hai nhóm](CODEX_ANTIGRAVITY_COORDINATION.md) và [tiêu chí kiểm trước khi viết](GENRE_RULE_ENGINE_SPEC.md).
