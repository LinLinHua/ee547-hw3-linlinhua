# Problem 1: README Analysis

This file answers the analysis questions for Problem 1, as required by Part F.

1. Schema Decisions: Natural vs Surrogate Keys?

I chose to use Natural Keys (like line_name, stop_name, trip_id) as the PRIMARY KEY for all tables.

Why?
The provided CSV files already use these names as unique identifiers to link data (e.g., line_stops.csv uses line_name and stop_name). Using natural keys makes the data loading process in load_data.py much simpler, as we don't need to look up surrogate SERIAL IDs (like line_id or stop_id) before inserting data into child tables.

2. Constraints: What CHECK/UNIQUE constraints did you add?

Beyond PRIMARY KEY and FOREIGN KEY constraints, I added:

UNIQUE Constraints:

lines(line_name): (Handled by PRIMARY KEY)

stops(stop_name): (Handled by PRIMARY KEY)

trips(trip_id): (Handled by PRIMARY KEY)

line_stops(line_name, stop_name, sequence): A UNIQUE constraint was added here to ensure no duplicate entries for the same stop on the same line.

CHECK Constraints:

lines(vehicle_type): Ensures this value is either 'rail' or 'bus'.

stop_events(passengers_on): Ensures the count is not negative (>= 0).

stop_events(passengers_off): Ensures the count is not negative (>= 0).

line_stops(sequence): Ensures the stop order is a positive number (> 0).

line_stops(time_offset_minutes): Ensures the time offset is not negative (>= 0).

3. Complex Query: Which query was hardest? Why?

Q10 (Stops with above-average boardings) was the most complex.

Why?
It requires a subquery or a Common Table Expression (CTE) to first calculate the overall average, and then compare every individual stop's total against that calculated average. This two-step aggregation process (GROUP BY first, then a WHERE ... > (SELECT AVG(...) ...) second) makes it more complex than a simple GROUP BY or JOIN.

4. Foreign Keys: Give example of invalid data they prevent

Foreign keys enforce "referential integrity."

Example:
The FOREIGN KEY (trip_id) REFERENCES trips(trip_id) on the stop_events table prevents this invalid data:

It would block an attempt to INSERT a new stop_event with a trip_id of 'T9999' if the trip_id 'T9999' does not already exist in the trips table. This prevents "orphaned" records.

5. When Relational: Why is SQL good for this domain?

SQL is excellent for this domain for two main reasons:

* High Structure & Relationships: The data is highly relational. Lines have stops, trips belong to lines, and events belong to trips. SQL is built to join and query these relationships efficiently.

* Data Integrity (ACID): A transit system needs strong data integrity. We need FOREIGN KEY constraints to ensure a stop_event can't exist without a valid trip, and CHECK constraints to ensure passenger counts are never negative. SQL databases enforce these rules automatically.