"""
AIDB-H 6-Department Hospital Multi-Schema Database Generator (PostgreSQL & SQLite)
Creates 6 isolated hospital department schemas inside `aidb_clinical`:
  1. hbys.*       (HBYS / Core Clinical DB: patients, admissions, diagnoses_icd)
  2. lis.*        (Laboratory Information System: lab_results, test_catalog, lab_kit_inventory)
  3. pharmacy.*   (Pharmacy & Drug Stock: prescriptions, drug_interactions, pharmacy_stock)
  4. radiology.*  (PACS / RIS: radiology_reports)
  5. finance.*    (Finance & SGK Billing: billing_records)
  6. cdw.*        (Clinical Data Warehouse: anonymized_cohort)

Generates realistic Turkish clinical records (24 patients + rich multi-department linked data)
and writes `clinical-data/hospital_6_schemas_seed.sql`.
"""

import os
import random
from datetime import date, timedelta

random.seed(202612)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_SQL = os.path.join(BASE_DIR, "hospital_6_schemas_seed.sql")


def esc(v):
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


PATIENTS_DATA = [
    (1, "Ahmet Yılmaz", "13948271661", "1968-03-14", "E", "Mersin", "05324182291"),
    (2, "Fatma Kaya", "24819304512", "1974-07-22", "K", "Ankara", "05428193340"),
    (3, "Mehmet Demir", "31984726103", "1959-11-05", "E", "İstanbul", "05356104482"),
    (4, "Ayşe Çelik", "48271639424", "1982-01-19", "K", "İzmir", "05059217733"),
    (5, "Mustafa Şahin", "52739184635", "1953-09-30", "E", "Adana", "05337428819"),
    (6, "Zeynep Yıldız", "61829473546", "1991-05-11", "K", "Mersin", "05442196605"),
    (7, "Ali Öztürk", "73918264557", "1964-12-03", "E", "Bursa", "05368812247"),
    (8, "Emine Aydın", "84629173568", "1978-08-27", "K", "Antalya", "05553201194"),
    (9, "Hüseyin Özdemir", "91728364579", "1949-04-16", "E", "Konya", "05329984410"),
    (10, "Hatice Arslan", "19283746580", "1986-02-09", "K", "Gaziantep", "05436129981"),
    (11, "İbrahim Doğan", "28374659191", "1961-06-25", "E", "Mersin", "05375143326"),
    (12, "Elif Kılıç", "37465918202", "1995-10-14", "K", "Eskişehir", "05064821170"),
    (13, "Murat Aslan", "46591827313", "1971-03-29", "E", "Ankara", "05332176654"),
    (14, "Merve Çetin", "55918273624", "1988-11-18", "K", "İstanbul", "05419382215"),
    (15, "Hasan Kara", "64827361935", "1956-07-07", "E", "Adana", "05387415592"),
    (16, "Selin Koç", "73916254846", "1980-09-12", "K", "İzmir", "05538294461"),
    (17, "Emre Kurt", "82736451957", "1966-01-21", "E", "Mersin", "05346291108"),
    (18, "Büşra Özkan", "91827364568", "1993-04-04", "K", "Antalya", "05453187729"),
    (19, "Kemal Şimşek", "16273849579", "1951-12-19", "E", "Bursa", "05327193384"),
    (20, "Derya Polat", "27384951680", "1976-08-08", "K", "Mersin", "05076128843"),
    (21, "Yusuf Erdoğan", "38495162791", "1963-05-23", "E", "Ankara", "05394127765"),
    (22, "Esra Aksoy", "49516273802", "1984-02-15", "K", "İstanbul", "05468291132"),
    (23, "Ömer Güneş", "51627384913", "1958-10-02", "E", "Adana", "05315284479"),
    (24, "Ceren Yavuz", "62738495124", "1990-06-30", "K", "İzmir", "05529146601"),
]

DIAGNOSES_CATALOG = [
    ("E11", "44054006", "Tip 2 diabetes mellitus", "Endokrinoloji"),
    ("I10", "59621000", "Esansiyel hipertansiyon", "Kardiyoloji"),
    ("I21", "57054005", "Akut miyokard enfarktüsü", "Kardiyoloji"),
    ("I50", "84114007", "Kalp yetmezliği", "Kardiyoloji"),
    ("J18", "233604007", "Toplum kökenli pnömoni", "Göğüs Hastalıkları"),
    ("J44", "13645005", "KOAH (Kronik obstrüktif akciğer hastalığı)", "Göğüs Hastalıkları"),
    ("J45", "195967001", "Bronşiyal astım", "Göğüs Hastalıkları"),
    ("N18", "709044004", "Kronik böbrek yetmezliği (Evre 3-4)", "Nefroloji"),
    ("A41", "91302008", "Sepsis", "Yoğun Bakım"),
    ("I63", "422504002", "İskemik inme (Serebral enfarktüs)", "Nöroloji"),
    ("D50", "87522002", "Demir eksikliği anemisi", "Hematoloji"),
    ("C34", "254637007", "Akciğer malign neoplazmı", "Onkoloji"),
]

TEST_CATALOG = [
    ("GLU-F", "Açlık Kan Şekeri", "Biyokimya", "mg/dL", 70.0, 100.0),
    ("HBA1C", "HbA1c", "Biyokimya", "%", 4.0, 5.7),
    ("TROP-I", "Troponin I (Yüksek Duyarlıklı)", "Kardiyak Belirteç", "ng/mL", 0.0, 0.04),
    ("CRP", "C-Reaktif Protein (CRP)", "İnflamasyon", "mg/L", 0.0, 5.0),
    ("WBC", "Lökosit (WBC)", "Hematoloji", "10^3/µL", 4.0, 10.5),
    ("HGB", "Hemoglobin", "Hematoloji", "g/dL", 12.0, 16.5),
    ("CREA", "Serum Kreatinin", "Biyokimya", "mg/dL", 0.6, 1.2),
    ("K", "Serum Potasyum (K+)", "Elektrolit", "mmol/L", 3.5, 5.1),
    ("ALT", "ALT (SGPT)", "Karaciğer Fonksiyon", "U/L", 0.0, 41.0),
    ("AST", "AST (SGOT)", "Karaciğer Fonksiyon", "U/L", 0.0, 40.0),
]

LAB_KITS = [
    (1, "HbA1c HPLC Reaktif Kiti (500 Test)", 14, 20, "2027-02-15"),
    (2, "Yüksek Duyarlıklı Troponin I Kiti", 8, 15, "2026-12-30"),
    (3, "CRP Türbidimetrik Reaktif", 42, 25, "2027-06-10"),
    (4, "Tam Kan Sayımı (Hemogram) Dilüent", 11, 20, "2027-01-20"),
    (5, "Serum Kreatinin Enzimatik Kit", 35, 15, "2027-08-01"),
    (6, "Elektrolit (Na/K/Cl) Kalibrasyon Kiti", 6, 12, "2027-01-05"),
    (7, "Karaciğer Paneli (ALT/AST/GGT) Kiti", 28, 15, "2027-05-18"),
    (8, "Kan Kültürü Aerobik/Anaerobik Şişe Seti", 9, 25, "2027-03-11"),
]

PHARMACY_STOCK = [
    (1, "Metformin 1000 mg Film Tablet", 420, 100),
    (2, "Ramipril 5 mg Tablet", 85, 100),
    (3, "Seftriakson 1 g IV Flakon", 32, 60),
    (4, "Amoksisilin/Klavulanik asit 1000 mg", 240, 80),
    (5, "Meropenem 1 g IV Flakon", 14, 40),
    (6, "Varfarin Sodyum 5 mg Tablet", 65, 50),
    (7, "Asetilsalisilik Asit (Aspirin) 100 mg", 510, 120),
    (8, "Furosemid 40 mg Ampul", 28, 50),
    (9, "İnsülin Glargin 100 U/mL Kalem", 19, 35),
    (10, "Atorvastatin 40 mg Tablet", 195, 70),
    (11, "Klaritromisin 500 mg Tablet", 44, 50),
    (12, "Salbutamol 100 mcg İnhaler", 22, 40),
]

DRUG_INTERACTIONS = [
    ("Varfarin Sodyum 5 mg Tablet", "Asetilsalisilik Asit (Aspirin) 100 mg", "YÜKSEK", "Ciddi gastrointestinal ve intrakraniyal kanama riski artar; yakın INR takibi zorunludur."),
    ("Ramipril 5 mg Tablet", "Spironolakton 25 mg Tablet", "YÜKSEK", "Hayatı tehdit eden hiperkalemi (yüksek potasyum) riski; serum K+ ve kreatinin izlenmelidir."),
    ("Metformin 1000 mg Film Tablet", "İyotlu Kontrast Madde (BT)", "YÜKSEK", "Laktik asidoz ve kontrast nefropatisi riski; eGFR < 45 ise işlem öncesi 48 saat kesilmelidir."),
    ("Klaritromisin 500 mg Tablet", "Atorvastatin 40 mg Tablet", "YÜKSEK", "CYP3A4 inhibisyonu sonucu rabdomiyoliz ve miyopati riski belirgin artar."),
    ("Furosemid 40 mg Ampul", "Gentamisin 80 mg Ampul", "ORTA", "Ototoksisite ve nefrotoksisite riskinde sinerjik artış görülebilir."),
    ("Ramipril 5 mg Tablet", "İbuprofen 400 mg Tablet", "ORTA", "Antihipertansif etki azalır ve akut böbrek hasarı (ABH) riski artar."),
    ("Metformin 1000 mg Film Tablet", "İnsülin Glargin 100 U/mL Kalem", "DÜŞÜK", "Hipoglisemi riski artabilir; düzenli kan şekeri takibi önerilir."),
]

RADIOLOGY_TEMPLATES = [
    ("BT", "Toraks", "Sağ alt lobda hava bronkogramları içeren konsolidasyon alanı ve minimal plevral kalınlaşma izlendi.", "Sağ alt lob pnömonisi ile uyumlu bulgular (J18)."),
    ("MR", "Kraniyal (Beyin)", "Sol MCA sulama alanında difüzyon kısıtlılığı gösteren akut iskemik enfarkt alanı saptandı.", "Akut sol MCA iskemik inme (I63)."),
    ("Röntgen", "Akciğer (PA)", "Kardiyotorasik indeks artmış (>0.55), bilateral alt zonlarda interstisyel konjesyon ve Kerley B çizgileri mevcut.", "Konjestif kalp yetmezliği ve pulmoner ödem bulguları (I50)."),
    ("USG", "Abdomen (Batın)", "Karaciğer parankim ekojenitesi grade 2 artmış; bilateral böbrek parankim kalınlığı incelmiş (9 mm).", "Grade 2 hepatosteatoz ve kronik renal parankimal hastalık (N18)."),
    ("BT", "Toraks (Kontrastlı)", "Sağ ana pulmoner arter dalında lümen içi dolum defekti mevcut; sağ ventrikül hafif dilate.", "Akut pulmoner emboli ile uyumlu görünüm."),
    ("MR", "Lomber Vertebra", "L4-L5 düzeyinde sol nöral forameni daraltan paramedian disk herniasyonu izlendi.", "L4-L5 sol paramedian disk hernisi."),
    ("BT", "Toraks", "Her iki akciğerde yaygın sentrilobüler amfizem bülleri ve bronş duvar kalınlaşması saptandı.", "İleri evre KOAH bulguları (J44)."),
    ("Röntgen", "Akciğer (PA)", "Sağ üst zonda 3.4 cm çapında spiküle konturlu kitle lezyonu ve hiler dolgunluk izlendi.", "Malignite açısından şüpheli kitle; kontrastlı Toraks BT ve biyopsi önerilir (C34)."),
]


def generate():
    lines = []
    lines.append("-- ============================================================================")
    lines.append("-- AIDB-H 6-Department Multi-Schema Hospital Database DDL + Seed Data")
    lines.append("-- Schemas: hbys, lis, pharmacy, radiology, finance, cdw")
    lines.append("-- ============================================================================\n")
    lines.append("BEGIN;\n")

    # 1. Create Schemas
    for sch in ("hbys", "lis", "pharmacy", "radiology", "finance", "cdw"):
        lines.append(f"CREATE SCHEMA IF NOT EXISTS {sch};")

    # 2. DDL for all 6 schemas
    lines.append("""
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
""")

    # Seed HBYS patients
    for p in PATIENTS_DATA:
        lines.append(
            f"INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES "
            f"({p[0]}, {esc(p[1])}, {esc(p[2])}, {esc(p[3])}, {esc(p[4])}, {esc(p[5])}, {esc(p[6])});"
        )

    # Seed LIS test catalog & lab kits
    for tc in TEST_CATALOG:
        lines.append(
            f"INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES ({esc(tc[0])}, {esc(tc[1])}, {esc(tc[2])});"
        )
    for kit in LAB_KITS:
        lines.append(
            f"INSERT INTO lis.lab_kit_inventory (kit_id, kit_name, stock_count, min_threshold, expiry_date) VALUES "
            f"({kit[0]}, {esc(kit[1])}, {kit[2]}, {kit[3]}, {esc(kit[4])});"
        )

    # Seed Pharmacy stock & drug interactions
    for st in PHARMACY_STOCK:
        lines.append(
            f"INSERT INTO pharmacy.pharmacy_stock (stock_id, drug_name, quantity, critical_level) VALUES "
            f"({st[0]}, {esc(st[1])}, {st[2]}, {st[3]});"
        )
    for di in DRUG_INTERACTIONS:
        lines.append(
            f"INSERT INTO pharmacy.drug_interactions (drug_a, drug_b, severity, warning_text) VALUES "
            f"({esc(di[0])}, {esc(di[1])}, {esc(di[2])}, {esc(di[3])});"
        )

    # Seed Admissions, Diagnoses, Lab Results, Prescriptions, Radiology, Finance, CDW
    adm_id = 1
    diag_id = 1
    lab_id = 1
    rx_id = 1
    rad_id = 1
    bill_id = 1
    cohort_id = 1
    base_d = date(2026, 6, 1)

    DRUG_BY_CODE = {
        "E11": [("Metformin 1000 mg Film Tablet", "Metformin HCl", "1000 mg", "2x1"), ("İnsülin Glargin 100 U/mL Kalem", "İnsülin Glargin", "18 Ünite", "1x1")],
        "I10": [("Ramipril 5 mg Tablet", "Ramipril", "5 mg", "1x1")],
        "I21": [("Asetilsalisilik Asit (Aspirin) 100 mg", "Asetilsalisilik Asit", "100 mg", "1x1"), ("Atorvastatin 40 mg Tablet", "Atorvastatin", "40 mg", "1x1")],
        "I50": [("Furosemid 40 mg Ampul", "Furosemid", "40 mg", "1x1"), ("Ramipril 5 mg Tablet", "Ramipril", "5 mg", "1x1")],
        "J18": [("Seftriakson 1 g IV Flakon", "Seftriakson", "1 g", "2x1"), ("Klaritromisin 500 mg Tablet", "Klaritromisin", "500 mg", "2x1")],
        "J44": [("Salbutamol 100 mcg İnhaler", "Salbutamol", "200 mcg", "3x1")],
        "J45": [("Salbutamol 100 mcg İnhaler", "Salbutamol", "100 mcg", "PRN")],
        "N18": [("Furosemid 40 mg Ampul", "Furosemid", "40 mg", "1x1")],
        "A41": [("Meropenem 1 g IV Flakon", "Meropenem", "1 g", "3x1")],
        "I63": [("Varfarin Sodyum 5 mg Tablet", "Varfarin Sodyum", "5 mg", "1x1"), ("Asetilsalisilik Asit (Aspirin) 100 mg", "Asetilsalisilik Asit", "100 mg", "1x1")],
    }

    for p in PATIENTS_DATA:
        pid, full_name, tckn, bdate, gender, city, phone = p
        birth_year = int(bdate[:4])
        age = 2026 - birth_year
        age_group = "18-39" if age < 40 else ("40-59" if age < 60 else ("60-74" if age < 75 else "75+"))

        # 1-2 admissions per patient
        num_adm = 2 if pid % 3 == 0 else 1
        for k in range(num_adm):
            diag = DIAGNOSES_CATALOG[(pid + k * 3) % len(DIAGNOSES_CATALOG)]
            icd, snomed, dname, dept = diag
            admit_d = base_d + timedelta(days=random.randint(0, 180))
            los = random.randint(2, 14)
            disch_d = admit_d + timedelta(days=los)
            disch_st = "EX" if (icd == "A41" and pid % 2 == 1) else ("SEVK" if pid % 9 == 0 else "TABURCU")

            lines.append(
                f"INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES "
                f"({adm_id}, {pid}, {esc(dept)}, {esc(admit_d.isoformat())}, {esc(disch_d.isoformat())}, {esc(disch_st)});"
            )
            lines.append(
                f"INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES "
                f"({diag_id}, {adm_id}, {esc(icd)}, {esc(snomed)}, {esc(dname)});"
            )
            diag_id += 1

            # Comorbidity for E11/I10/I21/J18
            if icd in ("E11", "J18", "I21"):
                com_icd, com_snomed, com_name = ("I10", "59621000", "Esansiyel hipertansiyon") if icd != "I10" else ("E11", "44054006", "Tip 2 diabetes mellitus")
                lines.append(
                    f"INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES "
                    f"({diag_id}, {adm_id}, {esc(com_icd)}, {esc(com_snomed)}, {esc(com_name)});"
                )
                diag_id += 1

            # LIS Lab results (include realistic PANIC values!)
            hba1c_val = round(random.uniform(7.2, 11.8), 1) if icd == "E11" else round(random.uniform(5.1, 6.9), 1)
            glu_val = round(random.uniform(210, 420), 1) if icd == "E11" else round(random.uniform(82, 145), 1)
            glu_panic = glu_val >= 350.0
            lines.append(
                f"INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES "
                f"({lab_id}, {pid}, 'HBA1C', 'HbA1c', {hba1c_val}, '%', 4.0, 5.7, {esc(hba1c_val >= 10.5)}, {esc(admit_d.isoformat())});"
            )
            lab_id += 1
            lines.append(
                f"INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES "
                f"({lab_id}, {pid}, 'GLU-F', 'Açlık Kan Şekeri', {glu_val}, 'mg/dL', 70.0, 100.0, {esc(glu_panic)}, {esc(admit_d.isoformat())});"
            )
            lab_id += 1

            if icd in ("I21", "I50"):
                trop = round(random.uniform(1.2, 18.4), 2)
                lines.append(
                    f"INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES "
                    f"({lab_id}, {pid}, 'TROP-I', 'Troponin I (Yüksek Duyarlıklı)', {trop}, 'ng/mL', 0.0, 0.04, TRUE, {esc(admit_d.isoformat())});"
                )
                lab_id += 1
            elif icd in ("J18", "A41"):
                crp = round(random.uniform(95.0, 290.0), 1)
                wbc = round(random.uniform(14.5, 26.8), 1)
                lines.append(
                    f"INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES "
                    f"({lab_id}, {pid}, 'CRP', 'C-Reaktif Protein (CRP)', {crp}, 'mg/L', 0.0, 5.0, {esc(crp >= 180.0)}, {esc(admit_d.isoformat())});"
                )
                lab_id += 1
                lines.append(
                    f"INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES "
                    f"({lab_id}, {pid}, 'WBC', 'Lökosit (WBC)', {wbc}, '10^3/µL', 4.0, 10.5, {esc(wbc >= 20.0)}, {esc(admit_d.isoformat())});"
                )
                lab_id += 1
            elif icd == "N18":
                crea = round(random.uniform(2.4, 6.8), 2)
                pot = round(random.uniform(5.2, 6.6), 2)
                lines.append(
                    f"INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES "
                    f"({lab_id}, {pid}, 'CREA', 'Serum Kreatinin', {crea}, 'mg/dL', 0.6, 1.2, {esc(crea >= 4.5)}, {esc(admit_d.isoformat())});"
                )
                lab_id += 1
                lines.append(
                    f"INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES "
                    f"({lab_id}, {pid}, 'K', 'Serum Potasyum (K+)', {pot}, 'mmol/L', 3.5, 5.1, {esc(pot >= 6.0)}, {esc(admit_d.isoformat())});"
                )
                lab_id += 1

            # Pharmacy Prescriptions
            drugs = DRUG_BY_CODE.get(icd, [("Amoksisilin/Klavulanik asit 1000 mg", "Amoksisilin/Klavulanat", "1000 mg", "2x1")])
            for d_name, ing, dose, freq in drugs:
                lines.append(
                    f"INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES "
                    f"({rx_id}, {pid}, {adm_id}, {esc(d_name)}, {esc(ing)}, {esc(dose)}, {esc(freq)}, {esc(admit_d.isoformat())});"
                )
                rx_id += 1

            # Radiology report
            rad_tpl = RADIOLOGY_TEMPLATES[(adm_id - 1) % len(RADIOLOGY_TEMPLATES)]
            lines.append(
                f"INSERT INTO radiology.radiology_reports (report_id, patient_id, modality, body_part, findings_text, impression, report_date) VALUES "
                f"({rad_id}, {pid}, {esc(rad_tpl[0])}, {esc(rad_tpl[1])}, {esc(rad_tpl[2])}, {esc(rad_tpl[3])}, {esc(admit_d.isoformat())});"
            )
            rad_id += 1

            # Finance & SGK Billing
            total_cost = round(random.uniform(18000, 65000) if dept == "Yoğun Bakım" else random.uniform(2500, 24000), 2)
            sgk_ratio = random.uniform(0.75, 0.92)
            sgk_cov = round(total_cost * sgk_ratio, 2)
            pat_share = round(total_cost - sgk_cov, 2)
            pay_status = random.choices(["ÖDENDİ", "SGK ONAY BEKLİYOR", "BEKLEMEDE"], weights=[0.65, 0.25, 0.10])[0]
            lines.append(
                f"INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES "
                f"({bill_id}, {adm_id}, {pid}, {esc(dept)}, {total_cost}, {sgk_cov}, {pat_share}, {esc(pay_status)}, {esc(disch_d.isoformat())});"
            )
            bill_id += 1

            # CDW Anonymized Cohort
            lines.append(
                f"INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES "
                f"({cohort_id}, {esc(age_group)}, {esc(gender)}, {esc(city)}, {esc(icd)}, {esc(dname)}, {hba1c_val}, {los}, {total_cost});"
            )
            cohort_id += 1
            adm_id += 1

    lines.append("\nCOMMIT;\n")
    with open(OUT_SQL, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(
        f"[AIDB-H 6-Schema Seed] Generated {len(PATIENTS_DATA)} patients, {adm_id-1} admissions, "
        f"{diag_id-1} diagnoses, {lab_id-1} lab_results, {rx_id-1} prescriptions, "
        f"{rad_id-1} radiology_reports, {bill_id-1} billing_records, {cohort_id-1} cdw_cohort rows."
    )
    print(f"  -> SQL output: {OUT_SQL}")


if __name__ == "__main__":
    generate()
