from odoo import models, fields, api # type: ignore
from odoo.exceptions import UserError # type: ignore

class GuestReviews(models.Model):
    _name = 'guest.reviews'
    _description = 'Guest Reviews'
    _rec_name = 'booking_id'

    booking_id = fields.Many2one('hotel.room.booking', string='Booking Reference', required=True, ondelete='cascade')
    hotel_rating = fields.Selection(
        selection=[(str(i), str(i)) for i in range(1, 6)],
        string='Hotel Rating',
        help='Rating for the overall hotel experience (1-5)',
        required=True
    )
    room_rating = fields.Selection(
        selection=[(str(i), str(i)) for i in range(1, 6)],
        string='Room Rating',
        help='Rating for the room experience (1-5)',
        required=True
    )
    review_text = fields.Text(string='Review', help='Detailed feedback from the guest')
    review_date = fields.Datetime(string='Review Date', default=fields.Datetime.now, help='Date and time when the review was submitted')

class GuestReviewsHall(models.Model):
    _name = 'guest.reviews.hall'
    _description = 'Guest Reviews Hall'
    _rec_name = 'booking_id'

    booking_id = fields.Many2one('hotel.hall.booking', string='Booking Reference', required=True, ondelete='cascade')
    hotel_rating = fields.Selection(
        selection=[(str(i), str(i)) for i in range(1, 6)],
        string='Hotel Rating',
        help='Rating for the overall hotel experience (1-5)',
        required=True
    )
    hall_rating = fields.Selection(
        selection=[(str(i), str(i)) for i in range(1, 6)],
        string='Hall Rating',
        help='Rating for the hall experience (1-5)',
        required=True
    )
    review_text = fields.Text(string='Review', help='Detailed feedback from the guest')
    review_date = fields.Datetime(string='Review Date', default=fields.Datetime.now, help='Date and time when the review was submitted')