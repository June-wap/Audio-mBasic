# Gate theo hợp đồng sáng tác · 14/12/2026

Ghim writing_contract trong config_snapshot của từng truyện. Chọn nhân vật P06 theo ID trong dàn ý, giữ nguyên Bible và bộ nhớ trong checkpoint. Bộ định tuyến dùng cùng hợp đồng cho Gemini và Local. Thư viện mới không ghi đè snapshot.

Trước CONTEXT-01 và P06-01, xác minh dữ liệu P01–P05 qua schema, đối chiếu ý tưởng được chọn, mục tiêu và động cơ, tính nhất quán nhân vật, timeline, world rules, nút thắt và kế hoạch hé lộ. Số chương theo công thức hiện có. Tổng mục tiêu lệch không quá 10% so với thời lượng × 230. Khi sai, dừng để chỉnh kế hoạch trước khi chi quota viết chương. Các điều kiện cấu trúc không chứng minh chất lượng foreshadowing, cao trào hoặc tính phù hợp thể loại. Các nội dung này cần reviewer và người đọc.

Sau P08, đánh giá báo cáo cùng validator SCRIPT, kiểm tra lặp nguyên chương và tín hiệu tiếng Việt. Không đánh giá lại mọi nhân vật ngoài danh sách bắt buộc. Phát hiện không đạt sẽ chặn P07. Lưu bằng chứng ở quality_reports phiên bản 0, P10 chỉ nhận chương cần sửa, các ràng buộc và finding. Lưu artifact mới với parent trỏ tới bản cũ, chỉ di chuyển con trỏ checkpoint hiện hành, kiểm tra lại P08 rồi mới ghi bộ nhớ. Dùng chung hai lượt sửa với kiểm tra cuối. Từ chối xuất khi chưa đạt duyệt cuối.

Mã rule dự phòng lấy từ loại lỗi P08 hoặc validator. Heuristic ngôn ngữ chỉ phát hiện trường hợp thiếu hoàn toàn dấu tiếng Việt, cần đánh giá thủ công. Không công nhận tăng điểm hay chất lượng khi chưa có đối chứng thật.
