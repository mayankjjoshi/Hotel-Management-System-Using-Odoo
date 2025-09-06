from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore

class LaundryReport(models.TransientModel):
    _name = 'laundry.report'
    _description = 'Laundry Report'

    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    booking_id = fields.Many2one('hotel.room.booking', string="Booking Id")
    laundry_status = fields.Selection([
        ('all', 'All'),
        ('done', 'Done'),
        ('pending', 'Pending'),
        ('draft', 'Draft')
    ], default="all", string="Laundry Status")

    def get_laundry_report(self):
        active_ids = self.env.context['active_ids']
        domain = [('id', 'in', active_ids)]
        if self.laundry_status == 'all':
            pass
        elif self.laundry_status == 'done':
            domain.append(('status', '=', 'done'))
        elif self.laundry_status == 'pending':
            domain.append(('status', '=', 'pending'))
        elif self.laundry_status == 'draft':
            domain.append(('status', '=', 'draft'))
        else:
            raise UserError('Invalid status')

        if self.booking_id:
            domain.append(('room_booking_id', '=', self.booking_id.id))

        if self.start_date and self.end_date:
            if self.start_date > self.end_date:
                raise UserError("Start Date should be less than End Date")
            domain.append(('date', '>=', self.start_date))
            domain.append(('date', '<=', self.end_date))
        elif self.start_date and not self.end_date:
            domain.append(('date', '>=', self.start_date))
        elif not self.start_date and self.end_date:
            domain.append(('date', '>=', self.end_date))
        else:
            pass
        laundry_info = self.env['hotel.laundry'].search_read(domain)
        
        action = self.env['ir.actions.report']._for_xml_id('hotel.report_laundry')
        action['data'] = {'info': laundry_info}
        return action