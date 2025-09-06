from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore


class HotelHalls(models.Model):
    _name = 'hotel.halls'
    _description = 'Hotel Halls'
    _rec_name = 'display_name'

    display_name = fields.Char(compute='_compute_display_name', store=True)
    hall_no = fields.Integer(string='Hall No', required=True)
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    hall_price = fields.Float(string='Price', required=True)
    hall_status = fields.Selection([
        ('available', 'Available'),
        ('booked', 'Booked'),
        ('housekeeping', 'Housekeeping'),
        ('maintenance', 'Maintenance'),
    ], string='Hall Status', default='available', required=True)
    hall_capacity = fields.Integer(string='Capacity', required=True)
    hall_image = fields.Binary(string='Display Image')
    booking_ids = fields.One2many('hotel.hall.booking', 'hall_id', string='Bookings')
    booking_history = fields.One2many('hotel.hall.booking', 'hall_id',string='Booking History', compute='_get_booking_history', store=False)
    hall_images = fields.One2many('hotel.hall.image', 'hall_id', string='Hall Images')
    hall_rating = fields.Float(string='Hall Rating', compute='_compute_hall_rating', store=False)
    guest_review_ids = fields.One2many('guest.reviews.hall', 'booking_id', string='Guest Reviews Hall')

    def _compute_hall_rating(self):
        for hall in self:
            reviews = self.env['guest.reviews.hall'].search([('booking_id.hall_id', '=', hall.id)])
            if reviews:
                total_rating = sum(float(review.hall_rating) for review in reviews)
                hall.hall_rating = total_rating / len(reviews)
            else:
                hall.hall_rating = 0.0

    @api.depends('booking_ids')
    def _get_booking_history(self):
        for rec in self:
            rec.booking_history = self.env['hotel.hall.booking'].search([
                ('booking_status', 'in', ['confirm', 'ongoing', 'completed']),
                ('hall_id', '=', rec.id)
            ])

    @api.depends('hall_no', 'company_id')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f'{rec.company_id.name}:H {rec.hall_no}'
    
    @api.constrains('hall_no')
    def _check_hall_no(self):
        if self.hall_no <= 0:
            raise UserError('Hall No should be greater than 0')
        hall_number = self.env['hotel.halls'].search([
            ('company_id', '=', self.env.company.id),
            ('hall_no', '=', self.hall_no)]
            ).mapped('hall_no')
        if len(hall_number) > 1:
            raise UserError('Hall No already exists')

    @api.constrains('hall_capacity')
    def _check_hall_capacity(self):
        if self.hall_capacity <= 0:
            raise UserError('Hall Capacity should be greater than 0')
    
    @api.constrains('hall_price')
    def _check_hall_price(self):
        if self.hall_price <= 0:
            raise UserError('Hall Price should be greater than 0')
    
    def action_book_hall(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'Book Hall',
            'res_model': 'hotel.hall.booking',
            'view_mode': 'form',
            'view_id': self.env.ref('hotel.hotel_hall_booking_form').id,
            'context': {'default_hall_id': self.id},
        }
    
    def action_hall_maintenance(self):
        for rec in self:
            if rec.hall_status != 'booked':
                rec.hall_status = 'maintenance'
            else:
                current_booking = self.env['hotel.hall.booking'].search([('hall_id', '=', rec.id), ('booking_status', '=', 'checkin')])
                if current_booking:
                    raise UserError('hall is booked, cannot perform maintenance')
                else:
                    rec.hall_status = 'maintenance'
    
    def action_hall_maintenance_completed(self):
        for rec in self:
            rec.hall_status = 'available'


class HotelHallImage(models.Model):
    _name = 'hotel.hall.image'
    _description = 'Hotel Hall Images'
    _rec_name = "hall_id"

    hall_id = fields.Many2one('hotel.halls', string='Hall', required=True)
    image = fields.Binary(string='Image', required=True) 