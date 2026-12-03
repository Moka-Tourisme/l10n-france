# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging

from odoo import SUPERUSER_ID, api

from odoo.addons.l10n_fr_vat_on_margin.models.account_chart_template import (
    VAT_MARGIN_TAX_SEQUENCE,
)

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Move the margin taxes of existing companies after the French ones.

    They were created with the default sequence (1), so the import of an
    electronic vendor bill gave them to ordinary purchases. A sequence set by
    hand (anything but 1) is kept.
    """
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env["res.company"].search([("chart_template", "=", "fr")])
    count = 0
    for company in companies:
        Template = env["account.chart.template"].with_company(company)
        for xmlid in Template._get_fr_vat_margin_account_tax():
            tax = Template.ref(xmlid, raise_if_not_found=False)
            if tax and tax.sequence == 1:
                tax.sequence = VAT_MARGIN_TAX_SEQUENCE
                count += 1
    _logger.info("Margin taxes moved after the French ones: %s", count)
