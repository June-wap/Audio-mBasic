# Bàn giao Benchmark Local 30 phút cho Codex · Biên bản chuông thứ ba

- **Nhánh Antigravity:** `antigravity/local-30m-benchmark` (worktree riêng `D:/ASF-Antigravity-Worktrees/local-30m-benchmark`)
- **Base SHA:** `935dd8dbde45b39e5d61a0db61a1d05392a7c7fd`
- **Tác phẩm đối chứng:** *Biên bản chuông thứ ba* (Linh dị/quy tắc, 30 phút, 7 chương, mục tiêu ~6.900 đơn vị khoảng trắng)
- **Trạng thái kết thúc:** **`BLOCKED`** tại `P08-01` (Chương 1) sau đủ 2 vòng sửa `P10-01`. Chưa đạt QC, chưa tới `P09`/`WAITING_APPROVAL`, **chưa duyệt xuất**, **không tạo ZIP**.
- **Quyền hạn:** Codex giữ quyền tích hợp; Owner giữ quyền nghiệm thu. Không merge `main`, không tự push. Giữ nguyên DB/checkpoint Gemini cũ và Ollama mặc định (`11434`) của Owner.

---

## 1. Xác minh điều kiện chạy & Preflight

| Hạng mục | Giá trị thực đo |
|---|---|
| Git Base SHA | `935dd8dbde45b39e5d61a0db61a1d05392a7c7fd` |
| Story ID (Local run duy nhất) | `de78323d00b44fa6923fd13e16031072` |
| Mode / Preset / Strategy | `LOCAL` / `None` (nhập thủ công P01–P05) / `manual` (`metrics.strategy=SEMI_AUTO`) |
| Rule pack versions (base, 43 rules) | `registry=1.0.0`, `universal=1.0.0`, `structure=1.0.0`, `character_world=1.0.0`, `audio=1.0.0`, `Linh dị/quy tắc=1.0.0` |
| Extension pack versions (6 rules) | `trope_rule_packs=1.2.0`, `genre_depth_packs=1.2.0`, `compatibility_matrix=1.2.0` |
| SHA-256 `hybrid_manual_30m_plan.json` | `ab77d7b5136d682ed86aaab35282ff97b86084142ac1e70ab6bcba872a0ede12` |
| `extension_snapshot_hash` | `7965cd24bb95dc2fb15c2979db99f6516761bd7ed9910e13eda715951c8ee427` (khớp `HYBRID_MANUAL_30M_PLAN.md`) |
| SHA-256 canonical `writing_contract` | `bed6eae1869f1eaf1fa4ef4f11b685022a205db4fbd2d75948527f24c83a87c0` |
| Đường dẫn DB tương đối (cô lập) | `.runtime/local_30m_data/database/asf.sqlite` (nằm trong `.gitignore`) |
| Model & Digest | `gemma3:4b` · `68ceab7e468a31c988b44d5a4984a0e21f58c4f7158c6ce29c1804babac38df7` (khớp `LOCAL_DIGESTS`) |
| Ollama cô lập & bằng chứng tắt Cloud | `http://127.0.0.1:11439` (`OLLAMA_NO_CLOUD=1`, `ASF_SCRIPT_OLLAMA_URL=http://127.0.0.1:11439`) → `GET /api/status` trả `{"cloud":{"disabled":true,"source":"env"}}` trước suy luận; đã dừng tiến trình cô lập sau khi xong |
| Thời điểm chạy | Lượt 1 (tạo job → `P06-01` → lỗi `NameError` ở `P08-01`): ~`2026-12-14T22:22:51+07:00`, `97s`; Lượt 2 (resume đúng job từ `P08-01` → `BLOCKED`): `2026-12-14T22:24:58+07:00` → `2026-12-14T22:27:17+07:00` (`138.36s`) |
| Preflight & Import `P01–P05` | `POST /api/v1/system/plan` (30 phút) PASS; `SELECTION → P01 → P02 → P03 → P04 → P05 → CONTEXT-01 → P06-01` hoàn tất với **0 LLM calls** |

---

## 2. Bảng so sánh Local (`gemma3:4b`) vs Baseline Gemini (`bb63dde`)

| Chỉ số | Local (`gemma3:4b`, `935dd8d` + patch `evidence`) | Baseline Gemini (`bb63dde`, giữ nguyên để đối chứng) |
|---|---|---|
| Số chương được chấp nhận (`P06` + `P08` + `P07`) | **0/7** (có 1 bản nháp Chương 1 qua `P06`, bị `BLOCKED` ở `P08-01`) | **0/7** (dừng ở `P06-01`) |
| Độ dài bản nháp (đơn vị khoảng trắng) | **1.007** đơn vị (Chương 1, 4.501 ký tự, 23 đoạn, ~4,38 phút @ 230 đv/phút) | **0** (2 phản hồi bị loại không lưu văn bản) |
| Input / Output tokens (có usage) | **26.548** in / **10.808** out (`8/9` calls có usage; 1 call `P08-01` lỗi HTTP 500 không có usage) | **3.700** in / **2.538** out (thinking: `UNKNOWN`) |
| Request theo stage | `P01–P05`: 0 (nhập cục bộ); `P06`: **2** (1 retry); `P08`: **5**; `P10`: **2**; `P07/P09/P11`: 0 · **Tổng: 9 calls** | `discovery`: **1**; `P06`: **2**; các stage khác: 0 · **Tổng: 3/26** |
| Thời gian thực | **225,27s** tổng `elapsed_ms` LLM (`~235,4s` wall-clock gộp 2 lượt) | `6,66s` + `9,22s` cho 2 lượt `P06-01` (wall-clock tổng: `UNKNOWN`) |
| Peak RAM / VRAM | Peak RAM hệ thống **15.246,4 / 16.104,5 MiB** (baseline 14.774,4 MiB, `+472 MiB`); Peak VRAM **4.007 / 6.141 MiB** (baseline trước nạp model `8 MiB`, RTX 4050 Laptop) | `UNKNOWN` |
| Lỗi `P06` | Attempt 0 `invalid` (`28,99s`, 1.859 in / 1.137 out; nguyên nhân chi tiết `UNKNOWN` do crash ở `P08-01` trước khi ghi log chẩn đoán lượt 1); Attempt 1 `ok` (`31,44s`, 1.931 in / 1.693 out): `ordinal=1`, `1.007` đơn vị (`800–1.200`), có dấu câu kết, JSON hợp lệ, không timeout | 2 lượt `P06-01` bị validator chặn cùng mã lỗi (ordinal hoặc độ dài ngoài `800–1.200`), không lưu text nên chưa tách được điều kiện nào sai |
| QC & Điểm P09 | `quality=NEEDS_REVIEW`, `score=None` (chưa tới `P09`), `blocking=4` ở `P08-01` cuối | Chưa tới QC / P09 |
| Trạng thái duyệt & Xuất | `stage=BLOCKED`, `approved=false`, `export_eligible=false`, chưa tạo ZIP | Dừng tại checkpoint `P06-01`, chưa duyệt, chưa tạo ZIP |
| Chi phí API | **`$0`** (`cost_microusd=0`, hoàn toàn offline loopback) | Phí thực trên báo cáo Google: `UNKNOWN` |

### Chi tiết usage theo stage (Local `gemma3:4b`)

| Stage | Attempts | Measured | Input tokens | Output tokens | Elapsed (ms) | Retries | Trạng thái từng lượt |
|---|---:|---:|---:|---:|---:|---:|---|
| `P06-01` | 2 | 2 | 3.790 | 2.830 | 60.422 | 1 | `invalid` (retry 0) → `ok` (retry 1) |
| `P08-01` | 5 | 4 | 12.184 | 5.067 | 107.422 | 0 | `invalid` (lượt 1 trước vá `NameError`), `WAITING_GEMINI_REWRITE` (5 issues), `error` (HTTP 500 `local_llm`), `WAITING_GEMINI_REWRITE` (7 issues), `WAITING_GEMINI_REWRITE` (7 issues → `BLOCKED`) |
| `P10-01` | 2 | 2 | 10.574 | 2.911 | 57.422 | 0 | `ok` (vòng 1, 28,97s), `ok` (vòng 2, 28,45s) |

---

## 3. Finding kỹ thuật & chất lượng

### 3.1 Lỗi lõi phát hiện khi chạy thật (Core Bug · Cần Codex review & tích hợp)

| ID | Thành phần (Chủ sở hữu) | Mức độ | Trạng thái | Mô tả & Bằng chứng |
|---|---|---|---|---|
| `BUG-LOCAL-01` | `backend/app/story/local.py:20` & `:138` (Codex) | **CRITICAL** | Đã vá tạm 1 dòng trên nhánh riêng + thêm test MOCK | `local.status()` gọi `evidence.instruction(i, cfg["writing_contract"], count(story["duration"]))` khi `issues` khác rỗng, nhưng `evidence` chưa được import trong `local.py` (`from . import gates, route`). Kết quả: `NameError: name 'evidence' is not defined` làm sập `POST /api/v1/scripts/{sid}/advance` ngay khi `P08-01` phát sinh finding đầu tiên. Bản vá: `from . import evidence, gates, route`. |

### 3.2 Đánh giá chất lượng Chương 1 & nguyên nhân `BLOCKED` (không trích toàn văn chương)

| Rule / ID | Chương | Mức độ | Trạng thái | Bằng chứng cục bộ (chỉ số / trích đoạn ngắn) |
|---|---:|---|---|---|
| `C01` (ID nhân vật / Bible) | 1 | **HIGH** | `VERIFIED_LOCAL` | Bản nháp Chương 1 tự thêm nhân vật ngoài Bible (`Lý Hùng`) vào sổ trực hiện tại, trong khi `P03.fixed.characters` chỉ khai báo `mai` và `tu`. |
| `U06` / `LD03` (Timeline & dàn ý) | 1 | **HIGH** | `VERIFIED_LOCAL` | Chương 1 mở bằng chuông thứ hai đã tắt (`has_hoi2=True`, `has_hoi1=False`) và Ông Tư đã mở tủ sổ ngay Chương 1, vượt tiến độ `P04` (Chương 1 chỉ có hồi một; hồi hai khóa tên ở cuối Chương 2 và Ông Tư né tủ sổ ở Chương 2). **Ghi chú kế hoạch:** `P05` hook #1 trong `hybrid_manual_30m_plan.json` có câu mở đầu nhắc *"Chuông thứ hai vừa tắt..."* khiến model bám hook mà lệch timeline `P04` Chương 1. |
| `P10-ECHO` (Rewrite không sửa nội dung) | 1 | **HIGH** | `VERIFIED_LOCAL` | So sánh 3 phiên bản artifact `P06-01` trong `.runtime/local_30m_data`: `rev1` (`1.007` từ, `4.502` ký tự, sha `afc1228b8f05afc3`) → `rev2` sau `P10-01` vòng 1 (`1.007` từ, `4.501` ký tự, sha `6884e0a5f68fa70b`, tương đồng `99,99%`, chỉ đổi 1 ký tự) → `rev3` sau `P10-01` vòng 2 (`1.007` từ, `4.501` ký tự, cùng sha `6884e0a5f68fa70b`, tương đồng `100,00%`). `gemma3:4b` sao chép gần nguyên văn bản nháp thay vì sửa lỗi. |
| `P08-OVERFLAG` (Reviewer 4B tự chặn tiền đề) | 1 | **MEDIUM** | `VERIFIED_LOCAL` | `gemma3:4b` ở `P08-01` liên tục gắn `critical`/`high` (`U04`) cho chính tiền đề bí ẩn mở truyện (yêu cầu giải thích ngay ở Chương 1 vì sao loa gọi tên Mai) và ở vòng 3 trả về `1` finding `unverified=true` (`id=1-5`), kích hoạt dừng `BLOCKED` sau 2 vòng sửa. |
| Phong cách & định dạng | 1 | **LOW** | `VERIFIED_LOCAL` | Không nhiễm Markdown (`**`/`##`), có dấu câu kết, độ dài đạt `1.007` đơn vị (`800–1.200`), giữ được hai nhân vật chính `Mai` và `Ông Tư`. |
| Chương 2–7, payoff, `P09`, `P11` | 2–7 | `N/A` | `NOT_REACHED` | Chưa chạy do pipeline dừng đúng luật tại `BLOCKED` ở `P08-01` (tối đa 2 vòng sửa). |

---

## 4. Thay đổi mã nguồn & Kết quả kiểm thử trên nhánh riêng

### Danh sách tệp thay đổi (từ `935dd8d`)
1. `backend/app/story/local.py` (Chủ sở hữu: **Codex** — đề xuất CR/bugfix 1 dòng: bổ sung import `evidence` để sửa `NameError` tại dòng 138; không đổi schema, không đổi API, không đụng provider/vault/quota/billing).
2. `tests/test_production_profile.py` (Bổ sung `test_local_status_formats_issues_with_writing_contract` xác minh `local.status()` định dạng `issues` có `writing_contract` không lỗi `NameError`).
3. `docs/antigravity/LOCAL_BENCHMARK_HANDOFF_TO_CODEX.md` (Tài liệu bàn giao này).

### Kết quả kiểm thử (phân biệt rõ MOCK vs Gemma thật)

| Loại kiểm thử | Lệnh thực thi | Kết quả | Thời gian | Phạm vi & Giới hạn |
|---|---|---|---:|---|
| **MOCK** · Pytest liên quan | `.venv\Scripts\pytest.exe -q tests/test_production_profile.py tests/test_script_local.py tests/test_local_llm.py tests/test_hybrid_writing.py tests/test_smart_hybrid.py` | **44 passed**, 0 failed, 1 warning (`StarletteDeprecationWarning`) | `9,26s` | Xác minh import kế hoạch Local, `local.status()` có `issues`, `LocalOpenAIProvider` MOCK, hybrid writing & smart hybrid. Chưa chạy full suite 350+ tests. |
| **BUILD** · Frontend | `npm --prefix frontend run build` (`tsc --noEmit && vite build`) | **PASSED** (0 errors) | `1,75s` | Xác minh build production frontend SCRIPT ONLY. |
| **MOCK** · Playwright E2E | `.venv\Scripts\pytest.exe -q tests/frontend/test_script_only.py tests/frontend/test_hybrid_ui.py` | **2 passed**, 0 failed | `11,49s` | Xác minh UI SCRIPT ONLY & Hybrid UI trên trình duyệt thực với backend MOCK. |
| **REAL LOCAL LLM** · Gemma 4B | 1 job cô lập `de78323d00b44fa6923fd13e16031072` qua `http://127.0.0.1:11439` (`OLLAMA_NO_CLOUD=1`) | Dừng **`BLOCKED`** tại `P08-01` sau 2 vòng `P10-01` | `225,27s` LLM (`~235,4s` wall) | Chỉ hoàn tất bản nháp Chương 1 (`1.007` từ); chưa có Chương 2–7, `P07`, `P09`, `P11`, `P12`, `P13`. Dữ liệu giữ cục bộ trong `.runtime/local_30m_data` (ngoài Git). |

---

## 5. Khuyến nghị cho Codex & Owner

1. **Tích hợp ngay bản vá 1 dòng `evidence` trong `backend/app/story/local.py`** (và test hồi quy tương ứng) vào `codex/integration-v12-script-only` — đây là lỗi runtime chắc chắn xảy ra bất cứ khi nào một truyện có `writing_contract` phát sinh finding ở `P08`.
2. **Rà soát mâu thuẫn hook `P05` vs `P04` Chương 1** trong `docs/benchmarks/hybrid_manual_30m_plan.json` (`P05` hook #1 nhắc *"Chuông thứ hai vừa tắt"* trong khi `P04` Chương 1 mới là hồi một và hồi hai ở cuối Chương 2).
3. **Cải thiện prompt/gate cho `P10` & `P08` trên model 4B (hoặc giữ tuyến Hybrid):** Với `gemma3:4b`, `P06-01` viết được đủ `1.007` từ (tốt hơn lượt Gemini `0` chương ở ngưỡng độ dài), nhưng `P10-01` bị hiện tượng lặp nguyên văn (`99,99%–100%`) và `P08-01` tự gắn lỗi `critical` lên chính tiền đề bí ẩn Chương 1, dẫn đến `BLOCKED` ngay Chương 1.
