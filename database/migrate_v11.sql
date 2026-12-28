-- Doctor pictures (own photo or a sample avatar). Adds one table; changes nothing else. Safe to run again.
CREATE TABLE IF NOT EXISTS doctor_photos(doctor_id INT PRIMARY KEY REFERENCES doctors ON DELETE CASCADE,
    preset VARCHAR(20), kind VARCHAR(20), image BYTEA);
