"""Replay of the captures: monthly VAT on margin period, its detail, its
journal entry and the VAT return. Target read from the environment.

It creates a customer invoice under the margin scheme and its payment in the
month the next period proposes, then that period, and posts it.
"""

import os
import sys

from playwright.sync_api import sync_playwright

URL = os.environ.get("PARCOURS_URL", "http://localhost:8152")
DB = os.environ.get("PARCOURS_DB", "vat-period")
LOGIN = os.environ.get("PARCOURS_LOGIN", "admin")
PASSWORD = os.environ.get("PARCOURS_PASSWORD", "admin")
OUT = sys.argv[1] if len(sys.argv) > 1 else "."


def shot(page, name):
    page.wait_for_timeout(1200)
    page.screenshot(path=os.path.join(OUT, name))


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="fr-FR")
    page.goto(f"{URL}/web/login?db={DB}")
    page.fill("input[name=login]", LOGIN)
    page.fill("input[name=password]", PASSWORD)
    page.press("input[name=password]", "Enter")
    page.wait_for_selector(".o_navbar, .o_home_menu", timeout=60000)

    def rpc(model, method, args, kwargs=None):
        res = page.evaluate(
            "async ([m, me, a, k]) => (await (await fetch("
            "'/web/dataset/call_kw/' + m + '/' + me, {method: 'POST', "
            "headers: {'Content-Type': 'application/json'}, body: JSON.stringify("
            "{jsonrpc: '2.0', method: 'call', "
            "params: {model: m, method: me, args: a, kwargs: k}})})).json())",
            [model, method, args, kwargs or {}],
        )
        assert "error" not in res, res["error"]
        return res["result"]

    # 1. A file paid in the month of the first draft period, or of the
    # month the next period proposes (a second run reuses its draft).
    draft = rpc(
        "vat.margin.period",
        "search_read",
        [[["state", "=", "draft"]]],
        {"fields": ["date_from", "name"], "order": "date_from", "limit": 1},
    )
    month = rpc("vat.margin.period", "default_get", [["date_from", "company_id"]])
    date_from = draft[0]["date_from"] if draft else month["date_from"]
    company_id = month["company_id"]
    day = date_from[:8] + "10"
    position = rpc(
        "account.fiscal.position",
        "search_read",
        [[["vat_on_margin", "=", True], ["company_id", "=", company_id]]],
        {"fields": ["id"], "limit": 1},
    )
    tax = rpc(
        "account.tax",
        "search_read",
        [
            [
                ["vat_on_margin", "=", True],
                ["type_tax_use", "=", "sale"],
                ["company_id", "=", company_id],
            ]
        ],
        {"fields": ["id"], "limit": 1},
    )
    assert position and tax, (position, tax)
    partner = rpc(
        "res.partner", "name_create", ["Famille Dupont (parcours TVA marge)"]
    )[0]
    invoice_id = rpc(
        "account.move",
        "create",
        [
            {
                "move_type": "out_invoice",
                "partner_id": partner,
                "invoice_date": day,
                "fiscal_position_id": position[0]["id"],
                "invoice_line_ids": [
                    [
                        0,
                        0,
                        {
                            "name": "Séjour à Nice, 5 jours",
                            "quantity": 1,
                            "price_unit": 1200.0,
                            "tax_ids": [[6, 0, [tax[0]["id"]]]],
                        },
                    ]
                ],
            }
        ],
    )
    rpc("account.move", "action_post", [[invoice_id]])
    wizard = rpc(
        "account.payment.register",
        "create",
        [{"payment_date": day}],
        {
            "context": {
                "active_model": "account.move",
                "active_ids": [invoice_id],
            }
        },
    )
    rpc("account.payment.register", "action_create_payments", [[wizard]])

    # 2. List of the periods, from the menu.
    page.goto(f"{URL}/odoo/action-l10n_fr_vat_on_margin.vat_margin_period_action")
    page.wait_for_selector(".o_list_view, .o_view_nocontent", timeout=30000)
    shot(page, "periodes-liste.png")

    # 3. New period (or the draft one), computed.
    if draft:
        page.click(f".o_data_row:has-text('{draft[0]['name']}')")
    else:
        page.click(".o_list_button_add, .o-kanban-button-new")
    page.wait_for_selector(".o_form_view button[name=action_compute]")
    page.click("button[name=action_compute]")
    page.wait_for_selector(".o_field_widget[name=line_ids] .o_data_row")
    period = rpc(
        "vat.margin.period",
        "search_read",
        [[["date_from", "=", date_from], ["state", "=", "draft"]]],
        {"fields": ["id", "amount_received", "base_ttc", "tax_amount", "line_ids"]},
    )[0]
    assert period["amount_received"] >= 1200.0, period
    shot(page, "periode-calculee.png")

    # 4. Detail, pivot grouped by sales order.
    page.click("button[name=action_open_lines]")
    page.wait_for_selector(".o_list_view")
    page.click(".o_switch_view.o_pivot")
    page.wait_for_selector(".o_pivot")
    shot(page, "detail-pivot.png")
    page.click(".o_breadcrumb a:has-text('TVAM/')")
    page.wait_for_selector(".o_form_view button[name=action_post]")

    # 5. Post, then the journal entry.
    page.click("button[name=action_post]")
    page.wait_for_selector("button[name=action_open_move]")
    period = rpc(
        "vat.margin.period",
        "read",
        [[period["id"]], ["state", "move_id", "tax_amount", "base_ttc", "base_ht"]],
    )[0]
    assert period["state"] == "posted" and period["move_id"], period
    lines = rpc(
        "account.move.line",
        "search_read",
        [[["move_id", "=", period["move_id"][0]]]],
        {"fields": ["account_id", "debit", "credit", "tax_tag_ids"]},
    )
    assert round(sum(line["debit"] - line["credit"] for line in lines), 2) == 0
    assert any(line["credit"] == period["tax_amount"] for line in lines), lines
    page.click("button[name=action_open_move]")
    page.wait_for_selector(".o_form_view .o_field_widget[name=line_ids]")
    shot(page, "od-tva-marge.png")

    # 6. VAT return of the month, when the French report is installed.
    report = rpc(
        "ir.model.data",
        "search_read",
        [[["module", "=", "l10n_fr_account"], ["name", "=", "tax_report"]]],
        {"fields": ["res_id"]},
    )
    if report and rpc("ir.model", "search_count", [[["model", "=", "account.report"]]]):
        page.goto(f"{URL}/odoo/action-account_reports.action_account_report_gt")
        page.wait_for_selector(".o_account_reports_page, .o_content", timeout=30000)
        shot(page, "rapport-tva-ligne-08.png")

    # 7. Cancel, compute again, same amount.
    rpc("vat.margin.period", "action_cancel", [[period["id"]]])
    rpc("vat.margin.period", "action_compute", [[period["id"]]])
    rpc("vat.margin.period", "action_post", [[period["id"]]])
    again = rpc("vat.margin.period", "read", [[period["id"]], ["tax_amount"]])[0]
    assert again["tax_amount"] == period["tax_amount"], (again, period)
    browser.close()
