-- This table stores validated canonical support tickets.
-- Grain: One row represents one accepted canonical ticket.
-- The table is created and maintained by src/validate_data.py.

SELECT *
FROM fact_tickets
LIMIT 0;
