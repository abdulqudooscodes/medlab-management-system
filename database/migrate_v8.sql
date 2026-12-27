-- Test defaults, booked prices, shared family email. Safe to run again.
ALTER TABLE tests ADD COLUMN IF NOT EXISTS unit VARCHAR(40),
    ADD COLUMN IF NOT EXISTS ref_male VARCHAR(80), ADD COLUMN IF NOT EXISTS ref_female VARCHAR(80);
ALTER TABLE appointments ADD COLUMN IF NOT EXISTS prices NUMERIC(10,2)[];
ALTER TABLE patient_portal DROP CONSTRAINT IF EXISTS patient_portal_email_key;
