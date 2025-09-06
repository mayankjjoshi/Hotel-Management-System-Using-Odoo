from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore

class DefaultPrices(models.Model):
    _name = 'default.prices'
    _description = 'Default Prices'
    _rec_name = 'display_name'

    display_name = fields.Char(default="Default Prices")
    default_laundry_price = fields.Float(string='Default Laundry Price', default=0)
    default_required_deposit = fields.Float(string='Default Required Deposit', default=0)
    default_cancelation_charge = fields.Float(string='Default Cancelation Charge', default=0)
    minimum_booking_hours_room = fields.Float(string='Minimum Booking Hours Room', default=1)
    minimum_booking_hours_hall = fields.Float(string='Minimum Booking Hours Hall', default=1)