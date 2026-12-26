BEGIN;

CREATE TABLE commune (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL
) STRICT;

CREATE TABLE unit (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    address TEXT NOT NULL,
    commune_id INTEGER NOT NULL,

    FOREIGN KEY (commune_id) REFERENCES commune(id)
) STRICT;

CREATE TABLE service (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL
) STRICT;

CREATE TABLE company (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    service_id INTEGER NOT NULL,

    UNIQUE (service_id, name),
    FOREIGN KEY (service_id) REFERENCES service(id)
) STRICT;

CREATE TABLE client (
    id INTEGER PRIMARY KEY,
    number TEXT NOT NULL,
    unit_id INTEGER NOT NULL,
    company_id INTEGER NOT NULL,

    UNIQUE (company_id, number),
    FOREIGN KEY (unit_id) REFERENCES unit(id),
    FOREIGN KEY (company_id) REFERENCES company(id)
) STRICT;

CREATE TABLE meter (
    id INTEGER PRIMARY KEY,
    number TEXT NOT NULL,
    client_id INTEGER NOT NULL,

    UNIQUE (client_id, number),
    FOREIGN KEY (client_id) REFERENCES client(id)
) STRICT;

CREATE TABLE receipt (
    id INTEGER PRIMARY KEY,
    receipt_number TEXT NOT NULL,
    current_read_date TEXT NOT NULL,
    previous_read_date TEXT NOT NULL,
    used REAL NOT NULL,
    total_account INT NOT NULL,
    meter_id INTEGER NOT NULL,

    UNIQUE (meter_id, receipt_number),
    FOREIGN KEY (meter_id) REFERENCES meter(id),
    CHECK (current_read_date IS date(current_read_date)),
    CHECK (previous_read_date IS date(previous_read_date)),
    CHECK (current_read_date >= previous_read_date),
    CHECK (used >= 0)
) STRICT;

CREATE VIEW v_unit_receipts AS
    SELECT
        r.*,
        c.id AS client_id,
        c.unit_id
    FROM receipt r
    INNER JOIN meter m ON m.id = r.meter_id
    INNER JOIN client c ON c.id = m.client_id;

CREATE VIEW v_unit_meters AS
    SELECT
        m.*, c.unit_id
    FROM meter m
    INNER JOIN client c ON c.id = m.client_id;

CREATE INDEX idx_client_unit ON client(unit_id);

PRAGMA user_version = 2;
COMMIT;
