# Chất lượng truyện Hybrid · 14/12/2026

Wave 3B và 3C. Phân loại kỹ thuật [47 finding](QUALITY_CALIBRATION_REPORT.md) theo ID và mức độ gốc, đối chiếu đủ 47/47 với JSON cục bộ. Tổng 6 hiện tượng xác nhận, 16 báo sai, 4 trùng, 21 chưa xác minh. Trong 26 Critical/High, lần lượt là 3, 11, 3 và 9. Chưa xác nhận mức độ của AI. V12-038 vẫn BLOCKED_AT_QC.

## Vì sao 100 thành 67

P09 trả điểm tối đa dù còn nhận xét High. Bộ trừ điểm độc lập đưa logic từ 20 xuống 0, nhân vật từ 10 xuống 0 và văn phong từ 10 xuống 7. Hai sai lệch hoa thường và ba dấu câu trước ngoặc đóng giải thích trọn phần trừ nhân vật và văn phong. Mặc dù vậy, mạch chuyển cảnh, ngôi kể và điều kiện giải quyết xung đột cần duyệt. Hai lượt sửa đã hết. Không thay báo cáo hoặc tính lại điểm để mở xuất.

## Thay đổi

- Giữ điểm thô P09 riêng, giới hạn từng nhóm theo finding. Kiểm tra cả điểm reviewer và điểm tổng. Không hạ ngưỡng 85 hoặc bỏ chặn lỗi nghiêm trọng.
- Chuẩn hóa Unicode, biên từ và chữ hoa thường khi dò tên bắt buộc. Chấp nhận dấu câu trong ngoặc thoại. Việc nhắc tên chưa chứng minh xuất hiện đúng ngữ cảnh.
- Bổ sung hướng dẫn tiếng Việt chung, yêu cầu bằng chứng, ưu tiên sửa chương có lỗi nghiêm trọng và chuyển mục tiêu chương cho P10. Bỏ cắt ngầm chương Local quá dài.
- Với preset mới, tái sử dụng P08 và P07 khi toàn bộ chuỗi đến chương hiện tại còn đúng văn bản và phiên bản đầu. Kiểm lại ràng buộc memory và validator. Chương sửa và phần phụ thuộc cần đánh giá lại. P11 dùng kết quả đối chiếu kho, không gọi AI. P09 vẫn kiểm tra toàn văn.

## Kiểm thử riêng

28 test script_local, story_live và quality đạt. 7 test hybrid_writing đạt sau khi sửa dữ liệu thử 800 từ thiếu dấu câu. 7 test genre_rules đạt. Tổng 42 test pytest offline tại worktree B, một cảnh báo Starlette. Không gọi mô hình, không dùng quota LIVE. Chưa có cơ sở kết luận tăng điểm hay tăng sản lượng.
