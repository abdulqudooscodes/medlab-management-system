-- Lab hours, holidays, doctors and test timings. Run after migrate_v3. Safe to run again.
CREATE TABLE IF NOT EXISTS lab_hours(weekday INT PRIMARY KEY, opens TIME, closes TIME);
-- 0 = Monday. Empty times = closed. Starting values only: change them in the app.
INSERT INTO lab_hours SELECT d, CASE WHEN d < 6 THEN TIME '08:00' END,
    CASE WHEN d < 6 THEN TIME '20:00' END FROM generate_series(0,6) d
    ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS closed_dates(day DATE PRIMARY KEY, reason VARCHAR(100));
CREATE TABLE IF NOT EXISTS doctors(doctor_id SERIAL PRIMARY KEY, name VARCHAR(120) NOT NULL,
    specialty VARCHAR(100), weekdays INT[] NOT NULL, starts TIME NOT NULL, ends TIME NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE);
ALTER TABLE tests ADD COLUMN IF NOT EXISTS from_time TIME, ADD COLUMN IF NOT EXISTS to_time TIME,
    ADD COLUMN IF NOT EXISTS report_hours INT, ADD COLUMN IF NOT EXISTS preparation VARCHAR(200);
ALTER TABLE appointments ADD COLUMN IF NOT EXISTS doctor_id INT REFERENCES doctors;
-- Patients per hour. 0 = no limit.
CREATE TABLE IF NOT EXISTS lab_settings(id INT PRIMARY KEY, per_hour INT NOT NULL DEFAULT 0);
INSERT INTO lab_settings(id) VALUES (1) ON CONFLICT DO NOTHING;
