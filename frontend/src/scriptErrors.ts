export interface ErrorGuidance {
  title: string;
  detail: string;
  steps: string[];
}

export function diagnoseError(rawMessage: string): ErrorGuidance {
  const msg = (rawMessage || "").trim();
  const lower = msg.toLowerCase();

  if (lower.includes("gpu") || lower.includes("503") || lower.includes("lease")) {
    return {
      title: "GPU đang bận hoặc chưa xác minh được lease",
      detail: msg,
      steps: [
        "Kiểm tra xem có worker hoặc tiến trình Ollama khác đang giữ GPU không.",
        "Đợi 15–30 giây để hệ thống thu hồi lease hết hạn rồi thử lại.",
        "Nếu vừa crash, kiểm tra lại trạng thái Ollama tại 127.0.0.1:11434.",
      ],
    };
  }

  if (lower.includes("ownership") || lower.includes("worker")) {
    return {
      title: "Xung đột quyền xử lý (Worker Ownership)",
      detail: msg,
      steps: [
        "Kịch bản đang được một worker tự động giữ quyền chạy.",
        "Vào mục Hàng đợi (Scheduler) để Tạm dừng (Pause) trước khi chỉnh sửa thủ công.",
      ],
    };
  }

  if (lower.includes("quota") || lower.includes("429") || lower.includes("exhausted")) {
    return {
      title: "Hết hạn mức tài khoản (Quota Exhausted)",
      detail: msg,
      steps: [
        "Hệ thống đã dừng lịch sự và KHÔNG tự chuyển sang API trả phí.",
        "Chờ hết thời gian cooldown hiển thị ở thanh trạng thái tài khoản.",
        "Hoặc chuyển sang chế độ LOCAL (Ollama) để tiếp tục viết miễn phí.",
      ],
    };
  }

  if (lower.includes("approval_gate") || lower.includes("duyệt") || lower.includes("đọc thử")) {
    return {
      title: "Chưa qua cổng phê duyệt (Approval Gate)",
      detail: msg,
      steps: [
        "Mở tab Trình biên tập / Đọc thử của truyện hiện tại.",
        "Kiểm tra nội dung bản chuẩn hóa và nhấn nút Duyệt bản để xuất.",
      ],
    };
  }

  if (lower.includes("quality") || lower.includes("85") || lower.includes("qc") || lower.includes("blocked")) {
    return {
      title: "Chưa đạt ngưỡng chất lượng (QC < 85/100)",
      detail: msg,
      steps: [
        "Xem chi tiết điểm thành phần trong tab Chất lượng (Quality Dashboard).",
        "Kiểm tra số chương đủ theo thời lượng (30p=7, 45p=10, 60p=13 chương).",
        "Chạy lại bước P10 (Sửa lỗi) hoặc chỉnh sửa trực tiếp trong Trình biên tập.",
      ],
    };
  }

  if (lower.includes("checkpoint") || lower.includes("checksum") || lower.includes("version")) {
    return {
      title: "Sai lệch Checkpoint hoặc Checksum",
      detail: msg,
      steps: [
        "Tải lại trạng thái truyện mới nhất từ Thư viện.",
        "Không chỉnh sửa trực tiếp tệp trong thư mục workspace khi đang chạy.",
        "Nếu tệp artifact bị hỏng, hãy thử lại từ bước hợp lệ hoặc tạo bản mới.",
      ],
    };
  }

  if (lower.includes("phiên hết hạn") || lower.includes("401") || lower.includes("403") || lower.includes("csrf")) {
    return {
      title: "Phiên làm việc cục bộ hết hạn",
      detail: msg,
      steps: [
        "Truy cập đúng địa chỉ 127.0.0.1 (không dùng localhost hay domain khác).",
        "Nhấn F5 để tải lại trang và cấp lại phiên + CSRF token.",
      ],
    };
  }

  if (lower.includes("ollama") || lower.includes("11434") || lower.includes("connect") || lower.includes("fetch")) {
    return {
      title: "Không kết nối được máy chủ cục bộ",
      detail: msg,
      steps: [
        "Đảm bảo dịch vụ backend script_api và Ollama (127.0.0.1:11434) đang chạy.",
        "Kiểm tra model cục bộ (ví dụ gemma3:4b) đã sẵn sàng.",
      ],
    };
  }

  return {
    title: "Lỗi xử lý kịch bản",
    detail: msg || "Đã xảy ra lỗi không xác định.",
    steps: [
      "Kiểm tra lại thông báo chi tiết bên trên.",
      "Tải lại trạng thái truyện hoặc thử lại thao tác.",
    ],
  };
}
