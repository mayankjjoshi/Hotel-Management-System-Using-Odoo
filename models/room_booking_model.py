from odoo import models, fields, api, _ # type: ignore
from odoo.exceptions import UserError # type: ignore
from datetime import timedelta
import base64
import razorpay
from odoo.http import request # type: ignore
import requests


class HotelRoomBooking(models.Model):
    _name = 'hotel.room.booking'
    _description = 'Hotel Room Booking'
    _rec_name = 'display_name'

    display_name = fields.Char(string="Display Name", compute="_verify_display_name")
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    check_in_date = fields.Datetime(string='Check In', required=True, default=lambda self: fields.Datetime.now() + timedelta(minutes=3))
    check_out_date = fields.Datetime(string='Check Out', required=True, default=lambda self: fields.Datetime.now() + timedelta(hours = self.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_room or 1, minutes=3))
    room_id = fields.Many2one('hotel.rooms', string='Room', required=True)
    customer_id = fields.Many2one('res.partner', string='Customer', required=True, domain=lambda self: [('company_id', 'in', [self.env.company.id, False])])
    booking_price = fields.Float(string='Room Price', compute='_compute_booking_price', store=True)
    hours = fields.Float(string='Hours', compute='_compute_hours', readonly=True)
    num_of_persons = fields.Integer(string='Number of Persons', required=True)
    deposit = fields.Float(string='Deposit', required=True)
    required_deposit = fields.Float(string='Required Deposit', compute='_compute_deposit', readonly=True)
    journal = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank'),
    ], string='Payment Mode', required=True)
    agent = fields.Boolean(string='Agent')
    agent_id = fields.Many2one('hr.employee', string='Agent ID')
    agent_commission = fields.Float(string='Agent Commission')
    extra_charges = fields.One2many('hotel.extra.charges', 'applied_on', string='Extra Charges')
    booking_status = fields.Selection([
        ('draft', 'Draft'),
        ('confirm', 'Confirm'),
        ('checkin', 'Check In'),
        ('checkout', 'Check Out'),
        ('cancel', 'Cancel'),
    ], string='Booking Status', default='draft', required=True)
    confirm_datetime = fields.Datetime(string='Confirm Date', readonly=True)
    checkin_datetime = fields.Datetime(string='Check In Date', readonly=True)
    checkout_datetime = fields.Datetime(string='Check Out Date', readonly=True)
    cancelation_charge = fields.Float(string='Cancelation Charge')
    booking_id = fields.Char(string = 'Booking ID', readonly=True, compute='_compute_booking_id', store=True)
    laundry_id = fields.One2many('hotel.laundry', 'room_booking_id', string='Laundry ID')
    transportation_id = fields.One2many('hotel.transportation', 'room_booking_id', string='Transportation ID')
    restaurant_service_ids = fields.One2many('hotel.restaurant.service', 'room_booking_id', string='Restaurant Services')
    is_room_change = fields.Boolean(string="Room Change")
    room_change_reason = fields.Selection([
        ('upgrade', 'Upgrade'),
        ('issueinroom', 'Issue In Room'),
    ],string="Change Reason", default = 'upgrade')
    old_price = fields.Integer(string='Old Price', readonly=True)
    old_room_id = fields.Many2one('hotel.rooms', string='Old Room Id')
    checkin_reminder = fields.Boolean()
    checkout_reminder = fields.Boolean()
    current_datetime = fields.Datetime(string="Current DateTime", compute='_compute_current_datetime', store=False)
    total_price = fields.Float(string="Total Price", compute='_compute_total_price', store=True)
    amount_paid = fields.Float(string="Total Amount Paid")
    payment_ids = fields.One2many('room.payment.details', 'booking_id', string='Payments')
    move_ids = fields.Many2many('account.move', string="Move Ids")
    review_id = fields.One2many('guest.reviews', 'booking_id', string='Review')

    def _compute_current_datetime(self):
        self.current_datetime = fields.Datetime.now()            

    def _verify_display_name(self):
        for rec in self:
            if rec.booking_id:
                rec.display_name = rec.booking_id
            else:
                rec.display_name = 'Draft'

    @api.depends('booking_price')
    def _compute_deposit(self):
        for rec in self:
            required_deposit_percentage = (self.env['default.prices'].sudo().search([], limit=1).default_required_deposit / 100)
            rec.required_deposit = rec.booking_price * required_deposit_percentage

    @api.depends('check_in_date', 'check_out_date')
    def _compute_hours(self):
        for rec in self:
            if rec.booking_status == 'draft':
                dif = rec.check_out_date - rec.check_in_date
                rec.hours = dif.days * 24 + dif.seconds / 3600
            else:
                dif = rec.check_out_date - rec.check_in_date
                rec.hours = dif.days * 24 + dif.seconds / 3600

    @api.constrains('num_of_persons')
    def _verify_num_of_persons(self):
        if self.num_of_persons > self.room_id.room_capacity or self.room_id.room_capacity < 0:
            raise UserError(f'Room Capacity: {self.room_id.room_capacity} Your Requirement: {self.num_of_persons}')
        if self.num_of_persons == 0:
            raise UserError("Please provide the num of persons.")

    @api.depends('hours', 'extra_charges','room_id', 'room_change_reason')
    def _compute_booking_price(self):
        for rec in self:
            if not rec.is_room_change:
                rec.booking_price = (rec.room_id.room_price * rec.hours) + sum(rec.room_id.room_facilities.mapped('price'))
            else:
                new_price = (rec.room_id.room_price * rec.hours) + sum(rec.room_id.room_facilities.mapped('price'))
                if self.room_change_reason == 'issueinroom':
                    rec.booking_price = min(self.old_price, new_price)
                else:
                    if rec.booking_status == 'confirm':
                        rec.booking_price = new_price
                    elif rec.booking_status == 'checkin':
                        current_time = fields.Datetime.now()
                        if current_time < rec.check_in_date:
                            rec.booking_price = new_price
                        else:
                            rec.booking_price = new_price
                            old_hours = (current_time - rec.check_in_date).days * 24 + (current_time - rec.check_in_date).seconds / 3600
                            new_hours = rec.hours-old_hours
                            old_facilities_price = sum(rec.old_room_id.room_facilities.mapped('price'))
                            new_facilities_price = sum(rec.room_id.room_facilities.mapped('price'))
                            old_room_price = self.old_room_id.room_price * old_hours
                            new_room_price = self.room_id.room_price * new_hours
                            rec.booking_price = (old_room_price + new_room_price) + max( old_facilities_price, new_facilities_price)

    @api.depends('booking_price', 'extra_charges', 'agent_commission', 'laundry_id', 'transportation_id', 'restaurant_service_ids')
    def _compute_total_price(self):
        for rec in self:
            rec.total_price = rec.booking_price + sum(rec.extra_charges.mapped('price')) + sum(rec.laundry_id.mapped('total_price')) + sum(rec.transportation_id.mapped('total_price')) + sum(rec.restaurant_service_ids.mapped('subtotal')) + rec.agent_commission

    @api.constrains('agent')
    def _reset_agent(self):
        for rec in self:
            if not rec.agent:
                rec.agent_id = False
                rec.agent_commission = 0.0

    @api.constrains('deposit')
    def _verify_diposite(self):
        if self.deposit < self.required_deposit and not self.is_room_change:
            required_deposit = (self.env['default.prices'].sudo().search([], limit=1).default_required_deposit)
            raise UserError(f'Deposit must be at least {required_deposit}% of booking price')

    # action buttons
    def action_confirm(self):
        if self.check_in_date < fields.Datetime.now() and not self.is_room_change:
            raise UserError('Check In Date must be greater or same as current date')
        if self.check_in_date > self.check_out_date:
            raise UserError('Check Out Date must be greater than Check In Date')
        default_minimum_time_room = (request.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_room)
        if self.hours < default_minimum_time_room:
            raise UserError(f'Minimum booking duration is {default_minimum_time_room} hours')
        if self.deposit < self.required_deposit and not self.is_room_change:
            required_deposit = (self.env['default.prices'].sudo().search([], limit=1).default_required_deposit)
            raise UserError(f'Deposit must be at least {required_deposit}% of booking price')
        if self.num_of_persons > self.room_id.room_capacity or self.num_of_persons < 0:
            raise UserError(f'Room Capacity: {self.room_id.room_capacity} Your Requirement : {self.num_of_persons}')
        if self.deposit > self.booking_price:
            raise UserError('Deposit must be less than or equal to booking price')

        records = self.env['hotel.room.booking'].sudo().search([
            ('check_out_date', '>=', fields.Datetime.now()),
            ('booking_status', 'in', ['confirm', 'checkin'])
        ])
        for rec in records:
            if rec.company_id == self.company_id and rec.room_id == self.room_id:
                if rec.booking_status == 'checkout':
                    check_out_date = rec.check_out_date + timedelta(minutes=30)
                else:
                    check_out_date = rec.check_out_date
                is_conflicting = (
                    (rec.check_in_date <= self.check_in_date <= check_out_date) or
                    (rec.check_in_date <= self.check_out_date <= check_out_date) or
                    (self.check_in_date <= rec.check_in_date and self.check_out_date >= check_out_date)
                )
                if is_conflicting:
                    raise UserError('Room is already booked on that date and time')

        if not self.old_room_id:
            sale_journal = self.env['account.journal'].sudo().search([
                ('type', '=', 'sale'),
                ('company_id', '=', self.company_id.id)
            ], limit=1)
            if not sale_journal:
                raise UserError(f"Sale Journal Not Found. Create one in accounting settings for {self.company_id.name}")

            if not self.customer_id:
                raise UserError("No customer defined for the booking.")
            
            journal_id = self.env['account.journal'].sudo().search([('type', '=', self.journal), ('company_id', '=', self.company_id.id)],limit=1)
            if not journal_id:
                raise UserError(f"No {self.journal} journal found for {self.company_id.name}.")

        if self.journal == 'bank':
            deposit_amount = self.deposit
            booking_id = self.id
            request.session['booking_data'] = {'amount_to_paid': deposit_amount, 'booking_id': booking_id, 'place': 'room'}

            url = f"/razorpay/payment"
            return {
                'type': 'ir.actions.act_url',
                'target': 'self',
                'url': url,
            }
        self.amount_paid += self.deposit
        self.create_customer_invoice('deposit')
        self.write({'booking_status': 'confirm', 'confirm_datetime': fields.Datetime.now()})

        if not self.old_room_id:
            report = self.env.ref('hotel.action_report_hotel_room_booking_invoice')   
            data_record = base64.b64encode(
            self.env['ir.actions.report'].sudo()._render_qweb_pdf(
                report, [self.id], data=None)[0])

            report_name = f"Room_booking_Invoice_{self.booking_id}.pdf"
            body = f"""
                    Dear {self.customer_id.name},<br/>
                    We are pleased to confirm your booking for room {self.room_id.room_no} at {self.company_id.name}. Attached to this email, you will find your invoice for the reservation.<br/>
                    We are excited to welcome you to our hotel and look forward to providing you with an exceptional stay. Should you need any assistance or have any special requests, please do not hesitate to reach out.<br/>
                    Warm regards,<br/>
                    The {self.company_id.name} Team
                """
            mail_values = {
                'subject': f'Confirmation of Your Booking at {self.company_id.name}',
                'body_html': body,
                'email_from': 'pateltirth2833@gmail.com',
                'email_to': self.customer_id.email,
                'attachment_ids': [(0, 0, {
                    'name': report_name,
                    'type': 'binary',
                    'datas': data_record,
                    'res_model': 'hotel.room.booking',
                    'res_id': self.id,
                    'mimetype': 'application/pdf'
                })]
            }
            self.env['mail.mail'].sudo().create(mail_values).send()

    def action_checkin(self):
        if self.booking_status == 'cancel':
            raise UserError('This booking has been cancelled.')
        if self.booking_status != 'confirm':
            raise UserError('Booking status must be confirm')
        if self.check_in_date > fields.Datetime.now():
            raise UserError(f'Time Remain for Check-in time is {self.check_in_date - fields.Datetime.now()}')
        if self.room_id.room_status != 'available':
            raise UserError('Room is not ready for checkin')
        self.room_id.room_status = 'booked'
        self.write({'booking_status': 'checkin', 'checkin_datetime': fields.Datetime.now()})

    def action_checkout(self):
        if self.journal == 'bank' and self.amount_paid < self.total_price:
            payment_amount = self.total_price - self.amount_paid
            booking_id = self.id

            request.session['booking_data'] = {'amount_to_paid': payment_amount, 'booking_id': booking_id, 'place': 'room'}
            url = f"/razorpay/payment"

            return {
                'type': 'ir.actions.act_url',
                'target': 'self',
                'url': url,
            }

        self.create_customer_invoice('full')
        if self.amount_paid < self.total_price:
            self.amount_paid += self.total_price - self.amount_paid
        self.env['house.keeping'].sudo().create({'company_id': self.company_id.id, 'place': 'room', 'room_id' : self.room_id.id, 'housekeeping_deadline': fields.datetime.now() + timedelta(minutes=30), 'housekeeping_status': 'pending'})
        self.room_id.room_status = 'housekeeping'
        self.write({'booking_status': 'checkout', 'checkout_datetime': fields.Datetime.now()})

        report = self.env.ref('hotel.action_report_hotel_room_booking_invoice')
        data_record = base64.b64encode(
        self.env['ir.actions.report'].sudo()._render_qweb_pdf(
            report, [self.id], data=None)[0])

        report_name = f"Room_booking_Invoice_{self.booking_id}.pdf"
        # body = f"Dear {self.customer_id.name},<br>Thank you for choosing our hotel. We hope you had a wonderful stay with us. Please find the invoice attached to this email for your reference."
        base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url')
        review_url = f"{base_url}/hotel/review/{self.id}"

        body = f"""
        Dear {self.customer_id.name},<br>
        Thank you for choosing our hotel. We hope you had a wonderful stay with us. Please find the invoice attached to this email for your reference.<br><br>
        We would greatly appreciate it if you could take a moment to share your feedback. You can leave a review for your stay by clicking the link below:<br>
        <a href="{review_url}">Leave a Review</a>
        """
        
        mail_values = {
            'subject': 'Invoice Report',
            'body_html': body,
            'email_from': 'pateltirth2833@gmail.com',
            'email_to': self.customer_id.email,
            'attachment_ids': [(0, 0, {
                'name': report_name,
                'type': 'binary',
                'datas': data_record,
                'res_model': 'hotel.room.booking',
                'res_id': self.id,
                'mimetype': 'application/pdf'
            })]
        }
        self.env['mail.mail'].sudo().create(mail_values).send()
    
    def create_razorpay_refund(self, refund_data):
        razorpay_key = request.env['ir.config_parameter'].sudo().get_param('razorpay.api.key')
        razorpay_key_secret = request.env['ir.config_parameter'].sudo().get_param('razorpay.api.key.secret')
        if not razorpay_key or not razorpay_key_secret:
            raise UserError("There is an issue with retrieving the Razorpay key from the parameters. Please contact the administration.")
        razorpay_api_key = razorpay_key
        razorpay_api_secret = razorpay_key_secret

        amount_in_paise = int(refund_data.get('amount') * 100)
        payment_id = refund_data.get('razorpay_payment_id')
        refund_url = f"https://api.razorpay.com/v1/payments/{payment_id}/refund"

        payload = {
            "amount": amount_in_paise,
        }

        response = requests.post(refund_url, auth=(razorpay_api_key, razorpay_api_secret), data=payload)

        if response.status_code == 200:
            refund_info = response.json()
            payment = self.env['room.payment.details'].sudo().search([('razorpay_payment_id', '=', payment_id)])
            payment.amount = refund_data.get('amount')
            return refund_info
        else:
            error_message = response.text
            raise UserError("Failed to create Razorpay refund: " + error_message)


    def action_cancel(self):
        for rec in self:
            if rec.booking_status == 'draft':
                rec.write({'booking_status': 'cancel'})
                return True

            elif rec.booking_status == 'confirm':
                cancelation_percentage = (
                    self.env['default.prices'].sudo().search([], limit=1).default_cancelation_charge / 100
                )
                cancelation_charge = rec.booking_price * cancelation_percentage
                rec.write({'booking_status': 'cancel', 'cancelation_charge': cancelation_charge})

                self.env['hotel.extra.charges'].sudo().create({
                    'applied_on': rec.id,
                    'name': 'Cancellation Charge',
                    'description': 'This is a cancellation charge',
                    'price': cancelation_charge,
                })

                sale_journal = self.env['account.journal'].sudo().search([
                    ('type', '=', 'sale'),
                    ('company_id', '=', rec.company_id.id)
                ], limit=1)

                receivable_account = rec.customer_id.with_company(rec.company_id).property_account_receivable_id
                if not receivable_account:
                    receivable_account = self.env['account.account'].sudo().search([
                        ('account_type', '=', 'asset_receivable'),
                        ('company_ids', '=', [rec.company_id.id])
                    ], limit=1)

                    if not receivable_account:
                        raise UserError("No receivable account found for the company. Please configure one in the accounting settings.")

                    rec.customer_id.with_company(rec.company_id).property_account_receivable_id = receivable_account

                room_income_account = self.env['account.account'].sudo().search([
                    ('name', '=', f'{rec.company_id.name} Room Income'),
                ], limit=1)

                if not room_income_account:
                    room_income_account = rec.create_room_income_account()
                
                journal_id = self.env['account.journal'].sudo().search([
                    ('type', '=', rec.journal),
                    ('company_id', '=', rec.company_id.id)
                ], limit=1)

                if not journal_id:
                    raise UserError("No payment journal found for this transaction.")

                company = rec.company_id
                currency = company.currency_id
                refund_amount = rec.deposit - cancelation_charge

                if refund_amount > 0:
                    credit_note_line_vals = (0, 0, {
                        'name': "Cancellation Refund",
                        'quantity': 1,
                        'price_unit': refund_amount,
                        'product_id': False,
                        'account_id': room_income_account.id,
                        'company_id': rec.company_id.id,
                        'currency_id':currency.id,
                    })
                    invoice = rec.move_ids.filtered(lambda m: m.move_type == 'out_invoice')[:1]
                    credit_note = self.env['account.move'].sudo().create({
                        'move_type': 'out_refund',
                        'partner_id': rec.customer_id.id,
                        'journal_id': sale_journal.id,
                        'invoice_origin': invoice.id,
                        'invoice_date': fields.Date.today(),
                        'invoice_line_ids': [credit_note_line_vals],
                        'company_id': rec.company_id.id,
                        'currency_id':currency.id,  
                    })
                    credit_note.action_post()

                    rec.move_ids = [(4, credit_note.id)]

                    credit_ctx = dict(self.env.context, active_model='account.move', active_ids=credit_note.ids, allowed_company_ids=[rec.company_id.id])
                    payment_register_credit = self.env['account.payment.register'].with_context(credit_ctx).sudo().create({
                        'journal_id': journal_id.id,
                        'amount': refund_amount,
                        'payment_date': fields.Date.today(),
                        'communication': credit_note.name,
                    })
                    payment_register_credit.action_create_payments()

                if rec.journal == 'bank':
                    payment_details = self.env['room.payment.details'].sudo().search([
                        ('booking_id', '=', rec.id)
                    ], limit=1)

                    if payment_details and payment_details.razorpay_order_id and payment_details.razorpay_payment_id:
                        self.create_razorpay_refund({
                            'razorpay_order_id': payment_details.razorpay_order_id,
                            'razorpay_payment_id': payment_details.razorpay_payment_id,
                            'amount': refund_amount,
                        })

                report = self.env.ref('hotel.action_report_hotel_room_booking_invoice')
                data_record = base64.b64encode(
                    self.env['ir.actions.report'].sudo()._render_qweb_pdf(report, [rec.id], data=None)[0]
                )

                report_name = f"Room_Cancelation_Invoice_{rec.booking_id}.pdf"
                body = f"""
                Dear {rec.customer_id.name},<br> 
                We regret to inform you that your booking for room {rec.room_id.room_no} has been cancelled by you. 
                Please find the invoice attached to this email for your reference.
                """

                mail_values = {
                    'subject': 'Invoice Report',
                    'body_html': body,
                    'email_from': 'pateltirth2833@gmail.com',
                    'email_to': rec.customer_id.email,
                    'attachment_ids': [(0, 0, {
                        'name': report_name,
                        'type': 'binary',
                        'datas': data_record,
                        'res_model': 'hotel.room.booking',
                        'res_id': rec.id,
                        'mimetype': 'application/pdf'
                    })]
                }

                self.env['mail.mail'].sudo().create(mail_values).send()
                return True

            elif rec.booking_status in ['checkin', 'checkout']:
                raise UserError('Cannot cancel booking after check-in')
            
            else:
                raise UserError('The booking has already been canceled.')

    @api.depends('company_id', 'check_in_date', 'booking_status')
    def _compute_booking_id(self):
        for rec in self:
            if rec.booking_status == 'confirm':
                if ' ' in rec.company_id.name:
                    initial = ''.join([i[0] for i in rec.company_id.name.split()]).upper()
                elif len(rec.company_id.name) >= 2:
                    initial = rec.company_id.name[:2].upper()
                else:
                    initial = rec.company_id.name.upper()
                if 5 > len(str(rec.id)):
                    book_id ='0'*(5-len(str(rec.id))) + str(rec.id)
                else:
                    book_id = rec.id
                rec.booking_id = f'{initial}/{rec.check_in_date.year}/{rec.check_in_date.month}/{rec.check_in_date.day}/R{book_id}'
    
    def action_change_room(self):
        self.is_room_change = True
        self.old_price = self.booking_price
        self.old_room_id = self.room_id

    def action_confirm_change(self):
        if self.room_change_reason == 'issueinroom':
            if self.old_room_id != self.room_id:
                current_state = self.booking_status
                self.booking_status = 'draft'
                self.action_confirm()
                self.booking_status = current_state
                self.is_room_change = False
                self.room_id.room_status = 'booked'
                self.old_room_id.room_status = 'housekeeping'
                self.env['house.keeping'].sudo().create({'company_id': self.company_id.id, 'place': 'room', 'room_id' : self.old_room_id.id, 'housekeeping_deadline': fields.datetime.now() + timedelta(minutes=30), 'housekeeping_status': 'pending'})
                

        elif self.room_change_reason == 'upgrade':
            if self.old_room_id != self.room_id:
                if self.booking_status == 'confirm':
                    self.booking_status = 'draft'
                    self.action_confirm()
                    self.booking_status = 'confirm'
                    self.is_room_change = False
                elif self.booking_status == 'checkin':
                    self.booking_status = 'draft'
                    self.action_confirm()
                    self.booking_status = 'checkin'
                    self.is_room_change = False
                    self.room_id.room_status = 'booked'
                self.old_room_id.room_status = 'housekeeping'
                self.env['house.keeping'].sudo().create({'company_id': self.company_id.id, 'place': 'room', 'room_id' : self.old_room_id.id, 'housekeeping_deadline': fields.datetime.now() + timedelta(minutes=30), 'housekeeping_status': 'pending'})
    
    def action_cancel_change(self):
        self.booking_price = self.old_price
        self.room_id = self.old_room_id
        self.is_room_change = False
        self.old_price = None
        self.old_room_id = None

    def send_email_reminder(self, subject, body):
        mail_values = {
            'subject': subject,
            'body_html': body,
            'email_from': 'pateltirth2833@gmail.com',
            'email_to': self.customer_id.email,
        }
        self.env['mail.mail'].sudo().create(mail_values).send()

    def action_cron_reminder_for_checkin(self):
        current_time = fields.Datetime.now()
        
        checkin_reminder_time = current_time + timedelta(hours=1)
        checkin_bookings = self.env['hotel.room.booking'].sudo().search([
            ('check_in_date', '<=', checkin_reminder_time),
            ('check_in_date', '>', current_time),
            ('booking_status', '=', 'confirm')
        ])
        for booking in checkin_bookings:
            if not booking.checkin_reminder and booking.customer_id.email:
                subject = "Upcoming Check-in Reminder"
                body = f"Hello {booking.customer_id.name},<br>Your check-in at our hotel is in 1 hour. We look forward to welcoming you!"
                booking.checkin_reminder = True
                booking.send_email_reminder(subject, body)

    def action_cron_reminder_for_checkout(self):
        current_time = fields.Datetime.now()

        checkout_reminder_time = current_time + timedelta(minutes=10)
        checkout_bookings = self.env['hotel.room.booking'].sudo().search([
            ('check_out_date', '<=', checkout_reminder_time),
            ('check_out_date', '>', current_time),
            ('booking_status', '=', 'checkin')
        ])
        for booking in checkout_bookings:
            if not booking.checkout_reminder and booking.customer_id.email:
                subject = "Upcoming Check-out Reminder"
                body = f"Hello {booking.customer_id.name},<br>You are scheduled to check out in 10 minutes. Please ensure all your luggage are packed."
                booking.checkout_reminder = True
                booking.send_email_reminder(subject, body)

        remain_checkout_reminder_start = current_time - timedelta(minutes=10)
        remain_checkout_reminder_end = current_time - timedelta(minutes=11)
        remain_checkout_bookings = self.env['hotel.room.booking'].sudo().search([
            ('check_out_date', '<=', remain_checkout_reminder_start),
            ('check_out_date', '>=', remain_checkout_reminder_end),
            ('booking_status', '=', 'checkin')
        ])
        if remain_checkout_bookings:
            for booking in remain_checkout_bookings:
                if booking.customer_id.email:
                    subject = "Your Check-out Reminder"
                    body = f"Hello {booking.customer_id.name},<br>Your check-out time is over. You have to checkout within 5 minutes or else you have to pay extra charges of added hours."
                    booking.send_email_reminder(subject, body)

    def action_early_checkin(self):
        if self.booking_status == 'cancel':
            raise UserError('This booking has been cancelled.')
        if self.booking_status != 'confirm':
            raise UserError('Booking status must be confirm')
        if self.room_id.room_status != 'available':
            raise UserError('Room is not ready for checkin')
        if self.check_in_date > fields.Datetime.now():
            remain_time = self.check_in_date - fields.Datetime.now()
            remain_hours = remain_time.days * 24 + remain_time.seconds / 3600
            default_minimum_time_room = (request.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_room)
            if remain_time > timedelta(hours=default_minimum_time_room):
                raise UserError(f"Early checkin is not allowed before {default_minimum_time_room} hours.")
            early_checkin_charge = remain_hours * self.room_id.room_price
            self.env['hotel.extra.charges'].sudo().create({'applied_on':self.id, 'name': 'Early-Check-in Charge', 'description': f'you check-in {self.check_in_date - fields.Datetime.now()} time before.', 'price': early_checkin_charge})
            self.room_id.room_status = 'booked'
            self.write({'booking_status': 'checkin', 'checkin_datetime': fields.Datetime.now()})

    def action_late_checkout(self):
        if self.check_out_date + timedelta(minutes=5) <= fields.datetime.now():
            late_time = fields.Datetime.now() - self.check_out_date
            late_hours = late_time.days * 24 + late_time.seconds / 3600
            late_checkout_charge = late_hours * self.room_id.room_price
            if self.env['hotel.extra.charges'].sudo().search([('applied_on', '=', self.id), ('name', '=', 'Late-Checkout Charge')]):
                self.env['hotel.extra.charges'].sudo().search([('applied_on', '=', self.id), ('name', '=', 'Late-Checkout Charge')]).write({'price': late_checkout_charge, 'description': f'you check-out {fields.Datetime.now() - self.check_out_date} time after.'})
            else:
                self.env['hotel.extra.charges'].sudo().create({'applied_on':self.id, 'name': 'Late-Checkout Charge', 'description': f'you check-out {fields.Datetime.now() - self.check_out_date} time after.', 'price': late_checkout_charge})
            return self.action_checkout()
        else:
            return self.action_checkout()

    def _process_razorpay_payment(self, amount, payment_type='deposit'):
        razorpay_key = request.env['ir.config_parameter'].sudo().get_param('razorpay.api.key')
        razorpay_key_secret = request.env['ir.config_parameter'].sudo().get_param('razorpay.api.key.secret')
        if not razorpay_key or not razorpay_key_secret:
            return {
                "razorpay_order_id": "",
                "razorpay_payment_id": ""
            }
        key_id = razorpay_key
        secret_key = razorpay_key_secret
        
        client = razorpay.Client(auth=(key_id, secret_key))
        
        company_currency = self.company_id.currency_id
        if company_currency.name != 'INR':
            amount_in_inr = company_currency._convert(amount, self.env.ref('base.INR'), self.company_id, fields.Date.today())
            currency_code = 'INR'
        else:
            amount_in_inr = amount
            currency_code = 'INR'
        
        order_data = {
            "amount": int(amount_in_inr * 100),
            "currency": currency_code,
            "receipt": self.booking_id or "receipt_dummy",
            "payment_capture": 1
        }
        
        try:
            order = client.order.create(data=order_data)
            return {
                "razorpay_order_id": order.get("id"),
                "razorpay_payment_id": "",
                "status": order.get("status")
            }
        except Exception as e:
            raise UserError("Razorpay Payment Error: %s" % str(e))
        
    def create_room_income_account(self):
        room_income_account = self.env['account.account'].sudo().create({
            'name': f'{self.company_id.name} Room Income',
            'code': f'{self.company_id.id}.ROOM.INCOME',
            'account_type': 'income',
            'company_ids': [self.company_id.id],
        })
        return room_income_account
    
    def create_customer_invoice(self, payment_for):
        sale_journal = self.env['account.journal'].sudo().search([
            ('type', '=', 'sale'),
            ('company_id', '=', self.company_id.id)
        ], limit=1)
        
        journal_id = self.env['account.journal'].sudo().search([('type', '=', self.journal), ('company_id', '=', self.company_id.id)],limit=1)

        room_income_account = self.env['account.account'].sudo().search([
            ('name', '=', f'{self.company_id.name} Room Income'),
        ], limit=1)
        if not room_income_account:
            room_income_account = self.create_room_income_account()

        # If payment is for deposit
        if payment_for == 'deposit':
            invoice_line_val1 = (0, 0, {
                'name': "Room Booking Deposit Payment",
                'quantity': 1,
                'price_unit': self.deposit,
                'product_id': False,
                'account_id': room_income_account.id,
            })
            invoice = self.env['account.move'].sudo().create({
                'move_type': 'out_invoice',
                'partner_id': self.customer_id.id,
                'journal_id': sale_journal.id,
                'company_id': self.company_id.id,
                'invoice_date': fields.Date.today(),
                'invoice_line_ids': [invoice_line_val1],
            })

            self.move_ids = [(4, invoice.id)]
            invoice.action_post()

            ctx = dict(self.env.context, active_model='account.move', active_ids=invoice.ids, allowed_company_ids=[self.company_id.id])

            # Payment for deposit
            payment_register = self.env['account.payment.register'].with_context(ctx).sudo().create({
                'journal_id': journal_id.id,
                'amount': self.deposit,
                'payment_date': fields.datetime.now(),
                'communication': invoice.name,
                'company_id': self.company_id.id
            })
            payment_register.action_create_payments()

        # If payment is for final payment (i.e. full payment)
        elif payment_for == 'full':
            if self.amount_paid >= self.total_price:
                return True
            else:
                invoice_line_val1 = (0, 0, {
                    'name': "Room Booking Final Payment",
                    'quantity': 1,
                    'price_unit': self.total_price - self.amount_paid,
                    'product_id': False,
                    'account_id': room_income_account.id,
                })
                invoice = self.env['account.move'].sudo().create({
                    'move_type': 'out_invoice',
                    'partner_id': self.customer_id.id,
                    'journal_id': sale_journal.id,
                    'company_id': self.company_id.id,
                    'invoice_date': fields.Date.today(),
                    'invoice_line_ids': [invoice_line_val1],
                })
                self.move_ids = [(4, invoice.id)]
                invoice.action_post()

                ctx = dict(self.env.context, active_model='account.move', active_ids=invoice.ids, allowed_company_ids=[self.company_id.id])

                # Full payment payment register
                payment_register = self.env['account.payment.register'].with_context(ctx).sudo().create({
                    'journal_id': journal_id.id,
                    'amount': self.total_price - self.amount_paid,
                    'payment_date': fields.datetime.now(),
                    'communication': invoice.name,
                    'company_id': self.company_id.id
                })
                payment_register.action_create_payments()
        return True

    def button_open_invoices(self):
        if self.move_ids:
            invoices = self.move_ids.filtered(lambda m: m.move_type == 'out_invoice')
            if invoices:
                return {
                    'type': 'ir.actions.act_window',
                    'name': 'Invoices',
                    'res_model': 'account.move',
                    'domain': [('id', 'in', invoices.ids)],
                    'view_mode': 'list,form',
                    'target': 'current',
                }
        else:
            raise UserError("No invoice associated with this booking.")

    def button_open_credit_note(self):
        if self.move_ids:
            invoices = self.move_ids.filtered(lambda m: m.move_type == 'out_refund')
            if invoices:
                return {
                    'type': 'ir.actions.act_window',
                    'name': 'Invoices',
                    'res_model': 'account.move',
                    'domain': [('id', 'in', invoices.ids)],
                    'view_mode': 'list,form',
                    'target': 'current',
                }
        else:
            raise UserError("No credit note associated with this booking. please verify from invoicing.")

    def button_open_payments(self):
        if self.move_ids:
            payments = self.env['account.payment'].sudo().search([('invoice_ids', 'in', self.move_ids.ids)])
            if payments:
                return {
                    'type': 'ir.actions.act_window',
                    'name': 'Payments',
                    'res_model': 'account.payment',
                    'domain': [('id', 'in', payments.ids)],
                    'view_mode': 'list,form',
                    'target': 'current',
                }
            else:
                raise UserError("No payments associated with these invoices.")
        else:
            raise UserError("No invoices associated with this booking. Please verify from invoicing.")
    
    def button_open_journal_entries(self):
        if self.move_ids:
            journal_entries = self.env['account.move.line'].sudo().search([('move_id', 'in', self.move_ids.ids)])
            if journal_entries:
                return {
                    'type': 'ir.actions.act_window',
                    'name': 'Journal Entries',
                    'res_model': 'account.move.line',
                    'domain': [('id', 'in', journal_entries.ids)],
                    'view_mode': 'list,form',
                    'target': 'current',
                }
            else:
                raise UserError("No journal entries associated with these invoices.")
        else:
            raise UserError("No invoices associated with this booking.")


class HotelExtraCharges(models.Model):
    _name = 'hotel.extra.charges'
    _description = 'Hotel Extra Charges'

    applied_on = fields.Many2one('hotel.room.booking', string='Applied On', ondelete='cascade')
    name = fields.Char(string='Charge Name', required=True)
    description = fields.Text(string='Description')
    price = fields.Float(string='Price')


class PaymentDetails(models.Model):
    _name = 'room.payment.details'
    _description = 'Payment Details'

    razorpay_order_id = fields.Char('Razorpay Order ID')
    razorpay_payment_id = fields.Char('Razorpay Payment ID')
    amount = fields.Float('Amount Paid')
    payment_date = fields.Datetime('Payment Date', default=fields.Datetime.now)
    booking_id = fields.Many2one('hotel.room.booking', string='Booking Reference', ondelete='cascade')