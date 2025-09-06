from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore
from datetime import timedelta

class HotelTransportation(models.Model):
    _name = 'hotel.transportation'
    _description = 'Hotel Transportation Service'
    _rec_name = 'display_name'

    display_name = fields.Char(string="Display Name", compute="_compute_display_name")
    vehicle_id = fields.Many2one('hotel.vehicals', string='Vehicle', required=True)
    pickup_location = fields.Char(string='Pickup Location', required=True)
    drop_location = fields.Char(string='Drop Location', required=True)
    service_date = fields.Datetime(string='Service Date', required=True)
    estimated_drop_time = fields.Datetime(string='Estimated Drop Time', compute="_compute_estimated_drop_time", store=True)
    kilometers = fields.Float(string='Kilometers', required=True)
    price_per_km = fields.Float(string='Price per Kilometer', related='vehicle_id.vehicel_price')
    total_price = fields.Float(string='Total Price', compute="_compute_total_price", store=True)
    room_booking_id = fields.Many2one('hotel.room.booking', string='Room Booking', ondelete='cascade')
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    status = fields.Selection([
        ('draft','Draft'),
        ('done','Done')
        ], string="Transportation Status", default='draft')
    current_datetime = fields.Datetime(string='Current Date Time', compute='_compute_current_datetime', store=False)

    def _compute_current_datetime(self):
        self.current_datetime = fields.Datetime.now()

    @api.depends('vehicle_id', 'pickup_location')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"{rec.vehicle_id.vehicel_name} - {rec.pickup_location}"
    
    @api.constrains('service_date')
    def _verify_service_date(self):
        if self.service_date > self.room_booking_id.check_out_date + timedelta(hours=1):
            raise UserError("Transportation services will no longer be available one hour after your checkout time.")

    @api.depends('service_date', 'kilometers')
    def _compute_estimated_drop_time(self):
        for rec in self:
            if rec.service_date and rec.kilometers:
                average_speed = 50
                travel_time_hours = rec.kilometers / average_speed
                rec.estimated_drop_time = rec.service_date + timedelta(hours=travel_time_hours)
            else:
                rec.estimated_drop_time = False

    @api.depends('kilometers', 'price_per_km')
    def _compute_total_price(self):
        for rec in self:
            rec.total_price = rec.kilometers * rec.price_per_km
            rec.room_booking_id._compute_total_price()

    @api.depends('vehicle_id', 'service_date', 'estimated_drop_time')
    def _check_vehicle_availability(self):
        for rec in self:
            if rec.vehicle_id and rec.service_date and rec.estimated_drop_time:
                overlapping_services = self.search([
                    ('vehicle_id', '=', rec.vehicle_id.id),
                    ('id', '!=', rec.id),
                    ('service_date', '<', rec.estimated_drop_time),
                    ('estimated_drop_time', '>', rec.service_date),
                ])
                if overlapping_services:
                    raise UserError("The selected vehicle is not available at the specified time.")
                
    def done_transportation(self):
        for rec in self:
            rec.status = 'done'


class HotelVehical(models.Model):
    _name = 'hotel.vehicals'
    _description = 'Hotel Vehical'
    _rec_name = 'vehicel_name'

    vehicel_name = fields.Char(string='Name', required=True)
    vehicel_type = fields.Selection([
        ('car', 'Car'),
        ('bus', 'Bus'),
        ('van', 'Van'),
        ('pickup_truck', 'Pickup Truck'),
        ('bike', 'Bike'),
    ], string='Vehicel Type', required=True)
    capacity = fields.Integer(string='Capacity', required=True)
    vehicel_price = fields.Float(string='Price', required=True)
    vehicel_number = fields.Char(string='Vehicel Number', required=True)
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    description = fields.Text(string='Description')
    image = fields.Binary(string='Image')