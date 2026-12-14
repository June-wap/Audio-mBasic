## 14/12/2026 · V1.2 Hybrid và Antigravity

Ưu tiên GPT_GEMINI_FREE và SMART_HYBRID, hỗ trợ Quality First, Continuous Production, Gemini Free Only, GPT thủ công + Gemini Free và Local Offline. Chỉ SCRIPT ONLY. Đã tiếp nhận Q0–Q6 qua 99e8afd. Không bổ sung Audio, TTS hoặc Video. Kiểm thử hồi quy V1.1 bằng fixture không phải benchmark sản xuất V1.2.

# V1.2 · SCRIPT ONLY

Ngày 14/12/2026 · Nhánh `codex/integration-v12-script-only`. Phạm vi này thay thế các đề xuất audio V1.2 trước đây. Ba tài liệu nguồn được giữ nguyên.

## Chạy tại máy

- Dùng worktree riêng với Python 3.12, môi trường .venv và frontend/dist đã build. START.bat gọi manage.py và backend.app.script_api:app tại 127.0.0.1. STOP.bat dừng dịch vụ. Không dùng DB V1.1 đang vận hành. Nếu đặt ASF_DATA, chọn một thư mục riêng trong dự án và dùng cùng giá trị cho cả hai lệnh.
- UI chỉ tạo từng truyện LOCAL 30 phút, chọn thể loại, dừng sau bước hiện tại, mở lại từ thư viện và tải ZIP khi hoàn tất. Thời lượng mục tiêu dựa trên 230 đơn vị khoảng trắng mỗi phút. Không đo thời lượng bằng âm thanh.
- Ollama ở 127.0.0.1:11434 phải xác nhận cloud.disabled=true và duy nhất một tag gemma3:4b có digest đã duyệt, không có remote_host hoặc remote_model. Thiếu bằng chứng thì dừng. Không tải model, không chuyển sang API, không tự chỉnh cấu hình máy.
- Mỗi worker dùng SQLite lease chung tại đường dẫn tuyệt đối dưới ASF_DATA/automation/gpu_lease.sqlite. Nếu có nhiều thư mục dữ liệu dùng chung GPU, đặt cùng ASF_GPU_LEASE_DB tuyệt đối cho các tiến trình. Một slot llm_local. Sau crash phải thu hồi lease và xác minh /api/ps trước khi cấp lại.
- Gateway có đường ACCOUNT qua OAuth, tách khỏi LOCAL. Không nhập API key, không fallback trả phí. UI script không mở đường mạng ACCOUNT. Không chạy đăng nhập hay gửi prompt ra ngoài trong đợt này.

## Điều kiện xuất

P01–P07 lập và viết 7 chương, cập nhật trạng thái. P08 kiểm chương. P09 kiểm toàn truyện. P10 sửa khi có chỉ định, tối đa hai vòng, kiểm lại sau sửa. P11 so trùng nội bộ. Lỗi cấu trúc, chương thiếu, văn bản cắt, lỗi high/critical, điểm P09 hoặc QC tính lại dưới 85 đều chặn xuất. Mỗi phản hồi bị cắt chỉ được thử thêm một lần. Mỗi lần chạy UI tối đa 64 bước, không tự chạy lại khi lỗi.

P12 chuẩn hóa NFC, khoảng trắng cuối dòng và xuống dòng. Sau P12, Owner đọc bản chuẩn hóa và duyệt phiên bản hiện hành. P13 kiểm tra phê duyệt, nguồn và checksum, ghi ZIP gồm full_script.txt, full_script.json và metadata.json. Bản nháp nội bộ phục vụ QC không phải bản xuất hoàn tất. Token, thời gian và lần thử lưu trong usage. Chỉ P13 thành công mới ghi COMPLETED.

## Ranh giới V1.1

Không mount Audio, Subtitle, TTS, Piper, F5-TTS, ElevenLabs, Vbee, scheduler hay worker V1.1 vào runtime V1.2. Mã lịch sử, migrations 001–006, test và fixture V1.1 được giữ để hồi quy. tests/legacy_launcher.py chỉ phục vụ pytest trong dữ liệu cô lập. UI V1.1 build riêng ở frontend/.legacy/dist. Không dùng kết quả MOCK để suy ra năng suất thật.
