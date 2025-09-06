from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore
from datetime import timedelta


class HouseKeeping(models.Model):
    _name = 'house.keeping'
    _description = 'House Keeping'
    _rec_name = 'display_name'

    display_name = fields.Char(compute='_compute_display_name')
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    place = fields.Selection([('room', 'Room'), ('hall', 'Hall')], default="room", string="place", required=True)
    room_id = fields.Many2one('hotel.rooms', string='Room')
    hall_id = fields.Many2one('hotel.halls', string='hall')
    housekeeping_deadline = fields.Datetime(string="Housekeeping Deadline", required=True, default=lambda self: fields.Datetime.now() + timedelta(minutes=30))
    housekeeping_status = fields.Selection([
        ('draft', 'Draft'),
        ('pending', 'Pending'),
        ('done', 'Done')
    ], default='draft')
    current_datetime = fields.Datetime(string='Current Date Time', compute='_compute_current_datetime', store=False)

    def _compute_current_datetime(self):
        self.current_datetime = fields.Datetime.now()

    @api.depends('room_id', 'hall_id')
    def _compute_display_name(self):
        for rec in self:
            if rec.place == 'room':
                rec.display_name = rec.room_id.display_name
            elif rec.place == 'hall':
                rec.display_name = rec.hall_id.display_name

    def house_keeping_completed(self):
        for rec in self:
            if rec.place == 'room':
                self.room_id.room_status = 'available'
                self.housekeeping_status = 'done'
            else:
                self.hall_id.hall_status = 'available'
                self.housekeeping_status = 'done'
            
    
    def house_keeping_confirm(self):
        for rec in self:
            if rec.place == 'room':
                if rec.room_id.room_status == 'booked':
                    raise UserError("This Room is Currenty Unable to Perform House Keeping")
                elif rec.room_id.room_status == 'housekeping':
                    raise UserError("This Room is Already Scheduled for Housekeeping")
                else:
                    current_pending_housekeepings = self.env['house.keeping'].search([
                        ('room_id', '=', rec.room_id.id),
                        ('housekeeping_status', '=', 'pending')
                    ])
                    if current_pending_housekeepings:
                        raise UserError("This Room is Already Scheduled for Housekeeping")
                    else:
                        rec.housekeeping_status = 'pending'
                        rec.room_id.room_status = 'housekeeping'
            elif rec.place == 'hall':
                if rec.hall_id.hall_status == 'booked':
                    raise UserError("This Hall is Currenty Unable to Perform House Keeping")
                elif rec.hall_id.hall_status == 'housekeping':
                    raise UserError("This hall is Already Scheduled for Housekeeping")
                else:
                    current_pending_housekeepings = self.env['house.keeping'].search([
                        ('hall_id', '=', rec.hall_id.id),
                        ('housekeeping_status', '=', 'pending')
                    ])
                    if current_pending_housekeepings:
                        raise UserError("This Hall is Already Scheduled for Housekeeping")
                    else:
                        rec.housekeeping_status = 'pending'
                        rec.hall_id.hall_status = 'housekeeping'
    
    @api.constrains('housekeeping_deadline')
    def _verify_housekeeping_deadline(self):
        if self.housekeeping_deadline < fields.datetime.now():
            raise UserError("Please provide a deadline in the future")