# Biên bản chuông thứ ba · kế hoạch benchmark

Thể loại Linh dị/quy tắc, 30 phút ở tốc độ thiết kế 230 đơn vị/phút. Bảy chương có tổng mục tiêu 6.900 đơn vị khoảng trắng. [Gói P01–P05 nhập cục bộ](hybrid_manual_30m_plan.json) đã qua ManualPlan và preflight với lựa chọn Linh dị/quy tắc, không thêm mô típ và giữ tất cả quy tắc đang áp dụng. Đây là kế hoạch chuẩn bị cục bộ cho tuyến GPT Manual. Người dùng có thể đọc và chấp nhận kế hoạch này trước khi duyệt riêng lượt Gemini.

Snapshot đã kiểm tra dùng registry 1.0.0 và ba gói mở rộng 1.2.0. SHA snapshot `7965cd24bb95dc2fb15c2979db99f6516761bd7ed9910e13eda715951c8ee427`. Hợp đồng đầy đủ được ghim khi tạo job và đọc lại ở báo cáo truyện.

## Hiệu chỉnh sau đối chứng

Kế hoạch dùng cho lượt tiếp theo đặt hook P01 và P05 sau hồi thứ nhất để khớp Chương 1. Hồi thứ hai vẫn khóa tên ở cuối Chương 2. Bản gốc dùng cho hai lượt đối chứng có tại Git SHA `935dd8d` và trong checkpoint đã ghim. Giá trị hash của tệp kế hoạch mới thay đổi. Quy tắc sáng tác và nội dung dàn ý giữ nguyên.

## Character DNA

|Nhân vật|Mục đích và áp lực|Căn cứ cho chuyển biến|
|---|---|---|
|Mai|Muốn đưa người trực về. Từng im lặng trước một sai sót và sợ lặp lại hậu quả.|Bằng chứng ở hai nguồn giúp Mai chuyển từ hỏi riêng sang ký chịu trách nhiệm dừng chuyến. Giữ điểm nhìn giới hạn theo Mai.|
|Ông Tư|Phụ thuộc tiền phà và sợ mất việc nếu chữ ký cũ bị biết.|Đối chiếu vết mực với giờ trực khiến ông không thể tiếp tục giải thích bằng lỗi máy. Mai nhận phần trách nhiệm hiện tại, ông tự sửa và bàn giao chìa khóa.|

## Manh mối, payoff và bộ nhớ

|Chương|Gieo hoặc phát triển|P07 sau khi chương được chấp nhận|
|---|---|---|
|1|Số ca trên loa khác sổ và giờ đã khóa.|Ghi thời điểm hồi một, Mai chưa biết ai sửa sổ.|
|2|Vết bấm giờ và tủ sổ của ông Tư, hồi hai khóa tên.|Thêm chứng cứ độc lập, giữ người ký là câu hỏi mở.|
|3|Người trực cũ ở buồng phà và tên Mai trong ô sai.|Theo dõi vị trí người trực, Mai nhận ra tên sai nhưng chưa biết động cơ.|
|4|Vết mực liên hệ chữ ký ông Tư.|Ghi người ký thừa nhận, còn điều kiện sửa và hạn hồi ba.|
|5|Mai khóa cầu dẫn và nhận trách nhiệm hoãn chuyến.|Theo dõi thời gian, ông Tư có sổ và cả hai chứng cứ.|
|6|Ông Tư ký sửa đúng, người trực trở lại.|Ghi hành động hoàn tất, hậu quả, planned_reveals và đóng câu hỏi về tên.|
|7|Bàn giao công khai, đổi quy trình và trả giá.|Giữ hậu quả dừng chuyến, không mở thêm nút thắt.|

Bible và luật giữ nguyên. P07 chỉ ghi thay đổi có bằng chứng, kiến thức theo người, vị trí, thời gian, nút thắt, tiết lộ và quan hệ. Khi sửa chương, kiểm tra lại trạng thái và payoff phụ thuộc. Bản chuẩn bị chưa có văn bản chương hay kết quả QC. File kế hoạch không cấp quyền provider.

Xem [phiếu duyệt và hướng dẫn đo](../HYBRID_LIVE_READINESS.md).
