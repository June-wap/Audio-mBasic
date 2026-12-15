# CHAPTER 2 ROOT CAUSE REPORT (Task B · Job `43c8f5d3fc484fb0b36cb8682975cb1f`)

- **Tested SHA:** `582cd2adf10bab42e172d8015af3a91f5de40269` (trên nhánh `antigravity/wave-semantic-verification`, base `3f3f487`)
- **Job & Checkpoint:** `43c8f5d3fc484fb0b36cb8682975cb1f` · `stage=BLOCKED` tại `P08-02` (`progress=30`, `1/7` chương chấp nhận, `P07-01` đã commit đúng 1 lần `24a24a42...`, `rewrites=0`, `P10 calls=0`).
- **Bản nháp Chương 2 (đọc chỉ-đọc, không đưa toàn văn vào Git):** `978` đơn vị khoảng trắng, `4.373` ký tự, `30` đoạn văn (`sha256_16=3d129373be81a81f`).

---

## 1. Phân loại chi tiết 6 findings tại `P08-02`

| ID | Severity / Rule | Trạng thái hệ thống | Phân loại QA | Bằng chứng & Lý do |
|---|---|---|---|---|
| `2-0` | `medium` / `U20` (`repeat`) | `UNVERIFIED` (`candidate_ambiguous`, `5` bản trùng) | **`VERIFIED` (Lỗi thật của Gemma 4B)** | `validators.repetitions()` bắt đúng đoạn *"Tôi nhìn ông, cảm thấy một sự bất an khó tả..."* (`42` từ) bị lặp nguyên văn **5 lần** (các đoạn 2, 9, 12, 18, 25). |
| `2-1` | **`critical`** / `U05` (`logic`) | `UNVERIFIED` (`evidence_not_anchored`, **`unverified=True`**) | **`UNVERIFIED` → BLOCKER CHÍNH** | Qwen 7B chép kèm nhãn `[P11.S2]` vào cuối trường `evidence` (`"...phức tạp hơn thôi.’ [P11.S2]"`), làm `evidence.anchored()` trả `False`. **Đây là finding duy nhất làm `reject_draft()` khóa thẳng sang `BLOCKED` trước khi gọi `P10`.** *(Đã vá tự bỏ `[P\d+\.S\d+]` tại `schemas.py` trong `582cd2a`.)* |
| `2-2` | `high` / `U05` (`logic`) | **`VERIFIED`** (`bounded_semantic_adjudication`, `unverified=False`) | **`DISPROVED` (False positive từ Qwen 7B)** | Câu *"‘Vậy tại sao?’ tôi hỏi..."* là câu thoại bình thường (tuy lời dẫn `tôi hỏi` bị sai POV `U18`, không phải lỗi `U05` bước chuyển tính cách). |
| `2-3` | `medium` / `U11` (`style`) | `UNVERIFIED` (`candidate_ambiguous`, `5` bản trùng) | **`DUPLICATE` của `2-0`** | Cùng chỉ ra câu lặp 5 lần ở đoạn 2/9/12/18/25. |
| `2-4` | `low` / `U04` (`style`) | `UNVERIFIED` (`exact`, đoạn 4) | **`NOT_APPLICABLE`** (ghi chú văn phong nhẹ, không chặn) | Không phải lỗi blocking. |
| `2-5` | `medium` / `U04` (`style`) | `UNVERIFIED` (`evidence_not_anchored`, dính tag `[P24.S2]`) | **`DUPLICATE` lỗi chép tag `[P.S]`** | Không phải lỗi blocking (`medium`). |

---

## 2. Kết luận hai tầng nguyên nhân gốc

1. **Nguyên nhân kỹ thuật khiến `P10` không được gọi (`P10 calls = 0`):** Không phải lỗi routing của `P10`. `local.py:reject_draft()` tuân thủ đúng nguyên tắc fail-closed: khi còn `2-1` (`critical`, `unverified=True` do dính tag `[P11.S2]`), hệ thống bắt buộc chuyển thẳng `BLOCKED` thay vì gửi finding chưa xác minh sang `P10`.
2. **Nguyên nhân cốt lõi ở bản nháp Chương 2 (Gemma 3 4B):**
   - **Trôi POV nghiêm trọng trên `21/30` đoạn (`53` lần `"tôi"` trong lời dẫn truyện ngoài hội thoại, chỉ `1` lần `"Mai"` trong lời dẫn)**, trái trực tiếp `P03.fixed.pov` (*Ngôi thứ ba giới hạn theo Mai*).
   - **Vòng lặp sao chép nguyên văn chiếm `42,9%` chương (`420 / 978` từ):** 2 đoạn dài `42` từ lặp nguyên văn đúng **5 lần mỗi đoạn** (`10/30` đoạn, `21` cặp có `similarity >= 0,72`).
   - **Hệ quả:** Bản nháp Chương 2 bị hỏng cấu trúc trên diện rộng (`21/30` đoạn lệch POV + `10/30` đoạn lặp) → **vượt ngoài phạm vi sửa của 1-paragraph `P10` Targeted Patch**.
