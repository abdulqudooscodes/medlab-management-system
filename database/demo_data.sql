-- Demo data for a NEW, EMPTY database only. Login: admin / Demo@12345
INSERT INTO users(full_name,username,password_hash,role) VALUES('Admin User','admin','scrypt:32768:8:1$Hg0oP0m2ZqxOmS1e$99a0cb450703f5a5a41fd6844c95fa0d595d88d01ae3f75a36c096790e6faeb135a3222249dd2fddc2e281048b3e34e2a8e46e2310160e42644a255486f1988e','admin');
INSERT INTO patients(full_name,gender,date_of_birth,phone) SELECT 'Demo Patient '||i, CASE WHEN i%2=0 THEN 'Female' ELSE 'Male' END, DATE '1990-01-01'+i*200, '0300-000000'||(i%10) FROM generate_series(1,24) i;
INSERT INTO tests(test_code,test_name,price) VALUES('CBC','Complete Blood Count',800),('BSF','Blood Sugar Fasting',300),('LIP','Lipid Profile',1500),('URE','Urine R/E',400),('LFT','Liver Function Test',1400);
INSERT INTO samples(sample_code,patient_id,specimen_type,current_status,collection_date)
SELECT 'LAB-DEMO-'||(1000+i), 1+i%24, (ARRAY['Blood','Urine','Blood','Swab'])[1+i%4],
(ARRAY['Registered','Collected','Received at Laboratory','Under Testing','Testing Completed','Report Ready','Delivered','Delivered','Report Ready','Under Testing'])[1+(i*7)%10],
now()-(floor(360*power((61-i)/61.0,1.5)+(i*13)%17)||' days')::interval FROM generate_series(1,60) i;
INSERT INTO sample_tests(sample_id,test_id,test_status) SELECT sample_id, 1+(sample_id*sample_id)%5, CASE WHEN current_status IN('Testing Completed','Report Ready','Delivered') THEN 'Completed' WHEN current_status='Under Testing' THEN 'In Progress' ELSE 'Pending' END FROM samples;
INSERT INTO test_results(sample_test_id,result_value,unit,reference_range,entered_by,verified_by,verified_at) SELECT st.sample_test_id,'Normal','-','Demo',1,1,s.collection_date+interval '20 hours' FROM sample_tests st JOIN samples s USING(sample_id) WHERE s.current_status IN('Report Ready','Delivered');
