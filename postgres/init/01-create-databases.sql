-- Runs once, when the database volume is first created.
-- Each microservice gets its OWN database, so neither service
-- can read or change the other's tables directly. They may
-- only talk to each other through their APIs.

CREATE DATABASE inventory_db;
CREATE DATABASE shipment_db;
CREATE DATABASE auth_db;
CREATE DATABASE notification_db;
