from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore

class RestaurantReport(models.TransientModel):
    _name = 'restaurant.report'
    _description = 'Restaurant Report'

    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    booking_id = fields.Many2one('hotel.room.booking', string="Booking Id")
    order_state = fields.Selection([
        ('all', 'All'),
        ('done', 'Done'),
        ('pending', 'Pending')
    ], default="all", string="Order Status")

    def get_restaurant_report(self):
        active_ids = self.env.context['active_ids']
        domain = [('id', 'in', active_ids)]
        if self.order_state == 'all':
            pass
        elif self.order_state == 'done':
            domain.append(('order_state', '=', 'Done'))
        elif self.order_state == 'pending':
            domain.append(('order_state', '=', 'pending'))
        else:
            raise UserError('Invalid Order State')

        if self.booking_id:
            domain.append(('room_booking_id', '=', self.booking_id.id))

        if self.start_date and self.end_date:
            if self.start_date > self.end_date:
                raise UserError("Start Date should be less than End Date")
            domain.append(('create_date', '>=', self.start_date))
            domain.append(('create_date', '<=', self.end_date))
        elif self.start_date and not self.end_date:
            domain.append(('create_date', '>=', self.start_date))
        elif not self.start_date and self.end_date:
            domain.append(('create_date', '>=', self.end_date))
        else:
            pass
        restaurant_info = self.env['hotel.restaurant.service'].search_read(domain)
        
        action = self.env['ir.actions.report']._for_xml_id('hotel.report_restaurant')
        action['data'] = {'info': restaurant_info}
        return action