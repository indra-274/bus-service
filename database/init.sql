-- Enable UUID extension
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Create custom types
CREATE TYPE bus_status AS ENUM ('active', 'maintenance', 'inactive');
CREATE TYPE booking_status AS ENUM ('confirmed', 'cancelled', 'pending');

-- Indexes for performance
CREATE INDEX idx_routes_origin_destination ON routes(origin, destination);
CREATE INDEX idx_schedules_departure_time ON schedules(departure_time);
CREATE INDEX idx_bookings_user_id ON bookings(user_id);
CREATE INDEX idx_bookings_booking_reference ON bookings(booking_reference);

-- View for active schedules
CREATE VIEW active
