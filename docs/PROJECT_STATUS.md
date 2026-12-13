# Trạng thái ngày 13/12/2026

## Integration Milestone 01 · Audio-Only V1.1 (`integration/audio-only-v1.1`)

Đã hợp nhất Phase 4 Quality (`b3a0b6e`), Architect Contract V1.1 (`docs/API_CONTRACT.md`, `docs/SCOPE_V1_1.md`, `docs/MODULE_OWNERSHIP.md`, `docs/INTEGRATION_PLAN.md`) và Phase 5 Audio Engine (`62a5cd2`) trên nhánh tích hợp riêng `integration/audio-only-v1.1` (chưa merge `main`, chờ Project Owner phê duyệt).

- **DB Migration 006 (`006_audio.py`):** Thống nhất `voice_profiles`, `audio_runs`, `audio_chunks`, `audio_exports` và `tts_usage` ledger; giữ bất biến `001..005`; đã kiểm thử nâng cấp `005 → 006` có backup/restore, `integrity_check=ok`, `foreign_key_check=[]`.
- **Backend & Worker:** Đã mount `/api/v1/voices*`, `/api/v1/stories/{sid}/audio`, `/api/v1/audio/*`, `/api/v1/tts-usage`; nối `WindowsVault`, lease/fencing token, Tier-2 Approval Gate tại 3 điểm (enqueue, claim, pre-publish), chặn MOCK approval chạy LIVE TTS.
- **SCOPE-001:** Loại bỏ yêu cầu video (`16:9`/`9:16`, `template_id`) ở UI/API V1.1; đánh dấu Phase 6 `REMOVED_FROM_SCOPE`; giữ FFmpeg/FFprobe chỉ cho audio.
- **Frontend tối thiểu:** Thêm `frontend/src/Audio.tsx` (Voice Profiles, tạo audio từ kịch bản đã duyệt, tiến độ, pause/resume/retry/cancel, audio player, download MP3/WAV/SRT/ASS/manifest, hiển thị chi phí và nhãn MOCK/LIVE).
- **Kiểm thử:** 124/124 bài Python đạt (73 hồi quy Phase 1–4 + 24 Contract V1.1 + 7 E2E Integration + 20 Phase 5 Audio/TTS/Subtitle); `npm run build` đạt. Không gọi API trả phí; **chưa tuyên bố sản phẩm LIVE sẵn sàng**.

---

Phase 4 Quality Engine MOCK trên feature/phase-4-quality-engine từ 2b300f87356dbaa792ea2fa0ce5c8bd5a57aa1e4, chờ Project Owner review. Phase 2 được duyệt offline. Phase 2 và 3 chưa merge. Bản nháp riêng trong [PR 2](pr/PHASE_2.md) và [PR 3](pr/PHASE_3.md).

Đã bổ sung kiểm tra chương và toàn truyện, đối chiếu kho cục bộ, sửa có giới hạn và duyệt theo phiên bản. DB 005 đã được sao lưu trước nâng cấp. Xem TEST_REPORT.md và HANDOFF.md. Chưa nghiệm thu LIVE, chưa đánh giá sáng tác hay âm thanh. Dừng trước Phase 5.
