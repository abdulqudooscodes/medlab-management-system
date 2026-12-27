-- Keeps each test's price with the sample, so old receipts never change.
-- Safe to run again; nothing is deleted.
ALTER TABLE sample_tests ADD COLUMN IF NOT EXISTS price NUMERIC(10,2);
UPDATE sample_tests st SET price = t.price FROM tests t
    WHERE t.test_id = st.test_id AND st.price IS NULL;
CREATE OR REPLACE FUNCTION set_sample_test_price() RETURNS trigger AS $$
BEGIN
    IF NEW.price IS NULL THEN
        SELECT price INTO NEW.price FROM tests WHERE test_id = NEW.test_id;
    END IF;
    RETURN NEW;
END $$ LANGUAGE plpgsql;
CREATE OR REPLACE TRIGGER sample_test_price BEFORE INSERT ON sample_tests
    FOR EACH ROW EXECUTE FUNCTION set_sample_test_price();

-- Portal patients without an email on file get their sign-up email.
UPDATE patients p SET email = a.email FROM patient_portal a
    WHERE a.patient_id = p.patient_id AND a.email IS NOT NULL
      AND COALESCE(p.email, '') = '';
