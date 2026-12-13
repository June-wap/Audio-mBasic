import os
import socket
import subprocess
import sys
import time

import httpx
from playwright.sync_api import sync_playwright, expect


def test_studio():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    env = dict(os.environ, ASF_PORT=port, ASF_BROWSER="0")
    url = "http://127.0.0.1:" + port
    proc = subprocess.Popen(["cmd.exe", "/c", "START.bat"], env=env)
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
            assert not errors
            browser.close()
    finally:
        subprocess.run(["cmd.exe", "/c", "STOP.bat"], env=env, check=True)
        assert proc.wait(timeout=15) == 0
