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
            expect(page.locator("#arena tbody tr")).to_have_count(6)
            expect(page.locator("#assistant-status")).to_contain_text("Desativado")
            expect(page.locator("#dataset-rows")).to_contain_text("Nenhum dataset")
            page.click("#import-dataset")
            page.set_input_files(
                "[name=dataset_file]",
                "fixtures/synthetic/dataset-example.csv",
            )
            page.fill("[name=source_name]", "Fixture sintética de browser")
            page.fill("[name=instrument]", "EUR/USD")
            page.fill("[name=market_type]", "synthetic")
            page.fill("[name=timezone]", "UTC")
            page.click("#dataset-form .primary")
            expect(page.locator("#dataset-rows")).to_contain_text("ds-")
            expect(page.locator("#experiment-dataset")).to_have_value(
                page.locator("#experiment-dataset option").nth(1).get_attribute("value")
            )
            expect(page.locator("#selected-dataset-meta")).to_contain_text(
                "6 observações"
            )
            expect(page.locator("#selected-dataset-meta")).to_contain_text(
                "não verificada independentemente"
            )
            expect(page.locator("#experiment-hypothesis option")).to_have_count(5)
            page.select_option("#experiment-hypothesis", "mean-reversion|1.0")
            page.click("#experiment-form .primary")
            expect(page.locator("#job-rows")).to_contain_text("job-", timeout=10000)
            expect(page.locator("#job-rows")).to_contain_text(
                "Relatório retrospectivo; hipótese não validada", timeout=10000
            )
            page.click("#job-rows button:has-text('Ver relatório')")
            expect(page.locator("#report-content")).to_contain_text("coverage")
            expect(page.locator("#report-content")).to_contain_text("synthetic")
            expect(page.locator("#report-content")).to_contain_text("configuration")
            expect(page.locator("#report-content")).to_contain_text(
                "not independently verified"
            )
            expect(page.locator("#report-content")).to_contain_text(
                '"hypothesis_id": "mean-reversion"'
            )
            page.click("#configure")
            assert not errors, errors
            expect(page.locator("dialog").first).to_be_visible()
            page.fill("[name=expiry]", "1")
            page.select_option("[name=asset]", "USD/BRL Sintético")
            page.click("dialog:not([id]) .primary")
            page.click("#play")
            expect(page.locator("#asset")).to_have_text("USD/BRL Sintético")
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
