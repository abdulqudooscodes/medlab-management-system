-- Payment screenshots. Run after migrate_v3. Safe to run again.
CREATE TABLE IF NOT EXISTS payment_proofs(
    appointment_id INT PRIMARY KEY REFERENCES appointments ON DELETE CASCADE,
    kind VARCHAR(20) NOT NULL,
    image BYTEA NOT NULL
);
