from odoo import fields, models


class StockMove(models.Model):
    _inherit = "stock.move"

    def _get_incoming_unit_price_usd(self):
        self.ensure_one()
        usd = self.env.ref("base.USD", raise_if_not_found=False)
        company = self.company_id or self.env.company
        move_date = fields.Date.context_today(self, self.date)

        # 1. Si viene de línea de compra, usar el precio unitario de la PO convertido a USD
        if self.purchase_line_id:
            po_line = self.purchase_line_id
            currency = po_line.currency_id or company.currency_id
            unit_price = po_line.price_unit or 0.0
            if usd and currency != usd:
                return currency._convert(unit_price, usd, company, move_date)
            return unit_price

        # 2. Respaldo: usar price_unit del movimiento (en moneda de compañía, ej. Bs.) convertido a USD
        move_unit_price = self.price_unit or 0.0
        if usd and company.currency_id != usd and move_unit_price:
            return company.currency_id._convert(move_unit_price, usd, company, move_date)
        return move_unit_price

    def _get_vendor_return_unit_price_usd(self, fallback_avg_usd=0.0):
        """Obtiene el costo unitario USD de la devolución a proveedor."""
        self.ensure_one()
        # Si es devolución de un movimiento anterior, usa el costo unitario USD de ese movimiento
        if self.origin_returned_move_id:
            orig = self.origin_returned_move_id
            if orig.purchase_line_id:
                return orig._get_incoming_unit_price_usd()
            usd = self.env.ref("base.USD", raise_if_not_found=False)
            company = orig.company_id or self.company_id or self.env.company
            move_date = fields.Date.context_today(orig, orig.date or self.date)
            orig_price = orig.price_unit or 0.0
            if orig_price > 0.0:
                if usd and company.currency_id != usd:
                    return company.currency_id._convert(orig_price, usd, company, move_date)
                return orig_price

        # Si tiene línea de compra asociada, usa el precio de la PO convertido a USD
        if self.purchase_line_id:
            return self._get_incoming_unit_price_usd()

        # Respaldo: costo promedio USD actual
        return fallback_avg_usd

    def _write_standard_price_usd(self, product, new_avg_usd):
        product.write({"standard_price_usd": new_avg_usd})
        if "standard_price_usd" in product.product_tmpl_id._fields:
            product.product_tmpl_id.write({"standard_price_usd": new_avg_usd})

    def _update_standard_price_usd_on_receipt(self):
        for move in self:
            if move.state != "done":
                continue

            qty_done = move.quantity or 0.0
            if qty_done <= 0.0:
                continue

            company = move.company_id or self.env.company
            product = move.product_id.with_company(company)
            current_avg_usd = product.standard_price_usd or 0.0

            # Caso A: Recepción de compra (entrada de proveedor a ubicación interna)
            if move.picking_type_id.code == "incoming" and (
                move.location_id.usage == "supplier" and move.location_dest_id.usage == "internal"
            ):
                incoming_unit_usd = move._get_incoming_unit_price_usd()
                if incoming_unit_usd <= 0.0:
                    continue

                qty_after = product.qty_available or 0.0
                qty_before = max(qty_after - qty_done, 0.0)
                total_qty = qty_before + qty_done

                if qty_before > 0.0 and total_qty > 0.0:
                    new_avg_usd = ((qty_before * current_avg_usd) + (qty_done * incoming_unit_usd)) / total_qty
                else:
                    new_avg_usd = incoming_unit_usd

                self._write_standard_price_usd(product, new_avg_usd)

            # Caso B: Devolución a proveedor (salida de ubicación interna a proveedor)
            elif move.location_id.usage == "internal" and move.location_dest_id.usage == "supplier":
                return_unit_usd = move._get_vendor_return_unit_price_usd(fallback_avg_usd=current_avg_usd)
                # En una salida ya descontada de qty_available, la cantidad previa era qty_after + qty_done
                qty_after = product.qty_available or 0.0
                qty_before = qty_after + qty_done
                remaining_qty = qty_before - qty_done

                if remaining_qty > 0.0:
                    remaining_value_usd = max((qty_before * current_avg_usd) - (qty_done * return_unit_usd), 0.0)
                    new_avg_usd = remaining_value_usd / remaining_qty
                else:
                    new_avg_usd = 0.0

                self._write_standard_price_usd(product, new_avg_usd)

    def _action_done(self, cancel_backorder=False):
        res = super()._action_done(cancel_backorder=cancel_backorder)
        self._update_standard_price_usd_on_receipt()
        return res