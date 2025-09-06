from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore

class RoomBookingReport(models.TransientModel):
    _name = 'room.booking.report'
    _description = 'Room Booking Report'

    start_date = fields.Date(string="Start Date")
    end_date = fields.Date(string="End Date")
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    room_id = fields.Many2one('hotel.rooms', string="Room")
    booking_status = fields.Selection([
        ('all', 'All'),
        ('confirmed', 'Confirmed'),
        ('checkin', 'Checkin'),
        ('checkout', 'Checkout'),
        ('cancelled', 'Cancelled'),
    ], string="Booking Status", default='all')
    report_type = fields.Selection([
        ('pdf', 'PDF'),
        ('excel', 'Excel')
    ], string="Report Type", default='pdf')

    def get_room_booking_report(self):
        active_ids = self.env.context.get('active_ids', [])
        domain = [('id', 'in', active_ids), ('booking_status', '!=', 'draft')]

        # Apply booking status filter
        if self.booking_status == 'all':
            pass
        elif self.booking_status == 'confirmed':
            domain.append(('booking_status', '=', 'confirm'))  # Adjust if 'confirmed' is the correct value
        elif self.booking_status == 'checkin':
            domain.append(('booking_status', '=', 'checkin'))
        elif self.booking_status == 'checkout':
            domain.append(('booking_status', '=', 'checkout'))
        elif self.booking_status == 'cancelled':
            domain.append(('booking_status', '=', 'cancel'))
        else:
            raise UserError('Invalid booking status')

        # Apply room filter
        if self.room_id:
            domain.append(('room_id', '=', self.room_id.id))

        # Apply date filters
        if self.start_date and self.end_date:
            if self.start_date > self.end_date:
                raise UserError("Start Date should be less than End Date")
            domain.append(('check_in_date', '>=', self.start_date))
            domain.append(('check_in_date', '<=', self.end_date))
        elif self.start_date and not self.end_date:
            domain.append(('check_in_date', '>=', self.start_date))
        elif not self.start_date and self.end_date:
            domain.append(('check_in_date', '<=', self.end_date))  # Fixed to '<='
        else:
            pass

        if self.report_type == 'pdf':
            booking_info = self.env['hotel.room.booking'].search_read(domain)
            action = self.env['ir.actions.report']._for_xml_id('hotel.report_room_booking')
            action['data'] = {'info': booking_info}
            return action
        elif self.report_type == 'excel':
            domain_str = str(domain)
            url = f'/hotel/reports/room_booking_excel?domain={domain_str}'
            return {
                'type': 'ir.actions.act_url',
                'url': url,
                'target': 'self',
            }
        else:
            raise UserError("Please Select Valid Report Type.")