# Quyết định
## Phase 3 · Chỉ MOCK

- Tách POST /api/v1/story-batches khỏi /batches cũ, dùng chung bảng và cơ chế claim, heartbeat, fencing, pause, resume, retry. Tên bước chương có số thứ tự để mỗi artifact có khóa riêng. Checksum được kiểm tra trước khi chạy tiếp. Ghi chương, usage và bước kế tiếp trong cùng transaction sau kiểm tra lease.
- Lưu seed, trọng số, lựa chọn và 20 cặp gần nhất khi tạo job. Trọng số cặp bằng tích hai trọng số chia cho 1 cộng số lần xuất hiện gần đây. Không chọn mục khóa, trọng số 0 hoặc hai tên giống nhau. Muốn tái lập lựa chọn cần cùng seed, cấu hình và lịch sử.
- Ghim prompt P01–P08 theo ID phiên bản. Chỉ dùng schema nội bộ Pydantic và MockProvider của Gateway. Không đọc cấu hình LIVE. Số token MOCK là số đơn vị cách trắng, chi phí mỗi lượt bằng 0. Kiểm tra P08 chỉ đối chiếu cấu trúc, nhân vật, độ dài và sự kiện trước cập nhật P07. Không thực hiện chấm điểm chất lượng toàn truyện, sửa tự động hay chống trùng Phase 4.
- Bản MOCK đi qua SELECTION, P01–P05, rồi CONTEXT, P06, P08, P07 cho từng chương, ASSEMBLY và EXPORT. Số chương gần 1.000 đơn vị/chương, lấy mục tiêu 230 đơn vị/phút. Dữ liệu mẫu lặp có chủ đích để kiểm tra quy mô. Không quy đổi thành cam kết thời lượng audio.
- Mỗi lần sửa dùng expected_version của chương, tạo bộ tệp bất biến mới và bỏ duyệt. Không suy đoán state từ văn bản người dùng. Giữ lịch sử gốc, đánh dấu stale_from và bỏ state lỗi thời khỏi bản xuất. Duyệt MOCK không khởi động TTS.

## Rà soát Phase 2 từ 797eba1

- Migration 003 lưu initial_hold và budget_excess. Lượt cũ đã giải phóng dự trù để trống mức ban đầu. Đặt trước và ghi nhận dùng transaction ghi riêng, không giữ khóa SQLite khi chờ HTTP. Chi phí từ usage được ghi đủ kể cả khi vượt trần. Phân biệt tiền đã ghi nhận, đang giữ và chưa đối soát. Không thể hủy phần phí của lượt đã gửi.
- Gemini gửi pageToken từ nextPageToken, tối đa 10 trang. Trả lỗi khi gặp chu kỳ hoặc vượt giới hạn, không báo thành công một danh sách thiếu.
- Fixture JSON tối giản dùng khóa tác vụ và schema chuẩn hóa thứ tự trường. Chưa đại diện cho toàn bộ hợp đồng Story Engine hay chất lượng truyện. Hai mẫu LIVE có một lần gửi, không dự phòng, tối đa 64 token đầu ra.
- Chỉ dùng mục Windows Credential Manager đúng namespace của provider. Ghi đè cùng mục khi thay khóa. Từ chối đổi cấu hình lúc đang dùng adapter trong tiến trình API. Khi xóa, tắt trước để lỗi vault không bật lại dịch vụ. Xóa cục bộ không thu hồi tại dịch vụ.

## Phase 2
- docs/MASTER_REQUIREMENTS.md, docs/SYSTEM_ARCHITECTURE.md và docs/MASTER_PROMPT_LIBRARY.md là nguồn chính thức. Không sửa ba bản gốc ở thư mục gốc.
- Tách Gateway khỏi hàng đợi Phase 1. Dùng một cấu hình mỗi nhà cung cấp, không luân chuyển khóa. Chỉ backend đọc lại khóa từ Windows Credential Manager. Ô nhập mật khẩu gửi tạm tới API loopback, xóa ngay khi gửi và không lưu phía trình duyệt.
- Dùng HTTPX đồng bộ trong luồng xử lý FastAPI. Không theo redirect hoặc cấu hình proxy môi trường. Dùng schema nội tuyến để không tải tham chiếu từ mạng. Chọn model và nhập đơn giá thủ công do giá và khả năng schema tùy model.
- Ngân sách tích lũy mỗi nhà cung cấp. Dự trù trong BEGIN IMMEDIATE trước mỗi lần gửi, không khóa DB trong lúc gọi HTTP. Timeout, 5xx và phản hồi thiếu usage giữ khoản chưa rõ. Yêu cầu dở dang được đánh dấu khi START khởi động lại. Đối soát một lần theo hóa đơn. Chưa tích hợp ngân sách theo lô viết truyện.
- Cảnh báo Starlette TestClient được ghi nhận trong báo cáo. Giữ HTTPX của Phase 1 cho đến khi kiểm tra tương thích thư viện thay thế.

## Phase 0–1
- Thiếu docs lúc đầu. Sao chép 3 bản gốc cùng tên, dùng docs làm chuẩn phát triển. Không sửa bản gốc.
- Không tìm thấy rtk.exe trong PATH. Dùng hàm PowerShell tạm chuyển tiếp lệnh với tiền tố rtk trong phiên, không có nén đầu ra. Cache đặt tại dự án vì cache mặc định của uv bị chặn.
- Mục 17 giới hạn đợt này tới Phase 1. Áp dụng giai đoạn A trong kiến trúc. Mô phỏng kiểm tra đường đi của dữ liệu và hàng đợi, chưa sinh truyện hoặc media. Chưa chọn nhà cung cấp TTS. Không bật full-auto trước đánh giá người đọc.
- SQLite qua SQLAlchemy Core, Alembic 001, timestamp Unix. Mỗi bước giữ lease 15 giây và gia hạn sau 5 giây. Tạm dừng hoặc hủy làm mất quyền ghi của lượt cũ. Tệp bất biến trong data/workspace để backup theo cùng thư mục dữ liệu. Lỗi checkpoint chặn thực thi tiếp, không tự ghi đè. Chỉ thao tác với DB thử trong pytest.
- Cấu hình mặc định chỉ hỗ trợ semi. CONFIG, MOCK, MANIFEST là các bước thử độc lập với P01–13. Các trạng thái chờ duyệt và cần kiểm tra dành cho phase có QC. JSON mô phỏng không phải gói xuất FR13.
