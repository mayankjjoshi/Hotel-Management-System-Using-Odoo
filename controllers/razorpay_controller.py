from odoo import http, fields # type: ignore
from odoo.http import request # type: ignore
from odoo.exceptions import UserError # type: ignore
import json
from datetime import timedelta
import base64


class RazorpayController(http.Controller):
    def create_room_income_account(self, booking_data):
        room_income_account = request.env['account.account'].sudo().create({
            'name': f'{booking_data.company_id.name} Room Income',
            'code': f'{booking_data.company_id.id}.ROOM.INCOME',
            'account_type': 'income',
            'company_ids': [booking_data.company_id.id],
        })
        return room_income_account
    
    def create_hall_income_account(self, booking_data):
        hall_income_account = request.env['account.account'].sudo().create({
            'name': f'{booking_data.company_id.name} Hall Income',
            'code': f'{booking_data.company_id.id}.HALL.INCOME',
            'account_type': 'income',
            'company_ids': [booking_data.company_id.id],
        })
        return hall_income_account
    
    @http.route('/razorpay/payment', type='http', auth='public', website=True)
    def razorpay_payment(self, **kwargs):
        booking_data = request.session.get('booking_data')
        amount_to_paid = booking_data.get('amount_to_paid')
        booking_id = booking_data.get('booking_id')
        place = booking_data.get('place')
        
        # Access the booking model and data
        booking_model = request.env['hotel.room.booking'].sudo()
        order_data = booking_model._process_razorpay_payment(amount_to_paid)

        razorpay_key = request.env['ir.config_parameter'].sudo().get_param('razorpay.api.key')
        
        if place == 'room':
            booking_data = booking_model.browse(booking_id)
        elif place == 'hall':
            booking_data = request.env['hotel.hall.booking'].sudo().browse(booking_id)
        elif place == 'room-website' or place == 'hall-website':
            # For website bookings, we don't have a booking record yet, just return template with place
            return request.render('hotel.razorpay_payment_template', {
                'order_id': order_data.get('razorpay_order_id'),
                'amount': int(amount_to_paid * 100),
                'currency': 'INR',
                'key_id': razorpay_key,
                'name': "Hotel Booking",
                'description': "Payment for booking",
                'booking_id': 0,
                'action': 0,
                'place': place,
                'prefill': {
                    'name': request.env.user.partner_id.name or '',
                    'email': request.env.user.partner_id.email or '',
                    'contact': request.env.user.partner_id.phone or ''
                }
            })
        else:
            raise UserError("Issue in selecting the place.")
        
        # Create the Razorpay order for non-website bookings
        values = {
            'order_id': order_data.get('razorpay_order_id'),
            'amount': int(amount_to_paid * 100),
            'currency': 'INR',
            'key_id': razorpay_key,
            'name': booking_data.company_id.name,
            'description': "Payment for booking",
            'booking_id': booking_id,
            'place': place,
            'prefill': {
                'name': booking_data.customer_id.name,
                'email': booking_data.customer_id.email,
                'contact': booking_data.customer_id.phone
            }
        }
        return request.render('hotel.razorpay_payment_template', values)

    @http.route('/payment/razorpay/confirm', type='json', auth="public", methods=['POST'], csrf=False)
    def razorpay_confirm(self, **kwargs):
        try:
            data = json.loads(request.httprequest.data)
            payment_id = data.get("payment_id")
            order_id = data.get("order_id")
            amount = float(data.get("amount")) / 100
            place = data.get("place")
            if place != 'room-website' and place != 'hall-website':
                booking_id = int(data.get("booking_id"))

            if place == 'room-website':
                booking_information = data.get("booking_data")
                customer_id = int(data.get("customer_id"))

                # Calculate booking price based on room price and hours
                room_id = request.env['hotel.rooms'].sudo().search([('id', '=', booking_information.get('room_id'))])
                checkin_date = fields.Datetime.from_string(booking_information.get('checkin_date').replace('T', ' ')) - timedelta(hours=5, minutes=30)
                checkout_date = fields.Datetime.from_string(booking_information.get('checkout_date').replace('T', ' ')) - timedelta(hours=5, minutes=30)
                hours = (checkout_date - checkin_date).total_seconds() / 3600
                booking_price = (room_id.room_price * hours) + sum(room_id.room_facilities.mapped('price'))
                booking_id = request.env['hotel.room.booking'].sudo().create({
                    'company_id': int(booking_information.get('company_id')),
                    'room_id': int(booking_information.get('room_id')),
                    'customer_id': int(customer_id),
                    'hours': float(hours),
                    'check_in_date': checkin_date,
                    'check_out_date': checkout_date,
                    'required_deposit': float(booking_information.get('required_deposit')),
                    'deposit': float(booking_information.get('deposit')),
                    'num_of_persons': int(booking_information.get('num_of_persons')),
                    'journal': 'bank',
                    'booking_status': 'confirm',
                    'confirm_datetime': fields.Datetime.now(),
                    'amount_paid': float(amount),
                })
                booking_id.create_customer_invoice('deposit')

                # Create payment record
                payment_record = request.env['room.payment.details'].sudo().create({
                    'razorpay_order_id': order_id,
                    'razorpay_payment_id': payment_id,
                    'amount': amount,
                    'booking_id': booking_id.id
                })

                # Send confirmation email
                report = request.env.ref('hotel.action_report_hotel_room_booking_invoice')   
                data_record = base64.b64encode(
                request.env['ir.actions.report'].sudo()._render_qweb_pdf(
                    report, [booking_id.id], data=None)[0])

                report_name = f"Room_booking_Invoice_{booking_id.booking_id}.pdf"
                body = f"""
                        Dear {booking_id.customer_id.name},<br/>
                        We are pleased to confirm your booking for room {booking_id.room_id.room_no} at {booking_id.company_id.name}. Attached to this email, you will find your invoice for the reservation.<br/>
                        We are excited to welcome you to our hotel and look forward to providing you with an exceptional stay. Should you need any assistance or have any special requests, please do not hesitate to reach out.<br/>
                        Warm regards,<br/>
                        The {booking_id.company_id.name} Team
                    """
                mail_values = {
                    'subject': f'Confirmation of Your Booking at {booking_id.company_id.name}',
                    'body_html': body,
                    'email_from': 'pateltirth2833@gmail.com',
                    'email_to': booking_id.customer_id.email,
                    'attachment_ids': [(0, 0, {
                        'name': report_name,
                        'type': 'binary',
                        'datas': data_record,
                        'res_model': 'hotel.room.booking',
                        'res_id': booking_id.id,
                        'mimetype': 'application/pdf'
                    })]
                }
                request.session.pop('booking_data', None)
                request.env['mail.mail'].sudo().create(mail_values).send()
                url = '/current/bookings'

                return {
                    "success": True,
                    "message": f"Your payment has been successfully processed! Your booking for Room No. {booking_id.room_id.room_no} at {booking_id.company_id.name} has been confirmed. You can view more details in your bookings.",
                    "url": url
                }

            elif place == 'hall-website':
                booking_information = data.get("booking_data")
                customer_id = int(data.get("customer_id"))

                # Calculate booking price based on room price and hours
                hall_id = request.env['hotel.halls'].sudo().search([('id', '=', booking_information.get('hall_id'))])
                ongoing_date = fields.Datetime.from_string(booking_information.get('ongoing_date').replace('T', ' ')) - timedelta(hours=5, minutes=30)
                complete_date = fields.Datetime.from_string(booking_information.get('complete_date').replace('T', ' ')) - timedelta(hours=5, minutes=30)
                hours = (complete_date - ongoing_date).total_seconds() / 3600
                booking_price = hall_id.hall_price * hours
                booking_id = request.env['hotel.hall.booking'].sudo().create({
                    'company_id': int(booking_information.get('company_id')),
                    'hall_id': int(booking_information.get('hall_id')),
                    'customer_id': int(customer_id),
                    'hours': float(hours),
                    'ongoing_date': ongoing_date,
                    'complete_date': complete_date,
                    'required_deposit': float(booking_information.get('required_deposit')),
                    'deposit': float(booking_information.get('deposit')),
                    'num_of_persons': int(booking_information.get('num_of_persons')),
                    'journal': 'bank',
                    'booking_status': 'confirm',
                    'confirm_datetime': fields.Datetime.now(),
                    'amount_paid': float(amount),
                })

                # Create payment record
                payment_record = request.env['hall.payment.details'].sudo().create({
                    'razorpay_order_id': order_id,
                    'razorpay_payment_id': payment_id,
                    'amount': amount,
                    'booking_id': booking_id.id
                })

                booking_id.create_customer_invoice('deposit')

                # Send confirmation email
                report = request.env.ref('hotel.action_report_hotel_hall_booking_invoice')   
                data_record = base64.b64encode(
                request.env['ir.actions.report'].sudo()._render_qweb_pdf(
                    report, [booking_id.id], data=None)[0])

                report_name = f"Hall_booking_Invoice_{booking_id.booking_id}.pdf"
                body = f"""
                        Dear {booking_id.customer_id.name},<br/>
                        We are pleased to confirm your booking for hall {booking_id.hall_id.hall_no} at {booking_id.company_id.name}. Attached to this email, you will find your invoice for the reservation.<br/>
                        We are excited to welcome you to our hotel and look forward to providing you with an exceptional stay. Should you need any assistance or have any special requests, please do not hesitate to reach out.<br/>
                        Warm regards,<br/>
                        The {booking_id.company_id.name} Team
                    """
                mail_values = {
                    'subject': f'Confirmation of Your Booking at {booking_id.company_id.name}',
                    'body_html': body,
                    'email_from': 'pateltirth2833@gmail.com',
                    'email_to': booking_id.customer_id.email,
                    'attachment_ids': [(0, 0, {
                        'name': report_name,
                        'type': 'binary',
                        'datas': data_record,
                        'res_model': 'hotel.hall.booking',
                        'res_id': booking_id.id,
                        'mimetype': 'application/pdf'
                    })]
                }
                request.session.pop('booking_data', None)
                request.env['mail.mail'].sudo().create(mail_values).send()
                url = '/current/bookings'

                return {
                    "success": True,
                    "message": f"Your payment has been successfully processed! Your booking for Hall No. {booking_id.hall_id.hall_no} at {booking_id.company_id.name} has been confirmed. You can view more details in your bookings.",
                    "url": url
                }

            elif place == 'room':
                payment_record = request.env['room.payment.details'].sudo().create({
                    'razorpay_order_id': order_id,
                    'razorpay_payment_id': payment_id,
                    'amount': amount,
                    'booking_id': booking_id
                })

                booking_data = request.env['hotel.room.booking'].sudo().browse(booking_id)
                if booking_data:
                    if booking_data.booking_status == 'draft':
                        booking_data.booking_status = 'confirm'
                        booking_data.confirm_datetime = fields.Datetime.now()
                        booking_data.amount_paid += amount
                        booking_data.create_customer_invoice('deposit')

                        report = request.env.ref('hotel.action_report_hotel_room_booking_invoice')   
                        data_record = base64.b64encode(
                        request.env['ir.actions.report'].sudo()._render_qweb_pdf(
                            report, [booking_data.id], data=None)[0])

                        report_name = f"Room_booking_Invoice_{booking_data.booking_id}.pdf"
                        body = f"""
                                Dear {booking_data.customer_id.name},<br/>
                                We are pleased to confirm your booking for room {booking_data.room_id.room_no} at {booking_data.company_id.name}. Attached to this email, you will find your invoice for the reservation.<br/>
                                We are excited to welcome you to our hotel and look forward to providing you with an exceptional stay. Should you need any assistance or have any special requests, please do not hesitate to reach out.<br/>
                                Warm regards,<br/>
                                The {booking_data.company_id.name} Team
                            """
                        mail_values = {
                            'subject': f'Confirmation of Your Booking at {booking_data.company_id.name}',
                            'body_html': body,
                            'email_from': 'pateltirth2833@gmail.com',
                            'email_to': booking_data.customer_id.email,
                            'attachment_ids': [(0, 0, {
                                'name': report_name,
                                'type': 'binary',
                                'datas': data_record,
                                'res_model': 'hotel.room.booking',
                                'res_id': booking_data.id,
                                'mimetype': 'application/pdf'
                            })]
                        }
                        request.session.pop('booking_data', None)
                        request.env['mail.mail'].sudo().create(mail_values).send()
                    elif booking_data.booking_status == 'checkin':
                        booking_data.booking_status = 'checkout'
                        booking_data.checkout_datetime = fields.Datetime.now()
                        booking_data.create_customer_invoice('full')
                        request.env['house.keeping'].sudo().create({'company_id': booking_data.company_id.id, 'place': 'room', 'room_id' : booking_data.room_id.id, 'housekeeping_deadline': fields.datetime.now() + timedelta(minutes=30), 'housekeeping_status': 'pending'})
                        booking_data.amount_paid += amount
                        booking_data.room_id.room_status = 'housekeeping'
                        report = request.env.ref('hotel.action_report_hotel_room_booking_invoice')
                        data_record = base64.b64encode(
                        request.env['ir.actions.report'].sudo()._render_qweb_pdf(
                            report, [booking_data.id], data=None)[0])
                        
                        report_name = f"Room_booking_Invoice_{booking_data.booking_id}.pdf"
                        # body = f"Dear {booking_data.customer_id.name},<br/>Thank you for choosing our hotel. We hope you had a wonderful stay with us. Please find the invoice attached to this email for your reference."
                        base_url = request.env['ir.config_parameter'].sudo().get_param('web.base.url')
                        review_url = f"{base_url}/hotel/review/{booking_data.id}"

                        body = f"""
                        Dear {booking_data.customer_id.name},<br/>
                        Thank you for choosing our hotel. We hope you had a wonderful stay with us. Please find the invoice attached to this email for your reference.<br/><br/>
                        We would greatly appreciate it if you could take a moment to share your feedback. You can leave a review for your stay by clicking the link below:<br/>
                        <a href="{review_url}">Leave a Review</a>
                        """
                        
                        mail_values = {
                            'subject': 'Invoice Report',
                            'body_html': body,
                            'email_from': 'pateltirth2833@gmail.com',
                            'email_to': booking_data.customer_id.email,
                            'attachment_ids': [(0, 0, {
                                'name': report_name,
                                'type': 'binary',
                                'datas': data_record,
                                'res_model': 'hotel.room.booking',
                                'res_id': booking_data.id,
                                'mimetype': 'application/pdf'
                            })]
                        }
                        request.session.pop('booking_data', None)
                        request.env['mail.mail'].create(mail_values).send()

                base_url = request.env['ir.config_parameter'].sudo().get_param('web.base.url')
                action = request.env['ir.actions.act_window'].sudo().search([('res_model', '=', 'hotel.room.booking'), ('name', '=', 'Room Booking')], limit=1)
                action_id = action.id
                form_view_url = f"{base_url}/odoo/action-{action_id}/{booking_id}"

                return {
                    "success": True,
                    "redirect_url": form_view_url
                }
            elif place == 'hall':
                payment_record = request.env['hall.payment.details'].sudo().create({
                    'razorpay_order_id': order_id,
                    'razorpay_payment_id': payment_id,
                    'amount': amount,
                    'booking_id': booking_id
                })

                booking_data = request.env['hotel.hall.booking'].sudo().browse(booking_id)
                if booking_data:
                    if booking_data.booking_status == 'draft':
                        booking_data.booking_status = 'confirm'
                        booking_data.confirm_datetime = fields.Datetime.now()
                        booking_data.amount_paid += amount
                        booking_data.create_customer_invoice('deposit')
                        report = request.env.ref('hotel.action_report_hotel_hall_booking_invoice')   
                        data_record = base64.b64encode(
                        request.env['ir.actions.report'].sudo()._render_qweb_pdf(
                            report, [booking_data.id], data=None)[0])

                        report_name = f"Hall_booking_Invoice_{booking_data.booking_id}.pdf"
                        body = f"""
                                Dear {booking_data.customer_id.name},<br/>
                                We are pleased to confirm your booking for hall {booking_data.hall_id.hall_no} at {booking_data.company_id.name}. Attached to this email, you will find your invoice for the reservation.<br/>
                                We are excited to welcome you to our hotel and look forward to providing you with an exceptional stay. Should you need any assistance or have any special requests, please do not hesitate to reach out.<br/>
                                Warm regards,<br/>
                                The {booking_data.company_id.name} Team
                            """
                        mail_values = {
                            'subject': f'Confirmation of Your Booking at {booking_data.company_id.name}',
                            'body_html': body,
                            'email_from': 'pateltirth2833@gmail.com',
                            'email_to': booking_data.customer_id.email,
                            'attachment_ids': [(0, 0, {
                                'name': report_name,
                                'type': 'binary',
                                'datas': data_record,
                                'res_model': 'hotel.hall.booking',
                                'res_id': booking_data.id,
                                'mimetype': 'application/pdf'
                            })]
                        }
                        request.session.pop('booking_data', None)
                        request.env['mail.mail'].sudo().create(mail_values).send()
                    elif booking_data.booking_status == 'ongoing':
                        booking_data.booking_status = 'completed'
                        booking_data.completed_datetime = fields.Datetime.now()
                        booking_data.create_customer_invoice('full')
                        request.env['house.keeping'].sudo().create({'company_id': booking_data.company_id.id, 'place': 'hall', 'hall_id' : booking_data.hall_id.id, 'housekeeping_deadline': fields.datetime.now() + timedelta(hours=2), 'housekeeping_status': 'pending'})
                        booking_data.amount_paid += amount
                        booking_data.hall_id.hall_status = 'housekeeping'
                        report = request.env.ref('hotel.action_report_hotel_hall_booking_invoice')
                        data_record = base64.b64encode(
                        request.env['ir.actions.report'].sudo()._render_qweb_pdf(
                            report, [booking_data.id], data=None)[0])
                        
                        report_name = f"hall_booking_Invoice_{booking_data.booking_id}.pdf"
                        base_url = request.env['ir.config_parameter'].sudo().get_param('web.base.url')
                        review_url = f"{base_url}/hotel/review/hall/{booking_data.id}"
                        body = f"""
                            Dear {booking_data.customer_id.name},<br/>
                            Thank you for choosing our hotel. We hope you had a wonderful stay with us. Please find the invoice attached to this email for your reference.<br/>
                            We would greatly appreciate it if you could take a moment to share your feedback. You can leave a review for your stay by clicking the link below:<br/>
                            <a href="{review_url}">Leave a Review</a>
                        """
                        
                        mail_values = {
                            'subject': 'Invoice Report',
                            'body_html': body,
                            'email_from': 'pateltirth2833@gmail.com',
                            'email_to': booking_data.customer_id.email,
                            'attachment_ids': [(0, 0, {
                                'name': report_name,
                                'type': 'binary',
                                'datas': data_record,
                                'res_model': 'hotel.hall.booking',
                                'res_id': booking_data.id,
                                'mimetype': 'application/pdf'
                            })]
                        }
                        request.session.pop('booking_data', None)
                        request.env['mail.mail'].create(mail_values).send()

                base_url = request.env['ir.config_parameter'].sudo().get_param('web.base.url')
                action = request.env['ir.actions.act_window'].sudo().search([('res_model', '=', 'hotel.hall.booking'), ('name', '=', 'Hall Booking')], limit=1)
                action_id = action.id
                form_view_url = f"{base_url}/odoo/action-{action_id}/{booking_id}"

                return {
                    "success": True,
                    "redirect_url": form_view_url
                }
            else:
                return {"success": False, "message": "Booking not found."}
        except Exception as e:
            return {"success": False, "message": str(e)}
    
    @http.route('/razorpay/payment-website', type='http', auth='user', website=True)
    def razorpay_payment_website(self, **kwargs):

        booking_data = request.session.get('booking_data')
        amount_to_paid = booking_data.get('amount', 0)
        place = booking_data.get('place', '')
        booking_model = request.env['hotel.room.booking'].sudo()
        company_name = request.env.user.company_id.name
        order_data = booking_model._process_razorpay_payment(amount_to_paid)
        customer_id = request.env.user.partner_id
        razorpay_key = request.env['ir.config_parameter'].sudo().get_param('razorpay.api.key')

        values = {
            'order_id': order_data.get('razorpay_order_id'),
            'amount': int(amount_to_paid * 100),
            'currency': 'INR',
            'key_id': razorpay_key,
            'name': company_name,
            'description': "Payment for booking",
            'place': place,
            'customer_id': customer_id.id,
            'prefill': {
                'name': customer_id.name,
                'email': customer_id.email,
                'contact': customer_id.phone
            }
        }
        return request.render('hotel.razorpay_payment_template', values)