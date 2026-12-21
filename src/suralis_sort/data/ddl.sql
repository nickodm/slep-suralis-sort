PRAGMA user_version = 1;

CREATE TABLE IF NOT EXISTS units (
    id INT PRIMARY KEY,
    name TEXT NOT NULL,
    address TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS client_numbers (
    id TEXT PRIMARY KEY,
    unit_id INT NOT NULL,

    CONSTRAINT fk_client_numbers__unit FOREIGN KEY (unit_id) REFERENCES units(id)
);

CREATE TABLE IF NOT EXISTS meter_numbers (
    id TEXT PRIMARY KEY,
    client_number_id TEXT NOT NULL,

    CONSTRAINT fk_meter_numbers__client_number
        FOREIGN KEY (client_number_id)
        REFERENCES client_numbers(id)
);

CREATE TABLE IF NOT EXISTS receipts (
    id TEXT PRIMARY KEY,
    unit_id INT NOT NULL,
    actual_read TEXT,
    previous_read TEXT,
    used REAL,
    client_number_id TEXT,
    meter_number_id TEXT,
    total_account INT,

    CONSTRAINT fk_receipt__unit FOREIGN KEY (unit_id) REFERENCES units(id),
    CONSTRAINT fk_receipt__client_number
        FOREIGN KEY (client_number_id)
        REFERENCES client_numbers(id),
    CONSTRAINT fk_receipt__meter_number
        FOREIGN KEY (meter_number_id)
        REFERENCES meter_numbers(id)
);
