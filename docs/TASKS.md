# Lộ trình và điều kiện nghiệm thu
Ngày 13/12/2026 đã đạt mốc 0 và 1 trong phạm vi mô phỏng. Các mốc 2–9 chưa triển khai.
|Phase|Bàn giao|Kiểm thử để chuyển mốc|
|---|---|---|
|0|Kiểm kê tài liệu, máy, repo|Xác nhận Python 3.12 và thử H264 thực|
|1|Migration WAL, API lô, worker độc lập, mock, dashboard, SSE, backup|Kiểm tra submit lặp, lease, phục hồi, checksum, pause/resume/retry/cancel, build và E2E|
|2|FR01/12, vault, HTTPX OpenAI/Gemini, route và sổ chi phí|Đọc tài liệu chính thức, test 401/429/timeout/JSON, giới hạn ngân sách và quyền fallback|
|3|FR02–05/07, quản lý thể loại, mô típ, prompt, kho và editor|Seed lặp lại được, 3 ý tưởng, Bible, P01–08, state có bằng chứng, sửa mất duyệt|
|4|FR06, P09–11, kiểm duyệt và so trùng|Chặn high/critical, tối đa hai vòng, rà lại state, ngưỡng 85, đánh giá 10–20 mẫu ≥5 nhóm|
|5|FR08–09, P12, hồ sơ giọng, MP3/SRT/ASS|Chọn TTS được phép, cache theo giọng, ngắt đoạn, đối chiếu thời gian thật|
|6|FR10, thư viện giấy phép và template FFmpeg|Thử hai chiều, overlay, nhạc, intro/outro, hủy, CPU fallback, FFprobe và nghe mẫu|
|7|FR11/13/14, lịch, P13, export, quản trị chi phí, cài đặt|Chống nhân đôi, manifest đủ tệp, chạy lại sau mất điện|
|8|Báo cáo tích hợp và tải|Mock toàn tuyến, lỗi đầy đĩa, tắt worker, một truyện 30 phút có phép, đo 5 rồi 20 job/24h|
|9|Bộ cài Windows, hướng dẫn và phục hồi|Cài sạch Windows 10/11, start/stop/backup/restore và hồi quy|
Mỗi mốc ghi bằng chứng vào TEST_REPORT.md. Không đăng video.
