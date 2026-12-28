-- Patient profile pictures. Adds one table; changes nothing else. Safe to run again.
CREATE TABLE IF NOT EXISTS patient_photos(patient_id INT PRIMARY KEY REFERENCES patients ON DELETE CASCADE,
  kind VARCHAR(20) NOT NULL, image BYTEA NOT NULL);
