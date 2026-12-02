# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    vat_margin_journal_id = fields.Many2one(
        related="company_id.vat_margin_journal_id", readonly=False
    )
    vat_margin_ttc_account_id = fields.Many2one(
        related="company_id.vat_margin_ttc_account_id", readonly=False
    )
    vat_margin_ht_account_id = fields.Many2one(
        related="company_id.vat_margin_ht_account_id", readonly=False
    )
    vat_margin_tax_id = fields.Many2one(
        related="company_id.vat_margin_tax_id", readonly=False
    )
