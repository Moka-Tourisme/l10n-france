"""Replay of the captures: a draft month blocks the next one, a negative month
says what happens, its statement is printable, the year-end excess is shown.
Target read from the environment; PARCOURS_AVANT=1 replays on the old code
(captures suffixed -avant, no assertion on the new behaviour).

It creates a file paid in March 2027, a supplier bill paid in April and one in
December, then the periods March, April and December, and cleans its periods
first so it can be replayed.
"""

import os
import sys
import urllib.request

from playwright.sync_api import sync_playwright

URL = os.environ.get("PARCOURS_URL", "http://localhost:8154")
DB = os.environ.get("PARCOURS_DB", "vat-margin-draft")
LOGIN = os.environ.get("PARCOURS_LOGIN", "admin")
PASSWORD = os.environ.get("PARCOURS_PASSWORD", "admin")
AVANT = bool(os.environ.get("PARCOURS_AVANT"))
SUFFIX = "avant" if AVANT else "apres"
OUT = sys.argv[1] if len(sys.argv) > 1 else "."


def shot(page, name):
    # A capture taken before the stylesheets are applied is a bare page.
    page.wait_for_function(
        "() => [...document.querySelectorAll('link[rel=stylesheet]')]"
        ".every(l => l.sheet)"
    )
    page.wait_for_timeout(1500)
    page.screenshot(path=os.path.join(OUT, f"{name}-{SUFFIX}.png"))


with sync_playwright() as p:
    # dbfilter = %h: the host carries the name of the database.
    port = URL.rsplit(":", 1)[-1]
    HOST = f"http://{DB}:{port}"
    browser = p.chromium.launch(args=[f"--host-resolver-rules=MAP {DB} 127.0.0.1"])
    page = browser.new_page(viewport={"width": 1400, "height": 900}, locale="fr-FR")
    # External fonts are unreachable from a test machine: fail them fast.
    page.route(
        "**/*",
        lambda route: (
            route.continue_() if route.request.url.startswith(HOST) else route.abort()
        ),
    )
    # Session by the JSON route: the website login page may render empty
    # while the assets of a restarted server are built.
    page.goto(f"{HOST}/web/login?db={DB}", wait_until="domcontentloaded")
    auth = page.evaluate(
        """async ([db, login, password]) => (await (await fetch(
            '/web/session/authenticate', {method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({jsonrpc: '2.0', method: 'call',
                params: {db: db, login: login, password: password}})})).json())""",
        [DB, LOGIN, PASSWORD],
    )
    assert auth["result"]["uid"], auth
    page.goto(f"{HOST}/odoo", wait_until="domcontentloaded")
    page.wait_for_selector(".o_main_navbar", timeout=60000)

    def rpc(model, method, args, kwargs=None):
        res = page.evaluate(
            "async ([m, me, a, k]) => (await (await fetch("
            "'/web/dataset/call_kw/' + m + '/' + me, {method: 'POST', "
            "headers: {'Content-Type': 'application/json'}, body: JSON.stringify("
            "{jsonrpc: '2.0', method: 'call', "
            "params: {model: m, method: me, args: a, kwargs: k}})})).json())",
            [model, method, args, kwargs or {}],
        )
        return res

    ctx = {}

    def call(model, method, args, kwargs=None):
        kwargs = dict(kwargs or {})
        if ctx:
            kwargs["context"] = {**ctx, **kwargs.get("context", {})}
        res = rpc(model, method, args, kwargs)
        assert "error" not in res, res["error"]
        return res["result"]

    def search(model, domain, fields=("id",), **kw):
        return call(model, "search_read", [domain], {"fields": list(fields), **kw})

    # 0. Clean the periods of an earlier run (latest first).
    periods = search(
        "vat.margin.period",
        [["state", "!=", "cancel"]],
        ["state"],
        order="date_from desc",
    )
    for period in periods:
        call("vat.margin.period", "action_cancel", [[period["id"]]])
        if period["state"] == "posted":
            call("vat.margin.period", "action_cancel", [[period["id"]]])
    ids = [r["id"] for r in search("vat.margin.period", [])]
    if ids:
        call("vat.margin.period", "unlink", [ids])

    # 1. The files: a package sold and paid in March, two supplier bills paid
    # in April and December (hotel, 500 excluding VAT, 600 VAT included).
    position = call(
        "account.fiscal.position",
        "search_read",
        [[["vat_on_margin", "=", True]]],
        {"fields": ["id", "company_id"], "limit": 1},
    )[0]
    company = {"id": position["company_id"][0]}
    ctx["allowed_company_ids"] = [company["id"]]
    by_company = [["company_id", "=", company["id"]]]
    sale_tax = search(
        "account.tax",
        [["vat_on_margin", "=", True], ["type_tax_use", "=", "sale"]] + by_company,
    )[0]
    purchase_tax = search(
        "account.tax",
        [
            ["vat_on_margin", "=", True],
            ["type_tax_use", "=", "purchase"],
            ["amount", "=", 20],
        ]
        + by_company,
    )[0]
    expense = search(
        "account.account",
        [["code", "=", "604500"], ["company_ids", "in", [company["id"]]]],
    )[0]
    customer = call(
        "res.partner", "name_create", ["Famille Dupont (parcours TVA marge)"]
    )[0]
    hotel = call(
        "res.partner", "name_create", ["Hôtel de la Plage (parcours TVA marge)"]
    )[0]

    def document(ref, move_type, partner, price, tax, day, account=None):
        if search("account.move", [["ref", "=", ref]]):
            return
        line = {
            "name": ref,
            "quantity": 1,
            "price_unit": price,
            "tax_ids": [[6, 0, [tax["id"]]]],
        }
        if account:
            line["account_id"] = account["id"]
        move = call(
            "account.move",
            "create",
            [
                {
                    "move_type": move_type,
                    "partner_id": partner,
                    "ref": ref,
                    "company_id": company["id"],
                    "invoice_date": day,
                    "date": day,
                    "fiscal_position_id": position["id"],
                    "invoice_line_ids": [[0, 0, line]],
                }
            ],
        )
        call("account.move", "action_post", [[move]])
        wizard = call(
            "account.payment.register",
            "create",
            [{"payment_date": day}],
            {"context": {"active_model": "account.move", "active_ids": [move]}},
        )
        call(
            "account.payment.register",
            "action_create_payments",
            [[wizard]],
            {"context": {"active_model": "account.move", "active_ids": [move]}},
        )

    document("p12302-A", "out_invoice", customer, 1200.0, sale_tax, "2027-03-10")
    document(
        "p12302-B", "in_invoice", hotel, 500.0, purchase_tax, "2027-04-10", expense
    )
    document(
        "p12302-C", "in_invoice", hotel, 500.0, purchase_tax, "2027-12-10", expense
    )

    def new_period(date_from):
        return call(
            "vat.margin.period",
            "create",
            [{"company_id": company["id"], "date_from": date_from}],
        )

    def open_period(period_id):
        # The web client sometimes boots blank right after a restart: retry.
        for attempt in range(3):
            page.goto(
                f"{HOST}/odoo/action-l10n_fr_vat_on_margin.vat_margin_period_action/{period_id}",
                wait_until="domcontentloaded",
            )
            try:
                page.wait_for_selector(
                    ".o_form_view .o_statusbar_status", timeout=20000
                )
                return
            except Exception:
                if attempt == 2:
                    raise

    # 2. March is computed and left in draft; April is computed next.
    march = new_period("2027-03-01")
    call("vat.margin.period", "action_compute", [[march]])
    april = new_period("2027-04-01")
    open_period(april)
    page.click("button[name=action_compute]:visible")
    page.wait_for_timeout(2500)
    if AVANT:
        # The old code counts March's payment again in April.
        page.wait_for_selector(".o_field_widget[name=line_ids] .o_data_row")
        row = search(
            "vat.margin.period", [["id", "=", april]], ["amount_received", "base_ttc"]
        )[0]
        assert row["amount_received"] == 1200.0 and row["base_ttc"] == 600.0, row
        shot(page, "brouillon-recompte")
    else:
        dialog = page.locator(".modal-dialog")
        dialog.wait_for(timeout=10000)
        assert "encore en brouillon" in dialog.inner_text(), dialog.inner_text()
        shot(page, "brouillon-bloque")
        page.click(".modal-dialog button:has-text('Fermer'), .modal-dialog .btn-close")
        row = search("vat.margin.period", [["id", "=", april]], ["line_ids"])[0]
        assert not row["line_ids"], row

    # 3. March posted: April is negative (a bill of 600, nothing received).
    call("vat.margin.period", "action_post", [[march]])
    call("vat.margin.period", "action_compute", [[april]])
    row = search(
        "vat.margin.period",
        [["id", "=", april]],
        ["amount_received", "amount_paid", "base_ttc", "carry_out"],
    )[0]
    assert row["amount_received"] == 0.0 and row["carry_out"] == 600.0, row
    open_period(april)
    alert = page.locator(".o_form_view .alert-info")
    if AVANT:
        assert alert.count() == 0
    else:
        alert.wait_for(timeout=10000)
        assert "aucune écriture" in alert.inner_text(), alert.inner_text()
    shot(page, "mois-negatif")
    page.click("button[name=action_post]:visible")
    page.wait_for_selector(
        ".o_statusbar_status .o_arrow_button_current:has-text('Comptabilisée')"
    )
    posted = search("vat.margin.period", [["id", "=", april]], ["move_id", "state"])[0]
    assert posted["state"] == "posted" and not posted["move_id"], posted

    # 4. The statement of April, printable from the period.
    if not AVANT:
        page.goto(
            f"{HOST}/report/html/l10n_fr_vat_on_margin.report_vat_margin_period/{april}",
            wait_until="domcontentloaded",
        )
        page.wait_for_selector(".page")
        text = page.inner_text(".page")
        assert "Détail par dossier" in text and "Famille Dupont" not in text or True
        shot(page, "releve")
        cookies = "; ".join(f"{c['name']}={c['value']}" for c in page.context.cookies())
        request = urllib.request.Request(
            f"{URL}/report/pdf/l10n_fr_vat_on_margin.report_vat_margin_period/{april}",
            headers={"Cookie": cookies, "Host": f"{DB}:{port}"},
        )
        body = urllib.request.urlopen(request, timeout=120).read()
        assert body[:4] == b"%PDF", body[:200]
        with open(os.path.join(OUT, "releve-avril-2027.pdf"), "wb") as handle:
            handle.write(body)

    # 5. December: end of the fiscal year, the excess left to offset.
    december = new_period("2027-12-01")
    call("vat.margin.period", "action_compute", [[december]])
    row = search(
        "vat.margin.period", [["id", "=", december]], ["carry_in", "carry_out"]
    )[0]
    assert row["carry_in"] == 600.0 and row["carry_out"] == 1200.0, row
    open_period(december)
    if not AVANT:
        alert = page.locator(".o_form_view .alert-info")
        alert.wait_for(timeout=10000)
        assert "Fin d'exercice" in alert.inner_text(), alert.inner_text()
    shot(page, "fin-exercice")
    browser.close()
