-- MEDLAB upgrade. Run once on an existing database (safe to run again).
-- Nothing is deleted. Take a backup first.
BEGIN;

CREATE TABLE IF NOT EXISTS result_corrections(
    correction_id SERIAL PRIMARY KEY,
    sample_test_id INT NOT NULL REFERENCES sample_tests ON DELETE CASCADE,
    result_value TEXT NOT NULL,
    unit VARCHAR(50),
    reference_range VARCHAR(100),
    remarks TEXT,
    entered_by INT REFERENCES users,
    entered_at TIMESTAMP,
    verified_by INT REFERENCES users,
    verified_at TIMESTAMP,
    reason TEXT NOT NULL,
    rejected_by INT REFERENCES users,
    rejected_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS patient_portal(
    patient_id INT PRIMARY KEY REFERENCES patients ON DELETE CASCADE,
    email VARCHAR(120) UNIQUE,
    password_hash TEXT,
    code_hash TEXT,
    code_expires_at TIMESTAMP
);

-- Move samples that are stuck at "Received at Laboratory" although
-- all of their tests are already completed.
WITH progress AS (
    SELECT s.sample_id,
           CASE WHEN COUNT(*) = COUNT(tr.verified_at)
                THEN 'Report Ready' ELSE 'Testing Completed' END AS new_status
    FROM samples s
    JOIN sample_tests st ON st.sample_id = s.sample_id
                        AND st.test_status <> 'Cancelled'
    LEFT JOIN test_results tr ON tr.sample_test_id = st.sample_test_id
    WHERE s.current_status = 'Received at Laboratory'
    GROUP BY s.sample_id
    HAVING bool_and(st.test_status = 'Completed')
), moved AS (
    UPDATE samples s
    SET current_status = progress.new_status
    FROM progress
    WHERE s.sample_id = progress.sample_id
    RETURNING s.sample_id, s.current_status
)
INSERT INTO sample_status_history(sample_id, old_status, new_status, remarks)
SELECT sample_id, 'Received at Laboratory', current_status,
       'Corrected by database upgrade.'
FROM moved;

COMMIT;
