from odoo import http, fields # type: ignore
from odoo.http import request # type: ignore
import json
from datetime import timedelta


class HomeController(http.Controller):

    @http.route('/', type='http', auth='public', website=True)
    def home(self, **kwargs):
        companies = request.env['res.company'].sudo().search([])
        return request.render('hotel.hotel_selection', {
            'companies': companies,
        })
    
    @http.route('/hotel/<int:company_id>', type='http', auth='public', website=True)
    def hotel_details(self, company_id, **kwargs):
        msg = ''
        available = True
        company = request.env['res.company'].sudo().search([('id', '=', company_id)])
        if not company:
            available = False
            msg = 'There is no company available with this id.'
        return request.render('hotel.hotel_booking_options', {
            'company': company,
            'available': available,
            'msg': msg,
        })

    @http.route('/hotel/<int:company_id>/room_booking', type='http', auth='public', website=True)
    def hotel_room_booking(self, company_id, **kwargs):
        msg = ''
        available = True
        company = request.env['res.company'].sudo().search([('id', '=', company_id)])
        checkin_date = kwargs.get('check_in_date')
        checkout_date = kwargs.get('check_out_date')
        dates = [checkin_date, checkout_date]
        conflicting_rooms = []
        if checkin_date and checkout_date:
            checkin_date = fields.Datetime.from_string(checkin_date.replace('T', ' '))
            checkout_date = fields.Datetime.from_string(checkout_date.replace('T', ' '))
            records = request.env['hotel.room.booking'].sudo().search([
                ('check_out_date', '>=', fields.Datetime.now()), 
                ('booking_status', 'in', ['confirm', 'checkin'])
            ])
            checkin_date -= timedelta(hours=5, minutes=30)
            checkout_date -= timedelta(hours=5, minutes=30)
            for rec in records:
                check_out_date = rec.check_out_date + timedelta(minutes=30)
                is_conflicting = (
                            (rec.check_in_date <= checkin_date <= check_out_date) or
                            (rec.check_in_date <= checkout_date <= check_out_date) or
                            (checkin_date <= rec.check_in_date and checkout_date >= check_out_date)
                        )
                if is_conflicting and rec.room_id.id not in conflicting_rooms:
                    conflicting_rooms.append(rec.room_id.id)
        if not company:
            available = False
            msg = 'There is no company available with this id.'
        available_rooms = request.env['hotel.rooms'].sudo().search([
            ('company_id', '=', company_id),
            ('id', 'not in', conflicting_rooms),
        ])
        return request.render('hotel.hotel_room_booking_website_list', {
            'company': company,
            'available_rooms': available_rooms,
            'available': available,
            'msg': msg,
            'dates': dates,
        })
    
    @http.route('/hotel/<int:company_id>/hall_booking', type='http', auth='public', website=True)
    def hotel_hall_booking(self, company_id, **kwargs):
        msg = ''
        available = True
        company = request.env['res.company'].sudo().search([('id', '=', company_id)])
        ongoing_date = kwargs.get('ongoing_date')
        complete_date = kwargs.get('complete_date')
        dates = [ongoing_date, complete_date]
        conflicting_halls = []
        if ongoing_date and complete_date:
            ongoing_date = fields.Datetime.from_string(ongoing_date.replace('T', ' '))
            complete_date = fields.Datetime.from_string(complete_date.replace('T', ' '))
            records = request.env['hotel.hall.booking'].sudo().search([
                ('complete_date', '>=', fields.Datetime.now()), 
                ('booking_status', 'in', ['confirm', 'ongoing'])
            ])
            ongoing_date -= timedelta(hours=5, minutes=30)
            complete_date -= timedelta(hours=5, minutes=30)
            for rec in records:
                completed_date = rec.complete_date + timedelta(minutes=30)
                is_conflicting = (
                            (rec.ongoing_date <= ongoing_date <= completed_date) or
                            (rec.ongoing_date <= complete_date <= completed_date) or
                            (ongoing_date <= rec.ongoing_date and complete_date >= completed_date)
                        )
                if is_conflicting and rec.hall_id.id not in conflicting_halls:
                    conflicting_halls.append(rec.hall_id.id)
        if not company:
            available = False
            msg = 'There is no company available with this id.'
        available_halls = request.env['hotel.halls'].sudo().search([
            ('company_id', '=', company_id),
            ('id', 'not in', conflicting_halls),
        ])
        return request.render('hotel.hotel_hall_booking', {
            'company': company,
            'available_halls': available_halls,
            'available': available,
            'msg': msg,
            'dates': dates,
        })
    
    @http.route('/hotel/<int:room_id>/room_booking_list', type='http', auth="user", website=True)
    def room_booking_form(self, room_id, **kw):
        room = request.env['hotel.rooms'].sudo().search([('id', '=', room_id)])
        available = True
        msg = ''
        if not room:
            available = False
            msg = 'There is no room available with this id.'
        else:
            customer_company_id = request.env.user.partner_id.company_id.id
            if customer_company_id and customer_company_id != room.company_id.id:
                available = False
                msg = 'You cannot make a booking with this account for this company. Please use your personal account to proceed.'
        values = {
            'room': room,
            'available': available,
            'msg': msg
        }
        return request.render("hotel.hotel_room_booking_website_form", values)

    @http.route('/hotel/<int:hall_id>/hall_booking_form', type='http', auth="user", website=True)
    def hall_booking_form(self, hall_id, **kw):
        hall = request.env['hotel.halls'].sudo().search([('id', '=', hall_id)])
        available = True
        msg = ''
        if not hall:
            available = False
            msg = 'There is no hall available with this id.'
        else:
            customer_company_id = request.env.user.partner_id.company_id.id
            if customer_company_id and customer_company_id != hall.company_id.id:
                available = False
                msg = 'You cannot make a booking with this account for this company. Please use your personal account to proceed.'
        
        values = {
            'hall': hall,
            'available': available,
            'msg': msg
        }
        return request.render("hotel.hotel_hall_booking_website_form", values)

    @http.route('/payment/website', type='json', auth="public", methods=['POST'], csrf=True)
    def action_confirm_room_booking(self, **post):
        try: 
            data = json.loads(request.httprequest.data)
            room_data = request.env['hotel.rooms'].sudo().search(
                [('id', '=', data['room_id'])]
            )
            room_capacity = room_data.room_capacity
            checkin_date = fields.Datetime.from_string(data['checkin_date'].replace('T', ' ')) - timedelta(hours=5, minutes=30)
            checkout_date = fields.Datetime.from_string(data['checkout_date'].replace('T', ' ')) - timedelta(hours=5, minutes=30)
            hours = (checkout_date - checkin_date).total_seconds() / 3600
            required_deposit_percentage = (request.env['default.prices'].sudo().search([], limit=1).default_required_deposit / 100)
            required_deposit = ((room_data.room_price * hours) + sum(room_data.room_facilities.mapped('price'))) * required_deposit_percentage
            
            error_message = ''
            default_minimum_time_room = (request.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_room)
            if hours < default_minimum_time_room:
                error_message = f'Minimum Required Booking Duration is {default_minimum_time_room} hours. Your Requirement: {round(hours, 2)} hours'
            if float(data['deposit']) < required_deposit:
                required_deposit = (request.env['default.prices'].sudo().search([], limit=1).default_required_deposit)
                error_message = f'Deposit must be at least {required_deposit}% of total price'
            if int(data['num_of_persons']) > room_capacity or int(data['num_of_persons']) <= 0:
                error_message = f"Room Capacity: {room_capacity}. Your Requirement: {data['num_of_persons']}"
            if float(data['deposit']) > float(data['total_price']):
                error_message = 'Deposit must be less than or equal to total price'
            
            records = request.env['hotel.room.booking'].sudo().search([
                ('check_out_date', '>=', fields.Datetime.now()), 
                ('booking_status', 'in', ['confirm', 'checkin'])
            ])
            for rec in records:
                if rec.company_id.id == int(data['company_id']) and rec.room_id.id == int(data['room_id']):
                    if rec.booking_status == 'checkout':
                        check_out_date = rec.check_out_date + timedelta(minutes=30)
                    else:
                        check_out_date = rec.check_out_date
                    is_conflicting = (
                        (rec.check_in_date <= checkin_date <= check_out_date) or
                        (rec.check_in_date <= checkout_date <= check_out_date) or
                        (checkin_date <= rec.check_in_date and checkout_date >= check_out_date)
                    )
                    if is_conflicting:
                        error_message = 'We regret to inform you that this room is already booked for the requested date and time.'
            if error_message:
                return {"success": False, "message": error_message}
            else:
                booking_data = {'amount': float(data['deposit']),'place': 'room-website'}
                request.session['booking_data'] = booking_data
                return {"success": True, 
                        "url": f"/razorpay/payment-website",
                        "booking_data": data}
        except Exception as e:
            return {"success": False, "message": str(e)}

    @http.route('/payment/hall/website', type='json', auth="public", methods=['POST'], csrf=True)
    def action_confirm_hall_booking(self, **post):
        try:
            data = json.loads(request.httprequest.data)
            hall_data = request.env['hotel.halls'].sudo().search(
                [('id', '=', data['hall_id'])]
            )
            hall_capacity = hall_data.hall_capacity
            ongoing_date = fields.Datetime.from_string(data['ongoing_date'].replace('T', ' ')) - timedelta(hours=5, minutes=30)
            complete_date = fields.Datetime.from_string(data['complete_date'].replace('T', ' ')) - timedelta(hours=5, minutes=30)
            hours = (complete_date - ongoing_date).total_seconds() / 3600
            required_deposit_percentage = (request.env['default.prices'].sudo().search([], limit=1).default_required_deposit / 100)
            required_deposit = (hall_data.hall_price * hours) * required_deposit_percentage
            
            error_message = ''
            default_minimum_time_hall = (request.env['default.prices'].sudo().search([], limit=1).minimum_booking_hours_hall)
            if hours < default_minimum_time_hall:
                error_message = f'Minimum Required Booking Duration is {default_minimum_time_hall} hours. Your Requirement: {round(hours, 2)} hours'
            if float(data['deposit']) < required_deposit:
                required_deposit = (request.env['default.prices'].sudo().search([], limit=1).default_required_deposit)
                error_message = f'Deposit must be at least {required_deposit}% of total price'
            if int(data['num_of_persons']) > hall_capacity or int(data['num_of_persons']) <= 0:
                error_message = f"Hall Capacity: {hall_capacity}. Your Requirement: {data['num_of_persons']}"
            if float(data['deposit']) > float(data['total_price']):
                error_message = 'Deposit must be less than or equal to total price'
            
            records = request.env['hotel.hall.booking'].sudo().search([
                ('complete_date', '>=', fields.Datetime.now()), 
                ('booking_status', 'in', ['confirm', 'ongoing'])
            ])
            for rec in records:
                if rec.company_id.id == int(data['company_id']) and rec.hall_id.id == int(data['hall_id']):
                    is_conflicting = (
                        (rec.ongoing_date <= ongoing_date <= rec.complete_date) or
                        (rec.ongoing_date <= complete_date <= rec.complete_date) or
                        (ongoing_date <= rec.ongoing_date and complete_date >= rec.complete_date)
                    )
                    if is_conflicting:
                        error_message = 'We regret to inform you that this hall is already booked for the requested date and time.'
            if error_message:
                return {"success": False, "message": error_message}
            else:
                booking_data = {'amount': float(data['deposit']),'place': 'hall-website'}
                request.session['booking_data'] = booking_data
                return {"success": True, 
                        "url": f"/razorpay/payment-website",
                        "booking_data": data}
        except Exception as e:
            return {"success": False, "message": str(e)}


class WebsiteBookingPortal(http.Controller):

    @http.route('/my/bookings', type='http', auth='user', website=True)
    def my_bookings(self, **kwargs):
        current_partner = request.env.user.partner_id
        room_bookings = request.env['hotel.room.booking'].sudo().search([
            ('customer_id', '=', current_partner.id),
            ('booking_status', 'in', ['checkout', 'cancel'])
        ])
        hall_bookings = request.env['hotel.hall.booking'].sudo().search([
            ('customer_id', '=', current_partner.id),
            ('booking_status', 'in', ['completed', 'cancel'])
        ])
        return request.render('hotel.my_bookings_template', {
            'room_bookings': room_bookings,
            'hall_bookings': hall_bookings,
        })
    
    @http.route('/current/bookings', type='http', auth='user', website=True)
    def current_bookings(self, **kwargs):
        current_partner = request.env.user.partner_id
        room_bookings = request.env['hotel.room.booking'].sudo().search([
            ('customer_id', '=', current_partner.id),
            ('booking_status', 'in', ['confirm', 'checkin'])
        ])
        hall_bookings = request.env['hotel.hall.booking'].sudo().search([
            ('customer_id', '=', current_partner.id),
            ('booking_status', 'in', ['confirm', 'ongoing'])
        ])
        return request.render('hotel.current_bookings_template', {
            'room_bookings': room_bookings,
            'hall_bookings': hall_bookings,
        })
    
    @http.route('/hotel/<int:booking_id>/room-invoice', type='http', auth='user', website=True)
    def room_bookings_invoice(self, booking_id, **kwargs):
        booking = request.env['hotel.room.booking'].sudo().search([('id', '=', booking_id)])
        if booking.customer_id != request.env.user.partner_id or not booking:
            return request.render('hotel.hotel_room_booking_report_template', {
                'error_msg': "You are not authorized to access this invoice",
            })
        
        if kwargs.get('download'):
            report = request.env['ir.actions.report'].sudo()._get_report_from_name('hotel.hotel_room_booking_report_template')
            pdf_content, _ = report._render_qweb_pdf(
                report_ref = report,
                data={'ids': booking.id}
            )
            pdfhttpheaders = [
                ('Content-Type', 'application/pdf'),
                ('Content-Length', len(pdf_content)),
                ('Content-Disposition', f'attachment; filename=Room_booking_Invoice_{booking.booking_id}.pdf;')
            ]
            return request.make_response(pdf_content, headers=pdfhttpheaders)
                    
        return request.render('hotel.hotel_room_booking_report_template', {
            'docs': booking,
        })

    @http.route('/hotel/<int:booking_id>/room-payment-slip', type='http', auth='user', website=True)
    def room_bookings_payment_slip(self, booking_id, **kwargs):
        booking = request.env['hotel.room.booking'].sudo().search([('id', '=', booking_id)])
        if booking.customer_id != request.env.user.partner_id or not booking:
            return request.render('hotel.hotel_room_booking_report_template', {
                'error_msg': "You are not authorized to access this invoice",
            })
        report = request.env['ir.actions.report'].sudo()._get_report_from_name('hotel.payment_report_template')
        pdf_content, _ = report._render_qweb_pdf(
            report_ref = report,
            data={'ids': booking.id}
        )
        pdfhttpheaders = [
            ('Content-Type', 'application/pdf'),
            ('Content-Length', len(pdf_content)),
            ('Content-Disposition', f'attachment; filename=Payment_slip_{booking.booking_id}.pdf;')
        ]
        return request.make_response(pdf_content, headers=pdfhttpheaders)
                    
    @http.route('/hotel/<int:booking_id>/hall-invoice', type='http', auth='user', website=True)
    def hall_bookings_invoice(self, booking_id, **kwargs):
        booking = request.env['hotel.hall.booking'].sudo().search([('id', '=', booking_id)])
        if booking.customer_id != request.env.user.partner_id or not booking:
            return request.render('hotel.hotel_hall_booking_report_template', {
                'error_msg': "You are not authorized to access this invoice",
            })
            
        if kwargs.get('download'):
            report = request.env['ir.actions.report'].sudo()._get_report_from_name('hotel.hotel_hall_booking_report_template')
            pdf_content, _ = report._render_qweb_pdf(
                report_ref = report,
                data={'ids': booking.id}
            )
            pdfhttpheaders = [
                ('Content-Type', 'application/pdf'),
                ('Content-Length', len(pdf_content)),
                ('Content-Disposition', f'attachment; filename=Hall_booking_Invoice_{booking.booking_id}.pdf;')
            ]
            return request.make_response(pdf_content, headers=pdfhttpheaders)
        return request.render('hotel.hotel_hall_booking_report_template', {
            'docs': booking,
        })
    
    @http.route('/hotel/<int:booking_id>/hall-payment-slip', type='http', auth='user', website=True)
    def hall_bookings_payment_slip(self, booking_id, **kwargs):
        booking = request.env['hotel.hall.booking'].sudo().search([('id', '=', booking_id)])
        if booking.customer_id != request.env.user.partner_id or not booking:
            return request.render('hotel.hotel_hall_booking_report_template', {
                'error_msg': "You are not authorized to access this invoice",
            })
        report = request.env['ir.actions.report'].sudo()._get_report_from_name('hotel.payment_report_template_hall')
        pdf_content, _ = report._render_qweb_pdf(
            report_ref = report,
            data={'ids': booking.id}
        )
        pdfhttpheaders = [
            ('Content-Type', 'application/pdf'),
            ('Content-Length', len(pdf_content)),
            ('Content-Disposition', f'attachment; filename=Payment_slip_{booking.booking_id}.pdf;')
        ]
        return request.make_response(pdf_content, headers=pdfhttpheaders)
    
    @http.route('/hotel/booking/cancel', type='json', auth='user', website=True, methods=['POST'])
    def booking_cancel(self, **kwargs):
        try:
            data = json.loads(request.httprequest.data)
            booking_id = int(data.get('booking_id'))
            place = data.get('place')
            if place == 'room':
                booking = request.env['hotel.room.booking'].sudo().browse(booking_id)
                if booking.booking_status == 'checkin':
                    return {'success': False, 'msg': 'You can not cancel booking after checkin.'}
                if booking.booking_status == 'checkout':
                    return {'success': False, 'msg': 'This booking has been checked out..'}
            elif place == 'hall':
                booking = request.env['hotel.hall.booking'].sudo().browse(booking_id)
                if booking.booking_status == 'ongoing':
                    return {'success': False, 'msg': 'You can not cancel booking after ongoing event.'}
                if booking.booking_status == 'complete':
                    return {'success': False, 'msg': 'This booking has been completed.'}
            else:
                return {'success': False, 'msg': 'An issue occurred while processing your cancellation. Please contact the hotel for assistance.'}
            if booking.booking_status == 'cancel':
                return {'success': False, 'msg': 'The booking has already been canceled.'}
            booking.action_cancel()
            return {'success': True, 'url': '/current/bookings'}
        except Exception as e:
            return {'success': False, 'error': e, 'msg': e}

class BookingController(http.Controller):
    @http.route('/set_booking_id', type='json', auth='user', methods=['POST'])
    def set_booking_id(self):
        data = json.loads(request.httprequest.data)
        booking_id = int(data.get('booking_id'))
        place = data.get('place')
        laundry_charges = []
        transportation_charges = []
        restaurant_charges = []

        if place == 'room':
            booking_data = request.env['hotel.room.booking'].sudo().search_read(
                [('id', '=', booking_id)],
                ['booking_id', 'check_in_date', 'check_out_date', 'total_price', 'amount_paid', 'booking_status', 'company_id', 'room_id', 'customer_id', 'extra_charges', 'journal', 'laundry_id', 'transportation_id', 'restaurant_service_ids']
            )
            if booking_data:
                room_id = booking_data[0].get('room_id')[0]
                room_no, room_capacity = 'N/A', 'N/A'
                if room_id:
                    room = request.env['hotel.rooms'].sudo().browse(room_id)
                    room_no = room.room_no if room else 'N/A'
                    room_capacity = room.room_capacity if room else 'N/A'

                laundry_id = booking_data[0].get('laundry_id')
                transportation_id = booking_data[0].get('transportation_id')
                restaurant_service_ids = booking_data[0].get('restaurant_service_ids')

                if laundry_id:
                    laundry_data = request.env['hotel.laundry'].sudo().search([('room_booking_id', '=', booking_id)])
                    laundry_sum = sum(laundry.total_price for laundry in laundry_data)
                    laundry_charges = [
                        {
                            'name': 'Laundry Charges',
                            'price': laundry_sum
                        }
                    ]

                if transportation_id:
                    transportation_data = request.env['hotel.transportation'].sudo().search([('room_booking_id', '=', booking_id)])
                    transportation_sum = sum(transportation.total_price for transportation in transportation_data)
                    transportation_charges = [
                        {
                            'name': 'Transportation Charges',
                            'price': transportation_sum
                        }
                    ]

                if restaurant_service_ids:
                    restaurant_data = request.env['hotel.restaurant.service'].sudo().search([('room_booking_id', '=', booking_id)])
                    restaurant_sum = sum(restaurant.subtotal for restaurant in restaurant_data)
                    restaurant_charges = [
                        {
                            'name': 'Restaurant Charges',
                            'price': restaurant_sum
                        }
                    ]

                booking_data[0].update({
                    'room_no': room_no,
                    'room_capacity': room_capacity
                })

                
        elif place == 'hall':
            booking_data = request.env['hotel.hall.booking'].sudo().search_read(
                [('id', '=', booking_id)],
                ['booking_id', 'ongoing_date', 'complete_date', 'total_price', 'amount_paid', 'booking_status', 'company_id', 'hall_id', 'customer_id', 'extra_charges', 'journal']
            )

            if booking_data:
                hall_id = booking_data[0].get('hall_id')[0]
                hall_no, hall_capacity = 'N/A', 'N/A'
                if hall_id:
                    hall = request.env['hotel.halls'].sudo().browse(hall_id)
                    hall_no = hall.hall_no if hall else 'N/A'
                    hall_capacity = hall.hall_capacity if hall else 'N/A'

                booking_data[0].update({
                    'hall_no': hall_no,
                    'hall_capacity': hall_capacity
                })
                
        else:
            return {'success': False}

        # Fetching extra charges
        extra_charges = []
        if booking_data[0].get('extra_charges'):
            if place == 'room':
                extra_charges = request.env['hotel.extra.charges'].sudo().search_read(
                    [('id', 'in', booking_data[0].get('extra_charges'))],
                    ['name', 'price']
                )
            elif place =='hall':
                extra_charges = request.env['hotel.hall.extra.charges'].sudo().search_read(
                    [('id', 'in', booking_data[0].get('extra_charges'))],
                    ['name', 'price']
                )
            else:
                return {'success': False}
        
        if booking_data[0].get('company_id'):
                    currency_symbol = request.env['res.company'].sudo().browse(booking_data[0].get('company_id')[0]).currency_id.symbol if booking_data[0].get('company_id') else 'N/A'

        # Pass extra charges and other data
        booking_data[0].update({
            'extra_charges': extra_charges,
            'laundry_charges': laundry_charges,
            'transportation_charges': transportation_charges,
            'restaurant_charges': restaurant_charges,
            'currency_symbol': currency_symbol
        })

        # Return all the data to be sent to the frontend
        data = booking_data
        return {'success': True, 'data': data}
