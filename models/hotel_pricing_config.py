from odoo import models, fields, api # type: ignore


class HotelPricingConfig(models.Model):
    _name = 'hotel.pricing.config'
    _description = 'Hotel Pricing Configuration'
    _rec_name = 'display_name'

    display_name = fields.Char(default="Manage Pricing")
    room_price_change = fields.Float(string="Room Price Adjustment", default=0.0)
    hall_price_change = fields.Float(string="Hall Price Adjustment", default=0.0)
    vehical_price_change = fields.Float(string="Vehical Price Adjustment", default=0.0)

    def apply_price_changes(self):
        rooms = self.env['hotel.rooms'].search([('company_id', '=', self.env.company.id)])
        halls = self.env['hotel.halls'].search([('company_id', '=', self.env.company.id)])
        vehicels = self.env['hotel.vehicals'].search([('company_id', '=', self.env.company.id)])

        for room in rooms:
            room.room_price += self.room_price_change

        for hall in halls:
            hall.hall_price += self.hall_price_change

        for vehical in vehicels:
            vehical.vehicel_price += self.vehical_price_change