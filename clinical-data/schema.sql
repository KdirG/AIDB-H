-- ============================================================================
-- AIDB-H Synthetic Clinical Database Schema (MIMIC-IV / HL7-FHIR Inspired)
-- Compatible with PostgreSQL 14+ and SQLite 3
-- ============================================================================

CREATE TABLE IF NOT EXISTS patients (
    patient_id      INTEGER PRIMARY KEY,
    tckn            VARCHAR(11) NOT NULL UNIQUE,
    first_name      VARCHAR(60) NOT NULL,
    last_name       VARCHAR(60) NOT NULL,
    gender          VARCHAR(10) NOT NULL,
    birth_date      DATE NOT NULL,
    phone           VARCHAR(20),
    city            VARCHAR(50),
    blood_type      VARCHAR(5)
);

CREATE TABLE IF NOT EXISTS d_icd_diagnoses (
    icd10_code      VARCHAR(10) PRIMARY KEY,
    snomed_code     VARCHAR(20) NOT NULL,
    title_en        VARCHAR(200) NOT NULL,
    title_tr        VARCHAR(200) NOT NULL,
    category        VARCHAR(80) NOT NULL
);

CREATE TABLE IF NOT EXISTS admissions (
    admission_id     INTEGER PRIMARY KEY,
    patient_id       INTEGER NOT NULL REFERENCES patients(patient_id),
    admit_time       TIMESTAMP NOT NULL,
    discharge_time   TIMESTAMP,
    admission_type   VARCHAR(30) NOT NULL,
    department       VARCHAR(80) NOT NULL,
    discharge_status VARCHAR(30) NOT NULL,
    total_cost       NUMERIC(10, 2) NOT NULL
);

CREATE TABLE IF NOT EXISTS diagnoses_icd (
    diagnosis_id    INTEGER PRIMARY KEY,
    admission_id    INTEGER NOT NULL REFERENCES admissions(admission_id),
    patient_id      INTEGER NOT NULL REFERENCES patients(patient_id),
    icd10_code      VARCHAR(10) NOT NULL REFERENCES d_icd_diagnoses(icd10_code),
    seq_num         INTEGER NOT NULL DEFAULT 1,
    is_primary      BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS prescriptions (
    prescription_id INTEGER PRIMARY KEY,
    admission_id    INTEGER NOT NULL REFERENCES admissions(admission_id),
    patient_id      INTEGER NOT NULL REFERENCES patients(patient_id),
    drug_name       VARCHAR(100) NOT NULL,
    atc_code        VARCHAR(15),
    dosage          VARCHAR(40),
    route           VARCHAR(30),
    start_date      DATE NOT NULL,
    end_date        DATE
);

CREATE TABLE IF NOT EXISTS labevents (
    lab_id          INTEGER PRIMARY KEY,
    admission_id    INTEGER NOT NULL REFERENCES admissions(admission_id),
    patient_id      INTEGER NOT NULL REFERENCES patients(patient_id),
    test_name       VARCHAR(80) NOT NULL,
    loinc_code      VARCHAR(20),
    value_num       NUMERIC(10, 2) NOT NULL,
    unit            VARCHAR(25),
    ref_low         NUMERIC(10, 2),
    ref_high        NUMERIC(10, 2),
    flag            VARCHAR(15) NOT NULL,
    chart_time      TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS clinical_notes (
    note_id         INTEGER PRIMARY KEY,
    admission_id    INTEGER NOT NULL REFERENCES admissions(admission_id),
    patient_id      INTEGER NOT NULL REFERENCES patients(patient_id),
    note_type       VARCHAR(40) NOT NULL,
    author_role     VARCHAR(40) NOT NULL,
    note_text       TEXT NOT NULL,
    created_at      TIMESTAMP NOT NULL
);
