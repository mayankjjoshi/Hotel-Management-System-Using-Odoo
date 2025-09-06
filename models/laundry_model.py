from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore
from datetime import timedelta


class HotelLaundry(models.Model):
    _name = 'hotel.laundry'
    _description = 'Hotel Laundry'
    _rec_name = 'display_name'

    display_name = fields.Char(string="Display Name", compute="_compute_display_name")
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    laundry_for = fields.Selection([('room_booking', 'Room Booking'), ('room', 'Room'), ('hall', 'Hall')], string='Laundry For', default='room_booking', required=True)
    room_booking_id = fields.Many2one('hotel.room.booking', string='Room Booking Id', ondelete='cascade')
    room_id = fields.Many2one('hotel.rooms', string='Room', ondelete='cascade')
    hall_id = fields.Many2one('hotel.halls', string='Hall', ondelete='cascade')
    item_id = fields.One2many('hotel.laundry.items', 'laundry_id', string='Laundry Items')
    quantity = fields.Integer(string='Total Quantity', compute='_compute_qty', readonly=True)
    price = fields.Float(string='Price', required=True, default=lambda self: self.env['default.prices'].sudo().search([], limit=1).default_laundry_price or 0.0)
    status = fields.Selection([
        ('draft', 'Draft'),
        ('pending', 'Pending'),
        ('done', 'Done')
        ], string='Status', default='draft')
    total_price = fields.Float(string='Total Price', compute='_compute_total_price', readonly=True)
    date = fields.Datetime(string='Date', default=fields.Datetime.now())
    deadline = fields.Datetime(string='Deadline', compute='_compute_deadline', store=True)
    current_datetime = fields.Datetime(string='Current Date Time', compute='_compute_current_datetime', store=False)
    notes = fields.Html(string="Notes")

    @api.depends('laundry_for')
    def _compute_display_name(self):
        for rec in self:
            if rec.laundry_for == 'room_booking':
                rec.display_name = rec.room_booking_id.booking_id
            elif rec.laundry_for == 'room':
                rec.display_name = rec.room_id.display_name
            elif rec.laundry_for == 'hall':
                rec.display_name = rec.hall_id.display_name
            else:
                raise UserError("Laundry for is Invaid.")

    def _compute_current_datetime(self):
        self.current_datetime = fields.Datetime.now()

    @api.constrains('item_id')
    def _check_laundry_items(self):
        for rec in self:
            if not rec.item_id:
                raise UserError("Laundry items cannot be empty")

    @api.depends('item_id')
    def _compute_qty(self):
        for rec in self:
            qty = 0
            if rec.item_id:
                for items in rec.item_id:
                    qty += items.quantity
                rec.quantity = qty
            else:
                rec.quantity = qty

    @api.constrains('deadline')
    def _check_deadline(self):
        for rec in self:
            if rec.deadline < fields.Datetime.now():
                raise UserError("Deadline cannot be in the past")
            
    @api.constrains('price')
    def _check_price(self):
        for rec in self:
            if rec.price < 0:
                raise UserError("Price cannot be negative")
            
    @api.depends('date')
    def _compute_deadline(self):
        for rec in self:
            rec.deadline = rec.date + timedelta(hours=3)
    
    @api.depends('quantity','price')
    def _compute_total_price(self):
        for rec in self:
            if rec.laundry_for in ['room', 'hall']:
                rec.total_price = 0.0
            else:
                if rec.quantity > 0:
                    rec.total_price = rec.price * rec.quantity
                else:
                    rec.total_price = 0.0
            if rec.laundry_for == 'room_booking' and rec.room_booking_id and not self.env.user.has_group('hotel.group_laundry'):
                rec.room_booking_id._compute_total_price()

    def laundry_completed(self):
        for rec in self:
            rec.status = 'done'
        return True
    
    def laundry_confirm(self):
        for rec in self:
            rec.status = 'pending'
        return True
    
    @api.constrains('laundry_for')
    def _check_laundry_for(self):
        if not self.laundry_for:
            raise UserError("Laundry for cannot be empty")
        elif self.laundry_for == 'room':
            self.hall_id = None
            self.room_booking_id = None
        elif self.laundry_for == 'hall':
            self.room_id = None
            self.room_booking_id = None

class HotelLaundryItems(models.Model):
    _name = 'hotel.laundry.items'
    _description = 'Hotel Laundry Items'
    _rec_name = 'display_name'

    display_name = fields.Char(string="Display Name", compute='_compute_display_name')
    name = fields.Char(string='Item Name', required=True)
    quantity = fields.Integer(string='Quantity', default=1)
    laundry_id = fields.Many2one('hotel.laundry', string='Laundry Order', ondelete='cascade')

    @api.depends('name', 'quantity')
    def _compute_display_name(self):
        for rec in self:
            if rec.name and rec.quantity:
                rec.display_name = f"{rec.name} - {rec.quantity}"
            else:
                rec.display_name = "Draft"