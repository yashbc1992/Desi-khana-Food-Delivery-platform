-- Desi Khana — PostgreSQL Init Script
-- Creates one database per microservice (true microservice pattern)
-- Runs once when the postgres container first starts

CREATE DATABASE orders_db;
CREATE DATABASE payments_db;
CREATE DATABASE notifications_db;
CREATE DATABASE deliveries_db;

GRANT ALL PRIVILEGES ON DATABASE orders_db TO desikhana;
GRANT ALL PRIVILEGES ON DATABASE payments_db TO desikhana;
GRANT ALL PRIVILEGES ON DATABASE notifications_db TO desikhana;
GRANT ALL PRIVILEGES ON DATABASE deliveries_db TO desikhana;
