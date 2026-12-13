# Phase 0 · 13/12/2026
- Windows 11 Home Single Language 10.0.26300, i5-12450H 8 nhân/12 luồng, RAM khả dụng cho hệ điều hành 15,73 GiB. D trống 18,83 GiB tại lần đo. Cần đo lại trước render hàng loạt.
- RTX 4050 Laptop (32.0.15.9159), Intel UHD (32.0.101.7082). FFmpeg và FFprobe build 2025-06-02-git-688f3944ce, có AAC.
- Thử từng encoder bằng ffmpeg -v error -f lavfi -i color=s=1920x1080:r=30 -frames:v 8 -c:v ENCODER -f null -. Mã thoát 0 với libx264, h264_nvenc, h264_qsv, h264_mf. AMF thiếu DLL, Vulkan và VAAPI lỗi chuyển định dạng với đầu vào này. Ưu tiên thử NVENC, dự phòng libx264. Chưa đo tải dài.
- Python mặc định 3.11.9, uv 0.13.10 tìm thấy CPython 3.12.10 và tạo .venv thành công. Node 24.19.0, npm 11.17.0, Git 2.49.0.windows.1, Edge có sẵn.
- Ban đầu chỉ có 3 tệp Markdown ASF ở gốc, chưa có repo hay mã ASF. Đã đọc hết và sao chép vào docs. Phát hiện UltimateVideoMaster khi kiểm tra Git, loại khỏi phạm vi. CIM cần đọc ngoài sandbox. Không đổi thiết lập máy.
