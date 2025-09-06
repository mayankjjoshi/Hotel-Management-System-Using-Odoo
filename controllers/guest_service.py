from odoo import http, fields # type: ignore
from odoo.http import request # type: ignore
import json
from datetime import timedelta

class GuestServiceController(http.Controller):

    @http.route('/hotel/transportation/<int:booking_id>/<int:company_id>', type='http', auth='user', website=True)
    def room_booking_transport(self, booking_id, company_id, **kwargs):
        booking = request.env['hotel.room.booking'].sudo().search([('id', '=', booking_id),('booking_status', 'in', ['confirm','checkin'])])
        if booking.customer_id.id != request.env.user.partner_id.id or booking.company_id.id != company_id or not booking:
            return request.render('hotel.hotel_room_booking_transport_template', {
                'error_msg': "You are not authorized to book transportation for this booking",
            })
        vehicles = request.env['hotel.vehicals'].sudo().search([('company_id', '=', company_id)])
        return request.render("hotel.hotel_room_booking_transport_template", {'vehicles': vehicles, 'booking_id': booking_id})

    @http.route('/guest/transportation/submit', type='json', auth='user', methods=['POST'], website=True, csrf=True)
    def transportation_submit(self, **post):

        data = json.loads(request.httprequest.data)
        
        vehicle_id = int(data.get('vehical_id'))
        pickup_location = data.get('pickup_location')
        drop_location = data.get('drop_location')
        kilometers = float(data.get('kilometers'))
        service_date = data.get('service_date')
        total_amount = float(data.get('total_amount'))
        vehicle_price = float(data.get('vehicle_price'))
        booking_id = int(data.get('booking_id'))
        
        booking_data = request.env['hotel.room.booking'].sudo().search_read([('id', '=', booking_id)], ['company_id', 'check_out_date', 'booking_status'])
        vehicle_data = request.env['hotel.vehicals'].sudo().search([('id', '=', vehicle_id)])
        if booking_data[0]['company_id'][0] != vehicle_data.company_id.id:
            return {"success": False, "message": "You are not authorized to book this vehicle"}
        
        if booking_data[0]['booking_status'] not in ['confirm', 'checkin']:
            return {"success": False, "message": "Now you can not access transportation."}
        
        if not vehicle_id or not vehicle_price or not pickup_location or not drop_location or not kilometers or not service_date:
            return {"success": False, "message": "Please fill all the fields"}
        
        if not vehicle_data:
            return {"success": False, "message": "Invalid vehicle"}
        
        vehicle_price = vehicle_data.vehicel_price
        if kilometers > 0:
            total_amount = kilometers * vehicle_price
        else:
            return {"success": False, "message": "Kilometers must be greater than 0"}
        
        service_date = fields.Datetime.from_string(service_date.replace('T', ' ')) - timedelta(hours=5, minutes=30)
        if service_date < fields.Datetime.now():
            return {"success": False, "message": "Service date must be in the future"}
        
        if booking_data[0]['check_out_date'] + timedelta(hours=1) < service_date:
            return {"success": False, "message": "Transportation services will no longer be available one hour after your checkout time."}
        
        if total_amount != float(data.get('total_amount')):
            return {"success": False, "message": f"Total amount is not correct Expected: {total_amount}, Got: {data.get('total_amount')}"}
        
        average_speed = 50
        travel_time_hours = kilometers / average_speed
        estimated_drop_time = service_date + timedelta(hours=travel_time_hours)

        overlapping_services = request.env['hotel.transportation'].sudo().search([
                    ('vehicle_id', '=', vehicle_id),
                    ('service_date', '<', estimated_drop_time),
                    ('estimated_drop_time', '>', service_date),
                ])
        if overlapping_services:
            return {"success": False, "message": "The selected vehicle is not available at the specified time."}

        transportation = request.env['hotel.transportation'].sudo().create({
            'vehicle_id': vehicle_id,
            'pickup_location': pickup_location,
            'drop_location': drop_location,
            'service_date': service_date,
            'kilometers': kilometers,
            'company_id': vehicle_data.company_id.id,
            'room_booking_id': booking_id,
            "status": "draft"
        })
        return {"success": True, "message": "Transportation order confirmed. Charges will be added to your invoice.", "url": "/current/bookings"}

    # Laundry service
    @http.route('/hotel/laundry/<int:booking_id>', type='http', auth='user', website=True)
    def room_booking_laundry(self, booking_id, **kwargs):
        booking = request.env['hotel.room.booking'].sudo().search([('id', '=', booking_id),('booking_status', '=', 'checkin')])
        if booking.customer_id.id != request.env.user.partner_id.id or not booking:
            return request.render('hotel.hotel_room_booking_laundry_template', {
                'error_msg': "You are not authorized to book laundry for this booking",
            })
        default_laundry_price = request.env['default.prices'].sudo().search([], limit=1).default_laundry_price
        return request.render('hotel.hotel_room_booking_laundry_template', {
            'docs': booking,
            'default_laundry_price': default_laundry_price,
        })

    @http.route('/guest/laundry/submit', type='json', auth='user', methods=['POST'], website=True, csrf=True)
    def laundry_submit(self, **post):
        try:
            data = json.loads(request.httprequest.data)
            
            booking_id = data.get('booking_id')
            if not booking_id:
                return {'success': False, 'message': 'Booking ID is required'}
                
            # Check if booking exists
            booking = request.env['hotel.room.booking'].sudo().browse(int(booking_id))
            if not booking.exists():
                return {'success': False, 'message': 'Invalid booking reference'}
            
            if booking.booking_status != 'checkin':
                return {"success": False, "message": "Now you can not access laundry."}
            date = fields.Datetime.from_string(data.get('date').replace('T', ' '))
            date -= timedelta(hours=5, minutes=30)
            if date < fields.Datetime.now():
                return {'success': False, 'message': 'Date must be in the future'}
            company_id = request.env['hotel.room.booking'].sudo().browse(int(booking_id)).company_id.id
            # Create the laundry order
            laundry_order = request.env['hotel.laundry'].sudo().create({
                'laundry_for': 'room_booking',
                'room_booking_id': int(booking_id),
                'price': float(data.get('default_laundry_price', 20.0)),
                'notes': data.get('notes', ''),
                'date': date,
                'company_id': company_id,
            })
            
            # Create laundry items
            items = data.get('items', [])
            for item in items:
                if item.get('name') and item.get('quantity', 0) > 0:
                    request.env['hotel.laundry.items'].sudo().create({
                        'name': item['name'],
                        'quantity': int(item['quantity']),
                        'laundry_id': laundry_order.id,
                    })
            
            laundry_order.sudo().laundry_confirm()
            
            return {
                'success': True, 
                'message': 'Laundry order confirmed. The items will be collected and delivered as per your requested time.', 
                'url': '/current/bookings'
            }
        except Exception as e:
            return {'success': False, 'message': 'An error occurred while processing your laundry order. Please try again.'}

    # Restaurant service
    @http.route('/hotel/restaurant/<int:booking_id>', type='http', auth='user', website=True)
    def room_booking_restaurant(self, booking_id, **kwargs):
        booking = request.env['hotel.room.booking'].sudo().search([('id', '=', booking_id),('booking_status', '=', 'checkin')])
        if booking.customer_id.id != request.env.user.partner_id.id or not booking:
            return request.render('hotel.hotel_room_booking_restaurant_template', {
                'error_msg': "You are not authorized to book restaurant for this booking",
            })
        menu_items = request.env['product.product'].sudo().search([('pos_categ_ids.name', 'in', ['Cocktails', 'Pastries', 'Food', 'Breads', 'Drinks', 'Soft drinks'])])
        return request.render("hotel.hotel_room_booking_restaurant_template", {'menu_items': menu_items, 'booking_id': booking_id, 'curreny_symbol': booking.company_id.currency_id.symbol})

    @http.route('/guest/restaurant/submit', type='json', auth='user', methods=['POST'], website=True, csrf=True)
    def restaurant_submit(self, **post):
        try:
            data = json.loads(request.httprequest.data)
            
            # Validate booking ID
            booking_id = data.get('booking_id')
            if not booking_id:
                return {'success': False, 'message': 'Booking ID is required'}
                
            # Check if booking exists and is valid
            booking = request.env['hotel.room.booking'].sudo().browse(int(booking_id))
            if not booking.exists():
                return {'success': False, 'message': 'Invalid booking reference'}
            
            if booking.booking_status != 'checkin':
                return {"success": False, "message": "Now you can not access restaurant."}
                
            if booking.booking_status not in ['confirm', 'checkin']:
                return {'success': False, 'message': 'Can only place orders for confirmed or checked-in bookings'}
            
            # Validate items
            items = data.get('items', [])
            if not items:
                return {'success': False, 'message': 'Please add at least one item to your order'}
            
            # Create restaurant service orders
            for item in items:
                product_id = item.get('product_id')
                quantity = float(item.get('quantity', 0))
                
                if not product_id or quantity <= 0:
                    continue
                    
                # Validate product exists and is available
                product = request.env['product.product'].sudo().browse(int(product_id))
                if not product.exists():
                    continue
                
                # Create the restaurant service order
                request.env['hotel.restaurant.service'].sudo().create({
                    'room_booking_id': int(booking_id),
                    'product_id': int(product_id),
                    'quantity': quantity,
                    'notes': data.get('special_instructions', ''),
                    'order_state': 'pending'
                })
            
            return {
                'success': True,
                'message': 'Your restaurant order has been confirmed and will be delivered to your room shortly.',
                'url': '/current/bookings'
            }
            
        except Exception as e:
            return {'success': False, 'message': 'An error occurred while processing your order. Please try again.'}

    # Service Management Endpoints
    @http.route('/hotel/my-services/<int:booking_id>', type='http', auth='user', website=True)
    def my_services(self, booking_id, **kwargs):
        booking = request.env['hotel.room.booking'].sudo().search([('id', '=', booking_id)])
        if booking.customer_id.id != request.env.user.partner_id.id or not booking:
            return request.render('hotel.hotel_my_services_template', {
                'error_msg': "You are not authorized to view services for this booking",
            })
        
        # Get services for this booking
        transportation_services = request.env['hotel.transportation'].sudo().search([
            ('room_booking_id', '=', booking_id)
        ])
        
        laundry_services = request.env['hotel.laundry'].sudo().search([
            ('room_booking_id', '=', booking_id)
        ])
        
        restaurant_services = request.env['hotel.restaurant.service'].sudo().search([
            ('room_booking_id', '=', booking_id)
        ])
        
        return request.render('hotel.hotel_my_services_template', {
            'booking': booking,
            'transportation_services': transportation_services,
            'laundry_services': laundry_services,
            'restaurant_services': restaurant_services,
        })
    
    # Edit services
    @http.route('/hotel/edit-transportation/<int:service_id>', type='http', auth='user', website=True)
    def edit_transportation(self, service_id, **kwargs):
        service = request.env['hotel.transportation'].sudo().search([('id', '=', service_id)])
        if not service or service.room_booking_id.customer_id.id != request.env.user.partner_id.id:
            return request.redirect('/current/bookings')
        
        if service.status == 'done':
            return request.redirect(f'/hotel/my-services/{service.room_booking_id.id}')

        vehicles = request.env['hotel.vehicals'].sudo().search([('company_id', '=', service.company_id.id)])
        return request.render('hotel.hotel_edit_transportation_template', {
            'service': service,
            'vehicles': vehicles
        })
    
    @http.route('/hotel/edit-laundry/<int:service_id>', type='http', auth='user', website=True)
    def edit_laundry(self, service_id, **kwargs):
        service = request.env['hotel.laundry'].sudo().search([('id', '=', service_id)])
        if not service or service.room_booking_id.customer_id.id != request.env.user.partner_id.id:
            return request.redirect('/current/bookings')
        
        if service.status == 'done':
            return request.redirect(f'/hotel/my-services/{service.room_booking_id.id}')
        
        return request.render('hotel.hotel_edit_laundry_template', {
            'service': service,
            'default_laundry_price': service.price
        })
    
    @http.route('/hotel/edit-restaurant-service/<int:service_id>', type='http', auth='user', website=True)
    def edit_restaurant_service(self, service_id, **kwargs):
        service = request.env['hotel.restaurant.service'].sudo().search([('id', '=', service_id)])
        if not service or service.room_booking_id.customer_id.id != request.env.user.partner_id.id:
            return request.redirect('/current/bookings')
        
        if service.order_state == 'Done':
            return request.redirect(f'/hotel/my-services/{service.room_booking_id.id}')
        
        menu_items = request.env['product.product'].sudo().search([('pos_categ_ids.name', 'in', ['Cocktails', 'Pastries', 'Food', 'Breads', 'Drinks', 'Soft drinks'])])
        return request.render('hotel.hotel_edit_restaurant_service_template', {
            'service': service,
            'menu_items': menu_items
        })
    
    # Update services
    @http.route('/guest/transportation/update', type='json', auth='user', methods=['POST'], website=True, csrf=True)
    def transportation_update(self, **post):
        try:
            data = json.loads(request.httprequest.data)
            
            service_id = int(data.get('service_id'))
            service = request.env['hotel.transportation'].sudo().search([('id', '=', service_id)])
            
            if not service or service.room_booking_id.customer_id.id != request.env.user.partner_id.id:
                return {"success": False, "message": "You are not authorized to update this service"}
            
            if service.status == 'done':
                return {"success": False, "message": "Cannot update a completed service"}
            
            vehicle_id = int(data.get('vehical_id'))
            pickup_location = data.get('pickup_location')
            drop_location = data.get('drop_location')
            kilometers = float(data.get('kilometers'))
            service_date = data.get('service_date')
            
            if not vehicle_id or not pickup_location or not drop_location or not kilometers or not service_date:
                return {"success": False, "message": "Please fill all the fields"}
            
            vehicle_data = request.env['hotel.vehicals'].sudo().search([('id', '=', vehicle_id)])
            if not vehicle_data:
                return {"success": False, "message": "Invalid vehicle"}
            
            service_date = fields.Datetime.from_string(service_date.replace('T', ' ')) - timedelta(hours=5, minutes=30)
            if service_date < fields.Datetime.now():
                return {"success": False, "message": "Service date must be in the future"}
            
            if service.room_booking_id.check_out_date + timedelta(hours=1) < service_date:
                return {"success": False, "message": "Transportation services will no longer be available one hour after your checkout time."}
            
            # Update the service
            service.write({
                'vehicle_id': vehicle_id,
                'pickup_location': pickup_location,
                'drop_location': drop_location,
                'service_date': service_date,
                'kilometers': kilometers
            })
            
            return {"success": True, "message": "Transportation service updated successfully", "url": f"/hotel/my-services/{service.room_booking_id.id}"}
        except Exception as e:
            return {"success": False, "message": f"An error occurred: {str(e)}"}
    
    @http.route('/guest/laundry/update', type='json', auth='user', methods=['POST'], website=True, csrf=True)
    def laundry_update(self, **post):
        try:
            data = json.loads(request.httprequest.data)
            
            service_id = int(data.get('service_id'))
            service = request.env['hotel.laundry'].sudo().search([('id', '=', service_id)])
            
            if not service or service.room_booking_id.customer_id.id != request.env.user.partner_id.id:
                return {"success": False, "message": "You are not authorized to update this service"}
            
            if service.status == 'done':
                return {"success": False, "message": "Cannot update a completed service"}
            
            date = fields.Datetime.from_string(data.get('date').replace('T', ' ')) - timedelta(hours=5, minutes=30)
            notes = data.get('notes', '')
            
            if date < fields.Datetime.now():
                return {"success": False, "message": "Date must be in the future"}
            
            # Update the service
            service.write({
                'date': date,
                'notes': notes
            })
            
            # Handle items
            existing_items = service.item_id
            for item in existing_items:
                item.unlink()
                
            items = data.get('items', [])
            for item in items:
                if item.get('name') and int(item.get('quantity', 0)) > 0:
                    request.env['hotel.laundry.items'].sudo().create({
                        'name': item['name'],
                        'quantity': int(item['quantity']),
                        'laundry_id': service.id,
                    })
            
            return {"success": True, "message": "Laundry service updated successfully", "url": f"/hotel/my-services/{service.room_booking_id.id}"}
        except Exception as e:
            return {"success": False, "message": f"An error occurred: {str(e)}"}
    
    @http.route('/guest/restaurant-service/update', type='json', auth='user', methods=['POST'], website=True, csrf=True)
    def restaurant_service_update(self, **post):
        try:
            data = json.loads(request.httprequest.data)
            
            service_id = int(data.get('service_id'))
            service = request.env['hotel.restaurant.service'].sudo().search([('id', '=', service_id)])
            
            if not service or service.room_booking_id.customer_id.id != request.env.user.partner_id.id:
                return {"success": False, "message": "You are not authorized to update this service"}
            
            if service.order_state == 'Done':
                return {"success": False, "message": "Cannot update a completed service"}
            
            product_id = int(data.get('product_id'))
            quantity = float(data.get('quantity', 0))
            notes = data.get('notes', '')
            
            if not product_id or quantity <= 0:
                return {"success": False, "message": "Please fill all the fields with valid values"}
            
            # Update the service
            service.write({
                'product_id': product_id,
                'quantity': quantity,
                'notes': notes
            })
            
            return {"success": True, "message": "Restaurant service updated successfully", "url": f"/hotel/my-services/{service.room_booking_id.id}"}
        except Exception as e:
            return {"success": False, "message": f"An error occurred: {str(e)}"}
    
    # Delete services
    @http.route('/hotel/delete-transportation/<int:service_id>', type='http', auth='user', website=True)
    def delete_transportation(self, service_id, **kwargs):
        service = request.env['hotel.transportation'].sudo().search([('id', '=', service_id)])
        if not service or service.room_booking_id.customer_id.id != request.env.user.partner_id.id:
            return request.redirect('/current/bookings')
        
        if service.status == 'done':
            return request.redirect(f'/hotel/my-services/{service.room_booking_id.id}')
        
        booking_id = service.room_booking_id.id
        service.unlink()
        return request.redirect(f'/hotel/my-services/{booking_id}')
    
    @http.route('/hotel/delete-laundry/<int:service_id>', type='http', auth='user', website=True)
    def delete_laundry(self, service_id, **kwargs):
        service = request.env['hotel.laundry'].sudo().search([('id', '=', service_id)])
        if not service or service.room_booking_id.customer_id.id != request.env.user.partner_id.id:
            return request.redirect('/current/bookings')
        
        if service.status == 'done':
            return request.redirect(f'/hotel/my-services/{service.room_booking_id.id}')
        
        booking_id = service.room_booking_id.id
        service.unlink()
        return request.redirect(f'/hotel/my-services/{booking_id}')
    
    @http.route('/hotel/delete-restaurant-service/<int:service_id>', type='http', auth='user', website=True)
    def delete_restaurant_service(self, service_id, **kwargs):
        service = request.env['hotel.restaurant.service'].sudo().search([('id', '=', service_id)])
        if not service or service.room_booking_id.customer_id.id != request.env.user.partner_id.id:
            return request.redirect('/current/bookings')
        
        if service.order_state == 'Done':
            return request.redirect(f'/hotel/my-services/{service.room_booking_id.id}')
        
        booking_id = service.room_booking_id.id
        service.unlink()
        return request.redirect(f'/hotel/my-services/{booking_id}')
