from odoo import api, fields, models


class ProductProduct(models.Model):
    _inherit = "product.product"

    """standard_price_usd = fields.Float(
        string="Costo unitario REF",
        digits="Product Price",
        company_dependent=True,
        default=0.0,
    )"""

    total_value_ref = fields.Monetary(
        string="Valor total REF",
        currency_field="ref_currency_id",
        compute="_compute_total_value_ref",
        store=False,
    )

    ref_currency_id = fields.Many2one(
        comodel_name="res.currency",
        string="Moneda REF",
        compute="_compute_ref_currency_id",
        store=False,
    )

    @api.depends("company_id")
    def _compute_ref_currency_id(self):
        usd = self.env.ref("base.USD", raise_if_not_found=False)
        for product in self:
            company = product.company_id or self.env.company
            product.ref_currency_id = usd or company.currency_id

    def _get_scoped_qty_for_ref(self):
        """Devuelve {product_id: qty} respetando almacén o ubicación del contexto si existen."""
        self.ensure_one()
        ctx = self.env.context
        warehouse_id = ctx.get("warehouse_id") or ctx.get("warehouse")
        location_id = ctx.get("location_id") or ctx.get("location")

        # Si no hay filtro de almacén ni ubicación en el contexto, usa la existencia a la mano
        if not warehouse_id and not location_id:
            return self.qty_available or 0.0

        domain = [
            ("product_id", "=", self.id),
            ("location_id.usage", "=", "internal"),
        ]
        if location_id:
            if isinstance(location_id, (list, tuple)):
                domain.append(("location_id", "child_of", location_id))
            else:
                domain.append(("location_id", "child_of", int(location_id)))
        elif warehouse_id:
            wh_id = warehouse_id[0] if isinstance(warehouse_id, (list, tuple)) else int(warehouse_id)
            warehouse = self.env["stock.warehouse"].browse(wh_id)
            if warehouse.exists() and warehouse.lot_stock_id:
                domain.append(("location_id", "child_of", warehouse.lot_stock_id.id))

        quants = self.env["stock.quant"].search(domain)
        return sum(quants.mapped("quantity"))

    @api.depends("qty_available", "standard_price_usd")
    def _compute_total_value_ref(self):
        for product in self:
            scoped_qty = product._get_scoped_qty_for_ref()
            product.total_value_ref = scoped_qty * (product.standard_price_usd or 0.0)