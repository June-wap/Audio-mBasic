# AI Gateway · vận hành Phase 2

Để thử LIVE lần đầu, làm theo [quy trình từng lượt](LIVE_SMOKE.md). Giới hạn 64 token đầu ra và tắt retry chỉ áp dụng cho hai mẫu ngắn. Chế độ tùy chỉnh LIVE vẫn dùng tuyến và chính sách retry bình thường.

Từ DB 003, xem dự trù ban đầu và khoản vượt tại từng dòng. Lượt cũ thiếu dự trù hiển thị dấu gạch. Nếu chi phí đã ghi nhận vượt ngân sách, hệ thống chặn lượt sinh tiếp theo của nhà cung cấp. Tiền đang giữ cũng làm giảm phần khả dụng. Yêu cầu đã gửi song song có thể cùng vượt dự trù. Không tự tăng hạn mức.

## Thử không mất phí

Mở START.bat, chọn **Nhà cung cấp AI**, chọn MOCK nội bộ, bật mô phỏng rồi lưu cấu hình. Nhập tên tùy chọn vào ID model, lưu model. Chọn model chính và lưu mã tác vụ, ví dụ P01. Chọn tuyến, nhập văn bản và bấm **Chạy MOCK**. MOCK đếm từ để minh họa và trả JSON cố định nếu có schema. Để thử schema, dùng `{"type":"object","properties":{"simulation":{"type":"boolean"}},"required":["simulation"],"additionalProperties":false}`.

## LIVE chỉ chạy thủ công

1. Chọn OpenAI hoặc Google Gemini. Nhập khóa qua ô mật khẩu tại trang 127.0.0.1 của ASF. Không điền khóa vào tên model, mã tác vụ hoặc prompt. Để trống khi lưu lại nếu muốn giữ khóa. Nhập khóa mới để thay và xác nhận. Tắt cấu hình để chặn lượt gọi mới và giữ khóa trong Windows Credential Manager. Chọn Xóa khóa để tắt và xóa mục trên máy. Nếu đang có yêu cầu, đợi yêu cầu kết thúc rồi thử lại.
2. Đặt timeout từng thao tác mạng, giới hạn số lượt sinh mỗi phút và ngân sách USD tích lũy của nhà cung cấp. Bật quyền và lưu. Bấm **Kiểm tra kết nối** rồi xác nhận để yêu cầu danh sách model. Thao tác này không gửi prompt và không xác nhận quyền sinh văn bản.
3. Chọn ID từ danh sách hoặc nhập ID có quyền dùng. Nhập giá đầu vào và đầu ra bằng USD trên một triệu token. Kiểm tra bảng giá và khả năng hỗ trợ structured output của model trước khi chạy. Đơn giá mới áp dụng cho lần gọi kế tiếp.
4. Lưu tuyến theo mã tác vụ. Muốn chuyển dự phòng phải chọn model LIVE khác, tích đồng ý và xác nhận khi gửi từng lượt. Tuyến được lưu độc lập với tab nhà cung cấp. Hãy đọc nhãn LIVE và danh sách đích ở phần chạy thử trước khi gửi. Không có cơ chế chuyển từ MOCK sang LIVE.
5. Để trống schema cho văn bản thuần. Schema nội tuyến được kiểm tra bằng JSON Schema Draft 2020-12. Không dùng tham chiếu hoặc tải schema từ URL. Mỗi dịch vụ chỉ hỗ trợ một phần tiêu chuẩn. Bấm xác nhận LIVE có thể phát sinh chi phí.

## Hiểu chi phí

Mỗi lần thử giữ ngân sách theo số byte UTF-8 của prompt, schema tuần tự hóa, phần đệm 256 và giới hạn đầu ra. Dùng số token do dịch vụ trả về để tính lại, làm tròn lên micro-USD. Gemini tính đầu ra bằng tổng token trừ prompt, gồm phần suy luận khi có. Giá theo tầng, giảm giá cache, thuế và phụ phí chưa được mô hình hóa. Đây là ước tính, không đảm bảo trần hóa đơn tuyệt đối.

Mỗi model có tối đa ba lần thử lại ngoài lần đầu với 429 tạm thời hoặc 5xx, tăng thời gian chờ theo cấp số nhân có nhiễu. Nếu Retry-After vượt 60 giây, dừng thử lại model đó. Không thử lại khi lỗi xác thực, thiếu hạn mức được xác định, timeout hoặc JSON sai. Nếu thiếu usage sau lỗi mạng, không tự giải phóng số tiền đang giữ. Mở **Lịch sử sử dụng**, đối chiếu theo thời điểm, nhà cung cấp, model và hóa đơn rồi bấm **Đối soát**. Nhập 0 chỉ khi đã xác minh không tính phí. Mỗi lượt chỉ được đối soát một lần.

## Tài liệu chính thức đã đối chiếu

- OpenAI [Quickstart](https://developers.openai.com/api/docs/quickstart), [Responses](https://developers.openai.com/api/reference/resources/responses/methods/create), [Models](https://developers.openai.com/api/reference/resources/models/methods/list), [Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs).
- Google [Gemini API](https://ai.google.dev/api), [GenerateContent](https://ai.google.dev/api/generate-content), [Models](https://ai.google.dev/api/models), [Structured output](https://ai.google.dev/gemini-api/docs/structured-output).
- Microsoft [CredWriteW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credwritew).
