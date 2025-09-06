from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore


class HotelRooms(models.Model):
    _name = 'hotel.rooms'
    _description = 'Hotel Rooms'
    _rec_name = 'display_name'

    display_name = fields.Char(compute='_compute_display_name', store=True)
    room_no = fields.Integer(string='Room No', required=True)
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    floor_no = fields.Integer(string='Floor No', required=True)
    room_capacity = fields.Integer(string='Capacity', required=True)
    room_type = fields.Selection([
        ('single', 'Single'),
        ('double', 'Double'),
        ('suite', 'Suite'),
        ('penthouse', 'Penthouse'),
    ], string='Room Type', required=True)
    room_price = fields.Float(string='Price', required=True)
    room_status = fields.Selection([
        ('available', 'Available'),
        ('booked', 'Booked'),
        ('housekeeping', 'Housekeeping'),
        ('maintenance', 'Maintenance'),
    ], string='Room Status', default='available', required=True)
    room_facilities = fields.Many2many('hotel.facilities', string='Room Facilities')
    room_image = fields.Binary(string='Display Image')
    booking_ids = fields.One2many('hotel.room.booking', 'room_id', string='Bookings')
    booking_history = fields.One2many('hotel.room.booking', 'room_id',string='Booking History', compute='_get_booking_history', store=False)
    room_images = fields.One2many('hotel.room.image', 'room_id', string='Room Images')
    room_rating = fields.Float(string='Room Rating', compute='_compute_room_rating', store=False)
    guest_review_ids = fields.One2many('guest.reviews', 'booking_id', string='Guest Reviews')

    def _compute_room_rating(self):
        for room in self:
            reviews = self.env['guest.reviews'].search([('booking_id.room_id', '=', room.id)])
            if reviews:
                total_rating = sum(float(review.room_rating) for review in reviews)
                room.room_rating = total_rating / len(reviews)
            else:
                room.room_rating = 0.0

    @api.depends('booking_ids')
    def _get_booking_history(self):
        for rec in self:
            rec.booking_history = self.env['hotel.room.booking'].search([
                ('booking_status', 'in', ['confirm', 'checkin', 'checkout']),
                ('room_id', '=', rec.id)
            ])

    @api.depends('room_no', 'company_id', 'room_type')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f'{rec.company_id.name}:R {rec.room_no} {rec.room_type}'
    
    @api.constrains('room_no')
    def _check_room_no(self):
        if self.room_no <= 0:
            raise UserError('Room No should be greater than 0')
        room_number = self.env['hotel.rooms'].search([
            ('company_id', '=', self.env.company.id),
            ('room_no', '=', self.room_no)]
            ).mapped('room_no')
        if len(room_number) > 1:
            raise UserError('Room No already exists')
    
    @api.constrains('floor_no')
    def _check_floor_no(self):
        if self.floor_no < 0:
            raise UserError('Floor No should be greater than 0')

    @api.constrains('room_capacity')
    def _check_room_capacity(self):
        if self.room_capacity <= 0:
            raise UserError('Room Capacity should be greater than 0')
    
    @api.constrains('room_price')
    def _check_room_price(self):
        if self.room_price <= 0:
            raise UserError('Room Price should be greater than 0')
    
    def action_book_room(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Book Room',
            'res_model': 'hotel.room.booking',
            'view_mode': 'form',
            'view_id': self.env.ref('hotel.hotel_room_booking_form').id,
            'context': {'default_room_id': self.id},
        }

    def action_room_maintenance(self):
        for rec in self:
            if rec.room_status != 'booked':
                rec.room_status = 'maintenance'
            else:
                current_booking = self.env['hotel.room.booking'].search([('room_id', '=', rec.id), ('booking_status', '=', 'checkin')])
                if current_booking:
                    raise UserError('Room is booked, cannot perform maintenance')
                else:
                    rec.room_status = 'maintenance'
    
    def action_room_maintenance_completed(self):
        for rec in self:
            rec.room_status = 'available'


class HotelFacilities(models.Model):
    _name = 'hotel.facilities'
    _description = 'Hotel Facilities'

    name = fields.Char(string='Facility Name', required=True)
    description = fields.Text(string='Description')
    price = fields.Float(string='Price')
    facility_image = fields.Binary(string='Facility Image')

    @api.constrains('description')
    def _check_description(self):
        for record in self:
            if record.description and len(record.description) > 100:
                raise UserError('Description is too long, please keep it under 100 characters')


class HotelSeasonalPricing(models.Model):
    _name = 'hotel.seasonal.pricing'
    _description = 'Hotel Seasonal Pricing'

    season_title = fields.Char(string='Season Title', required=True)
    start_date = fields.Datetime(string='Start Date', required=True)
    end_date = fields.Datetime(string='End Date', required=True)
    seasonal_price = fields.Float(string='Price', required=True)
    calculated = fields.Boolean(string='Calculated')

    @api.constrains('start_date', 'end_date')
    def _check_valid_dates(self):
        for rec in self:
            if rec.start_date and rec.end_date:
                if rec.start_date < fields.datetime.now():
                    raise UserError("The start date must be greater than the current date.")

                if rec.end_date <= rec.start_date:
                    raise UserError("The end date must be greater than the start date.")
    
    @api.constrains('seasonal_price')
    def _check_valid_price(self):
        for rec in self:
            if rec.seasonal_price == 0:
                raise UserError("The price should not be 0.")

    def action_cron_add_seasonal_pricing(self):
        records = self.env['hotel.seasonal.pricing'].search([])
        for rec in records:
            if (rec.start_date <= fields.Datetime.now() <= rec.end_date) and not rec.calculated:
                rooms = self.env['hotel.rooms'].search([('room_status', '=', 'available')])
                for room in rooms:
                    room.room_price += rec.seasonal_price
                rec.calculated = True
            elif rec.calculated and rec.end_date < fields.Datetime.now():
                rooms = self.env['hotel.rooms'].search([('room_status', '=', 'available')])
                for room in rooms:
                    room.room_price -= rec.seasonal_price
                rec.calculated = False


class HotelRoomImage(models.Model):
    _name = 'hotel.room.image'
    _description = 'Hotel Room Images'
    _rec_name = "room_id"

    room_id = fields.Many2one('hotel.rooms', string='Room', required=True)
    image = fields.Binary(string='Image', required=True)