from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore


class HotelRestaurantService(models.Model):
    _name = 'hotel.restaurant.service'
    _description = 'Hotel Restaurant Service'

    room_booking_id = fields.Many2one('hotel.room.booking', string='Room Booking', ondelete='cascade')
    product_id = fields.Many2one('product.product',string='Restaurant Item',
            domain=lambda self: [('pos_categ_ids.name', 'in', ['Cocktails', 'Pastries', 'Food', 'Breads', 'Drinks', 'Soft drinks'])],
            required=True
        )
    quantity = fields.Float(string='Quantity', default=1.0)
    price = fields.Float(string='Price', related='product_id.list_price', readonly=True)
    subtotal = fields.Float(string='Subtotal', compute='_compute_subtotal', store=True)
    order_state = fields.Selection([('pending','Pending'),('Done','Done')],string="Order State", default='pending')
    notes = fields.Text(string='Notes')

    @api.depends('quantity', 'price')
    def _compute_subtotal(self):
        for rec in self:
            rec.subtotal = rec.quantity * rec.price
            rec.room_booking_id._compute_total_price()
    
    def order_prepared(self):
        for rec in self:
            rec.order_state = 'Done'