"""Capture documentation screenshots by driving the real application.

Synthetic sample data is uploaded through the actual UI, so every screenshot
shows genuine engine output (no mock-ups, no fake numbers).

Run with the development server listening on 127.0.0.1:5000::

    python tools/capture_screenshots.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5000"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "screenshots"
SAMPLE = ROOT / "sample_data"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as play:
        browser = play.chromium.launch(args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 950})
        page.set_default_timeout(20000)

        page.goto(f"{BASE}/", wait_until="networkidle")
        page.screenshot(path=str(OUT / "01_home.png"), full_page=True)

        # --- upload both files through the UI ---------------------------
        page.goto(f"{BASE}/upload", wait_until="networkidle")
        page.screenshot(path=str(OUT / "02_upload_empty.png"), full_page=True)

        page.set_input_files('form[action="/upload/invoice"] input[type=file]',
                             str(SAMPLE / "sample_invoices.csv"))
        page.click('form[action="/upload/invoice"] button[type=submit]')
        page.wait_for_load_state("networkidle")

        page.goto(f"{BASE}/upload", wait_until="networkidle")
        page.set_input_files('form[action="/upload/payment"] input[type=file]',
                             str(SAMPLE / "sample_payments.csv"))
        page.click('form[action="/upload/payment"] button[type=submit]')
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(OUT / "03_preview_validation.png"), full_page=True)

        # --- mapping ----------------------------------------------------
        page.goto(f"{BASE}/mapping", wait_until="networkidle")
        page.screenshot(path=str(OUT / "04_column_mapping.png"), full_page=True)
        # Saving one mapping redirects to the setup page once both files have a
        # mapping, so each form is submitted from a freshly loaded page.
        page.click('form[action="/mapping/payment"] button[type=submit]')
        page.wait_for_load_state("networkidle")
        page.goto(f"{BASE}/mapping", wait_until="networkidle")
        page.click('form[action="/mapping/invoice"] button[type=submit]')
        page.wait_for_load_state("networkidle")

        # --- configuration ----------------------------------------------
        page.goto(f"{BASE}/configure", wait_until="networkidle")
        page.screenshot(path=str(OUT / "05_reconciliation_setup.png"), full_page=True)

        # --- run ---------------------------------------------------------
        page.click('form[action="/reconcile"] button[type=submit]')
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(1200)          # let Chart.js finish its animation
        page.screenshot(path=str(OUT / "06_dashboard.png"), full_page=True)

        page.goto(f"{BASE}/exceptions", wait_until="networkidle")
        page.screenshot(path=str(OUT / "07_exceptions.png"), full_page=True)

        page.goto(f"{BASE}/downloads", wait_until="networkidle")
        page.screenshot(path=str(OUT / "08_downloads.png"), full_page=True)

        page.goto(f"{BASE}/about", wait_until="networkidle")
        page.screenshot(path=str(OUT / "09_methodology.png"), full_page=True)

        # --- mobile check -------------------------------------------------
        # Resizing the same page keeps the session, so this is the real dashboard
        # rendered at a phone width (not an empty state).
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(f"{BASE}/dashboard", wait_until="networkidle")
        page.wait_for_timeout(1200)
        page.screenshot(path=str(OUT / "10_dashboard_mobile.png"), full_page=False)
        page.goto(f"{BASE}/upload", wait_until="networkidle")
        page.screenshot(path=str(OUT / "11_upload_mobile.png"), full_page=False)

        browser.close()

    for path in sorted(OUT.glob("*.png")):
        print(f"{path.name:<32} {path.stat().st_size / 1024:8.1f} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
