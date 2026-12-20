-- ============================================================================
-- AIDB-H 6-Department Multi-Schema Hospital Database DDL + Seed Data
-- Schemas: hbys, lis, pharmacy, radiology, finance, cdw
-- ============================================================================

BEGIN;

CREATE SCHEMA IF NOT EXISTS hbys;
CREATE SCHEMA IF NOT EXISTS lis;
CREATE SCHEMA IF NOT EXISTS pharmacy;
CREATE SCHEMA IF NOT EXISTS radiology;
CREATE SCHEMA IF NOT EXISTS finance;
CREATE SCHEMA IF NOT EXISTS cdw;

-- 1) HBYS (Çekirdek Klinik DB)
CREATE TABLE IF NOT EXISTS hbys.patients (
    patient_id   INTEGER PRIMARY KEY,
    full_name    VARCHAR(120) NOT NULL,
    tckn         VARCHAR(11) NOT NULL UNIQUE,
    birth_date   DATE NOT NULL,
    gender       VARCHAR(10) NOT NULL,
    city         VARCHAR(60) NOT NULL,
    phone        VARCHAR(20)
);

CREATE TABLE IF NOT EXISTS hbys.admissions (
    admission_id     INTEGER PRIMARY KEY,
    patient_id       INTEGER NOT NULL REFERENCES hbys.patients(patient_id),
    department       VARCHAR(80) NOT NULL,
    admit_date       DATE NOT NULL,
    discharge_date   DATE,
    discharge_status VARCHAR(30) NOT NULL
);

CREATE TABLE IF NOT EXISTS hbys.diagnoses_icd (
    diag_id        INTEGER PRIMARY KEY,
    admission_id   INTEGER NOT NULL REFERENCES hbys.admissions(admission_id),
    icd10_code     VARCHAR(10) NOT NULL,
    snomed_code    VARCHAR(20) NOT NULL,
    diagnosis_name VARCHAR(200) NOT NULL
);

-- 2) LIS (Laboratuvar Bilgi Sistemi)
CREATE TABLE IF NOT EXISTS lis.test_catalog (
    test_code   VARCHAR(20) PRIMARY KEY,
    test_name   VARCHAR(100) NOT NULL,
    category    VARCHAR(60) NOT NULL
);

CREATE TABLE IF NOT EXISTS lis.lab_results (
    result_id    INTEGER PRIMARY KEY,
    patient_id   INTEGER NOT NULL,
    test_code    VARCHAR(20) NOT NULL REFERENCES lis.test_catalog(test_code),
    test_name    VARCHAR(100) NOT NULL,
    result_value NUMERIC(10, 2) NOT NULL,
    unit         VARCHAR(25) NOT NULL,
    ref_min      NUMERIC(10, 2) NOT NULL,
    ref_max      NUMERIC(10, 2) NOT NULL,
    is_panic     BOOLEAN NOT NULL DEFAULT FALSE,
    test_date    DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS lis.lab_kit_inventory (
    kit_id        INTEGER PRIMARY KEY,
    kit_name      VARCHAR(140) NOT NULL,
    stock_count   INTEGER NOT NULL,
    min_threshold INTEGER NOT NULL,
    expiry_date   DATE NOT NULL
);

-- 3) PHARMACY (Eczane & İlaç Stok DB)
CREATE TABLE IF NOT EXISTS pharmacy.prescriptions (
    rx_id             INTEGER PRIMARY KEY,
    patient_id        INTEGER NOT NULL,
    admission_id      INTEGER NOT NULL,
    drug_name         VARCHAR(140) NOT NULL,
    active_ingredient VARCHAR(100) NOT NULL,
    dosage            VARCHAR(40) NOT NULL,
    frequency         VARCHAR(40) NOT NULL,
    prescribed_date   DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS pharmacy.drug_interactions (
    interaction_id SERIAL PRIMARY KEY,
    drug_a         VARCHAR(140) NOT NULL,
    drug_b         VARCHAR(140) NOT NULL,
    severity       VARCHAR(20) NOT NULL,
    warning_text   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pharmacy.pharmacy_stock (
    stock_id       INTEGER PRIMARY KEY,
    drug_name      VARCHAR(140) NOT NULL,
    quantity       INTEGER NOT NULL,
    critical_level INTEGER NOT NULL
);

-- 4) RADIOLOGY (PACS / RIS)
CREATE TABLE IF NOT EXISTS radiology.radiology_reports (
    report_id     INTEGER PRIMARY KEY,
    patient_id    INTEGER NOT NULL,
    modality      VARCHAR(20) NOT NULL,
    body_part     VARCHAR(80) NOT NULL,
    findings_text TEXT NOT NULL,
    impression    TEXT NOT NULL,
    report_date   DATE NOT NULL
);

-- 5) FINANCE (Finans & SGK Faturalandırma DB)
CREATE TABLE IF NOT EXISTS finance.billing_records (
    bill_id        INTEGER PRIMARY KEY,
    admission_id   INTEGER NOT NULL,
    patient_id     INTEGER NOT NULL,
    department     VARCHAR(80) NOT NULL,
    total_cost     NUMERIC(12, 2) NOT NULL,
    sgk_coverage   NUMERIC(12, 2) NOT NULL,
    patient_share  NUMERIC(12, 2) NOT NULL,
    payment_status VARCHAR(30) NOT NULL,
    billing_date   DATE NOT NULL
);

-- 6) CDW (Klinik Veri Ambarı - Anonim İstatistik & Epidemiyoloji)
CREATE TABLE IF NOT EXISTS cdw.anonymized_cohort (
    cohort_id           INTEGER PRIMARY KEY,
    age_group           VARCHAR(20) NOT NULL,
    gender              VARCHAR(10) NOT NULL,
    city                VARCHAR(60) NOT NULL,
    icd10_code          VARCHAR(10) NOT NULL,
    diagnosis_name      VARCHAR(200) NOT NULL,
    avg_hba1c           NUMERIC(5, 2),
    length_of_stay_days INTEGER NOT NULL,
    total_cost          NUMERIC(12, 2) NOT NULL
);

-- Clean existing seed rows for idempotent reloads
TRUNCATE hbys.diagnoses_icd, hbys.admissions, hbys.patients,
         lis.lab_results, lis.test_catalog, lis.lab_kit_inventory,
         pharmacy.prescriptions, pharmacy.drug_interactions, pharmacy.pharmacy_stock,
         radiology.radiology_reports, finance.billing_records, cdw.anonymized_cohort
         RESTART IDENTITY CASCADE;

INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (1, 'Ahmet Yılmaz', '13948271661', '1968-03-14', 'E', 'Mersin', '05324182291');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (2, 'Fatma Kaya', '24819304512', '1974-07-22', 'K', 'Ankara', '05428193340');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (3, 'Mehmet Demir', '31984726103', '1959-11-05', 'E', 'İstanbul', '05356104482');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (4, 'Ayşe Çelik', '48271639424', '1982-01-19', 'K', 'İzmir', '05059217733');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (5, 'Mustafa Şahin', '52739184635', '1953-09-30', 'E', 'Adana', '05337428819');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (6, 'Zeynep Yıldız', '61829473546', '1991-05-11', 'K', 'Mersin', '05442196605');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (7, 'Ali Öztürk', '73918264557', '1964-12-03', 'E', 'Bursa', '05368812247');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (8, 'Emine Aydın', '84629173568', '1978-08-27', 'K', 'Antalya', '05553201194');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (9, 'Hüseyin Özdemir', '91728364579', '1949-04-16', 'E', 'Konya', '05329984410');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (10, 'Hatice Arslan', '19283746580', '1986-02-09', 'K', 'Gaziantep', '05436129981');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (11, 'İbrahim Doğan', '28374659191', '1961-06-25', 'E', 'Mersin', '05375143326');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (12, 'Elif Kılıç', '37465918202', '1995-10-14', 'K', 'Eskişehir', '05064821170');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (13, 'Murat Aslan', '46591827313', '1971-03-29', 'E', 'Ankara', '05332176654');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (14, 'Merve Çetin', '55918273624', '1988-11-18', 'K', 'İstanbul', '05419382215');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (15, 'Hasan Kara', '64827361935', '1956-07-07', 'E', 'Adana', '05387415592');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (16, 'Selin Koç', '73916254846', '1980-09-12', 'K', 'İzmir', '05538294461');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (17, 'Emre Kurt', '82736451957', '1966-01-21', 'E', 'Mersin', '05346291108');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (18, 'Büşra Özkan', '91827364568', '1993-04-04', 'K', 'Antalya', '05453187729');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (19, 'Kemal Şimşek', '16273849579', '1951-12-19', 'E', 'Bursa', '05327193384');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (20, 'Derya Polat', '27384951680', '1976-08-08', 'K', 'Mersin', '05076128843');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (21, 'Yusuf Erdoğan', '38495162791', '1963-05-23', 'E', 'Ankara', '05394127765');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (22, 'Esra Aksoy', '49516273802', '1984-02-15', 'K', 'İstanbul', '05468291132');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (23, 'Ömer Güneş', '51627384913', '1958-10-02', 'E', 'Adana', '05315284479');
INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (24, 'Ceren Yavuz', '62738495124', '1990-06-30', 'K', 'İzmir', '05529146601');
INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ('GLU-F', 'Açlık Kan Şekeri', 'Biyokimya');
INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ('HBA1C', 'HbA1c', 'Biyokimya');
INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ('TROP-I', 'Troponin I (Yüksek Duyarlıklı)', 'Kardiyak Belirteç');
INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ('CRP', 'C-Reaktif Protein (CRP)', 'İnflamasyon');
INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ('WBC', 'Lökosit (WBC)', 'Hematoloji');
INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ('HGB', 'Hemoglobin', 'Hematoloji');
INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ('CREA', 'Serum Kreatinin', 'Biyokimya');
INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ('K', 'Serum Potasyum (K+)', 'Elektrolit');
INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ('ALT', 'ALT (SGPT)', 'Karaciğer Fonksiyon');
INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ('AST', 'AST (SGOT)', 'Karaciğer Fonksiyon');
INSERT INTO lis.lab_kit_inventory (kit_id, kit_name, stock_count, min_threshold, expiry_date) VALUES (1, 'HbA1c HPLC Reaktif Kiti (500 Test)', 14, 20, '2027-02-15');
INSERT INTO lis.lab_kit_inventory (kit_id, kit_name, stock_count, min_threshold, expiry_date) VALUES (2, 'Yüksek Duyarlıklı Troponin I Kiti', 8, 15, '2026-12-30');
INSERT INTO lis.lab_kit_inventory (kit_id, kit_name, stock_count, min_threshold, expiry_date) VALUES (3, 'CRP Türbidimetrik Reaktif', 42, 25, '2027-06-10');
INSERT INTO lis.lab_kit_inventory (kit_id, kit_name, stock_count, min_threshold, expiry_date) VALUES (4, 'Tam Kan Sayımı (Hemogram) Dilüent', 11, 20, '2027-01-20');
INSERT INTO lis.lab_kit_inventory (kit_id, kit_name, stock_count, min_threshold, expiry_date) VALUES (5, 'Serum Kreatinin Enzimatik Kit', 35, 15, '2027-08-01');
INSERT INTO lis.lab_kit_inventory (kit_id, kit_name, stock_count, min_threshold, expiry_date) VALUES (6, 'Elektrolit (Na/K/Cl) Kalibrasyon Kiti', 6, 12, '2027-01-05');
INSERT INTO lis.lab_kit_inventory (kit_id, kit_name, stock_count, min_threshold, expiry_date) VALUES (7, 'Karaciğer Paneli (ALT/AST/GGT) Kiti', 28, 15, '2027-05-18');
INSERT INTO lis.lab_kit_inventory (kit_id, kit_name, stock_count, min_threshold, expiry_date) VALUES (8, 'Kan Kültürü Aerobik/Anaerobik Şişe Seti', 9, 25, '2027-03-11');
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (1, 'Metformin 1000 mg Film Tablet', 420, 100);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (2, 'Ramipril 5 mg Tablet', 85, 100);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (3, 'Seftriakson 1 g IV Flakon', 32, 60);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (4, 'Amoksisilin/Klavulanik asit 1000 mg', 240, 80);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (5, 'Meropenem 1 g IV Flakon', 14, 40);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (6, 'Varfarin Sodyum 5 mg Tablet', 65, 50);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (7, 'Asetilsalisilik Asit (Aspirin) 100 mg', 510, 120);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (8, 'Furosemid 40 mg Ampul', 28, 50);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (9, 'İnsülin Glargin 100 U/mL Kalem', 19, 35);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (10, 'Atorvastatin 40 mg Tablet', 195, 70);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (11, 'Klaritromisin 500 mg Tablet', 44, 50);
INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES (12, 'Salbutamol 100 mcg İnhaler', 22, 40);
INSERT INTO pharmacy.drug_interactions (drug_a, drug_b, severity, warning_text) VALUES ('Varfarin Sodyum 5 mg Tablet', 'Asetilsalisilik Asit (Aspirin) 100 mg', 'YÜKSEK', 'Ciddi gastrointestinal ve intrakraniyal kanama riski artar; yakın INR takibi zorunludur.');
INSERT INTO pharmacy.drug_interactions (drug_a, drug_b, severity, warning_text) VALUES ('Ramipril 5 mg Tablet', 'Spironolakton 25 mg Tablet', 'YÜKSEK', 'Hayatı tehdit eden hiperkalemi (yüksek potasyum) riski; serum K+ ve kreatinin izlenmelidir.');
INSERT INTO pharmacy.drug_interactions (drug_a, drug_b, severity, warning_text) VALUES ('Metformin 1000 mg Film Tablet', 'İyotlu Kontrast Madde (BT)', 'YÜKSEK', 'Laktik asidoz ve kontrast nefropatisi riski; eGFR < 45 ise işlem öncesi 48 saat kesilmelidir.');
INSERT INTO pharmacy.drug_interactions (drug_a, drug_b, severity, warning_text) VALUES ('Klaritromisin 500 mg Tablet', 'Atorvastatin 40 mg Tablet', 'YÜKSEK', 'CYP3A4 inhibisyonu sonucu rabdomiyoliz ve miyopati riski belirgin artar.');
INSERT INTO pharmacy.drug_interactions (drug_a, drug_b, severity, warning_text) VALUES ('Furosemid 40 mg Ampul', 'Gentamisin 80 mg Ampul', 'ORTA', 'Ototoksisite ve nefrotoksisite riskinde sinerjik artış görülebilir.');
INSERT INTO pharmacy.drug_interactions (drug_a, drug_b, severity, warning_text) VALUES ('Ramipril 5 mg Tablet', 'İbuprofen 400 mg Tablet', 'ORTA', 'Antihipertansif etki azalır ve akut böbrek hasarı (ABH) riski artar.');
INSERT INTO pharmacy.drug_interactions (drug_a, drug_b, severity, warning_text) VALUES ('Metformin 1000 mg Film Tablet', 'İnsülin Glargin 100 U/mL Kalem', 'DÜŞÜK', 'Hipoglisemi riski artabilir; düzenli kan şekeri takibi önerilir.');
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (1, 1, 'Kardiyoloji', '2026-07-11', '2026-07-17', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (1, 1, 'I10', '59621000', 'Esansiyel hipertansiyon');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (1, 1, 'HBA1C', 'HbA1c', 6.5, '%', 4.0, 5.7, FALSE, '2026-07-11');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (2, 1, 'GLU-F', 'Açlık Kan Şekeri', 131.6, 'mg/dL', 70.0, 100.0, FALSE, '2026-07-11');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (1, 1, 1, 'Ramipril 5 mg Tablet', 'Ramipril', '5 mg', '1x1', '2026-07-11');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (1, 1, 'BT', 'Toraks', 'Sağ alt lobda hava bronkogramları içeren konsolidasyon alanı ve minimal plevral kalınlaşma izlendi.', 'Sağ alt lob pnömonisi ile uyumlu bulgular (J18).', '2026-07-11');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (1, 1, 1, 'Kardiyoloji', 16423.02, 13696.75, 2726.27, 'SGK ONAY BEKLİYOR', '2026-07-17');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (1, '40-59', 'E', 'Mersin', 'I10', 'Esansiyel hipertansiyon', 6.5, 6, 16423.02);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (2, 2, 'Kardiyoloji', '2026-09-24', '2026-10-02', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (2, 2, 'I21', '57054005', 'Akut miyokard enfarktüsü');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (3, 2, 'I10', '59621000', 'Esansiyel hipertansiyon');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (3, 2, 'HBA1C', 'HbA1c', 6.7, '%', 4.0, 5.7, FALSE, '2026-09-24');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (4, 2, 'GLU-F', 'Açlık Kan Şekeri', 120.9, 'mg/dL', 70.0, 100.0, FALSE, '2026-09-24');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (5, 2, 'TROP-I', 'Troponin I (Yüksek Duyarlıklı)', 9.55, 'ng/mL', 0.0, 0.04, TRUE, '2026-09-24');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (2, 2, 2, 'Asetilsalisilik Asit (Aspirin) 100 mg', 'Asetilsalisilik Asit', '100 mg', '1x1', '2026-09-24');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (3, 2, 2, 'Atorvastatin 40 mg Tablet', 'Atorvastatin', '40 mg', '1x1', '2026-09-24');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (2, 2, 'MR', 'Kraniyal (Beyin)', 'Sol MCA sulama alanında difüzyon kısıtlılığı gösteren akut iskemik enfarkt alanı saptandı.', 'Akut sol MCA iskemik inme (I63).', '2026-09-24');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (2, 2, 2, 'Kardiyoloji', 21429.79, 17653.84, 3775.95, 'ÖDENDİ', '2026-10-02');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (2, '40-59', 'K', 'Ankara', 'I21', 'Akut miyokard enfarktüsü', 6.7, 8, 21429.79);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (3, 3, 'Kardiyoloji', '2026-10-04', '2026-10-17', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (4, 3, 'I50', '84114007', 'Kalp yetmezliği');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (6, 3, 'HBA1C', 'HbA1c', 6.5, '%', 4.0, 5.7, FALSE, '2026-10-04');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (7, 3, 'GLU-F', 'Açlık Kan Şekeri', 86.1, 'mg/dL', 70.0, 100.0, FALSE, '2026-10-04');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (8, 3, 'TROP-I', 'Troponin I (Yüksek Duyarlıklı)', 18.33, 'ng/mL', 0.0, 0.04, TRUE, '2026-10-04');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (4, 3, 3, 'Furosemid 40 mg Ampul', 'Furosemid', '40 mg', '1x1', '2026-10-04');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (5, 3, 3, 'Ramipril 5 mg Tablet', 'Ramipril', '5 mg', '1x1', '2026-10-04');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (3, 3, 'Röntgen', 'Akciğer (PA)', 'Kardiyotorasik indeks artmış (>0.55), bilateral alt zonlarda interstisyel konjesyon ve Kerley B çizgileri mevcut.', 'Konjestif kalp yetmezliği ve pulmoner ödem bulguları (I50).', '2026-10-04');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (3, 3, 3, 'Kardiyoloji', 15064.59, 12757.42, 2307.17, 'ÖDENDİ', '2026-10-17');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (3, '60-74', 'E', 'İstanbul', 'I50', 'Kalp yetmezliği', 6.5, 13, 15064.59);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (4, 3, 'Göğüs Hastalıkları', '2026-08-01', '2026-08-06', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (5, 4, 'J45', '195967001', 'Bronşiyal astım');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (9, 3, 'HBA1C', 'HbA1c', 5.9, '%', 4.0, 5.7, FALSE, '2026-08-01');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (10, 3, 'GLU-F', 'Açlık Kan Şekeri', 117.2, 'mg/dL', 70.0, 100.0, FALSE, '2026-08-01');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (6, 3, 4, 'Salbutamol 100 mcg İnhaler', 'Salbutamol', '100 mcg', 'PRN', '2026-08-01');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (4, 3, 'USG', 'Abdomen (Batın)', 'Karaciğer parankim ekojenitesi grade 2 artmış; bilateral böbrek parankim kalınlığı incelmiş (9 mm).', 'Grade 2 hepatosteatoz ve kronik renal parankimal hastalık (N18).', '2026-08-01');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (4, 4, 3, 'Göğüs Hastalıkları', 4661.12, 3992.07, 669.05, 'ÖDENDİ', '2026-08-06');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (4, '60-74', 'E', 'İstanbul', 'J45', 'Bronşiyal astım', 5.9, 5, 4661.12);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (5, 4, 'Göğüs Hastalıkları', '2026-10-24', '2026-10-26', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (6, 5, 'J18', '233604007', 'Toplum kökenli pnömoni');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (7, 5, 'I10', '59621000', 'Esansiyel hipertansiyon');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (11, 4, 'HBA1C', 'HbA1c', 6.8, '%', 4.0, 5.7, FALSE, '2026-10-24');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (12, 4, 'GLU-F', 'Açlık Kan Şekeri', 130.1, 'mg/dL', 70.0, 100.0, FALSE, '2026-10-24');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (13, 4, 'CRP', 'C-Reaktif Protein (CRP)', 268.8, 'mg/L', 0.0, 5.0, TRUE, '2026-10-24');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (14, 4, 'WBC', 'Lökosit (WBC)', 23.0, '10^3/µL', 4.0, 10.5, TRUE, '2026-10-24');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (7, 4, 5, 'Seftriakson 1 g IV Flakon', 'Seftriakson', '1 g', '2x1', '2026-10-24');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (8, 4, 5, 'Klaritromisin 500 mg Tablet', 'Klaritromisin', '500 mg', '2x1', '2026-10-24');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (5, 4, 'BT', 'Toraks (Kontrastlı)', 'Sağ ana pulmoner arter dalında lümen içi dolum defekti mevcut; sağ ventrikül hafif dilate.', 'Akut pulmoner emboli ile uyumlu görünüm.', '2026-10-24');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (5, 5, 4, 'Göğüs Hastalıkları', 8067.35, 6416.01, 1651.34, 'ÖDENDİ', '2026-10-26');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (5, '40-59', 'K', 'İzmir', 'J18', 'Toplum kökenli pnömoni', 6.8, 2, 8067.35);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (6, 5, 'Göğüs Hastalıkları', '2026-07-07', '2026-07-11', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (8, 6, 'J44', '13645005', 'KOAH (Kronik obstrüktif akciğer hastalığı)');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (15, 5, 'HBA1C', 'HbA1c', 5.9, '%', 4.0, 5.7, FALSE, '2026-07-07');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (16, 5, 'GLU-F', 'Açlık Kan Şekeri', 104.9, 'mg/dL', 70.0, 100.0, FALSE, '2026-07-07');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (9, 5, 6, 'Salbutamol 100 mcg İnhaler', 'Salbutamol', '200 mcg', '3x1', '2026-07-07');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (6, 5, 'MR', 'Lomber Vertebra', 'L4-L5 düzeyinde sol nöral forameni daraltan paramedian disk herniasyonu izlendi.', 'L4-L5 sol paramedian disk hernisi.', '2026-07-07');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (6, 6, 5, 'Göğüs Hastalıkları', 4917.93, 4158.33, 759.6, 'ÖDENDİ', '2026-07-11');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (6, '60-74', 'E', 'Adana', 'J44', 'KOAH (Kronik obstrüktif akciğer hastalığı)', 5.9, 4, 4917.93);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (7, 6, 'Göğüs Hastalıkları', '2026-10-31', '2026-11-10', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (9, 7, 'J45', '195967001', 'Bronşiyal astım');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (17, 6, 'HBA1C', 'HbA1c', 5.9, '%', 4.0, 5.7, FALSE, '2026-10-31');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (18, 6, 'GLU-F', 'Açlık Kan Şekeri', 138.8, 'mg/dL', 70.0, 100.0, FALSE, '2026-10-31');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (10, 6, 7, 'Salbutamol 100 mcg İnhaler', 'Salbutamol', '100 mcg', 'PRN', '2026-10-31');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (7, 6, 'BT', 'Toraks', 'Her iki akciğerde yaygın sentrilobüler amfizem bülleri ve bronş duvar kalınlaşması saptandı.', 'İleri evre KOAH bulguları (J44).', '2026-10-31');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (7, 7, 6, 'Göğüs Hastalıkları', 14380.2, 12905.09, 1475.11, 'ÖDENDİ', '2026-11-10');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (7, '18-39', 'K', 'Mersin', 'J45', 'Bronşiyal astım', 5.9, 10, 14380.2);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (8, 6, 'Nöroloji', '2026-07-29', '2026-08-01', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (10, 8, 'I63', '422504002', 'İskemik inme (Serebral enfarktüs)');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (19, 6, 'HBA1C', 'HbA1c', 5.5, '%', 4.0, 5.7, FALSE, '2026-07-29');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (20, 6, 'GLU-F', 'Açlık Kan Şekeri', 125.8, 'mg/dL', 70.0, 100.0, FALSE, '2026-07-29');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (11, 6, 8, 'Varfarin Sodyum 5 mg Tablet', 'Varfarin Sodyum', '5 mg', '1x1', '2026-07-29');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (12, 6, 8, 'Asetilsalisilik Asit (Aspirin) 100 mg', 'Asetilsalisilik Asit', '100 mg', '1x1', '2026-07-29');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (8, 6, 'Röntgen', 'Akciğer (PA)', 'Sağ üst zonda 3.4 cm çapında spiküle konturlu kitle lezyonu ve hiler dolgunluk izlendi.', 'Malignite açısından şüpheli kitle; kontrastlı Toraks BT ve biyopsi önerilir (C34).', '2026-07-29');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (8, 8, 6, 'Nöroloji', 5369.39, 4673.12, 696.27, 'SGK ONAY BEKLİYOR', '2026-08-01');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (8, '18-39', 'K', 'Mersin', 'I63', 'İskemik inme (Serebral enfarktüs)', 5.5, 3, 5369.39);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (9, 7, 'Nefroloji', '2026-06-10', '2026-06-12', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (11, 9, 'N18', '709044004', 'Kronik böbrek yetmezliği (Evre 3-4)');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (21, 7, 'HBA1C', 'HbA1c', 6.8, '%', 4.0, 5.7, FALSE, '2026-06-10');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (22, 7, 'GLU-F', 'Açlık Kan Şekeri', 124.9, 'mg/dL', 70.0, 100.0, FALSE, '2026-06-10');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (23, 7, 'CREA', 'Serum Kreatinin', 4.72, 'mg/dL', 0.6, 1.2, TRUE, '2026-06-10');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (24, 7, 'K', 'Serum Potasyum (K+)', 5.8, 'mmol/L', 3.5, 5.1, FALSE, '2026-06-10');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (13, 7, 9, 'Furosemid 40 mg Ampul', 'Furosemid', '40 mg', '1x1', '2026-06-10');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (9, 7, 'BT', 'Toraks', 'Sağ alt lobda hava bronkogramları içeren konsolidasyon alanı ve minimal plevral kalınlaşma izlendi.', 'Sağ alt lob pnömonisi ile uyumlu bulgular (J18).', '2026-06-10');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (9, 9, 7, 'Nefroloji', 18135.84, 14569.34, 3566.5, 'SGK ONAY BEKLİYOR', '2026-06-12');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (9, '60-74', 'E', 'Bursa', 'N18', 'Kronik böbrek yetmezliği (Evre 3-4)', 6.8, 2, 18135.84);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (10, 8, 'Yoğun Bakım', '2026-08-19', '2026-08-29', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (12, 10, 'A41', '91302008', 'Sepsis');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (25, 8, 'HBA1C', 'HbA1c', 6.6, '%', 4.0, 5.7, FALSE, '2026-08-19');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (26, 8, 'GLU-F', 'Açlık Kan Şekeri', 133.0, 'mg/dL', 70.0, 100.0, FALSE, '2026-08-19');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (27, 8, 'CRP', 'C-Reaktif Protein (CRP)', 266.9, 'mg/L', 0.0, 5.0, TRUE, '2026-08-19');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (28, 8, 'WBC', 'Lökosit (WBC)', 23.8, '10^3/µL', 4.0, 10.5, TRUE, '2026-08-19');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (14, 8, 10, 'Meropenem 1 g IV Flakon', 'Meropenem', '1 g', '3x1', '2026-08-19');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (10, 8, 'MR', 'Kraniyal (Beyin)', 'Sol MCA sulama alanında difüzyon kısıtlılığı gösteren akut iskemik enfarkt alanı saptandı.', 'Akut sol MCA iskemik inme (I63).', '2026-08-19');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (10, 10, 8, 'Yoğun Bakım', 29861.53, 26727.01, 3134.52, 'ÖDENDİ', '2026-08-29');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (10, '40-59', 'K', 'Antalya', 'A41', 'Sepsis', 6.6, 10, 29861.53);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (11, 9, 'Nöroloji', '2026-10-01', '2026-10-03', 'SEVK');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (13, 11, 'I63', '422504002', 'İskemik inme (Serebral enfarktüs)');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (29, 9, 'HBA1C', 'HbA1c', 5.6, '%', 4.0, 5.7, FALSE, '2026-10-01');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (30, 9, 'GLU-F', 'Açlık Kan Şekeri', 98.7, 'mg/dL', 70.0, 100.0, FALSE, '2026-10-01');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (15, 9, 11, 'Varfarin Sodyum 5 mg Tablet', 'Varfarin Sodyum', '5 mg', '1x1', '2026-10-01');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (16, 9, 11, 'Asetilsalisilik Asit (Aspirin) 100 mg', 'Asetilsalisilik Asit', '100 mg', '1x1', '2026-10-01');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (11, 9, 'Röntgen', 'Akciğer (PA)', 'Kardiyotorasik indeks artmış (>0.55), bilateral alt zonlarda interstisyel konjesyon ve Kerley B çizgileri mevcut.', 'Konjestif kalp yetmezliği ve pulmoner ödem bulguları (I50).', '2026-10-01');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (11, 11, 9, 'Nöroloji', 14425.61, 12272.55, 2153.06, 'SGK ONAY BEKLİYOR', '2026-10-03');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (11, '75+', 'E', 'Konya', 'I63', 'İskemik inme (Serebral enfarktüs)', 5.6, 2, 14425.61);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (12, 9, 'Endokrinoloji', '2026-08-13', '2026-08-15', 'SEVK');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (14, 12, 'E11', '44054006', 'Tip 2 diabetes mellitus');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (15, 12, 'I10', '59621000', 'Esansiyel hipertansiyon');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (31, 9, 'HBA1C', 'HbA1c', 8.1, '%', 4.0, 5.7, FALSE, '2026-08-13');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (32, 9, 'GLU-F', 'Açlık Kan Şekeri', 217.0, 'mg/dL', 70.0, 100.0, FALSE, '2026-08-13');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (17, 9, 12, 'Metformin 1000 mg Film Tablet', 'Metformin HCl', '1000 mg', '2x1', '2026-08-13');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (18, 9, 12, 'İnsülin Glargin 100 U/mL Kalem', 'İnsülin Glargin', '18 Ünite', '1x1', '2026-08-13');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (12, 9, 'USG', 'Abdomen (Batın)', 'Karaciğer parankim ekojenitesi grade 2 artmış; bilateral böbrek parankim kalınlığı incelmiş (9 mm).', 'Grade 2 hepatosteatoz ve kronik renal parankimal hastalık (N18).', '2026-08-13');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (12, 12, 9, 'Endokrinoloji', 15185.59, 11404.51, 3781.08, 'ÖDENDİ', '2026-08-15');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (12, '75+', 'E', 'Konya', 'E11', 'Tip 2 diabetes mellitus', 8.1, 2, 15185.59);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (13, 10, 'Hematoloji', '2026-07-31', '2026-08-12', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (16, 13, 'D50', '87522002', 'Demir eksikliği anemisi');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (33, 10, 'HBA1C', 'HbA1c', 6.4, '%', 4.0, 5.7, FALSE, '2026-07-31');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (34, 10, 'GLU-F', 'Açlık Kan Şekeri', 126.1, 'mg/dL', 70.0, 100.0, FALSE, '2026-07-31');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (19, 10, 13, 'Amoksisilin/Klavulanik asit 1000 mg', 'Amoksisilin/Klavulanat', '1000 mg', '2x1', '2026-07-31');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (13, 10, 'BT', 'Toraks (Kontrastlı)', 'Sağ ana pulmoner arter dalında lümen içi dolum defekti mevcut; sağ ventrikül hafif dilate.', 'Akut pulmoner emboli ile uyumlu görünüm.', '2026-07-31');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (13, 13, 10, 'Hematoloji', 4653.04, 3756.39, 896.65, 'SGK ONAY BEKLİYOR', '2026-08-12');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (13, '40-59', 'K', 'Gaziantep', 'D50', 'Demir eksikliği anemisi', 6.4, 12, 4653.04);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (14, 11, 'Onkoloji', '2026-09-12', '2026-09-15', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (17, 14, 'C34', '254637007', 'Akciğer malign neoplazmı');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (35, 11, 'HBA1C', 'HbA1c', 5.3, '%', 4.0, 5.7, FALSE, '2026-09-12');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (36, 11, 'GLU-F', 'Açlık Kan Şekeri', 92.6, 'mg/dL', 70.0, 100.0, FALSE, '2026-09-12');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (20, 11, 14, 'Amoksisilin/Klavulanik asit 1000 mg', 'Amoksisilin/Klavulanat', '1000 mg', '2x1', '2026-09-12');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (14, 11, 'MR', 'Lomber Vertebra', 'L4-L5 düzeyinde sol nöral forameni daraltan paramedian disk herniasyonu izlendi.', 'L4-L5 sol paramedian disk hernisi.', '2026-09-12');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (14, 14, 11, 'Onkoloji', 12483.69, 10984.61, 1499.08, 'BEKLEMEDE', '2026-09-15');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (14, '60-74', 'E', 'Mersin', 'C34', 'Akciğer malign neoplazmı', 5.3, 3, 12483.69);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (15, 12, 'Endokrinoloji', '2026-08-27', '2026-09-02', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (18, 15, 'E11', '44054006', 'Tip 2 diabetes mellitus');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (19, 15, 'I10', '59621000', 'Esansiyel hipertansiyon');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (37, 12, 'HBA1C', 'HbA1c', 9.6, '%', 4.0, 5.7, FALSE, '2026-08-27');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (38, 12, 'GLU-F', 'Açlık Kan Şekeri', 319.3, 'mg/dL', 70.0, 100.0, FALSE, '2026-08-27');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (21, 12, 15, 'Metformin 1000 mg Film Tablet', 'Metformin HCl', '1000 mg', '2x1', '2026-08-27');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (22, 12, 15, 'İnsülin Glargin 100 U/mL Kalem', 'İnsülin Glargin', '18 Ünite', '1x1', '2026-08-27');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (15, 12, 'BT', 'Toraks', 'Her iki akciğerde yaygın sentrilobüler amfizem bülleri ve bronş duvar kalınlaşması saptandı.', 'İleri evre KOAH bulguları (J44).', '2026-08-27');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (15, 15, 12, 'Endokrinoloji', 4709.06, 3923.4, 785.66, 'SGK ONAY BEKLİYOR', '2026-09-02');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (15, '18-39', 'K', 'Eskişehir', 'E11', 'Tip 2 diabetes mellitus', 9.6, 6, 4709.06);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (16, 12, 'Kardiyoloji', '2026-11-18', '2026-12-01', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (20, 16, 'I50', '84114007', 'Kalp yetmezliği');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (39, 12, 'HBA1C', 'HbA1c', 5.7, '%', 4.0, 5.7, FALSE, '2026-11-18');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (40, 12, 'GLU-F', 'Açlık Kan Şekeri', 112.6, 'mg/dL', 70.0, 100.0, FALSE, '2026-11-18');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (41, 12, 'TROP-I', 'Troponin I (Yüksek Duyarlıklı)', 17.78, 'ng/mL', 0.0, 0.04, TRUE, '2026-11-18');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (23, 12, 16, 'Furosemid 40 mg Ampul', 'Furosemid', '40 mg', '1x1', '2026-11-18');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (24, 12, 16, 'Ramipril 5 mg Tablet', 'Ramipril', '5 mg', '1x1', '2026-11-18');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (16, 12, 'Röntgen', 'Akciğer (PA)', 'Sağ üst zonda 3.4 cm çapında spiküle konturlu kitle lezyonu ve hiler dolgunluk izlendi.', 'Malignite açısından şüpheli kitle; kontrastlı Toraks BT ve biyopsi önerilir (C34).', '2026-11-18');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (16, 16, 12, 'Kardiyoloji', 17377.02, 15577.93, 1799.09, 'SGK ONAY BEKLİYOR', '2026-12-01');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (16, '18-39', 'K', 'Eskişehir', 'I50', 'Kalp yetmezliği', 5.7, 13, 17377.02);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (17, 13, 'Kardiyoloji', '2026-06-28', '2026-07-12', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (21, 17, 'I10', '59621000', 'Esansiyel hipertansiyon');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (42, 13, 'HBA1C', 'HbA1c', 5.3, '%', 4.0, 5.7, FALSE, '2026-06-28');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (43, 13, 'GLU-F', 'Açlık Kan Şekeri', 95.5, 'mg/dL', 70.0, 100.0, FALSE, '2026-06-28');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (25, 13, 17, 'Ramipril 5 mg Tablet', 'Ramipril', '5 mg', '1x1', '2026-06-28');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (17, 13, 'BT', 'Toraks', 'Sağ alt lobda hava bronkogramları içeren konsolidasyon alanı ve minimal plevral kalınlaşma izlendi.', 'Sağ alt lob pnömonisi ile uyumlu bulgular (J18).', '2026-06-28');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (17, 17, 13, 'Kardiyoloji', 2705.01, 2098.16, 606.85, 'BEKLEMEDE', '2026-07-12');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (17, '40-59', 'E', 'Ankara', 'I10', 'Esansiyel hipertansiyon', 5.3, 14, 2705.01);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (18, 14, 'Kardiyoloji', '2026-11-12', '2026-11-26', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (22, 18, 'I21', '57054005', 'Akut miyokard enfarktüsü');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (23, 18, 'I10', '59621000', 'Esansiyel hipertansiyon');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (44, 14, 'HBA1C', 'HbA1c', 6.0, '%', 4.0, 5.7, FALSE, '2026-11-12');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (45, 14, 'GLU-F', 'Açlık Kan Şekeri', 113.0, 'mg/dL', 70.0, 100.0, FALSE, '2026-11-12');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (46, 14, 'TROP-I', 'Troponin I (Yüksek Duyarlıklı)', 7.57, 'ng/mL', 0.0, 0.04, TRUE, '2026-11-12');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (26, 14, 18, 'Asetilsalisilik Asit (Aspirin) 100 mg', 'Asetilsalisilik Asit', '100 mg', '1x1', '2026-11-12');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (27, 14, 18, 'Atorvastatin 40 mg Tablet', 'Atorvastatin', '40 mg', '1x1', '2026-11-12');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (18, 14, 'MR', 'Kraniyal (Beyin)', 'Sol MCA sulama alanında difüzyon kısıtlılığı gösteren akut iskemik enfarkt alanı saptandı.', 'Akut sol MCA iskemik inme (I63).', '2026-11-12');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (18, 18, 14, 'Kardiyoloji', 8629.02, 7676.88, 952.14, 'ÖDENDİ', '2026-11-26');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (18, '18-39', 'K', 'İstanbul', 'I21', 'Akut miyokard enfarktüsü', 6.0, 14, 8629.02);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (19, 15, 'Kardiyoloji', '2026-08-16', '2026-08-27', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (24, 19, 'I50', '84114007', 'Kalp yetmezliği');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (47, 15, 'HBA1C', 'HbA1c', 6.2, '%', 4.0, 5.7, FALSE, '2026-08-16');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (48, 15, 'GLU-F', 'Açlık Kan Şekeri', 83.6, 'mg/dL', 70.0, 100.0, FALSE, '2026-08-16');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (49, 15, 'TROP-I', 'Troponin I (Yüksek Duyarlıklı)', 16.49, 'ng/mL', 0.0, 0.04, TRUE, '2026-08-16');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (28, 15, 19, 'Furosemid 40 mg Ampul', 'Furosemid', '40 mg', '1x1', '2026-08-16');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (29, 15, 19, 'Ramipril 5 mg Tablet', 'Ramipril', '5 mg', '1x1', '2026-08-16');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (19, 15, 'Röntgen', 'Akciğer (PA)', 'Kardiyotorasik indeks artmış (>0.55), bilateral alt zonlarda interstisyel konjesyon ve Kerley B çizgileri mevcut.', 'Konjestif kalp yetmezliği ve pulmoner ödem bulguları (I50).', '2026-08-16');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (19, 19, 15, 'Kardiyoloji', 21198.2, 18025.68, 3172.52, 'ÖDENDİ', '2026-08-27');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (19, '60-74', 'E', 'Adana', 'I50', 'Kalp yetmezliği', 6.2, 11, 21198.2);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (20, 15, 'Göğüs Hastalıkları', '2026-08-02', '2026-08-09', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (25, 20, 'J45', '195967001', 'Bronşiyal astım');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (50, 15, 'HBA1C', 'HbA1c', 5.8, '%', 4.0, 5.7, FALSE, '2026-08-02');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (51, 15, 'GLU-F', 'Açlık Kan Şekeri', 143.8, 'mg/dL', 70.0, 100.0, FALSE, '2026-08-02');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (30, 15, 20, 'Salbutamol 100 mcg İnhaler', 'Salbutamol', '100 mcg', 'PRN', '2026-08-02');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (20, 15, 'USG', 'Abdomen (Batın)', 'Karaciğer parankim ekojenitesi grade 2 artmış; bilateral böbrek parankim kalınlığı incelmiş (9 mm).', 'Grade 2 hepatosteatoz ve kronik renal parankimal hastalık (N18).', '2026-08-02');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (20, 20, 15, 'Göğüs Hastalıkları', 7444.04, 6624.82, 819.22, 'ÖDENDİ', '2026-08-09');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (20, '60-74', 'E', 'Adana', 'J45', 'Bronşiyal astım', 5.8, 7, 7444.04);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (21, 16, 'Göğüs Hastalıkları', '2026-09-28', '2026-10-04', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (26, 21, 'J18', '233604007', 'Toplum kökenli pnömoni');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (27, 21, 'I10', '59621000', 'Esansiyel hipertansiyon');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (52, 16, 'HBA1C', 'HbA1c', 6.6, '%', 4.0, 5.7, FALSE, '2026-09-28');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (53, 16, 'GLU-F', 'Açlık Kan Şekeri', 82.2, 'mg/dL', 70.0, 100.0, FALSE, '2026-09-28');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (54, 16, 'CRP', 'C-Reaktif Protein (CRP)', 252.0, 'mg/L', 0.0, 5.0, TRUE, '2026-09-28');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (55, 16, 'WBC', 'Lökosit (WBC)', 15.8, '10^3/µL', 4.0, 10.5, FALSE, '2026-09-28');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (31, 16, 21, 'Seftriakson 1 g IV Flakon', 'Seftriakson', '1 g', '2x1', '2026-09-28');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (32, 16, 21, 'Klaritromisin 500 mg Tablet', 'Klaritromisin', '500 mg', '2x1', '2026-09-28');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (21, 16, 'BT', 'Toraks (Kontrastlı)', 'Sağ ana pulmoner arter dalında lümen içi dolum defekti mevcut; sağ ventrikül hafif dilate.', 'Akut pulmoner emboli ile uyumlu görünüm.', '2026-09-28');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (21, 21, 16, 'Göğüs Hastalıkları', 23305.1, 20829.26, 2475.84, 'ÖDENDİ', '2026-10-04');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (21, '40-59', 'K', 'İzmir', 'J18', 'Toplum kökenli pnömoni', 6.6, 6, 23305.1);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (22, 17, 'Göğüs Hastalıkları', '2026-10-05', '2026-10-12', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (28, 22, 'J44', '13645005', 'KOAH (Kronik obstrüktif akciğer hastalığı)');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (56, 17, 'HBA1C', 'HbA1c', 5.9, '%', 4.0, 5.7, FALSE, '2026-10-05');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (57, 17, 'GLU-F', 'Açlık Kan Şekeri', 85.8, 'mg/dL', 70.0, 100.0, FALSE, '2026-10-05');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (33, 17, 22, 'Salbutamol 100 mcg İnhaler', 'Salbutamol', '200 mcg', '3x1', '2026-10-05');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (22, 17, 'MR', 'Lomber Vertebra', 'L4-L5 düzeyinde sol nöral forameni daraltan paramedian disk herniasyonu izlendi.', 'L4-L5 sol paramedian disk hernisi.', '2026-10-05');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (22, 22, 17, 'Göğüs Hastalıkları', 11309.38, 8906.42, 2402.96, 'ÖDENDİ', '2026-10-12');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (22, '60-74', 'E', 'Mersin', 'J44', 'KOAH (Kronik obstrüktif akciğer hastalığı)', 5.9, 7, 11309.38);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (23, 18, 'Göğüs Hastalıkları', '2026-06-17', '2026-06-29', 'SEVK');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (29, 23, 'J45', '195967001', 'Bronşiyal astım');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (58, 18, 'HBA1C', 'HbA1c', 5.3, '%', 4.0, 5.7, FALSE, '2026-06-17');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (59, 18, 'GLU-F', 'Açlık Kan Şekeri', 119.1, 'mg/dL', 70.0, 100.0, FALSE, '2026-06-17');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (34, 18, 23, 'Salbutamol 100 mcg İnhaler', 'Salbutamol', '100 mcg', 'PRN', '2026-06-17');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (23, 18, 'BT', 'Toraks', 'Her iki akciğerde yaygın sentrilobüler amfizem bülleri ve bronş duvar kalınlaşması saptandı.', 'İleri evre KOAH bulguları (J44).', '2026-06-17');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (23, 23, 18, 'Göğüs Hastalıkları', 3630.36, 2751.12, 879.24, 'ÖDENDİ', '2026-06-29');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (23, '18-39', 'K', 'Antalya', 'J45', 'Bronşiyal astım', 5.3, 12, 3630.36);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (24, 18, 'Nöroloji', '2026-09-11', '2026-09-23', 'SEVK');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (30, 24, 'I63', '422504002', 'İskemik inme (Serebral enfarktüs)');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (60, 18, 'HBA1C', 'HbA1c', 5.4, '%', 4.0, 5.7, FALSE, '2026-09-11');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (61, 18, 'GLU-F', 'Açlık Kan Şekeri', 116.9, 'mg/dL', 70.0, 100.0, FALSE, '2026-09-11');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (35, 18, 24, 'Varfarin Sodyum 5 mg Tablet', 'Varfarin Sodyum', '5 mg', '1x1', '2026-09-11');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (36, 18, 24, 'Asetilsalisilik Asit (Aspirin) 100 mg', 'Asetilsalisilik Asit', '100 mg', '1x1', '2026-09-11');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (24, 18, 'Röntgen', 'Akciğer (PA)', 'Sağ üst zonda 3.4 cm çapında spiküle konturlu kitle lezyonu ve hiler dolgunluk izlendi.', 'Malignite açısından şüpheli kitle; kontrastlı Toraks BT ve biyopsi önerilir (C34).', '2026-09-11');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (24, 24, 18, 'Nöroloji', 3369.74, 2985.29, 384.45, 'ÖDENDİ', '2026-09-23');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (24, '18-39', 'K', 'Antalya', 'I63', 'İskemik inme (Serebral enfarktüs)', 5.4, 12, 3369.74);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (25, 19, 'Nefroloji', '2026-06-23', '2026-07-05', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (31, 25, 'N18', '709044004', 'Kronik böbrek yetmezliği (Evre 3-4)');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (62, 19, 'HBA1C', 'HbA1c', 6.3, '%', 4.0, 5.7, FALSE, '2026-06-23');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (63, 19, 'GLU-F', 'Açlık Kan Şekeri', 116.6, 'mg/dL', 70.0, 100.0, FALSE, '2026-06-23');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (64, 19, 'CREA', 'Serum Kreatinin', 3.37, 'mg/dL', 0.6, 1.2, FALSE, '2026-06-23');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (65, 19, 'K', 'Serum Potasyum (K+)', 5.48, 'mmol/L', 3.5, 5.1, FALSE, '2026-06-23');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (37, 19, 25, 'Furosemid 40 mg Ampul', 'Furosemid', '40 mg', '1x1', '2026-06-23');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (25, 19, 'BT', 'Toraks', 'Sağ alt lobda hava bronkogramları içeren konsolidasyon alanı ve minimal plevral kalınlaşma izlendi.', 'Sağ alt lob pnömonisi ile uyumlu bulgular (J18).', '2026-06-23');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (25, 25, 19, 'Nefroloji', 12300.0, 10080.52, 2219.48, 'ÖDENDİ', '2026-07-05');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (25, '75+', 'E', 'Bursa', 'N18', 'Kronik böbrek yetmezliği (Evre 3-4)', 6.3, 12, 12300.0);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (26, 20, 'Yoğun Bakım', '2026-08-01', '2026-08-14', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (32, 26, 'A41', '91302008', 'Sepsis');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (66, 20, 'HBA1C', 'HbA1c', 5.6, '%', 4.0, 5.7, FALSE, '2026-08-01');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (67, 20, 'GLU-F', 'Açlık Kan Şekeri', 116.9, 'mg/dL', 70.0, 100.0, FALSE, '2026-08-01');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (68, 20, 'CRP', 'C-Reaktif Protein (CRP)', 130.4, 'mg/L', 0.0, 5.0, FALSE, '2026-08-01');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (69, 20, 'WBC', 'Lökosit (WBC)', 19.9, '10^3/µL', 4.0, 10.5, FALSE, '2026-08-01');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (38, 20, 26, 'Meropenem 1 g IV Flakon', 'Meropenem', '1 g', '3x1', '2026-08-01');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (26, 20, 'MR', 'Kraniyal (Beyin)', 'Sol MCA sulama alanında difüzyon kısıtlılığı gösteren akut iskemik enfarkt alanı saptandı.', 'Akut sol MCA iskemik inme (I63).', '2026-08-01');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (26, 26, 20, 'Yoğun Bakım', 56841.64, 49413.54, 7428.1, 'ÖDENDİ', '2026-08-14');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (26, '40-59', 'K', 'Mersin', 'A41', 'Sepsis', 5.6, 13, 56841.64);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (27, 21, 'Nöroloji', '2026-09-26', '2026-10-09', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (33, 27, 'I63', '422504002', 'İskemik inme (Serebral enfarktüs)');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (70, 21, 'HBA1C', 'HbA1c', 6.7, '%', 4.0, 5.7, FALSE, '2026-09-26');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (71, 21, 'GLU-F', 'Açlık Kan Şekeri', 121.1, 'mg/dL', 70.0, 100.0, FALSE, '2026-09-26');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (39, 21, 27, 'Varfarin Sodyum 5 mg Tablet', 'Varfarin Sodyum', '5 mg', '1x1', '2026-09-26');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (40, 21, 27, 'Asetilsalisilik Asit (Aspirin) 100 mg', 'Asetilsalisilik Asit', '100 mg', '1x1', '2026-09-26');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (27, 21, 'Röntgen', 'Akciğer (PA)', 'Kardiyotorasik indeks artmış (>0.55), bilateral alt zonlarda interstisyel konjesyon ve Kerley B çizgileri mevcut.', 'Konjestif kalp yetmezliği ve pulmoner ödem bulguları (I50).', '2026-09-26');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (27, 27, 21, 'Nöroloji', 14413.63, 12254.7, 2158.93, 'ÖDENDİ', '2026-10-09');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (27, '60-74', 'E', 'Ankara', 'I63', 'İskemik inme (Serebral enfarktüs)', 6.7, 13, 14413.63);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (28, 21, 'Endokrinoloji', '2026-11-23', '2026-12-05', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (34, 28, 'E11', '44054006', 'Tip 2 diabetes mellitus');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (35, 28, 'I10', '59621000', 'Esansiyel hipertansiyon');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (72, 21, 'HBA1C', 'HbA1c', 10.5, '%', 4.0, 5.7, TRUE, '2026-11-23');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (73, 21, 'GLU-F', 'Açlık Kan Şekeri', 259.7, 'mg/dL', 70.0, 100.0, FALSE, '2026-11-23');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (41, 21, 28, 'Metformin 1000 mg Film Tablet', 'Metformin HCl', '1000 mg', '2x1', '2026-11-23');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (42, 21, 28, 'İnsülin Glargin 100 U/mL Kalem', 'İnsülin Glargin', '18 Ünite', '1x1', '2026-11-23');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (28, 21, 'USG', 'Abdomen (Batın)', 'Karaciğer parankim ekojenitesi grade 2 artmış; bilateral böbrek parankim kalınlığı incelmiş (9 mm).', 'Grade 2 hepatosteatoz ve kronik renal parankimal hastalık (N18).', '2026-11-23');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (28, 28, 21, 'Endokrinoloji', 21583.97, 18298.28, 3285.69, 'ÖDENDİ', '2026-12-05');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (28, '60-74', 'E', 'Ankara', 'E11', 'Tip 2 diabetes mellitus', 10.5, 12, 21583.97);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (29, 22, 'Hematoloji', '2026-08-08', '2026-08-14', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (36, 29, 'D50', '87522002', 'Demir eksikliği anemisi');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (74, 22, 'HBA1C', 'HbA1c', 5.6, '%', 4.0, 5.7, FALSE, '2026-08-08');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (75, 22, 'GLU-F', 'Açlık Kan Şekeri', 104.4, 'mg/dL', 70.0, 100.0, FALSE, '2026-08-08');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (43, 22, 29, 'Amoksisilin/Klavulanik asit 1000 mg', 'Amoksisilin/Klavulanat', '1000 mg', '2x1', '2026-08-08');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (29, 22, 'BT', 'Toraks (Kontrastlı)', 'Sağ ana pulmoner arter dalında lümen içi dolum defekti mevcut; sağ ventrikül hafif dilate.', 'Akut pulmoner emboli ile uyumlu görünüm.', '2026-08-08');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (29, 29, 22, 'Hematoloji', 22218.05, 19106.63, 3111.42, 'BEKLEMEDE', '2026-08-14');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (29, '40-59', 'K', 'İstanbul', 'D50', 'Demir eksikliği anemisi', 5.6, 6, 22218.05);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (30, 23, 'Onkoloji', '2026-10-10', '2026-10-14', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (37, 30, 'C34', '254637007', 'Akciğer malign neoplazmı');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (76, 23, 'HBA1C', 'HbA1c', 6.5, '%', 4.0, 5.7, FALSE, '2026-10-10');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (77, 23, 'GLU-F', 'Açlık Kan Şekeri', 103.9, 'mg/dL', 70.0, 100.0, FALSE, '2026-10-10');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (44, 23, 30, 'Amoksisilin/Klavulanik asit 1000 mg', 'Amoksisilin/Klavulanat', '1000 mg', '2x1', '2026-10-10');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (30, 23, 'MR', 'Lomber Vertebra', 'L4-L5 düzeyinde sol nöral forameni daraltan paramedian disk herniasyonu izlendi.', 'L4-L5 sol paramedian disk hernisi.', '2026-10-10');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (30, 30, 23, 'Onkoloji', 23508.45, 18771.43, 4737.02, 'ÖDENDİ', '2026-10-14');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (30, '60-74', 'E', 'Adana', 'C34', 'Akciğer malign neoplazmı', 6.5, 4, 23508.45);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (31, 24, 'Endokrinoloji', '2026-10-05', '2026-10-10', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (38, 31, 'E11', '44054006', 'Tip 2 diabetes mellitus');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (39, 31, 'I10', '59621000', 'Esansiyel hipertansiyon');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (78, 24, 'HBA1C', 'HbA1c', 11.6, '%', 4.0, 5.7, TRUE, '2026-10-05');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (79, 24, 'GLU-F', 'Açlık Kan Şekeri', 392.4, 'mg/dL', 70.0, 100.0, TRUE, '2026-10-05');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (45, 24, 31, 'Metformin 1000 mg Film Tablet', 'Metformin HCl', '1000 mg', '2x1', '2026-10-05');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (46, 24, 31, 'İnsülin Glargin 100 U/mL Kalem', 'İnsülin Glargin', '18 Ünite', '1x1', '2026-10-05');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (31, 24, 'BT', 'Toraks', 'Her iki akciğerde yaygın sentrilobüler amfizem bülleri ve bronş duvar kalınlaşması saptandı.', 'İleri evre KOAH bulguları (J44).', '2026-10-05');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (31, 31, 24, 'Endokrinoloji', 16877.6, 13710.63, 3166.97, 'SGK ONAY BEKLİYOR', '2026-10-10');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (31, '18-39', 'K', 'İzmir', 'E11', 'Tip 2 diabetes mellitus', 11.6, 5, 16877.6);
INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (32, 24, 'Kardiyoloji', '2026-09-02', '2026-09-07', 'TABURCU');
INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (40, 32, 'I50', '84114007', 'Kalp yetmezliği');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (80, 24, 'HBA1C', 'HbA1c', 6.0, '%', 4.0, 5.7, FALSE, '2026-09-02');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (81, 24, 'GLU-F', 'Açlık Kan Şekeri', 102.6, 'mg/dL', 70.0, 100.0, FALSE, '2026-09-02');
INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (82, 24, 'TROP-I', 'Troponin I (Yüksek Duyarlıklı)', 7.17, 'ng/mL', 0.0, 0.04, TRUE, '2026-09-02');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (47, 24, 32, 'Furosemid 40 mg Ampul', 'Furosemid', '40 mg', '1x1', '2026-09-02');
INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (48, 24, 32, 'Ramipril 5 mg Tablet', 'Ramipril', '5 mg', '1x1', '2026-09-02');
INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES (32, 24, 'Röntgen', 'Akciğer (PA)', 'Sağ üst zonda 3.4 cm çapında spiküle konturlu kitle lezyonu ve hiler dolgunluk izlendi.', 'Malignite açısından şüpheli kitle; kontrastlı Toraks BT ve biyopsi önerilir (C34).', '2026-09-02');
INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (32, 32, 24, 'Kardiyoloji', 14225.57, 11373.1, 2852.47, 'ÖDENDİ', '2026-09-07');
INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (32, '18-39', 'K', 'İzmir', 'I50', 'Kalp yetmezliği', 6.0, 5, 14225.57);

COMMIT;
