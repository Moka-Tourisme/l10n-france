"""Replay of the captures: customer invoice under the margin scheme (PDF and
screen), fiscal position, taxes. Target read from the environment."""

import os
import re
import subprocess
import sys

from playwright.sync_api import sync_playwright

URL = os.environ.get("PARCOURS_URL", "http://localhost:8152")
DB = os.environ.get("PARCOURS_DB", "vat-margin-12302")
LOGIN = os.environ.get("PARCOURS_LOGIN", "admin")
PASSWORD = os.environ.get("PARCOURS_PASSWORD", "admin")
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
# Names of the two invoices (without the regime, then with it), created beforehand.
AVANT = os.environ.get("PARCOURS_INVOICE_BEFORE", "FAC/2026/00002")
APRES = os.environ.get("PARCOURS_INVOICE_AFTER", "FAC/2026/00003")


def pdf_to_png(page, move_id, prefix):
    resp = page.request.get(f"{URL}/report/pdf/account.report_invoice/{move_id}")
    assert resp.ok and resp.body()[:4] == b"%PDF", resp.status
    pdf = os.path.join(OUT, f"{prefix}.pdf")
    open(pdf, "wb").write(resp.body())
    subprocess.run(
        [
            "pdftoppm",
            "-png",
            "-r",
            "80",
            "-f",
            "1",
            "-l",
            "1",
            "-singlefile",
            pdf,
            os.path.join(OUT, prefix),
        ],
        check=True,
    )
    os.remove(pdf)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="fr-FR")
    page.goto(f"{URL}/web/login?db={DB}")
    page.fill("input[name=login]", LOGIN)
    page.fill("input[name=password]", PASSWORD)
    page.press("input[name=password]", "Enter")
    page.wait_for_selector(".o_navbar, .o_home_menu", timeout=60000)

    def rpc(model, method, args, kwargs=None):
        return page.evaluate(
            """async ([m, me, a, k]) => (await (await fetch('/web/dataset/call_kw/'+m+'/'+me, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({jsonrpc:'2.0', method:'call', params:{model:m, method:me, args:a, kwargs:k}})})).json()).result""",
            [model, method, args, kwargs or {}],
        )

    ids = {}
    for key, name in (("avant", AVANT), ("apres", APRES)):
        found = rpc(
            "account.move",
            "search_read",
            [[["name", "=", name], ["partner_id.name", "=", "Famille Dupont"]]],
            {"fields": ["id", "amount_tax", "taxes_legal_notes"]},
        )
        assert found, name
        ids[key] = found[0]
    # Evidence before the captures: tax and mention really differ.
    assert (
        ids["avant"]["amount_tax"] == 240.0 and not ids["avant"]["taxes_legal_notes"]
    ), ids
    assert (
        ids["apres"]["amount_tax"] == 0.0
        and "Agences de voyages" in ids["apres"]["taxes_legal_notes"]
    ), ids

    pdf_to_png(page, ids["avant"]["id"], "facture-pdf-avant")
    pdf_to_png(page, ids["apres"]["id"], "facture-pdf-apres")

    page.goto(
        f"{URL}/odoo/action-account.action_move_out_invoice_type/{ids['apres']['id']}"
    )
    page.wait_for_selector(".o_form_view", timeout=30000)
    page.wait_for_timeout(1500)
    page.screenshot(path=os.path.join(OUT, "facture-ecran-apres.png"))

    pos = rpc(
        "account.fiscal.position",
        "search_read",
        [[["vat_on_margin", "=", True]]],
        {"fields": ["id"], "limit": 1},
    )
    assert pos
    page.goto(
        f"{URL}/odoo/action-account.action_account_fiscal_position_form/{pos[0]['id']}"
    )
    page.wait_for_selector(".o_form_view", timeout=30000)
    page.wait_for_timeout(1500)
    page.screenshot(path=os.path.join(OUT, "position-fiscale-apres.png"))
    browser.close()
