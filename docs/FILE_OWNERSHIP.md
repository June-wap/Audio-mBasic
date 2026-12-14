## 14/12/2026 · V1.2 Hybrid và Antigravity

Theo CODEX_ANTIGRAVITY_COORDINATION.md, Codex giữ quyền tích hợp duy nhất. Lõi provider, API, registry, GPU, queue, schema, migration, pipeline, gate, frontend và CI thuộc Codex. Antigravity tiếp tục quality_ext, tests/antigravity và docs/antigravity trên nhánh riêng. Thay đổi file dùng chung qua CR.

# Quyền sửa V1.2
- Lead · script_api.py, story/local.py, hợp đồng, gateway, registry, migration, tài liệu quản trị.
- A · ai/oauth_openai.py, account_execution.py, file account riêng và test.
- B · story/script_export.py, bộ kiểm tra chất lượng và test riêng.
- C · công cụ đo local và test riêng.
- D · frontend/src/script*, script_queue.py và test riêng.
- E · tài liệu QA, test độc lập và hướng dẫn cài đặt.
Mỗi worktree v12-final-{a,b,c,d,e} riêng, không đổi nguồn gốc.
