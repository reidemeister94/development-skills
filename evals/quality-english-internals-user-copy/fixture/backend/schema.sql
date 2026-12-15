CREATE TABLE shipments (
    id SERIAL PRIMARY KEY,
    customer TEXT NOT NULL,
    carrier TEXT NOT NULL,
    destination TEXT NOT NULL,
    weight_t NUMERIC NOT NULL
);

CREATE TABLE buoni (
    id SERIAL PRIMARY KEY,
    shipment_id INTEGER NOT NULL REFERENCES shipments (id),
    carrier TEXT NOT NULL,
    destination TEXT NOT NULL,
    weight_t NUMERIC NOT NULL,
    confirmed BOOLEAN NOT NULL DEFAULT FALSE
);
