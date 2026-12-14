# Wave 3B–3D · Báo cáo tích hợp provider · 14/12/2026

## Trạng thái nghiệm thu

- GPT · BLOCKED_ACCOUNT_AUTHORIZATION. Mã PoC có PKCE, kiểm tra OIDC, Windows Vault, refresh, revoke, lấy danh sách model, SSE và AccountUsageLedger. Phạm vi chatgpt.tokens.use.direct và đường dẫn /models, /responses trên api.openai.com trong mã chưa chứng minh quyền của ứng dụng hoặc chi phí bằng 0. Tránh dùng giá trị mặc định DEFAULT_ACCOUNT_MODEL làm bằng chứng cấp quyền. Chưa chạy đăng nhập hay gọi GPT. Dùng import thủ công khi không có xác nhận chính thức.
- Gemini · FREE_TIER_UNVERIFIED. Chưa có chứng cứ project, model, key hoặc Owner duyệt quota. Không có request LIVE. Chi phí phát sinh khi kiểm thử MOCK bằng 0 USD. Chưa có số đo quota hay hóa đơn thật.
- V1.1 và dữ liệu Owner giữ nguyên. Kiểm thử riêng pytest test_gemini_free.py, test_account_execution.py, test_account_oauth.py đạt 66/66, gồm 22 test mới.

## Hợp đồng tích hợp

GeminiFreeExecution dùng hợp đồng story hiện có, schema nội bộ, instructions, kiểm tra Pydantic và validators. P09 chuyển finding về bộ kiểm duyệt. GeminiFreeProvider tái sử dụng GeminiProvider cho endpoint, header x-goog-api-key, phân trang và generateContent. Chỉ cho phép model trùng xác nhận và kết quả discovery. Không fallback vào gemini trả phí. Đánh dấu httpx.MockTransport là MOCK. Hủy trước request hoặc bỏ phản hồi nếu đã hủy khi đang chờ. Request đồng bộ đã gửi chịu timeout, không bảo đảm thu hồi quota.

FreeVerification chỉ dành cho backend. Khi thay khóa phải dùng ref WindowsVault mới và hủy xác nhận cũ. Owner kiểm tra project đúng với khóa trong AI Studio hoặc Cloud Console, billing tắt, model cụ thể có giá Free Tier tại https://ai.google.dev/gemini-api/docs/pricing và đồng ý sử dụng dữ liệu cùng quota. Ghi nguồn AI_STUDIO hoặc CLOUD_CONSOLE, thời hạn tối đa 24 giờ theo chính sách nội bộ. Nếu chưa xác nhận bất cứ điều kiện nào, chặn cả discovery. Không suy ra tier từ danh sách model. Xác nhận thủ công không tự phát hiện thay đổi trên console trong thời hạn đó. Chưa cho phép sử dụng với dữ liệu riêng tư.

GeminiQuota dùng SQLite riêng với BEGIN IMMEDIATE theo project/model. Cùng một file cho mọi worker cùng project. RPM, TPM, RPD do Owner cấu hình, trừ cả discovery một cách bảo thủ. Dùng cửa sổ trượt 60 giây và 24 giờ, quota thật UNKNOWN. Giữ dự trù khi lỗi hoặc crash. Output gồm thinking, cột thinking theo dõi phần đó nếu có. 429 có bằng chứng ngày dùng cooldown ít nhất một giờ cộng jitter. 429 khác dùng backoff lũy thừa có jitter, tôn trọng Retry-After. Không tự retry trong adapter. Checkpoint, resume và chuyển Local thuộc điều phối bên ngoài. Không coi sổ theo dõi cục bộ là bằng chứng thanh toán.

## Còn mở

Kiểm tra tài liệu chính thức và điều kiện dữ liệu tại thời điểm mở LIVE, liên kết xác nhận với vault trong cấu hình backend, nghiệm thu quyền GPT hoặc dùng SEMI_AUTO, xác nhận quota từng lần benchmark. Các kiểm thử trên không chứng minh trạng thái production.
