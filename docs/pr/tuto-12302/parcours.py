"""Replay of docs/pr/tuto-12302/parcours.md (steps 1, 3 and 4).

Usage: parcours.py <output dir>. Target read from PARCOURS_URL, PARCOURS_DB,
PARCOURS_LOGIN and PARCOURS_PASSWORD. Test database only.
"""

import os
import sys
import xmlrpc.client as xmlrpc

from playwright.sync_api import sync_playwright

URL = os.environ.get("PARCOURS_URL", "http://localhost:8069")
DB = os.environ["PARCOURS_DB"]
LOGIN = os.environ.get("PARCOURS_LOGIN", "admin")
PASSWORD = os.environ.get("PARCOURS_PASSWORD", "admin")
OUT = sys.argv[1]

uid = xmlrpc.ServerProxy(URL + "/xmlrpc/2/common").authenticate(DB, LOGIN, PASSWORD, {})
models = xmlrpc.ServerProxy(URL + "/xmlrpc/2/object", allow_none=True)


def call(model, method, *args, **kwargs):
    return models.execute_kw(DB, uid, PASSWORD, model, method, list(args), kwargs)


company = call("res.users", "read", [uid], ["company_id"])[0]["company_id"][0]


def xmlid(name):
    return call(
        "ir.model.data", "check_object_reference", "account", f"{company}_{name}"
    )[1]


def account(code):
    return call("account.account", "search", [("code", "=", code)], limit=1)[0]


def move(move_type, partner, lines, date):
    move_id = call(
        "account.move",
        "create",
        {
            "move_type": move_type,
            "partner_id": partner,
            "invoice_date": date,
            "date": date,
            "invoice_line_ids": [
                (
                    0,
                    0,
                    {
                        "name": label,
                        "quantity": 1,
                        "price_unit": price,
                        "account_id": account(code),
                        "tax_ids": [(6, 0, [xmlid(tax)])],
                    },
                )
                for label, price, tax, code in lines
            ],
        },
    )
    call("account.move", "action_post", [move_id])
    return move_id


def pay(move_id, date):
    ctx = {"active_model": "account.move", "active_ids": [move_id]}
    wizard = call(
        "account.payment.register", "create", {"payment_date": date}, context=ctx
    )
    call("account.payment.register", "action_create_payments", [wizard], context=ctx)


client = call("res.partner", "create", {"name": "Famille Dupont"})
hotel = call("res.partner", "create", {"name": "Hôtel de la Plage"})
invoice = move(
    "out_invoice",
    client,
    [("Séjour à Nice", 1200, "vat_margin_tax_sale_0", "706500")],
    "2026-12-02",
)
bill = move(
    "in_invoice",
    hotel,
    [
        ("Hôtel", 500, "vat_margin_tax_purchase_20", "604500"),
        ("Autocar", 150, "vat_margin_tax_purchase_20", "604500"),
        ("Restaurant", 200, "vat_margin_tax_purchase_10", "604500"),
    ],
    "2026-12-03",
)
pay(invoice, "2026-12-10")
pay(bill, "2026-12-11")
period = call(
    "vat.margin.period", "create", {"company_id": company, "date_from": "2026-12-01"}
)
call("vat.margin.period", "action_compute", [period])
template = call(
    "product.template", "create", {"name": "Séjour à Nice (tuto)", "type": "service"}
)
call("product.template", "write", [template], {"vat_on_margin": True})

with sync_playwright() as p:
    browser = p.chromium.launch(args=["--no-sandbox"])
    ctx = browser.new_context(viewport={"width": 1500, "height": 900}, locale="fr-FR")
    page = ctx.new_page()
    page.goto(f"{URL}/web/login?db={DB}")
    page.fill("input[name=login]", LOGIN)
    page.fill("input[name=password]", PASSWORD)
    page.press("input[name=password]", "Enter")
    page.wait_for_selector(".o_navbar", timeout=60000)
    page.goto(f"{URL}/odoo/action-sale.product_template_action/{template}")
    page.wait_for_selector(".o_form_view", timeout=60000)
    page.locator(".o_notebook_headers a", has_text="Comptabilité").click()
    page.wait_for_timeout(1200)
    assert page.locator("div[name=vat_on_margin] input:checked").count() == 1
    page.screenshot(path=f"{OUT}/article.png")
    page.goto(f"{URL}/odoo/action-l10n_fr_vat_on_margin.vat_margin_period_action")
    page.wait_for_selector(".o_data_row")
    page.click(".o_data_row td[name=name]")
    page.wait_for_selector(".o_form_view", timeout=60000)
    page.locator(".o_notebook_headers a", has_text="Détail").click()
    page.wait_for_timeout(1500)
    assert "200,00" in page.locator(".o_list_footer").inner_text()
    page.screenshot(path=f"{OUT}/detail.png")
    pdf = ctx.request.get(
        f"{URL}/report/pdf/account.report_invoice_with_payments/{invoice}"
    )
    with open(f"{OUT}/facture.pdf", "wb") as handle:
        handle.write(pdf.body())
    browser.close()
