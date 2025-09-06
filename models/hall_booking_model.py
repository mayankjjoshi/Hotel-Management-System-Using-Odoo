import requests
from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore
from odoo.http import request # type: ignore
from datetime import timedelta
import base64
import re


class HotelHallBooking(models.Model):
    _name = 'hotel.hall.booking'
    _description = 'Hotel Hall Booking'
    _rec_name = 'booking_id'

    display_name = fields.Char(string="Display Name", compute="_verify_display_name")
    company_id = fields.Many2one('res.company', string='Company', required=True, default=lambda self: self.env.company.id)
    hall_id = fields.Many2one('hotel.halls', string='Hall', required=True)
    ongoing_date = fields.Datetime(string='Ongoing Date', required=True, default=lambda self: fields.Datetime.now() + timedelta(minutes=3))
    complete_date = fields.Datetime(string='Completed Date', required=True, default=lambda self: fields.Datetime.now() + timedelta(hours=self.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_hall or 1, minutes=3))
    customer_id = fields.Many2one('res.partner', string='Customer', required=True, domain=lambda self: [('company_id', 'in', [self.env.company.id, False])])
    booking_price = fields.Float(string='Price', required=True, compute='_compute_booking_price')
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
    extra_charges = fields.One2many('hotel.hall.extra.charges', 'applied_on', string='Extra Charges')
    booking_status = fields.Selection([
        ('draft', 'Draft'),
        ('confirm', 'Confirmed'),
        ('ongoing', 'Ongoing'),
        ('completed', 'Completed'),
        ('cancel', 'Cancelled'),
    ], string='Hall Booking Status', default='draft', required=True)
    confirm_datetime = fields.Datetime(string='Confirm', readonly=True)
    ongoing_datetime = fields.Datetime(string='Ongoing', readonly=True)
    completed_datetime = fields.Datetime(string='Completed', readonly=True)
    cancelation_charge = fields.Float(string='Cancelation Charge')
    booking_id = fields.Char(string = 'Booking ID', readonly=True, compute='_compute_booking_id', store=True)
    total_price = fields.Float(string="Total Price", compute='_compute_total_price', store=True)
    ongoing_reminder = fields.Boolean()
    complete_reminder = fields.Boolean()
    current_datetime = fields.Datetime(string='Current Date Time', compute='_compute_current_datetime', store=False)
    amount_paid = fields.Float(string="Total Amount Paid")
    payment_ids = fields.One2many('hall.payment.details', 'booking_id', string='Payments')
    move_ids = fields.Many2many('account.move', string="Move Ids")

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

    @api.depends('ongoing_date', 'complete_date')
    def _compute_hours(self):
        for rec in self:
            if rec.booking_status == 'draft':
                if rec.complete_date < rec.ongoing_date:
                    raise UserError('Completed Date must be greater than Ongoing Date')
                dif = rec.complete_date - rec.ongoing_date
                rec.hours = dif.days * 24 + dif.seconds / 3600
            else:
                dif = rec.complete_date - rec.ongoing_date
                rec.hours = dif.days * 24 + dif.seconds / 3600
    
    @api.constrains('num_of_persons')
    def _verify_num_of_persons(self):
        for rec in self:
            if rec.num_of_persons > rec.hall_id.hall_capacity or rec.num_of_persons <= 0 :
                raise UserError(f'Hall Capacity: {rec.hall_id.hall_capacity} Your Requirement: {rec.num_of_persons}')
            if rec.num_of_persons == 0:
                raise UserError("Please provide the num of persons.")

    @api.depends('hours', 'hall_id.hall_price')
    def _compute_booking_price(self):
        for rec in self:
            rec.booking_price = rec.hall_id.hall_price * rec.hours

    @api.constrains('agent')
    def _reset_agent(self):
        for rec in self:
            if not rec.agent:
                rec.agent_id = False
                rec.agent_commission = 0.0

    @api.constrains('deposit')
    def _verify_diposite(self):
        if self.deposit < self.required_deposit:
            required_deposit = (self.env['default.prices'].sudo().search([], limit=1).default_required_deposit)
            raise UserError(f'Deposit must be at least {required_deposit}% of booking price')
    
    @api.depends('booking_price', 'extra_charges', 'agent_commission')
    def _compute_total_price(self):
        for rec in self:
            rec.total_price = rec.booking_price + sum(rec.extra_charges.mapped('price')) + rec.agent_commission

    # action buttons
    def action_confirm(self):
        if self.ongoing_date < fields.Datetime.now():
            raise UserError('Ongoing Date must be greater or same as current date')
        default_minimum_time_hall = (self.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_hall)
        if self.hours < default_minimum_time_hall:
            raise UserError(f'Minimum booking duration is {default_minimum_time_hall} hours')
        if self.deposit < self.required_deposit:
            required_deposit = (self.env['default.prices'].sudo().search([], limit=1).default_required_deposit)
            raise UserError(f'Deposit must be at least {required_deposit}% of booking price')
        if self.num_of_persons > self.hall_id.hall_capacity or self.num_of_persons < 0:
            raise UserError(f'Hall Capacity: {self.hall_id.hall_capacity} Your Requirement : {self.num_of_persons}')
        if self.deposit > self.total_price:
            raise UserError('Deposit must be less than or equal to booking price')

        records = self.env['hotel.hall.booking'].search([
            ('ongoing_date', '>=', fields.Datetime.now()), 
            ('booking_status', 'in', ['confirm', 'ongoing', 'completed'])
        ])
        for rec in records:
            if rec.company_id == self.company_id and rec.hall_id == self.hall_id:
                if rec.booking_status == 'completed':
                    complete_date = rec.complete_date + timedelta(hours=2)
                else:
                    complete_date = rec.complete_date
                is_conflicting = (
                    (rec.ongoing_date <= self.ongoing_date <= complete_date) or
                    (rec.ongoing_date <= self.complete_date <= complete_date) or
                    (self.ongoing_date <= rec.ongoing_date and self.complete_date >= complete_date)
                )
                if is_conflicting:
                    raise UserError('Hall is already booked on that date and time')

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
            request.session['booking_data'] = {'amount_to_paid': deposit_amount, 'booking_id': booking_id, 'place': 'hall'}
            url = f"/razorpay/payment"
            return {
                'type': 'ir.actions.act_url',
                'target': 'self',
                'url': url,
            }
        self.amount_paid += self.deposit
        self.create_customer_invoice('deposit')
        self.write({'booking_status': 'confirm', 'confirm_datetime': fields.Datetime.now()})
        report = self.env.ref('hotel.action_report_hotel_hall_booking_invoice')   
        data_record = base64.b64encode(
        self.env['ir.actions.report'].sudo()._render_qweb_pdf(
            report, [self.id], data=None)[0])

        report_name = f"Hall_booking_Invoice_{self.booking_id}.pdf"
        body = f"""
                Dear {self.customer_id.name},<br/>
                We are pleased to confirm your booking for hall {self.hall_id.hall_no} at {self.company_id.name}. Attached to this email, you will find your invoice for the reservation.<br/>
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
                'res_model': 'hotel.hall.booking',
                'res_id': self.id,
                'mimetype': 'application/pdf'
            })]
        }
        self.env['mail.mail'].sudo().create(mail_values).send()

    def action_ongoing(self):
        if self.booking_status == 'cancel':
            raise UserError('This booking has been cancelled.')
        if self.booking_status != 'confirm':
            raise UserError('Booking status must be confirm')
        if self.ongoing_date > fields.Datetime.now():
            raise UserError(f'Time Remain for Ongoing is {self.ongoing_date - fields.Datetime.now()}')
        if self.hall_id.hall_status != 'available':
            raise UserError('Hall is not ready for Ongoing')
    
        self.hall_id.hall_status = 'booked'
        self.write({'booking_status': 'ongoing', 'ongoing_datetime': fields.Datetime.now()})

    def action_completed(self):
        if self.journal == 'bank' and self.amount_paid < self.total_price:
            payment_amount = self.total_price - self.amount_paid
            booking_id = self.id
            request.session['booking_data'] = {'amount_to_paid': payment_amount, 'booking_id': booking_id, 'place': 'hall'}
            url = f"/razorpay/payment"
            return {
                'type': 'ir.actions.act_url',
                'target': 'self',
                'url': url,
            }
        self.create_customer_invoice('full')
        if self.amount_paid < self.total_price:
            self.amount_paid += self.total_price - self.amount_paid
        self.write({'booking_status': 'completed', 'completed_datetime': fields.Datetime.now()})
        self.env['house.keeping'].sudo().create({'company_id': self.company_id.id, 'place': 'hall', 'hall_id' : self.hall_id.id, 'housekeeping_deadline': self.completed_datetime + timedelta(hours=2), 'housekeeping_status': 'pending'}) 
        self.hall_id.hall_status = 'housekeeping'

        report = self.env.ref('hotel.action_report_hotel_hall_booking_invoice')
        data_record = base64.b64encode(
        self.env['ir.actions.report'].sudo()._render_qweb_pdf(
            report, [self.id], data=None)[0])
        
        report_name = f"Hall_booking_Invoice_{self.booking_id}.pdf"
        body = f"Dear {self.customer_id.name},<br>Thank you for choosing our hotel. We hope you had a wonderful Expiriance with us. Please find the invoice attached to this email for your reference."
        base_url = request.env['ir.config_parameter'].sudo().get_param('web.base.url')
        review_url = f"{base_url}/hotel/review/hall/{self.id}"
        body = f"""
            Dear {self.customer_id.name},<br/>
            Thank you for choosing our hotel. We hope you had a wonderful stay with us. Please find the invoice attached to this email for your reference.<br/>
            We would greatly appreciate it if you could take a moment to share your feedback. You can leave a review for your stay by clicking the link below:<br/>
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
                'res_model': 'hotel.hall.booking',
                'res_id': self.id,
                'mimetype': 'application/pdf'
            })]
        }
        self.env['mail.mail'].sudo().create(mail_values).send()
    
    def action_early_ongoing(self):
        if self.booking_status == 'cancel':
            raise UserError('This booking has been cancelled.')
        if self.booking_status != 'confirm':
            raise UserError('Booking status must be confirm')
        if self.hall_id.hall_status != 'available':
            raise UserError('Hall is not ready for checkin')
        if self.ongoing_date > fields.Datetime.now():
            remain_time = self.ongoing_date - fields.Datetime.now()
            remain_hours = remain_time.days * 24 + remain_time.seconds / 3600
            default_minimum_time_hall = (request.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_hall)
            if remain_time > timedelta(hours=default_minimum_time_hall):
                raise UserError(f"Early ongoing is not allowed before {default_minimum_time_hall} hours.")
            early_checkin_charge = remain_hours * self.hall_id.hall_price
            self.env['hotel.hall.extra.charges'].sudo().create({'applied_on':self.id, 'name': 'Early-Ongoing Charge', 'description': f'you start {self.ongoing_date - fields.Datetime.now()} time before.', 'price': early_checkin_charge})
            self.hall_id.hall_status = 'booked'
            self.write({'booking_status': 'ongoing', 'ongoing_datetime': fields.Datetime.now()})

    def action_late_completed(self):
        if self.complete_date + timedelta(minutes=15) <= fields.datetime.now():
            late_time = fields.Datetime.now() - self.complete_date
            late_hours = late_time.days * 24 + late_time.seconds / 3600
            late_complete_charge = late_hours * self.hall_id.hall_price
            if self.env['hotel.hall.extra.charges'].sudo().search([('applied_on', '=', self.id), ('name', '=', 'Late-Completed Charge')]):
                self.env['hotel.hall.extra.charges'].sudo().search([('applied_on', '=', self.id), ('name', '=', 'Late-Completed Charge')]).write({'price': late_complete_charge, 'description': f'you completed {fields.Datetime.now() - self.complete_date} time after.'})
            else:
                self.env['hotel.hall.extra.charges'].sudo().create({'applied_on':self.id, 'name': 'Late-Completed Charge', 'description': f'you completed {fields.Datetime.now() - self.complete_date} time after.', 'price': late_complete_charge})
            return self.action_completed()
        else:
            return self.action_completed()
    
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
            payment = self.env['hall.payment.details'].search([('razorpay_payment_id', '=', payment_id)])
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
                cancelation_percentage = (self.env['default.prices'].sudo().search([], limit=1).default_cancelation_charge / 100)
                cancelation_charge = rec.booking_price * cancelation_percentage
                rec.booking_status = 'cancel'
                rec.cancelation_charge = cancelation_charge
                self.env['hotel.hall.extra.charges'].create({'applied_on':rec.id, 'name': 'Cancellation Charge', 'description': 'This is an cancellation charge', 'price': cancelation_charge})

                sale_journal = self.env['account.journal'].sudo().search([
                                    ('type', '=', 'sale'),
                                    ('company_id', '=', rec.company_id.id)
                                ], limit=1)
                
                journal_id = self.env['account.journal'].sudo().search([('type', '=', rec.journal), ('company_id', '=', rec.company_id.id)], limit=1)

                hall_income_account = self.env['account.account'].sudo().search([
                    ('name', '=', f'{rec.company_id.name} Hall Income'),
                ], limit=1)
                if not hall_income_account:
                    hall_income_account = rec.create_hall_income_account()
                company = rec.company_id
                currency = company.currency_id
                currency.ensure_one()

                refund_amount = rec.deposit - cancelation_charge
                invoice = rec.move_ids.filtered(lambda m: m.move_type == 'out_invoice')[:1]

                credit_note_line_vals = (0, 0, {
                    'name': "Cancellation Refund",
                    'quantity': 1,
                    'price_unit': refund_amount,
                    'product_id': False,
                    'account_id': hall_income_account.id,
                    'company_id': rec.company_id.id,
                    'currency_id':currency.id,
                })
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
                    'company_id': rec.company_id.id,
                    'currency_id':currency.id,
                })
                payment_register_credit.action_create_payments()

                if rec.journal == 'bank':
                    payment_details = self.env['hall.payment.details'].search([
                        ('booking_id', '=', rec.id)
                    ], limit=1)
                    if payment_details and payment_details.razorpay_order_id and payment_details.razorpay_payment_id:
                        rec.create_razorpay_refund({
                            'razorpay_order_id': payment_details.razorpay_order_id,
                            'razorpay_payment_id': payment_details.razorpay_payment_id,
                            'amount': refund_amount,
                        })
                
                report = self.env.ref('hotel.action_report_hotel_hall_booking_invoice')
                data_record = base64.b64encode(
                self.env['ir.actions.report'].sudo()._render_qweb_pdf(
                    report, [rec.id], data=None)[0])
                
                report_name = f"Hall_Cancelation_Invoice_{rec.booking_id}.pdf"
                body = f"Dear {rec.customer_id.name},<br> We regret to inform you that your booking for hall {rec.hall_id.hall_no} has been cancelled by you. Please find the invoice attached to this email for your reference."
                mail_values = {
                    'subject': 'Invoice Report',
                    'body_html': body,
                    'email_from': 'pateltirth2833@gmail.com',
                    'email_to': rec.customer_id.email,
                    'attachment_ids': [(0, 0, {
                        'name': report_name,
                        'type': 'binary',
                        'datas': data_record,
                        'res_model': 'hotel.hall.booking',
                        'res_id': rec.id,
                        'mimetype': 'application/pdf'
                    })]
                }
                self.env['mail.mail'].sudo().create(mail_values).send()

                return True
            elif rec.booking_status in ['checkin', 'checkout']:
                raise UserError('Cannot cancel booking after check in')
            
            else:
                raise UserError('The booking has already been canceled.')

    @api.depends('company_id', 'ongoing_date', 'booking_status')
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
                rec.booking_id = f'{initial}/{rec.ongoing_date.year}/{rec.ongoing_date.month}/{rec.ongoing_date.day}/H{book_id}'

    def send_email_reminder(self, subject, body):
        mail_values = {
            'subject': subject,
            'body_html': body,
            'email_from': 'pateltirth2833@gmail.com',
            'email_to': self.customer_id.email,
        }
        self.env['mail.mail'].sudo().create(mail_values).send()

    def action_cron_reminder_for_ongoing(self):
        current_time = fields.Datetime.now()
        
        ongoing_reminder_time = current_time + timedelta(hours=2)
        ongoing_bookings = self.env['hotel.hall.booking'].search([
            ('ongoing_date', '<=', ongoing_reminder_time),
            ('ongoing_date', '>', current_time),
            ('booking_status', '=', 'confirm')
        ])
        for booking in ongoing_bookings:
            if not booking.ongoing_reminder and booking.customer_id.email:
                subject = "Upcoming Event Reminder"
                body = f"Hello {booking.customer_id.name},<br>Your Event Reminder at our hotel is in 2 hour. We look forward to welcoming you!"
                booking.ongoing_reminder = True
                booking.send_email_reminder(subject, body)
    
    def create_hall_income_account(self):
        hall_income_account = self.env['account.account'].sudo().create({
            'name': f'{self.company_id.name} Hall Income',
            'code': f'{self.company_id.id}.HALL.INCOME',
            'account_type': 'income',
            'company_ids': [self.company_id.id],
        })
        return hall_income_account
        
    def create_customer_invoice(self, payment_for):
        sale_journal = self.env['account.journal'].sudo().search([
            ('type', '=', 'sale'),
            ('company_id', '=', self.company_id.id)
        ], limit=1)
        
        journal_id = self.env['account.journal'].sudo().search([('type', '=', self.journal), ('company_id', '=', self.company_id.id)],limit=1)

        hall_income_account = self.env['account.account'].sudo().search([
            ('name', '=', f'{self.company_id.name} Hall Income'),
        ], limit=1)
        if not hall_income_account:
            hall_income_account = self.create_hall_income_account()

        # If payment is for deposit
        if payment_for == 'deposit':
            invoice_line_val1 = (0, 0, {
                'name': "Hall Booking Deposit Payment",
                'quantity': 1,
                'price_unit': self.deposit,
                'product_id': False,
                'account_id': hall_income_account.id,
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
                    'name': "Hall Booking Final Payment",
                    'quantity': 1,
                    'price_unit': self.total_price - self.amount_paid,
                    'product_id': False,
                    'account_id': hall_income_account.id,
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


class HotelHallExtraCharges(models.Model):
    _name = 'hotel.hall.extra.charges'
    _description = 'Hotel Hall Extra Charges'
    
    applied_on = fields.Many2one('hotel.hall.booking', string='Applied On', ondelete='cascade')
    name = fields.Char(string='Charge Name', required=True)
    description = fields.Text(string='Description')
    price = fields.Float(string='Price')


class HallPaymentDetails(models.Model):
    _name = 'hall.payment.details'
    _description = 'Payment Details'

    razorpay_order_id = fields.Char('Razorpay Order ID')
    razorpay_payment_id = fields.Char('Razorpay Payment ID')
    amount = fields.Float('Amount Paid')
    payment_date = fields.Datetime('Payment Date', default=fields.Datetime.now)
    booking_id = fields.Many2one('hotel.hall.booking', string='Booking Reference', ondelete='cascade')