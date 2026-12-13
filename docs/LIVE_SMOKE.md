# Kiểm thử LIVE có phê duyệt

Trạng thái hiện tại là **chưa chạy**. Project Owner trực tiếp nhập khóa ở giao diện local và quyết định từng lượt. Không gửi khóa, ảnh chứa khóa hoặc HTTP headers qua chat, báo cáo, GitHub hay CI. Kiểm tra tài khoản, quyền sử dụng và giá từ trang nhà cung cấp trước khi bật LIVE.

## Quy trình cho từng nhà cung cấp

Thực hiện riêng cho OpenAI rồi Google Gemini. Dừng bất kỳ lúc nào bằng cách hủy hộp xác nhận. Khi đổi nhà cung cấp, chọn đúng tuyến trên màn hình chạy thử. Tab cấu hình không đổi tuyến đã lưu.

1. Mở START.bat, chọn Nhà cung cấp AI. Chọn nhà cung cấp, nhập khóa vào ô mật khẩu. Đặt ngân sách 0 để chỉ kiểm tra kết nối. Bật LIVE và lưu. Thao tác lưu không gọi dịch vụ.
2. Bấm Kiểm tra kết nối và đọc hộp xác nhận. Chỉ đồng ý nếu muốn gửi khóa tới dịch vụ đã chọn. Thành công khi lấy được danh sách model phù hợp. Nếu báo 401 hoặc 403, dừng và kiểm tra quyền. Danh sách model không chứng minh quyền sinh nội dung.
3. Chọn model văn bản chi phí thấp có hỗ trợ JSON Schema. Nhập giá USD trên một triệu token vào và ra. Lưu model, tạo tuyến riêng như TEST_OPENAI hoặc TEST_GEMINI, không đặt dự phòng. Đặt ngân sách tích lũy vừa đủ sau khi tính cả tiền đã dùng và khoản đang giữ. Nếu chưa chấp thuận chi phí, giữ ngân sách 0. Cấu hình hạn mức tại dịch vụ nếu có.
4. Chọn đúng tuyến, chọn **Văn bản ngắn · một lượt**. Xem nội dung, đích gửi và giới hạn 64 token đầu ra. Chỉ khi Project Owner xác nhận mới gửi. Mong đợi OK, đúng nhà cung cấp, model, trạng thái thành công và số token.
5. Đối chiếu lịch sử và chi phí trước khi tiếp tục. Chọn **JSON ngắn · một lượt** và xác nhận riêng. Mong đợi đối tượng có ok bằng true, không có trường khác. Schema kiểm tra kiểu boolean, người duyệt xác nhận giá trị true. Mỗi mẫu gửi tối đa một yêu cầu sinh nội dung, không retry hoặc fallback. Một số model có thể dùng hết 64 token cho suy luận. Nếu thiếu kết quả, dừng và đánh giá chi phí trước khi thử lại.
6. So sánh token và chi phí với bảng điều khiển của nhà cung cấp khi dữ liệu sẵn sàng. Ghi ngày giờ, mã lượt cục bộ, model, token vào/ra, đơn giá, chi phí tính được, chi phí hóa đơn và kết quả. Nếu chưa rõ chi phí, không gửi lại ngay. Đối soát một lần theo hóa đơn cho dòng chưa rõ.
7. Bỏ chọn cho phép LIVE và lưu để vô hiệu hóa. Có thể thay khóa bằng cách nhập khóa mới rồi xác nhận khi lưu, hoặc dùng Xóa khóa để tắt và xóa trên máy. Thu hồi tại dịch vụ nếu cần chấm dứt hiệu lực ở mọi nơi.

## Biên bản chờ chủ máy

|Dịch vụ|Xác thực và model|Văn bản|JSON|Token và chi phí|
|---|---|---|---|---|
|OpenAI|Chưa chạy|Chưa chạy|Chưa chạy|Chưa đối chiếu|
|Google Gemini|Chưa chạy|Chưa chạy|Chưa chạy|Chưa đối chiếu|

Không ghi PASS bằng dữ liệu MOCK. Không merge hoặc bắt đầu Phase 3 nếu chưa có quyết định riêng.
