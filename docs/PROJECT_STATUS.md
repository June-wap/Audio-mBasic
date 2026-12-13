# Trạng thái ngày 13/12/2026
Nhánh feature/phase-2-ai-gateway xuất phát từ 7460c03, chờ review. Chưa merge. Nguồn yêu cầu chính thức nằm trong docs/. Phase 0–1 có kết quả kiểm thử nội bộ, chưa nghiệm thu độc lập.

Đã rà soát từ 797eba1. CI Windows của bản đó đạt. Bản bổ sung lưu mức dự trù và khoản vượt, xử lý phân trang Gemini, fixture MOCK, vòng đời khóa và mẫu thử LIVE. Hàng đợi vẫn chạy MOCK. Cơ sở dữ liệu cục bộ đã sao lưu và nâng lên 003. Build và 51 bài kiểm thử cục bộ đạt. Xem TEST_REPORT.md, AI_GATEWAY.md và LIVE_SMOKE.md.

Chưa thử dịch vụ thật, giá thực tế hoặc nghiệm thu V1. Chưa triển khai Phase 3–9. Không tự chuyển phase hay merge trước khi được duyệt.
