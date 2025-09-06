from odoo import models, fields # type: ignore
from odoo.exceptions import UserError # type: ignore

class TransportationReport(models.TransientModel):
    _name = 'transportation.report'
    _description = 'Transportation Report'

    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    room_booking_id = fields.Many2one('hotel.room.booking', string="Booking Id")
    vehicle_id = fields.Many2one('hotel.vehicals', string='Vehicle')
    status = fields.Selection([
        ('all', 'All'),
        ('done','Done'),
        ('draft','Draft')
    ], default="all", string="Transportation Status")

    def get_transportation_report(self):
        active_ids = self.env.context['active_ids']
        domain = [('id', 'in', active_ids)]
        if self.status == 'all':
            pass
        elif self.status == 'done':
            domain.append(('status', '=', 'done'))
        elif self.status == 'draft':
            domain.append(('status', '=', 'draft'))
        else:
            raise UserError('Invalid status')

        if self.room_booking_id:
            domain.append(('room_booking_id', '=', self.room_booking_id.id))

        if self.vehicle_id:
            domain.append(('vehicle_id', '=', self.vehicle_id.id))

        if self.start_date and self.end_date:
            if self.start_date > self.end_date:
                raise UserError("Start Date should be less than End Date")
            domain.append(('service_date', '>=', self.start_date))
            domain.append(('service_date', '<=', self.end_date))
        elif self.start_date and not self.end_date:
            domain.append(('service_date', '>=', self.start_date))
        elif not self.start_date and self.end_date:
            domain.append(('service_date', '>=', self.end_date))
        else:
            pass
        transportation_info = self.env['hotel.transportation'].search_read(domain)
        
        action = self.env['ir.actions.report']._for_xml_id('hotel.report_transportation')
        action['data'] = {'info': transportation_info}
        return action