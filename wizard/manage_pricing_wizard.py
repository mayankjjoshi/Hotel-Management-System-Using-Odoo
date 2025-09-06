from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore


class HotelPricingConfig(models.TransientModel):
    _name = 'hotel.pricing.config'
    _description = 'Hotel Pricing Configuration'
    _rec_name = 'display_name'

    display_name = fields.Char(default="Manage Pricing")
    room_price_change = fields.Float(string="Room Price", default=0.0)
    hall_price_change = fields.Float(string="Hall Price", default=0.0)
    vehical_price_change = fields.Float(string="Vehical Price", default=0.0)
    default_laundry_price = fields.Float(string="Laundry Price", default=lambda self: self.env['default.prices'].sudo().search([], limit=1).default_laundry_price or 0.0)
    default_required_deposit = fields.Float(string="Required Deposit(%)", default=lambda self: self.env['default.prices'].sudo().search([], limit=1).default_required_deposit or 0.0)
    default_cancelation_charge = fields.Float(string="Cancelation Charge(%)", default=lambda self: self.env['default.prices'].sudo().search([], limit=1).default_cancelation_charge or 0.0)
    minimum_booking_hours_room = fields.Float(string='Minimum Booking Room(hours)', default=lambda self: self.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_room or 1.0)
    minimum_booking_hours_hall = fields.Float(string='Minimum Booking Hall(hours)', default=lambda self: self.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_hall or 1.0)

    def apply_price_changes(self):
        rooms = self.env['hotel.rooms'].search([('company_id', '=', self.env.company.id)])
        halls = self.env['hotel.halls'].search([('company_id', '=', self.env.company.id)])
        vehicels = self.env['hotel.vehicals'].search([('company_id', '=', self.env.company.id)])

        if self.room_price_change:
            for room in rooms:
                room.room_price += self.room_price_change

        if self.hall_price_change:
            for hall in halls:
                hall.hall_price += self.hall_price_change

        if self.vehical_price_change:
            for vehical in vehicels:
                vehical.vehicel_price += self.vehical_price_change
        
        if not self.env['default.prices'].sudo().search([], limit=1):
            self.env['default.prices'].sudo().create({
                'default_laundry_price': self.default_laundry_price,
                'default_required_deposit': self.default_required_deposit,
                'default_cancelation_charge': self.default_cancelation_charge
            })
        
        if self.default_laundry_price:
            if self.default_laundry_price < 0:
                raise UserError("Default Laundry Price cannot be negative")
            self.env['default.prices'].sudo().search([], limit=1).default_laundry_price = self.default_laundry_price
        if self.default_required_deposit:
            if self.default_required_deposit < 0 or self.default_required_deposit > 100:
                raise UserError("Default Required Deposit must be between 0 and 100")
            if self.default_required_deposit < self.default_cancelation_charge:
                raise UserError("Default Required Deposit must be greater than Cancellation Charge.")
            self.env['default.prices'].sudo().search([], limit=1).default_required_deposit = self.default_required_deposit
        if self.default_cancelation_charge:
            if self.default_cancelation_charge < 0 or self.default_cancelation_charge > 100:
                raise UserError("Default Cancelation Charge must be between 0 and 100")
            self.env['default.prices'].sudo().search([], limit=1).default_cancelation_charge = self.default_cancelation_charge
        if self.minimum_booking_hours_room:
            if self.minimum_booking_hours_room < 0:
                raise UserError("Default Hours cannot be negative")
            self.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_room = self.minimum_booking_hours_room
        if self.minimum_booking_hours_hall:
            if self.minimum_booking_hours_hall < 0:
                raise UserError("Default Hours cannot be negative")
            self.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_hall = self.minimum_booking_hours_hall