"""Captures the CA3 (box E2 and chatter): python3 parcours.py <suffix> [<dir>].

Target read from PARCOURS_URL / PARCOURS_DB / PARCOURS_LOGIN /
PARCOURS_PASSWORD, plus PARCOURS_COMPANY (id of the company that holds the CA3).
The first CA3 of that company is opened. With PARCOURS_REGENERATE=1 it is first
sent back to manual lines and generated again, as the accountant would do after
posting the margin declaration.
"""

import os
import re
import sys

from playwright.sync_api import sync_playwright

url = os.environ["PARCOURS_URL"].rstrip("/")
login = os.environ.get("PARCOURS_LOGIN", "admin")
password = os.environ["PARCOURS_PASSWORD"]
company = int(os.environ["PARCOURS_COMPANY"])
regenerate = os.environ.get("PARCOURS_REGENERATE") == "1"
suffix = sys.argv[1] if len(sys.argv) > 1 else "apres"
out = sys.argv[2] if len(sys.argv) > 2 else "."
ACTION = "l10n_fr_account_vat_return.l10n_fr_account_vat_return_action"


def click_button(page, pattern):
    page.get_by_role("button", name=re.compile(pattern, re.IGNORECASE)).first.click()
    page.wait_for_timeout(2500)


with sync_playwright() as p:
    browser = p.chromium.launch(args=["--no-sandbox"])
    page = browser.new_context(viewport={"width": 1500, "height": 1000}).new_page()
    page.set_default_timeout(120000)
    page.goto(f"{url}/web/login", wait_until="domcontentloaded")
    page.fill("input[name=login]", login)
    page.fill("input[name=password]", password)
    page.press("input[name=password]", "Enter")
    page.wait_for_selector(".o_navbar")
    page.context.add_cookies([{"name": "cids", "value": str(company), "url": url}])
    page.goto(f"{url}/odoo/action-{ACTION}")
    page.wait_for_selector(".o_list_view, .o_form_view")
    row = page.locator(".o_data_row").first
    assert row.count(), "no VAT return found for this company"
    row.click()
    page.wait_for_selector(".o_form_view")
    if regenerate:
        click_button(page, "Retour aux lignes manuelles|Back to manual")
        click_button(page, "Générer les lignes automatiques|Generate Automatic")
    page.wait_for_timeout(800)
    e2 = page.locator(".o_data_row", has_text="Autres opérations non imposables")
    assert e2.count() == 1, "box E2 not displayed"
    print("E2 line:", " ".join(e2.inner_text().split()))
    page.screenshot(path=f"{out}/ca3-{suffix}.png")
    chatter = page.locator(".o-mail-Chatter")
    chatter.scroll_into_view_if_needed()
    page.wait_for_timeout(800)
    page.screenshot(path=f"{out}/ca3-{suffix}-suivi.png")
    browser.close()
