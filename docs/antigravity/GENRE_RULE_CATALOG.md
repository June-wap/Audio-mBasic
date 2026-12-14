# GENRE & TROPE RULE CATALOG — V1.2 Extended Registry (Q1)

- **Codex Base Registry:** `backend/app/story/genre_rules.json` (`v1.0.0`, 173 rules — untouched)
- **Q1 Extension Packs:** `backend/app/story/quality_ext/data/*.json` (`v1.2.0`, 71 rules)
- **Combined Unique Rules:** **244 rules** (0 duplicate IDs verified at load time)
- **Precedence Order:** `mandatory_deterministic > mandatory_semantic > advisory`
- **Style Safety Policy:** Mọi quy tắc `advisory` / phong cách chỉ được phép mang severity `medium` hoặc `low` (`conflict_resolution = "defer_to_mandatory"`), tuyệt đối không nâng thành lỗi chặn `critical`/`high`.

---

## 1. Tổng hợp số lượng quy tắc theo Thể loại (9 Genres)

| Thể loại | Codex Base (`v1.0.0`) | Q1 Depth Pack (`v1.2.0`) | Tổng cộng | Mức ưu tiên |
| :--- | :---: | :---: | :---: | :--- |
| **Linh dị/quy tắc** | 15 (`LD01`–`LD15`) | 6 (`GD_LD_01`–`GD_LD_06`) | **21** | Ưu tiên cao |
| **Trọng sinh** | 15 (`TS01`–`TS15`) | 6 (`GD_TS_01`–`GD_TS_06`) | **21** | Ưu tiên cao |
| **Mạt thế** | 15 (`MT01`–`MT15`) | 6 (`GD_MT_01`–`GD_MT_06`) | **21** | Ưu tiên cao |
| **Xuyên không** | 15 (`XK01`–`XK15`) | 3 (`GD_XK_01`–`GD_XK_03`) | **18** | Chuẩn |
| **Xuyên sách** | 15 (`XS01`–`XS15`) | 3 (`GD_XS_01`–`GD_XS_03`) | **18** | Chuẩn |
| **Hệ thống** | 15 (`HT01`–`HT15`) | 3 (`GD_HT_01`–`GD_HT_03`) | **18** | Chuẩn |
| **Tu tiên** | 15 (`TT01`–`TT15`) | 3 (`GD_TT_01`–`GD_TT_03`) | **18** | Chuẩn |
| **Đô thị** | 15 (`DT01`–`DT15`) | 3 (`GD_DT_01`–`GD_DT_03`) | **18** | Chuẩn |
| **Ngôn tình** | 15 (`NT01`–`NT15`) | 2 (`GD_NT_01`–`GD_NT_02`) | **17** | Chuẩn |

---

## 2. Tổng hợp số lượng quy tắc theo Mô típ (8 Tropes)

| Mô típ | Codex Base (`v1.0.0`) | Q1 Trope Pack (`v1.2.0`) | Tổng cộng |
| :--- | :---: | :---: | :---: |
| **Báo thù** | 1 (`T01`) | 5 (`TR_BT_01`–`TR_BT_05`) | **6** |
| **Tích trữ** | 1 (`T02`) | 5 (`TR_TT_01`–`TR_TT_05`) | **6** |
| **Thiên kim thật giả** | 1 (`T03`) | 4 (`TR_TK_01`–`TR_TK_04`) | **5** |
| **Nữ phụ thức tỉnh** | 1 (`T04`) | 4 (`TR_NP_01`–`TR_NP_04`) | **5** |
| **Đọc tâm** | 1 (`T05`) | 5 (`TR_DT_01`–`TR_DT_05`) | **6** |
| **Truy thê hỏa táng tràng** | 1 (`T06`) | 4 (`TR_TH_01`–`TR_TH_04`) | **5** |
| **Thay đổi số phận** | 1 (`T07`) | 5 (`TR_SP_01`–`TR_SP_05`) | **6** |
| **Giả heo ăn thịt hổ** | 1 (`T08`) | 4 (`TR_GH_01`–`TR_GH_04`) | **5** |

---

## 3. Chi tiết Genre Depth Packs (`genre_depth_packs.json`)

| ID | Thể loại | Kind | Severity | Rubric | Scope | Nội dung cốt lõi |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `GD_LD_01` | Linh dị/quy tắc | deterministic | critical | logic | all | Sổ cái quy tắc bất biến — cấm tự đổi chữ hay mất hiệu lực giữa chừng |
| `GD_LD_02` | Linh dị/quy tắc | semantic | high | logic | middle | Giải mã mâu thuẫn bề mặt giữa các bản nội quy (luật thật vs giả) |
| `GD_LD_03` | Linh dị/quy tắc | semantic | high | logic | middle | Phép thử luật phải có dấu vết quan sát và cái giá rủi ro thật |
| `GD_LD_04` | Linh dị/quy tắc | semantic | high | logic | climax | Giải pháp sống sót ở cao trào chỉ tổ hợp từ dữ kiện đã gieo trước |
| `GD_LD_05` | Linh dị/quy tắc | advisory | medium | audio_prose | all | Dựng bất an bằng sai lệch giác quan thay vì tính từ hù dọa rỗng |
| `GD_LD_06` | Linh dị/quy tắc | advisory | medium | pacing | middle | Nhịp căng-giãn cho phép đối chiếu manh mối giữa các lần chạm trán |
| `GD_TS_01` | Trọng sinh | deterministic | critical | logic | all | Giới hạn chân trời tri thức đời trước (trước mốc chết & trong tầm biết) |
| `GD_TS_02` | Trọng sinh | semantic | high | logic | middle | Suy giảm độ tin cậy của ký ức tương lai ngay sau khi rẽ nhánh lớn |
| `GD_TS_03` | Trọng sinh | semantic | high | character | opening | Khai thác độ vênh giữa tâm trí từng trải và uy tín/thể chất tuổi hiện tại |
| `GD_TS_04` | Trọng sinh | semantic | high | logic | middle | Chứng minh bằng chứng hợp lệ ở hiện tại khi thuyết phục người khác |
| `GD_TS_05` | Trọng sinh | advisory | medium | emotion | middle | Giữ vết hằn cảm xúc đời trước nhưng mở không gian chữa lành có điều kiện |
| `GD_TS_06` | Trọng sinh | advisory | low | pacing | opening | Hồi tưởng đời trước không vượt quá 1/3 chương mở đầu |
| `GD_MT_01` | Mạt thế | deterministic | critical | logic | all | Định luật bảo toàn vật tư và năng lượng (hao hụt & nguồn bù rõ ràng) |
| `GD_MT_02` | Mạt thế | semantic | high | logic | middle | Nhất quán cơ chế thảm họa, lây nhiễm và tốc độ suy thoái hạ tầng |
| `GD_MT_03` | Mạt thế | semantic | high | character | middle | Xung đột nội bộ nhóm phát sinh từ khan hiếm thực tế |
| `GD_MT_04` | Mạt thế | semantic | high | logic | climax | Địa hình và thời tiết tác động thật lên chiến thuật ở cao trào |
| `GD_MT_05` | Mạt thế | advisory | medium | pacing | all | Xen kẽ áp lực sinh tồn với nhịp sửa chữa và củng cố niềm tin |
| `GD_MT_06` | Mạt thế | advisory | low | audio_prose | all | Neo bối cảnh đổ nát bằng chi tiết vật lý cụ thể |
| `GD_XK_01` | Xuyên không | semantic | high | logic | middle | Cải tiến hiện đại phải vượt rào cản nguyên liệu và tay nghề bản địa |
| `GD_XK_02` | Xuyên không | semantic | high | character | opening | Xử lý nghi vấn từ người thân cận của thân xác cũ |
| `GD_XK_03` | Xuyên không | advisory | medium | emotion | ending | Dư vị lựa chọn bản sắc giữa quê hương cũ và thế giới đích |
| `GD_XS_01` | Xuyên sách | semantic | high | logic | middle | Tách bạch kiểm chứng thực địa với góc nhìn thiên lệch của nguyên tác |
| `GD_XS_02` | Xuyên sách | semantic | high | logic | climax | Luật rõ ràng cho phản lực cốt truyện (nếu có) |
| `GD_XS_03` | Xuyên sách | advisory | medium | character | middle | Phản ứng tự nhiên của nhân vật trung tâm nguyên tác khi mất đặc quyền |
| `GD_HT_01` | Hệ thống | deterministic | high | logic | all | Sổ cái điểm thưởng, nhiệm vụ và hình phạt khớp cộng-trừ |
| `GD_HT_02` | Hệ thống | semantic | high | logic | climax | Động cơ và giới hạn quyền năng tồn tại của bản thân hệ thống |
| `GD_HT_03` | Hệ thống | advisory | medium | audio_prose | all | Thông báo hệ thống gọn gàng, không đọc bảng chỉ số dài ngắt mạch audio |
| `GD_TT_01` | Tu tiên | semantic | high | logic | all | Vượt cấp phải dựa trên khắc chế công pháp, trận pháp, địa lợi hoặc tiêu hao |
| `GD_TT_02` | Tu tiên | semantic | high | logic | middle | Gắn tài nguyên tu luyện với cấu trúc quyền lực tông môn/phường thị |
| `GD_TT_03` | Tu tiên | advisory | medium | originality | climax | Khắc họa cảnh giới bằng đạo tâm và phong thái thay vì phóng đại hiệu ứng |
| `GD_DT_01` | Đô thị | semantic | high | logic | middle | Quy trình pháp lý, hợp đồng và nghề nghiệp hợp lý ở mức đời thực |
| `GD_DT_02` | Đô thị | semantic | high | character | all | Bước ngoặt sự nghiệp và dư luận phải có tích lũy chứng cứ và đồng minh |
| `GD_DT_03` | Đô thị | advisory | medium | audio_prose | all | Nhịp thoại đô thị tự nhiên, đúng vị thế nghề nghiệp |
| `GD_NT_01` | Ngôn tình | semantic | high | emotion | middle | Chuyển biến tin cậy gắn với hành động bảo vệ/trung thực có rủi ro thật |
| `GD_NT_02` | Ngôn tình | advisory | medium | character | all | Cân bằng quyền chủ động cốt truyện giữa hai nhân vật chính |

---

## 4. Chi tiết Trope Rule Packs (`trope_rule_packs.json`)

- **Báo thù (`TR_BT_01`–`TR_BT_05`):** Chủ thể trách nhiệm (`opening`), đòn bẩy đã gieo (`middle`), phản kháng hợp lý của phản diện (`climax`), hệ quả tâm lý (`ending`, advisory), phân tầng mục tiêu (`all`, advisory).
- **Tích trữ (`TR_TT_01`–`TR_TT_05`):** Chốt ngân sách & sức chứa (`opening`, deterministic), kiểm kê tiêu hao & hạn dùng (`all`, deterministic), vận chuyển & bảo mật kho (`middle`), tránh liệt kê hóa đơn dài (`opening`, advisory), đánh đổi nguồn lực ở cao trào (`climax`, advisory).
- **Thiên kim thật giả (`TR_TK_01`–`TR_TK_04`):** Bằng chứng tráo đổi (`opening`), chống nhị nguyên huyết thống (`all`), phân hóa thái độ gia tộc (`middle`), vị thế độc lập ở kết cục (`ending`, advisory).
- **Nữ phụ thức tỉnh (`TR_NP_01`–`TR_NP_04`):** Điểm bẻ quỹ đạo (`opening`), phản ứng dây chuyền từ tuyến chính (`middle`), mục tiêu tự thân độc lập (`all`), dư âm thói quen cũ (`climax`, advisory).
- **Đọc tâm (`TR_DT_01`–`TR_DT_05`):** Khóa điều kiện kích hoạt (`opening`, deterministic), phân biệt định kiến và sự thật (`all`), chi phí & nhiễu nhận thức (`middle`), ranh giới tri thức khi che giấu (`middle`), tách bạch thoại và tiếng lòng cho audio (`all`, advisory).
- **Truy thê hỏa táng tràng (`TR_TH_01`–`TR_TH_04`):** Nền tảng tổn thương tích tụ (`opening`), trả giá bằng thay đổi thực chất (`middle`), quyền tự quyết kết cục (`ending`), chống vòng lặp ngược-hòa (`middle`, advisory).
- **Thay đổi số phận (`TR_SP_01`–`TR_SP_05`):** Chốt biến cố định mệnh (`opening`), hiệu ứng cánh bướm có giá (`middle`), chủ động bẻ lái ở cao trào (`climax`), biến số từ người hưởng lợi cũ (`middle`, advisory), đối chiếu kết cục mới và cũ (`ending`, advisory).
- **Giả heo ăn thịt hổ (`TR_GH_01`–`TR_GH_04`):** Lý do ẩn mình thực dụng (`opening`), gieo dấu thực lực thật (`middle`), lộ bài giải quyết thế bí (`climax`), đối thủ có lý do chủ quan hợp lý (`all`, advisory).

---

## 5. Ma trận tương thích (`compatibility_matrix.json`)

### 5.1 Hard Conflicts (Đồng bộ 100% với Codex)
1. `Trọng sinh` × `Xuyên không`
2. `Trọng sinh` × `Xuyên sách`
3. `Xuyên không` × `Xuyên sách`
4. `Linh dị/quy tắc` × `Đọc tâm`
5. `Đô thị` × `Tu tiên`

### 5.2 Conditional Constraints (9 cặp)
- **Blocked by Codex unless CR approved:** `COND_LD_DT` (`Linh dị/quy tắc` + `Đọc tâm`), `COND_DT_TT` (`Đô thị` + `Tu tiên`).
- **Active conditional guardrails:** `COND_TS_BT`, `COND_MT_TT`, `COND_XS_NP`, `COND_NT_TH`, `COND_TS_SP`, `COND_HT_GH`, `COND_LD_MT`.

### 5.3 Synergies (8 cặp)
- **High:** `Trọng sinh + Báo thù`, `Mạt thế + Tích trữ`, `Xuyên sách + Nữ phụ thức tỉnh`, `Ngôn tình + Truy thê hỏa táng tràng`, `Trọng sinh + Thay đổi số phận`.
- **Medium:** `Đô thị + Thiên kim thật giả`, `Hệ thống + Giả heo ăn thịt hổ`, `Linh dị/quy tắc + Giả heo ăn thịt hổ`.
