-- (Part A) Database Schema Definition
-- This schema uses "Natural Keys" (e.g., 'Route 20', 'Wilshire / Veteran')
-- as Primary Keys to simplify loading from the CSVs.

-- (P-Req 5) Entity 1: lines
CREATE TABLE lines (
    line_name VARCHAR(50) PRIMARY KEY,
    vehicle_type VARCHAR(10) NOT NULL CHECK (vehicle_type IN ('rail', 'bus'))
);

-- (P-Req 5) Entity 2: stops
CREATE TABLE stops (
    stop_name VARCHAR(100) PRIMARY KEY,
    latitude DECIMAL(9, 6) NOT NULL,
    longitude DECIMAL(9, 6) NOT NULL
    -- (P-Req F) A UNIQUE constraint is implied by PRIMARY KEY
);

-- (P-Req 5) Entity 3: line_stops (The join table for lines and stops)
CREATE TABLE line_stops (
    line_stop_id SERIAL PRIMARY KEY, -- Using a surrogate key here
    line_name VARCHAR(50) NOT NULL,
    stop_name VARCHAR(100) NOT NULL,
    sequence INTEGER NOT NULL CHECK (sequence > 0),
    time_offset_minutes INTEGER NOT NULL CHECK (time_offset_minutes >= 0),

    -- (P-Req 5) Foreign key relationships
    FOREIGN KEY (line_name) REFERENCES lines(line_name),
    FOREIGN KEY (stop_name) REFERENCES stops(stop_name)
);

-- (P-Req 5) Entity 4: trips
CREATE TABLE trips (
    trip_id VARCHAR(20) PRIMARY KEY, -- From CSV (e.g., 'T0001')
    line_name VARCHAR(50) NOT NULL,
    scheduled_departure TIMESTAMP NOT NULL,
    vehicle_id VARCHAR(20) NOT NULL,

    -- (P-Req 5) Foreign key relationship
    FOREIGN KEY (line_name) REFERENCES lines(line_name)
);

-- (P-Req 5) Entity 5: stop_events
CREATE TABLE stop_events (
    event_id SERIAL PRIMARY KEY, -- Use a surrogate key (CSV has no event ID)
    trip_id VARCHAR(20) NOT NULL,
    stop_name VARCHAR(100) NOT NULL,

    scheduled TIMESTAMP NOT NULL,

    actual TIMESTAMP NOT NULL,

    passengers_on INTEGER NOT NULL CHECK (passengers_on >= 0),
    passengers_off INTEGER NOT NULL CHECK (passengers_off >= 0),

    -- (P-Req 5) Foreign key relationships
    FOREIGN KEY (trip_id) REFERENCES trips(trip_id),
    FOREIGN KEY (stop_name) REFERENCES stops(stop_name)
);

