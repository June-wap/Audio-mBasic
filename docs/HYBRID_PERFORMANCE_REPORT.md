# Hiệu năng V1.2 · 14/12/2026

Đọc SQLite Gốm Vong Sinh ở chế độ chỉ đọc, không chạy lại. Có 122 lần thử gồm 121 lần có bộ đếm token và 1 lỗi P07 không có usage. Trong đó 76 lần ok, 41 invalid, 4 length và 1 error. Đây là số lần thử của adapter.

| Bước | Thử | Input | Output |
|---|---:|---:|---:|
|P01|1|391|1701|
|P02|1|1852|608|
|P03|2|1862|5387|
|P04|4|7922|8259|
|P05|1|3582|619|
|P06|12|25099|17783|
|P07|55|179052|89703|
|P08|29|95937|23495|
|P09|8|125077|1915|
|P10|6|26224|12983|
|P11|3|2661|769|
|Tổng|122|469659|163222|

P07 và P08 chiếm 388.187 token. P09 đọc toàn văn nhiều lần tiêu thụ 125.077 token đầu vào. Đề xuất đo đường đi không sửa với 5 lượt lập kế hoạch, 7 × 3 lượt tạo chương, kiểm tra, cập nhật và một lần P09 độc lập. Ước lượng 27 lượt chỉ đúng nếu tái sử dụng toàn bộ kiểm tra hợp lệ và P11 chạy bằng thuật toán. Đối chiếu usage thực tế theo task và provider, kể cả retry, khi được phép LIVE. Chưa có bằng chứng đạt 5–20 truyện/ngày.

Smart Hybrid và Continuous Production cho phép Local ở P06–P08 sau phản hồi hạn mức. P10 chờ Gemini và P09 chờ GPT nếu định tuyến GPT. Quality First luôn chờ. Worker chỉ nhận preset được lên lịch, một checkpoint mỗi lần, gia hạn lease, chờ ít nhất Retry-After hoặc 900 giây khi thiếu thông tin, dừng sau ba lần chờ liên tiếp. Bản thảo có lỗi chặn được giữ lại để P10 sửa trước P07. Không tạo lại chương đạt. Hết hai vòng sửa thì chặn.

Đã chạy 14/14 test MOCK với test_smart_hybrid.py, test_script_queue.py, test_script_local.py trên nhánh C dùng kết hợp route/catalog của Lead và validators của B. Không gọi LIVE. Chưa đo GPU, thông lượng, quota thật hay phí nhà cung cấp. A/B/C và ba thể loại chờ Owner duyệt, không ép cạn quota thật.
