import os
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


def test_panel(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "apps.api.main:app", "--port", str(port)],
        env={**os.environ, "KISE_DB": str(tmp_path / "browser.db")},
    )
    try:
        for _ in range(100):
            try:
                with urlopen(url + "/api/health", timeout=1) as response:
                    assert response.status == 200
                break
            except OSError:
                time.sleep(0.1)
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=os.getenv("KISE_CHROMIUM"))
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(url)
            expect(page.locator("tbody tr")).to_have_count(6)
            expect(page.locator("#health")).to_contain_text("FastAPI local online")
            expect(page.locator("#mode")).to_have_text(
                "Simulação local — sem conexão com a IQ Option"
            )
            expect(page.locator("#params")).to_contain_text("Simulação local")
            page.click("#configure")
            page.fill("[name=expiry]", "1")
            page.select_option("[name=asset]", "USD/BRL OTC")
            page.click(".primary")
            page.click("#play")
            expect(page.locator("#asset")).to_have_text("USD/BRL OTC")
            expect(page.locator("#events")).to_contain_text("resultado", timeout=12000)
            page.click("#play")
            expect(page.locator("#status")).to_contain_text("Pausado")
            page.reload()
            expect(page.locator("#status")).to_contain_text("Pausado")
            page.click("#play")
            expect(page.locator("#status")).to_contain_text("Em execução")
            page.click("#stop")
            expect(page.locator("#status")).to_contain_text("Interrompido")
            with page.expect_download() as download:
                page.click("#download")
            assert download.value.suggested_filename == "kise-1.json"
            page.set_viewport_size({"width": 375, "height": 812})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
