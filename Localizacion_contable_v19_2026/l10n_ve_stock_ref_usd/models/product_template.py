from odoo import api, fields, models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    """standard_price_usd = fields.Float(
        string="Costo unitario REF ($)",
        digits="Product Price",
        company_dependent=True,
        compute="_compute_standard_price_usd",
        inverse="_inverse_standard_price_usd",
        store=True,
    )"""

    @api.depends("product_variant_ids", "product_variant_ids.standard_price_usd")
    def _compute_standard_price_usd(self):
        for template in self:
            variants = template.product_variant_ids
            if len(variants) == 1:
                template.standard_price_usd = variants.standard_price_usd
            elif variants:
                template.standard_price_usd = sum(variants.mapped("standard_price_usd")) / len(variants)
            else:
                template.standard_price_usd = 0.0

    def _inverse_standard_price_usd(self):
        for template in self:
            if len(template.product_variant_ids) == 1:
                template.product_variant_ids.standard_price_usd = template.standard_price_usd