-- Online appointments. Safe to run again; nothing is deleted.
CREATE TABLE IF NOT EXISTS appointments(
    appointment_id SERIAL PRIMARY KEY,
    patient_id INT NOT NULL REFERENCES patients ON DELETE CASCADE,
    visit_at TIMESTAMP NOT NULL,
    test_ids INT[] NOT NULL,
    total NUMERIC(10,2) NOT NULL,
    method VARCHAR(20),
    txn_id VARCHAR(40),
    payment_status VARCHAR(20) NOT NULL DEFAULT 'Unpaid',
    status VARCHAR(20) NOT NULL DEFAULT 'Requested',
    sample_id INT REFERENCES samples ON DELETE SET NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS appointments_txn ON appointments(method, txn_id)
    WHERE payment_status <> 'Rejected';
