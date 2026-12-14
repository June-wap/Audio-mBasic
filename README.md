# V1.2 · SCRIPT ONLY

Xem [phạm vi và hướng dẫn chạy](docs/SCOPE_V1_2.md) và [kết quả tích hợp](V1_2_INTEGRATION_STATUS.md).
START.bat chỉ phục vụ kịch bản LOCAL. Các hướng dẫn phía dưới là tư liệu V1.1, không áp dụng cho launcher V1.2.

---

# AI Story Factory · Phase 3 MOCK

Ứng dụng web tiếng Việt chạy trên Windows cho một người tại máy cục bộ. Hàng đợi sản xuất vẫn mô phỏng. Màn hình **Nhà cung cấp AI** hỗ trợ thử thủ công MOCK hoặc LIVE. Chưa có quy trình viết truyện thật, TTS, phụ đề hay dựng video. Không đăng lên nền tảng.

Nếu nâng cấp từ bản cũ, chạy STOP.bat, BACKUP.bat rồi INSTALL.bat để đồng bộ thư viện và nâng DB lên 004. Ba tài liệu nguồn trong docs/ là bản chính thức. Bản ở thư mục gốc được giữ nguyên để tham chiếu. Không cần nhập khóa cho Story Engine.

## Thử Story Engine

1. Mở START.bat, chọn **Kho truyện → Tạo lô truyện**. Đặt 1–20 truyện, 30–60 phút, thể loại, mô típ và seed tùy chọn. Bấm **Tạo truyện MOCK**. Để chạy thử nhanh, chọn một truyện 30 phút.
2. Mở **Thể loại & mô típ** để chỉnh trọng số và khóa mục. **Mẫu prompt** lưu phiên bản mới cho các lô sau. MOCK điền dữ liệu mẫu cố định theo cấu hình. Thay prompt làm đổi đầu vào và lịch sử, không mô phỏng khả năng hiểu prompt của model thật.
3. Chọn truyện, bấm **Xem hàng đợi** để theo dõi, tạm dừng hoặc tiếp tục. Sau khi hoàn tất, chọn chương để sửa, lưu và duyệt bản MOCK. Thay đổi chương làm mất duyệt. Bộ nhớ gốc có thể không còn khớp từ chương đã sửa. JSON mới bỏ state cũ khi có cảnh báo này.
4. Chọn bản xuất và tải full_script.txt, full_script.json hoặc manifest.json. Các bản nằm trong data/workspace theo mã truyện và phiên bản. File TXT là dữ liệu thử tiếng Việt, có câu lặp theo mẫu. Con số phút là mục tiêu tính theo độ dài, chưa đo bằng TTS.

Không sử dụng kịch bản MOCK để đánh giá chất lượng sáng tác. [AI Gateway](docs/AI_GATEWAY.md) và [kiểm thử LIVE](docs/LIVE_SMOKE.md) là luồng riêng, chưa được nghiệm thu.

## Kiểm tra hàng đợi Phase 1

1. Mở thư mục chứa README, chạy START.bat. Giữ cửa sổ này mở. Trình duyệt mở http://127.0.0.1:8765 sau khi API sẵn sàng.
2. Bấm **Tạo lô thử**, chọn từ 1 đến 20 nhiệm vụ, thời lượng mục tiêu 30–60 phút và ít nhất một khung hình. Chọn **Đưa vào hàng đợi**.
3. Chọn hàng để xem nhật ký, tạm dừng, tiếp tục, hủy hoặc thử lại khi lỗi. Ba bước kiểm tra cấu hình, lập kế hoạch mô phỏng và lưu JSON. Ví dụ 45 phút tương ứng 10.350 đơn vị ở tốc độ giả định 230/phút. Tệp JSON ghi rõ simulation, không chứa media.
4. Chạy STOP.bat để dừng cả API và worker. Lần mở sau, tác vụ đang chạy có thể đợi tối đa khoảng 15 giây để hết lease. Tác vụ tạm dừng vẫn chờ bạn bấm tiếp tục.

## Cài trong thư mục mới

Cần Git, uv, Python 3.12, Node.js và npm. Đã thử với Node 24 và Python 3.12.10. Edge dùng cho bài kiểm thử. FFmpeg và FFprobe cần cho các phase media sau. Chạy INSTALL.bat từ Command Prompt để xem toàn bộ thông báo. Cần mạng cho lần cài thư viện đầu tiên. Script đồng bộ .venv theo uv.lock, cài theo frontend/package-lock.json, build UI và nâng cấp Alembic. Không cần quyền quản trị hoặc cài gói toàn hệ thống. Dừng ứng dụng trước khi cài lại.

Cấu hình tùy chọn trong .env.example. Đặt biến bằng lệnh set trong cùng cửa sổ cmd khi chạy các script, ví dụ set ASF_PORT=8877. Dùng cùng ASF_DATA cho mọi lệnh. Không mở cổng ra mạng ngoài.

## Dữ liệu

- data/database/asf.sqlite dùng WAL. data/workspace lưu JSON theo phiên bản. Không thay đổi thủ công.
- Chạy BACKUP.bat để tạo thư mục mới trong data/backups. Chỉ dùng bản có thông báo Backup OK. Bản sao dùng SQLite backup API và kiểm tra SHA-256 các tệp đã đăng ký. Nên lưu thêm bản sao ở ổ khác.
- Để thử phục hồi, dừng ASF, tạo thư mục dữ liệu **mới**, đặt asf.sqlite từ bản sao vào thư mục con database, chép workspace cùng cấp với database nếu có. Đặt ASF_DATA tới thư mục mới rồi chạy START.bat. Giữ nguyên dữ liệu cũ đến khi kiểm tra xong. Đã kiểm thử trên DB mô phỏng. Khóa nằm ngoài bản sao. Bản phục hồi trên cùng tài khoản Windows có thể vẫn tham chiếu khóa đang dùng.

## Kiểm thử và xử lý lỗi

Chạy từ gốc dự án sau INSTALL.bat trong cmd.

```bat
.venv\Scripts\python.exe -m pytest -q
npm.cmd --prefix frontend run build
.venv\Scripts\python.exe -m alembic current
```

- Nếu cài lỗi DNS hoặc EPERM, kiểm tra mạng, đóng ứng dụng đang giữ tệp và chạy lại INSTALL.bat từ thư mục có quyền ghi.
- Không mở được trang thì xem cửa sổ START, kiểm tra có phiên ASF khác đang chạy và cổng có bị chiếm. Dùng đúng 127.0.0.1. Sau khi khởi động lại, tải lại trang nếu phiên hết hạn.
- Khi báo thiếu checkpoint hoặc sai checksum, dừng và đối chiếu bản sao lưu. Chỉ thử lại sau khi phục hồi dữ liệu hợp lệ. Nếu lỗi đĩa, kiểm tra dung lượng trước khi tiếp tục.
- Xem docs/TASKS.md, docs/TEST_REPORT.md và docs/HANDOFF.md để biết phạm vi đã kiểm chứng.
