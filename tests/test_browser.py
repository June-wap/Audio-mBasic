import os
import sys
import re
import socket
import subprocess
import time

import httpx
import pytest
from playwright.sync_api import sync_playwright, expect


@pytest.fixture
def server(legacy_ui,):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    env = dict(os.environ, ASF_PORT=port, ASF_BROWSER="0")
    url = "http://127.0.0.1:" + port
    proc = subprocess.Popen([sys.executable, "tests/legacy_launcher.py"], env=env)
    try:
        with httpx.Client(trust_env=False) as client:
            for _ in range(80):
                assert proc.poll() is None
                try:
                    if client.get(url).is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.2)
            else:
                raise AssertionError("API did not start")
        yield url
    finally:
        subprocess.run([sys.executable, "manage.py", "stop"], env=env, check=True)
        assert proc.wait(timeout=15) == 0


def test_studio(server):
    url = server
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.get_by_text("Tạo lô thử", exact=True).first.click(timeout=7000)
        page.get_by_label("Số nhiệm vụ").fill("2")
        page.get_by_text("Đưa vào hàng đợi").click()
        expect(page.locator("tbody tr")).to_have_count(2)
        page.get_by_role("button", name="Tạm dừng", exact=True).click(timeout=5000)
        page.get_by_text("Tiếp tục", exact=True).click(timeout=5000)
        expect(page.get_by_text("Hoàn tất mô phỏng", exact=True)).to_be_visible(
            timeout=15000
        )
        with page.expect_download() as result:
            page.get_by_text("Tải JSON mô phỏng").click()
        assert '"simulation":true' in result.value.path().read_text("utf-8")
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        page.get_by_role("button", name="Nhà cung cấp AI").click()
        page.get_by_label("Bật mô phỏng").check()
        page.get_by_role("button", name="Lưu cấu hình").click()
        page.get_by_role("button", name="Kiểm tra kết nối").click(timeout=5000)
        expect(page.get_by_text("MOCK sẵn sàng trên máy.")).to_be_visible()
        page.get_by_label("ID model").fill("local-test")
        page.get_by_role("button", name="Lưu model").click()
        page.get_by_label("Mã tác vụ").fill("P01")
        page.get_by_role("button", name="Lưu tuyến").click()
        page.get_by_label("Nội dung thử").fill("Thử nghiệm")
        page.get_by_role("button", name="Chạy MOCK").click(timeout=5000)
        expect(page.locator(".gateway pre")).to_contain_text('"simulation": true')
        expect(page.locator(".ledger tbody")).to_contain_text("local-test")
        page.get_by_role("button", name="OpenAI", exact=True).click()
        expect(page.get_by_label("API Key")).to_have_attribute("type", "password")
        expect(page.get_by_role("button", name="Kiểm tra kết nối")).to_be_disabled()
        # Create a disabled, keyless provider. Even the smoke test must wait for consent.
        page.get_by_role("button", name="Lưu cấu hình").click()
        page.get_by_label("ID model").fill("offline-only")
        for name in ("input_price", "output_price"):
            page.locator(f'input[name="{name}"]').fill("1")
        page.get_by_role("button", name="Lưu model").click()
        page.get_by_label("Mã tác vụ").fill("probe")
        page.get_by_role("button", name="Lưu tuyến").click()
        page.get_by_label("Mẫu thử LIVE").select_option("json", timeout=5000)
        expect(page.locator('input[name="limit"]')).to_have_value("64")
        expect(page.locator('textarea[name="json"]')).to_have_value(
            '{"type":"object","properties":{"ok":{"type":"boolean"}},"required":["ok"],"additionalProperties":false}'
        )
        sent = []
        prompts = []

        def decline(dialog):
            prompts.append(dialog.message)
            dialog.dismiss()

        page.on("dialog", decline)
        page.on("request", lambda r: sent.append(r.url))
        page.get_by_role("button", name="Xác nhận gửi LIVE").click()
        page.get_by_label("Mẫu thử LIVE").select_option("text")
        expect(page.locator('textarea[name="json"]')).to_have_value("")
        page.get_by_role("button", name="Xác nhận gửi LIVE").click()
        assert len(prompts) == 2 and all("không dự phòng" in msg for msg in prompts)
        assert not any(u.endswith("/generate") for u in sent)
        assert page.evaluate("localStorage.length") == 0
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        assert not errors
        browser.close()


def test_story_editor(server):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server)

        def button(label):
            return page.get_by_role("button", name=label, exact=True)

        button("Kho truyện").click(timeout=7000)
        button("Thể loại & mô típ").click()
        page.get_by_label("Tên", exact=True).fill("Thử nghiệm")
        button("Lưu danh mục").click()
        expect(button("Thử nghiệm · 10")).to_be_visible()
        button("Mẫu prompt").click()
        button("P06").click()
        expect(page.locator("textarea[name=template]")).to_have_value(
            re.compile(".*CHAPTER_WRITE.*", re.S)
        )
        button("Tạo lô truyện").click()
        page.get_by_role("spinbutton", name="Thời lượng mục tiêu (phút)").fill("30")
        button("Tạo truyện MOCK").click()
        editor = page.get_by_label("Nội dung chương")
        expect(editor).to_be_visible(timeout=30000)
        assert "Minh An" in editor.input_value()
        page.get_by_label("Chọn chương").select_option("1")
        assert "Ngày 2" in editor.input_value()
        button("Kiểm tra lại").click()
        expect(button("Duyệt bản MOCK")).to_be_enabled()
        button("Duyệt bản MOCK").click()
        expect(page.get_by_text("Đã duyệt bản MOCK.")).to_be_visible()
        editor.fill("Nội dung kiểm thử trên Edge.")
        button("Lưu chương").click()
        expect(page.get_by_text("Đã tạo phiên bản kịch bản mới.")).to_be_visible()
        expect(button("Duyệt bản MOCK")).to_be_disabled()
        button("Kiểm tra lại").click()
        expect(page.get_by_text("Cần rà soát", exact=True)).to_be_visible()
        expect(button("Duyệt bản MOCK")).to_be_disabled()
        with page.expect_download() as dl:
            page.get_by_role("link", name="full_script.txt").click()
        assert "Nội dung kiểm thử trên Edge." in dl.value.path().read_text("utf-8")
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        assert not errors
        browser.close()
