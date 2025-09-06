from odoo import http # type: ignore
from odoo.http import request, content_disposition # type: ignore
import io
import xlsxwriter

class HotelReportController(http.Controller):

    @http.route('/hotel/reports/room_booking_excel', type='http', auth='user')
    def get_room_booking_excel(self, domain=None, **kwargs):
        # Decode domain if passed as a string
        if isinstance(domain, str):
            domain = eval(domain)

        # Fetch bookings based on domain
        bookings = request.env['hotel.room.booking'].search(domain).sorted('id', reverse=True)

        # Create Excel file in memory
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Bookings')

        # Define formats for styling
        bold = workbook.add_format({'bold': True})
        date_format = workbook.add_format({'num_format': 'dd/mm/yyyy hh:mm', 'border': 1, 'align': 'center'})
        number_format = workbook.add_format({'num_format': '#,##0.00', 'border': 1, 'align': 'right'})
        text_format = workbook.add_format({'border': 1, 'align': 'left'})
        integer_format = workbook.add_format({'border': 1, 'align': 'right'})
        title_format = workbook.add_format({'bold': True, 'font_size': 14, 'align': 'center'})
        header_format = workbook.add_format({'bold': True, 'border': 1, 'bg_color': '#DDDDDD', 'align': 'center'})

        # Write title
        sheet.merge_range('A1:P1', 'Hotel Room Booking Report', title_format)

        # Define headers
        headers = [
            'Booking Ref.', 'Customer', 'Room', 'Check In', 'Check Out', 'Status',
            'Booking Price', 'Hours', 'Persons', 'Deposit', 'Mode', 
            'Agent', 'Agent Name', 'Commission', 'Total Price', 'Amount Paid'
        ]

        # Write headers to row 1 (second row)
        for col, header in enumerate(headers):
            sheet.write(1, col, header, header_format)

        # Set column widths for readability
        sheet.set_column(0, 0, 20)  # Booking ID
        sheet.set_column(1, 1, 18)  # Customer
        sheet.set_column(2, 2, 22)  # Room
        sheet.set_column(3, 3, 18)  # Check In
        sheet.set_column(4, 4, 18)  # Check Out
        sheet.set_column(5, 5, 10)  # Status
        sheet.set_column(6, 6, 15)  # Booking Price
        sheet.set_column(7, 7, 10)  # Hours
        sheet.set_column(8, 8, 10)  # Persons
        sheet.set_column(9, 9, 13)  # Deposit
        sheet.set_column(10, 10, 10) # Mode
        sheet.set_column(11, 11, 10) # Agent
        sheet.set_column(12, 12, 20) # Agent Name
        sheet.set_column(13, 13, 15) # Commission
        sheet.set_column(14, 14, 15) # Total Price
        sheet.set_column(15, 15, 15) # Amount Paid

        # Write booking data starting from row 2
        for row, booking in enumerate(bookings, start=2):
            status_label = dict(booking._fields['booking_status'].selection).get(booking.booking_status, '')
            journal_label = dict(booking._fields['journal'].selection).get(booking.journal, '')

            sheet.write(row, 0, booking.booking_id or '', text_format)
            sheet.write(row, 1, booking.customer_id.name or '', text_format)
            sheet.write(row, 2, booking.room_id.display_name or '', text_format)
            sheet.write_datetime(row, 3, booking.check_in_date, date_format)
            sheet.write_datetime(row, 4, booking.check_out_date, date_format)
            sheet.write(row, 5, status_label, text_format)
            sheet.write_number(row, 6, booking.booking_price, number_format)
            sheet.write_number(row, 7, booking.hours, number_format)
            sheet.write_number(row, 8, booking.num_of_persons, integer_format)
            sheet.write_number(row, 9, booking.deposit, number_format)
            sheet.write(row, 10, journal_label, text_format)
            sheet.write(row, 11, 'Yes' if booking.agent else 'No', text_format)
            sheet.write(row, 12, booking.agent_id.name if booking.agent_id else '', text_format)
            sheet.write_number(row, 13, booking.agent_commission, number_format)
            sheet.write_number(row, 14, booking.total_price, number_format)
            sheet.write_number(row, 15, booking.amount_paid, number_format)

        # Add autofilter and freeze panes for usability
        sheet.autofilter(1, 0, 1, len(headers) - 1)
        sheet.freeze_panes(2, 0)

        # Finalize and prepare the file
        workbook.close()
        output.seek(0)

        # Return the Excel file as a downloadable response
        response = request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', content_disposition('room_booking_report.xlsx'))
            ]
        )
        return response
    
    @http.route('/hotel/reports/hall_booking_excel', type='http', auth='user')
    def get_hall_booking_excel(self, domain=None, **kwargs):
        # Decode domain if passed as a string
        if isinstance(domain, str):
            domain = eval(domain)

        # Fetch bookings based on domain
        bookings = request.env['hotel.hall.booking'].search(domain).sorted('id', reverse=True)

        # Create Excel file in memory
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Bookings')

        # Define formats for styling
        bold = workbook.add_format({'bold': True})
        date_format = workbook.add_format({'num_format': 'dd/mm/yyyy hh:mm', 'border': 1, 'align': 'center'})
        number_format = workbook.add_format({'num_format': '#,##0.00', 'border': 1, 'align': 'right'})
        text_format = workbook.add_format({'border': 1, 'align': 'left'})
        integer_format = workbook.add_format({'border': 1, 'align': 'right'})
        title_format = workbook.add_format({'bold': True, 'font_size': 14, 'align': 'center'})
        header_format = workbook.add_format({'bold': True, 'border': 1, 'bg_color': '#DDDDDD', 'align': 'center'})

        # Write title
        sheet.merge_range('A1:P1', 'Hotel Hall Booking Report', title_format)

        # Define headers
        headers = [
            'Booking Ref.', 'Customer', 'Hall', 'Ongoing', 'Completed', 'Status',
            'Booking Price', 'Hours', 'Persons', 'Deposit',
            'Payment Mode', 'Agent', 'Agent Name', 'Commission', 'Total Price', 'Amount Paid'
        ]

        # Write headers to row 1 (second row)
        for col, header in enumerate(headers):
            sheet.write(1, col, header, header_format)

        # Set column widths for readability
        sheet.set_column(0, 0, 20)  # Booking ID
        sheet.set_column(1, 1, 18)  # Customer
        sheet.set_column(2, 2, 22)  # Hall
        sheet.set_column(3, 3, 18)  # Ongoing
        sheet.set_column(4, 4, 18)  # Completed
        sheet.set_column(5, 5, 10)  # Status
        sheet.set_column(6, 6, 15)  # Booking Price
        sheet.set_column(7, 7, 10)  # Hours
        sheet.set_column(8, 8, 10)  # Persons
        sheet.set_column(9, 9, 13)  # Deposit
        sheet.set_column(10, 10, 10) # Mode
        sheet.set_column(11, 11, 10) # Agent
        sheet.set_column(12, 12, 20) # Agent Name
        sheet.set_column(13, 13, 15) # Commission
        sheet.set_column(14, 14, 15) # Total Price
        sheet.set_column(15, 15, 15) # Amount Paid

        # Write booking data starting from row 2
        for row, booking in enumerate(bookings, start=2):
            status_label = dict(booking._fields['booking_status'].selection).get(booking.booking_status, '')
            journal_label = dict(booking._fields['journal'].selection).get(booking.journal, '')

            sheet.write(row, 0, booking.booking_id or '', text_format)
            sheet.write(row, 1, booking.customer_id.name or '', text_format)
            sheet.write(row, 2, booking.hall_id.display_name or '', text_format)
            sheet.write_datetime(row, 3, booking.ongoing_date, date_format)
            sheet.write_datetime(row, 4, booking.complete_date, date_format)
            sheet.write(row, 5, status_label, text_format)
            sheet.write_number(row, 6, booking.booking_price, number_format)
            sheet.write_number(row, 7, booking.hours, number_format)
            sheet.write_number(row, 8, booking.num_of_persons, integer_format)
            sheet.write_number(row, 9, booking.deposit, number_format)
            sheet.write(row, 10, journal_label, text_format)
            sheet.write(row, 11, 'Yes' if booking.agent else 'No', text_format)
            sheet.write(row, 12, booking.agent_id.name if booking.agent_id else '', text_format)
            sheet.write_number(row, 13, booking.agent_commission, number_format)
            sheet.write_number(row, 14, booking.total_price, number_format)
            sheet.write_number(row, 15, booking.amount_paid, number_format)

        # Add autofilter and freeze panes for usability
        sheet.autofilter(1, 0, 1, len(headers) - 1)
        sheet.freeze_panes(2, 0)

        # Finalize and prepare the file
        workbook.close()
        output.seek(0)

        # Return the Excel file as a downloadable response
        response = request.make_response(
            output.read(),
            headers=[
                ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
                ('Content-Disposition', content_disposition('hall_booking_report.xlsx'))
            ]
        )
        return response