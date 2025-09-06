from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore

class HallBookingReport(models.TransientModel):
    _name = 'hall.booking.report'
    _description = 'Hall Booking Report'

    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    hall_id = fields.Many2one('hotel.halls', string="Hall")
    booking_status = fields.Selection([
        ('all', 'All'),
        ('confirmed', 'Confirmed'),
        ('ongoing', 'Ongoing'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ], string="Booking Status", default='all')
    report_type = fields.Selection([
        ('pdf', 'PDF'),
        ('excel', 'Excel')
    ], string="Report Type", default='pdf')

    def get_hall_booking_report(self):
        active_ids = self.env.context['active_ids']
        domain = [('id', 'in', active_ids), ('booking_status', '!=', 'draft')]
        if self.booking_status == 'all':
            pass
        elif self.booking_status == 'confirmed':
            domain.append(('booking_status', '=', 'confirmed'))
        elif self.booking_status == 'ongoing':
            domain.append(('booking_status', '=', 'ongoing'))
        elif self.booking_status == 'completed':
            domain.append(('booking_status', '=', 'completed'))
        elif self.booking_status == 'cancelled':
            domain.append(('booking_status', '=', 'cancel'))
        else:
            raise UserError('Invalid booking status')

        if self.hall_id:
            domain.append(('hall_id', '=', self.hall_id.id))

        if self.start_date and self.end_date:
            if self.start_date > self.end_date:
                raise UserError("Start Date should be less than End Date")
            domain.append(('ongoing_date', '>=', self.start_date))
            domain.append(('ongoing_date', '<=', self.end_date))
        elif self.start_date and not self.end_date:
            domain.append(('ongoing_date', '>=', self.start_date))
        elif not self.start_date and self.end_date:
            domain.append(('ongoing_date', '>=', self.end_date))
        else:
            pass

        if self.report_type == 'pdf':
            booking_info = self.env['hotel.hall.booking'].search_read(domain)
            
            action = self.env['ir.actions.report']._for_xml_id('hotel.report_hall_booking')
            action['data'] = {'info': booking_info}
            return action
        elif self.report_type == 'excel':
                domain_str = str(domain)
                url = f'/hotel/reports/hall_booking_excel?domain={domain_str}'
                return {
                    'type': 'ir.actions.act_url',
                    'url': url,
                    'target': 'self',
                }
        else:
            raise UserError("Please Select Valid Report Type.")