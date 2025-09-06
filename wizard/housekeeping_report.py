from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore

class HousekeepingReport(models.TransientModel):
    _name = 'housekeeping.report'
    _description = 'Housekeeping Report'

    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    place = fields.Selection([('room', 'Room'), ('hall', 'Hall'), ('both', 'Both')], default="both", string="place")
    room_id = fields.Many2one('hotel.rooms', string='Room')
    hall_id = fields.Many2one('hotel.halls', string='hall')
    housekeeping_status = fields.Selection([
        ('all', 'All'),
        ('done', 'Done'),
        ('pending', 'Pending'),
        ('draft', 'Draft')
    ], default="all", string="Housekeeping Status")

    def get_housekeeping_report(self):
        active_ids = self.env.context['active_ids']
        domain = [('id', 'in', active_ids)]
        if self.housekeeping_status == 'all':
            pass
        elif self.housekeeping_status == 'done':
            domain.append(('housekeeping_status', '=', 'done'))
        elif self.housekeeping_status == 'pending':
            domain.append(('housekeeping_status', '=', 'pending'))
        elif self.housekeeping_status == 'draft':
            domain.append(('housekeeping_status', '=', 'draft'))
        else:
            raise UserError('Invalid status')

        if self.place != 'both':
            domain.append(('place', '=', self.place))
            if self.hall_id:
                domain.append(('hall_id', '=', self.hall_id.id))
            elif self.room_id:
                domain.append(('room_id', '=', self.room_id.id))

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
        housekeeping_info = self.env['house.keeping'].search_read(domain)
        
        action = self.env['ir.actions.report']._for_xml_id('hotel.report_housekeeping')
        action['data'] = {'info': housekeeping_info}
        return action