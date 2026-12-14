## 14/12/2026 · V1.2 Hybrid và Antigravity

Trong Chế độ & Tài khoản chọn tuyến và chế độ khi hết quota. Xem STORY_WRITING_CONTRACT.md để nhập JSON. Kiểm tra Free Tier và trạng thái thanh toán của đúng project trong Google AI Studio hoặc Cloud Console. Không bật billing. Chỉ khi quyết định cho phép gửi dữ liệu của một truyện 30 phút, nhập khóa trực tiếp vào ô mật khẩu, nhập hạn mức bảo thủ và xác nhận. Để trống khóa khi gia hạn cùng project và model. Không thay khóa khi đang viết. Nút thu hồi dừng quyền dùng Gemini. Dữ liệu Free Tier có thể được dùng cải thiện sản phẩm. Nếu chưa xác minh, không gửi truyện. Sau khi khôi phục, không tự động tái cấp quyền. Giữ bản gốc và các ledger, không dùng backup để né quota.

# Xưởng kịch bản V1.2 trên Windows

Hướng dẫn cho bản V1.2 SCRIPT ONLY (tích hợp `76a976e`). Dùng riêng bản SCRIPT ONLY. Để nguyên dữ liệu, model và dự án V1.1. Chỉ sử dụng thư mục dữ liệu mới của V1.2.

## Giao diện chính (5 tab)

- **Tổng quan (`dashboard`)**: Theo dõi trạng thái hệ thống, dung lượng ổ đĩa, tiến độ và phím tắt tạo truyện/hàng đợi.
- **Tạo mới (`create`)**: Tạo **Truyện đơn** hoặc **Hàng loạt (`5`, `10`, `20`)** theo thời lượng `30 / 45 / 60` phút, thể loại và chiến lược (`manual`, `semi`, `auto`).
- **Thư viện (`library`)**: Quản lý danh sách truyện, theo dõi pipeline `P01..P13`, đọc/sửa bản chuẩn hóa và xem báo cáo QC.
- **Hàng đợi (`queue`)**: Theo dõi lịch chạy (`script_queue`) và điều khiển `Tạm dừng` / `Tiếp tục` / `Thử lại` / `Hủy`.
- **Cấu hình (`config`)**: Chọn chế độ `LOCAL` / `ACCOUNT` / `HYBRID`, kiểm tra trạng thái đăng nhập OAuth và giữ khóa an toàn không fallback trả phí.

## Mở ứng dụng

Cần Python 3.12, uv, Node.js và npm. Trên máy đã có đủ gói trong bộ nhớ đệm của dự án, mở PowerShell ở thư mục dự án. Đặt cùng biến môi trường ở cả hai cửa sổ PowerShell dùng để chạy và dừng ứng dụng.

```powershell
$env:ASF_DATA = Join-Path $PWD 'data\script-v12'
$env:ASF_PORT = '8765'
$env:UV_OFFLINE = '1'
$env:npm_config_offline = 'true'
```

1. Khi cài lần đầu, chạy `.\INSTALL.bat`. Chỉ tiếp tục nếu hiện `ASF installed.`. Thiếu gói ngoại tuyến thì dừng cài. Đây là quy trình dự kiến, chưa nghiệm thu trên Windows sạch.
2. Chạy `.\START.bat`. Giữ cửa sổ này mở. Nếu trình duyệt không tự mở, truy cập [Xưởng kịch bản](http://127.0.0.1:8765).
3. Trước khi viết thật, cần Ollama cục bộ tại `127.0.0.1:11434`, đã tắt Cloud và có model `gemma3:4b` đúng bản được duyệt. Nếu ứng dụng không xác minh được, giữ bản nháp và dừng. Không nhập API key, tải thêm model hoặc bật dịch vụ đám mây.

## Từ ý tưởng đến ZIP

1. Chọn **Truyện mới**, chọn thể loại hoặc **Tự động**, rồi **Tạo bản nháp**. Lưu ý tên truyện trong **Thư viện**. Mốc 30 phút là ước tính cho 7 chương theo 230 đơn vị cách nhau bằng khoảng trắng mỗi phút. Thời lượng thực tế còn phụ thuộc tốc độ đọc.
2. Chọn **Bắt đầu viết**. Nếu cần nghỉ, chọn **Dừng sau bước này**, đợi xử lý xong rồi mới đóng. Mở lại từ **Thư viện** và chọn **Tiếp tục**. Khi báo GPU bận, đợi tác vụ trước kết thúc. Nếu báo phiên hết hạn, tải lại trang và mở bản cũ.
3. Khi thấy **Chưa đạt kiểm duyệt**, giữ bản nháp để rà soát. Điểm tối thiểu là 85/100. Kiểm tra đủ chương, mở đầu, nhất quán nhân vật, diễn biến, đoạn bị cắt, trùng lặp và kết thúc. Lỗi High hoặc Critical phải được xử lý trước khi duyệt.
4. Ở **Đọc thử**, Owner đọc toàn bộ bản chuẩn hóa. Nếu chưa hài lòng, dừng tại đây. Chỉ Owner chọn **Duyệt bản … để xuất** cho đúng phiên bản. Khi bản thay đổi, mở lại, đọc và duyệt lại.
5. Chọn **Xuất kịch bản**, sau đó **Tải kịch bản ZIP**. Gói B14 đầy đủ gồm `full_script.txt` (UTF-8 NFC), `full_script.json`, `story_bible.json`, `outline.json`, `chapters/chapter_NN.txt`, `quality_report.json`, `metadata.json`, `manifest.json` và `checksums.json`. Ứng dụng không dựng âm thanh hay video.

## Dừng, sao lưu và phục hồi

Trong cửa sổ thứ hai đã đặt cùng biến môi trường, chạy `.\STOP.bat` sau khi bước hiện tại kết thúc. Chờ cửa sổ đầu trả về dấu nhắc rồi chạy `.\BACKUP.bat`. Ghi lại đường dẫn sau `Backup OK`. Bản sao chứa dữ liệu truyện, cần giữ riêng tại máy.

Để phục hồi thử, dùng một thư mục **mới và trống** trong dự án, ví dụ `data\restore-v12`. Tạo thư mục con `database`, chép `asf.sqlite` từ bản sao vào đó và chép cả thư mục `workspace` cạnh `database` nếu có. Đặt `ASF_DATA` ở cả hai cửa sổ thành đường dẫn tuyệt đối của thư mục mới. Chạy START, kiểm tra thư viện và bước kế tiếp, rồi STOP. Nếu sai, giữ nguyên bản sao và trỏ lại thư mục cũ. Không chép đè cơ sở dữ liệu đang dùng. Bài thử phục hồi đã kiểm tra mốc P01.
