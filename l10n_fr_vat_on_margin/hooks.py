# Copyright 2026 Moka Tourisme (https://www.mokatourisme.fr)
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def post_init_hook(env):
    """Companies that loaded the French chart before this module was installed
    are not served by the chart template machinery: give them the same data."""
    companies = env["res.company"].search(
        [("chart_template", "=", "fr")], order="parent_path"
    )
    for company in companies:
        Template = env["account.chart.template"].with_company(company)
        data = Template._vat_margin_existing_company_data(company)
        Template._load_data(data)
        Template._load_translations(companies=company, template_data=data)
        Template._vat_margin_set_company_defaults(company)
