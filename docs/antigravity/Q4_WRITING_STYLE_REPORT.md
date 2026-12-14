# Q4 — Vietnamese Writing Style, Emotion/Engagement & Prose/Dialogue Extension Report

- **Worktree:** `D:/ASF-Antigravity-Worktrees/q4-writing-style`
- **Branch:** `antigravity/v1.2-q4-writing-style`
- **Codex Baseline SHA:** `c6e64fb1488b0b9d62c26688cfe02f5d651b9907`
- **Wave 0 Base SHA:** `258924725bfb7567515729013eca5cd0d49e0ccb`
- **Scope:** AI Story Factory V1.2 (SCRIPT ONLY · OFFLINE / MOCK ONLY · Zero billing)

## 1. Deliverables Created

| File | Vai trò |
|---|---|
| `backend/app/story/quality_ext/writing_style.py` | Module Q4 độc lập: 9 hồ sơ văn phong thể loại + 8 bộ điều chỉnh mô típ, `ChapterEmotionPlan`, `EngagementPlan` (`structural_engagement_assessment`), `validate_vietnamese_prose`, `validate_dialogue`, `SceneSpec` / `validate_scene_quality`, và `build_writing_style_fragment`. |
| `tests/antigravity/test_q4_writing_style.py` | 15 unit test offline bao phủ toàn bộ thành phần Q4, nguyên tắc không cấm đơn lẻ, bảo toàn cảnh lắng cảm xúc, kế hoạch cảm xúc không ép cliffhanger, nhất quán xưng hô, phát hiện nhiễm bẩn AI/Markdown, và tính tất định xuyên model. |
| `docs/antigravity/Q4_WRITING_STYLE_REPORT.md` | Báo cáo kỹ thuật Q4 và đề xuất `CR-Q4-001` cho Codex. |

## 2. Kiến trúc & Nguyên tắc Thiết kế

1. **Hồ sơ văn phong cho đủ 9 thể loại Codex (`WritingStyleProfile`, `get_style_profile`):**
   - Khớp chính xác 100% danh sách 9 thể loại trong `backend/app/story/genre_rules.json` (ưu tiên `Linh dị/quy tắc`, `Trọng sinh`, `Mạt thế`, cùng `Xuyên không`, `Xuyên sách`, `Hệ thống`, `Tu tiên`, `Đô thị`, `Ngôn tình`) và 8 bộ điều chỉnh văn phong cho 8 mô típ Codex.
   - Chỉ tập trung vào thực thi văn phong và độ dễ đọc thành tiếng (audio-readability), tuyệt đối không lặp lại luật cốt truyện/thế giới của Q1.
2. **Kế hoạch cảm xúc (`ChapterEmotionPlan`, `validate_emotion_plan`):**
   - Theo dõi `emotional_starting_state -> emotional_beat -> emotional_ending_state`, `emotional_objective`, `conflict`, `curiosity_gap`, `mini_payoff`, `has_cliffhanger: bool = False`.
   - **Không bắt buộc cliffhanger ở mọi chương**; chỉ kiểm tra thứ tự chương, độ dịch chuyển cảm xúc nội chương và chống lặp cung cảm xúc liên tiếp.
3. **Đánh giá gắn kết cấu trúc (`EngagementPlan`, `evaluate_engagement_plan`):**
   - Kiểm tra đủ 10 tiêu chí cấu trúc (`opening_hook`, `narrative_promise`, `curiosity_hooks`, `conflict_progression`, `meaningful_scenes`, `information_reveals`, `payoffs`, `chapter_transitions`, `climax_setup`, `ending_satisfaction`) và cân bằng `curiosity_hooks` vs `payoffs`.
   - Gắn nhãn tường minh `assessment_type="structural_engagement_assessment"` kèm disclaimer không tuyên bố tỷ lệ giữ chân người nghe thực tế (`real listener retention`).
4. **Kiểm định văn xuôi & hội thoại tiếng Việt (`validate_vietnamese_prose`, `validate_dialogue`):**
   - **Kỷ luật mức độ nghiêm trọng:** Toàn bộ lỗi văn phong/cảm xúc/nhịp điệu/xưng hô giữ ở mức `low`/`medium` (`advisory` hoặc `deterministic`). Chỉ lỗi nhiễm bẩn kịch bản cứng (Markdown `**`/`###`/```` ``` ````, ghi chú kỹ thuật `[Ghi chú]`, nhãn meta `Chương X:`, lời dẫn AI `Dưới đây là...`/`As an AI`) mới nhận `severity="high"` (không bao giờ gán `critical`).
   - **Ngưỡng tần suất & ngữ cảnh (không cấm đơn lẻ):** Văn dịch máy (`một cách ...`, `bị/được ... bởi`, `cô ấy/anh ấy`), giải thích cảm xúc (`cảm thấy buồn bã/...`), chuyển cảnh khuôn mẫu (`Sáng hôm sau...`), lặp cụm 4 từ, và lời dẫn thoại lặp đều chỉ cảnh báo khi vượt ngưỡng tần suất hoặc xuất hiện liên tiếp; 1 lần dùng tự nhiên không bao giờ bị báo lỗi.
   - **Nhất quán xưng hô (`PronounPairRule` / `pronoun_map`):** Kiểm tra cặp nhân vật khi có bản đồ xưng hô khóa trước.
   - **Lẫn ngôn ngữ (`Q4-PROSE-MIXED-LANG`):** Bắt từ tiếng Anh lọt ngoài ngữ cảnh, tôn trọng `allowed_terms` và không báo nhầm từ tiếng Việt không dấu thông dụng.
5. **Kiểm định chất lượng cảnh (`SceneSpec`, `validate_scene_quality`):**
   - Bảo toàn tường minh các cảnh chậm mang giá trị cảm xúc (`is_emotional_breather=True` có đủ `scene_purpose` và `meaningful_change` luôn hợp lệ, không đòi `obstacle` hay `character_goal` hành động).
6. **Mảnh prompt văn phong dùng chung (`build_writing_style_fragment`):**
   - Tái sử dụng nguyên văn `backend.app.story.writing_contract.STYLE` của Codex.
   - Đầu ra giống hệt từng byte trên cả 3 provider `gpt`, `gemini`, `local` để khóa nhất quán giọng kể, ngôi kể, tên nhân vật, xưng hô và nhịp độ.

## 3. Đề xuất Change Request cho Codex (`CR-Q4-001`)

- **ID:** `CR-Q4-001`
- **Mục tiêu:** Tích hợp tùy chọn (opt-in, backward-compatible) mảnh prompt văn phong Q4 và bộ kiểm tra nhiễm bẩn kịch bản / văn xuôi tiếng Việt vào pipeline V1.2 mà không phá hợp đồng P01–P13.
- **Điểm chạm đề xuất (chỉ Codex thực hiện khi duyệt):**
  1. `backend/app/story/writing_contract.py` / stage `P06` & `P10`: ghép `build_writing_style_fragment(...)` làm phần bổ sung ngay sau `DIRECTIONS["P06"]` / `DIRECTIONS["P10"]` khi `StoryWritingContractExt.writing_style_profile` được kích hoạt.
  2. `backend/app/story/validators.py` / `gates.py`: gọi `validate_vietnamese_prose(...)` ở chế độ `script=True`, map các finding `severity="high"` (`Q4-PROSE-CONTAMINATION`) vào cổng chặn `A02`, đồng thời giữ các finding `low`/`medium` dưới dạng cảnh báo tư vấn (`advisory`) không tự động chặn xuất bản.
  3. `backend/app/story/quality_ext/__init__.py`: re-export các symbol công khai của `writing_style.py` ở bước hội tụ Wave 2.
- **Rủi ro & tương thích ngược:** Không thay đổi rubric 100 điểm (`LIMITS`), ngưỡng đạt `>= 85`, hay giới hạn tối đa 2 vòng viết lại.

## 4. Kết quả kiểm thử

- Lệnh: `D:\Tool Tạo Audio\.venv\Scripts\python.exe -m pytest tests/antigravity/test_q4_writing_style.py -v`
- Kết quả: **15 passed, 0 failed** (offline 100%, không gọi API ngoài).
