"""Playwright UI E2E Test for Audio-Only V1.1 Flow on 127.0.0.1:8003 (Agent D)."""

from __future__ import annotations

import os
import sys
import socket
import subprocess
import time

import httpx
import pytest
from playwright.sync_api import expect, sync_playwright


@pytest.fixture
def server_8003(legacy_ui,tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
    data_dir = tmp_path / "asf_e2e_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ,
        ASF_PORT=port,
        ASF_DATA=str(data_dir),
        ASF_BROWSER="0",
    )
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen([sys.executable, "tests/legacy_launcher.py"], env=env)
    try:
        with httpx.Client(trust_env=False) as client:
            for _ in range(100):
                assert proc.poll() is None, "V1.1 test launcher exited unexpectedly"
                try:
                    if client.get(url).is_success:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.2)
            else:
                raise AssertionError(f"Server did not start on {url}")
        yield url
    finally:
        subprocess.run([sys.executable, "manage.py", "stop"], env=env, check=False)
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_e2e_audio_only_v11_story_quality_approve_and_mock_labels(server_8003):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))

        page.goto(server_8003)

        def btn(label: str):
            return page.get_by_role("button", name=label, exact=True)

        # Navigate to Story Library -> Create MOCK story batch
        btn("Kho truyện").click(timeout=10000)
        btn("Tạo lô truyện").click()
        page.get_by_role("spinbutton", name="Thời lượng mục tiêu (phút)").fill("30")
        btn("Tạo truyện MOCK").click()

        # Wait for MOCK story generation & editor
        editor = page.get_by_label("Nội dung chương")
        expect(editor).to_be_visible(timeout=30000)

        # Run Quality Check & Approve MOCK script (wait until export completes & button enabled)
        expect(btn("Kiểm tra lại")).to_be_enabled(timeout=20000)
        btn("Kiểm tra lại").click()
        expect(btn("Duyệt bản MOCK")).to_be_enabled(timeout=20000)
        btn("Duyệt bản MOCK").click()
        expect(page.get_by_text("Đã duyệt bản MOCK.")).to_be_visible()

        # Verify audio-only script exports exist and NO MP4/video export links exist
        expect(page.get_by_role("link", name="full_script.txt")).to_be_visible()
        expect(page.get_by_role("link", name="full_script.json")).to_be_visible()
        expect(page.get_by_role("link", name="manifest.json")).to_be_visible()
        assert page.locator('a[href*=".mp4"]').count() == 0

        # Download full_script.json and confirm MOCK simulation flag
        with page.expect_download() as dl:
            page.get_by_role("link", name="full_script.json").click()
        downloaded = dl.value.path().read_text("utf-8")
        assert '"simulation": true' in downloaded or '"simulation":true' in downloaded

        # Edit chapter after approval -> invalidates approval & disables Approve button
        editor.fill("Nội dung chỉnh sửa E2E kiểm tra mất hiệu lực duyệt.")
        btn("Lưu chương").click()
        expect(page.get_by_text("Đã tạo phiên bản kịch bản mới.")).to_be_visible()
        expect(btn("Duyệt bản MOCK")).to_be_disabled()

        assert not errors, f"Unexpected page errors: {errors}"
        browser.close()
