from odoo import http # type: ignore
from odoo.http import request # type: ignore

class WebsiteReviewController(http.Controller):

    @http.route('/hotel/review/<int:booking_id>', type='http', auth="user", website=True)
    def review_form(self, booking_id, **kwargs):
        existing_review = request.env['guest.reviews'].sudo().search([
            ('booking_id', '=', booking_id),
            ('booking_id.customer_id', '=', request.env.user.partner_id.id)

        ], limit=1)
        
        if existing_review:
            return request.redirect('/hotel/review/thank_you')
            
        booking = request.env['hotel.room.booking'].sudo().browse(booking_id)
        
        if not booking or booking.customer_id.id != request.env.user.partner_id.id or booking.booking_status != 'checkout':
            return request.render('hotel.error_template', {
                'error_message': 'You are not authorized to review this booking.'
            })
            
        return request.render('hotel.review_form_template', {
            'booking': booking,
        })
    
    @http.route('/hotel/review/hall/<int:booking_id>', type='http', auth="user", website=True)
    def review_form_hall(self, booking_id, **kwargs):
        existing_review = request.env['guest.reviews.hall'].sudo().search([
            ('booking_id', '=', booking_id),
            ('booking_id.customer_id', '=', request.env.user.partner_id.id)

        ], limit=1)
        
        if existing_review:
            return request.redirect('/hotel/review/thank_you')
        booking = request.env['hotel.hall.booking'].sudo().browse(booking_id)
        
        if not booking or booking.customer_id.id != request.env.user.partner_id.id or booking.booking_status != 'completed':
            return request.render('hotel.error_template', {
                'error_message': 'You are not authorized to review this booking.'
            })
            
        return request.render('hotel.review_form_template_hall', {
            'booking': booking,
        })

    @http.route('/hotel/review/submit/<place>', type='http', auth="user", website=True)
    def submit_review(self, place, **kwargs):
        booking_id = kwargs.get('booking_id')
        hotel_rating = kwargs.get('hotel_rating')
        review_text = kwargs.get('review_text')

        if place == 'room':
            room_rating = kwargs.get('room_rating')
            # Check if a review already exists for this booking
            existing_review = request.env['guest.reviews'].sudo().search([
                ('booking_id.id', '=', booking_id)
            ], limit=1)
            
            if existing_review:
                return request.redirect('/hotel/review/thank_you')

            if booking_id and hotel_rating and room_rating:
                request.env['guest.reviews'].sudo().create({
                    'booking_id': booking_id,
                    'hotel_rating': hotel_rating,
                    'room_rating': room_rating,
                    'review_text': review_text,
                })
                return request.redirect('/hotel/review/thank_you')
        elif place == 'hall':
            hall_rating = kwargs.get('hall_rating')
            # Check if a review already exists for this booking
            existing_review = request.env['guest.reviews.hall'].sudo().search([
                ('booking_id.id', '=', booking_id)
            ], limit=1)
            
            if existing_review:
                return request.redirect('/hotel/review/thank_you')

            if booking_id and hotel_rating and hall_rating:
                request.env['guest.reviews.hall'].sudo().create({
                    'booking_id': booking_id,
                    'hotel_rating': hotel_rating,
                    'hall_rating': hall_rating,
                    'review_text': review_text,
                })
                return request.redirect('/hotel/review/thank_you')
        return request.redirect('/hotel/review/error')

    @http.route('/hotel/review/thank_you', type='http', auth="user", website=True)
    def thank_you(self, **kwargs):
        return request.render('hotel.thank_you_template')

    @http.route('/hotel/review/error', type='http', auth="user", website=True)
    def error(self, **kwargs):
        return request.render('hotel.error_template')