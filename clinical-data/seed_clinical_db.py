"""
AIDB-H Synthetic Clinical Database Generator (MIMIC-IV / FHIR Inspired)
Generates deterministic, KVKK-safe synthetic patient data with real ICD-10 & SNOMED-CT codes,
medically coherent lab results, prescriptions, and unstructured clinical notes.

Outputs:
  - clinical-data/aidb_h_clinical_seed.sql  (PostgreSQL ready)
  - clinical-data/aidb_h_clinical.db        (SQLite ready for instant tests & benchmarks)
"""

import json
import os
import random
import sqlite3
from datetime import datetime, timedelta

random.seed(202604)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TERMS_PATH = os.path.join(BASE_DIR, "medical_terminology.json")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")
SQL_OUT_PATH = os.path.join(BASE_DIR, "aidb_h_clinical_seed.sql")
SQLITE_OUT_PATH = os.path.join(BASE_DIR, "aidb_h_clinical.db")

FIRST_NAMES_M = ["Ahmet", "Mehmet", "Mustafa", "Ali", "Hüseyin", "Hasan", "İbrahim", "Murat", "Emre", "Burak", "Kemal", "Yusuf", "Ömer", "Serkan", "Kadir"]
FIRST_NAMES_F = ["Fatma", "Ayşe", "Emine", "Hatice", "Zeynep", "Elif", "Merve", "Esra", "Selin", "Büşra", "Derya", "Gül", "Ceren", "Seda", "Deniz"]
LAST_NAMES = ["Yılmaz", "Kaya", "Demir", "Çelik", "Şahin", "Yıldız", "Yıldırım", "Öztürk", "Aydın", "Özdemir", "Arslan", "Doğan", "Kılıç", "Aslan", "Çetin"]
CITIES = ["Mersin", "Ankara", "İstanbul", "İzmir", "Adana", "Antalya", "Bursa", "Konya", "Gaziantep", "Eskişehir"]
BLOOD_TYPES = ["A+", "A-", "B+", "B-", "AB+", "AB-", "0+", "0-"]
ADMISSION_TYPES = ["ACİL", "POLİKLİNİK", "PLANLI YATIŞ", "YOĞUN BAKIM"]

# Clinically coherent drug & lab mappings per ICD-10 code
CLINICAL_PROTOCOLS = {
    "E11": {
        "drugs": [("Metformin 1000mg", "A10BA02", "2x1", "Oral"), ("Empagliflozin 10mg", "A10BK03", "1x1", "Oral")],
        "labs": [("HbA1c", "4548-4", 6.8, 11.4, "%", 4.0, 5.7), ("Açlık Kan Şekeri", "1558-6", 135, 290, "mg/dL", 70, 100)],
        "note": "Hasta tip 2 diyabet (E11) regülasyon bozukluğu ile başvurdu. HbA1c yüksek saptandı, oral antidiyabetik tedavisi ve diyet düzenlendi."
    },
    "I10": {
        "drugs": [("Ramipril 5mg", "C09AA05", "1x1", "Oral"), ("Amlodipin 5mg", "C08CA01", "1x1", "Oral")],
        "labs": [("Potasyum", "2823-3", 3.6, 5.1, "mmol/L", 3.5, 5.0), ("Kreatinin", "2160-0", 0.7, 1.3, "mg/dL", 0.6, 1.2)],
        "note": "Esansiyel hipertansiyon (I10) tanılı hastanın tansiyon takibi 160/95 mmHg ölçüldü. Antihipertansif tedavi revize edildi."
    },
    "I21": {
        "drugs": [("Asetilsalisilik Asit 100mg", "B01AC06", "1x1", "Oral"), ("Klopidogrel 75mg", "B01AC04", "1x1", "Oral"), ("Atorvastatin 40mg", "C10AA05", "1x1", "Oral")],
        "labs": [("Troponin I", "10839-9", 0.45, 18.5, "ng/mL", 0.0, 0.04), ("CK-MB", "13969-1", 12, 85, "U/L", 0, 5)],
        "note": "Göğüs ağrısı ile acil servise başvuran hastada Troponin yüksekliği ve EKG değişikliği ile Akut Miyokard Enfarktüsü (I21) tanısı konuldu."
    },
    "I50": {
        "drugs": [("Furosemid 40mg", "C03CA01", "1x1", "IV/Oral"), ("Bisoprolol 5mg", "C07AB07", "1x1", "Oral")],
        "labs": [("NT-proBNP", "33762-6", 450, 4800, "pg/mL", 0, 125), ("Kreatinin", "2160-0", 0.9, 1.8, "mg/dL", 0.6, 1.2)],
        "note": "Dispne ve pretibial ödem ile yatırılan hastada kalp yetmezliği (I50) dekompansasyonu saptandı. Diüretik tedaviye iyi yanıt alındı."
    },
    "J18": {
        "drugs": [("Amoksisilin-Klavulanat 1000mg", "J01CR02", "2x1", "Oral"), ("Seftriakson 1g", "J01DD04", "2x1", "IV")],
        "labs": [("CRP", "1988-5", 25, 210, "mg/L", 0, 5), ("WBC (Lökosit)", "6690-2", 11.5, 22.0, "10^3/uL", 4.0, 10.5)],
        "note": "Ateş, öksürük ve akciğer grafisinde infiltrasyon mevcut. Pnömoni (J18) tanısıyla antibiyoterapi başlandı."
    },
    "J44": {
        "drugs": [("Tiotropium 18mcg", "R03BB04", "1x1", "İnhaler"), ("Budesonid/Formoterol", "R03AK07", "2x1", "İnhaler")],
        "labs": [("SpO2", "2708-6", 86, 94, "%", 95, 100), ("CRP", "1988-5", 8, 65, "mg/L", 0, 5)],
        "note": "KOAH (J44) alevlenmesi nedeniyle bronkodilatör ve oksijen desteği uygulandı. Solunum fonksiyonları stabilize edildi."
    },
    "J45": {
        "drugs": [("Salbutamol 100mcg", "R03AC02", "PRN", "İnhaler"), ("Montelukast 10mg", "R03DC03", "1x1", "Oral")],
        "labs": [("Eozinofil", "711-2", 3.5, 9.2, "%", 0.0, 4.0)],
        "note": "Astım (J45) atağı ile başvuran hastada hışıltılı solunum mevcuttu, inhaler bronkodilatör sonrası rahatlama gözlendi."
    },
    "N18": {
        "drugs": [("Eritropoietin", "B03XA01", "Haftada 2", "SC"), ("Kalsiyum Asetat", "V03AE07", "3x1", "Oral")],
        "labs": [("Kreatinin", "2160-0", 1.9, 5.8, "mg/dL", 0.6, 1.2), ("eGFR", "33914-3", 14, 52, "mL/min", 60, 120)],
        "note": "Evre 3-4 Kronik Böbrek Hastalığı (N18) takibinde kreatinin yüksekliği ve eGFR düşüklüğü izlendi. Nefroloji kontrolü planlandı."
    },
    "D50": {
        "drugs": [("Demir (II) Sülfat 80mg", "B03AA07", "1x1", "Oral")],
        "labs": [("Hemoglobin", "718-7", 7.8, 11.4, "g/dL", 12.0, 16.0), ("Ferritin", "2276-4", 4, 14, "ng/mL", 15, 200)],
        "note": "Halsizlik şikayetiyle başvuran hastada düşük hemoglobin ve ferritin değerleri ile demir eksikliği anemisi (D50) saptandı."
    },
    "A41": {
        "drugs": [("Meropenem 1g", "J01DH02", "3x1", "IV"), ("Noradrenalin", "C01CA03", "İnfüzyon", "IV")],
        "labs": [("Prokalsitonin", "33959-8", 2.5, 32.0, "ng/mL", 0.0, 0.5), ("CRP", "1988-5", 110, 340, "mg/L", 0, 5), ("Laktat", "2524-7", 2.4, 7.2, "mmol/L", 0.5, 2.0)],
        "note": "Yoğun bakım ünitesinde sepsis (A41) protokolü uygulandı. Geniş spektrumlu antibiyotik ve sıvı resüsitasyonu başlandı."
    },
}

DEFAULT_PROTOCOL = {
    "drugs": [("Parasetamol 500mg", "N02BE01", "2x1", "Oral"), ("Pantoprazol 40mg", "A02BC02", "1x1", "Oral")],
    "labs": [("CRP", "1988-5", 1.0, 14.0, "mg/L", 0, 5), ("Hemoglobin", "718-7", 11.8, 15.6, "g/dL", 12.0, 16.0)],
    "note": "Rutin klinik değerlendirme tamamlandı, semptomatik tedavi düzenlenerek poliklinik kontrolü önerildi."
}


def sql_escape(val):
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, (int, float)):
        return str(val)
    return "'" + str(val).replace("'", "''") + "'"


def generate():
    with open(TERMS_PATH, "r", encoding="utf-8") as f:
        terms = json.load(f)
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    sql_lines = [schema_sql, "\nBEGIN;\n-- Seed Data\n"]

    # 1. d_icd_diagnoses
    for t in terms:
        sql_lines.append(
            f"INSERT INTO d_icd_diagnoses (icd10_code, snomed_code, title_en, title_tr, category) VALUES "
            f"({sql_escape(t['icd10_code'])}, {sql_escape(t['snomed_code'])}, {sql_escape(t['title_en'])}, {sql_escape(t['title_tr'])}, {sql_escape(t['category'])});"
        )

    # 2. patients (2,000 synthetic patients -> ~3,400 admissions, ~5,000 diagnoses, ~6,800 labevents)
    num_patients = 2000
    for pid in range(1, num_patients + 1):
        gender = random.choice(["E", "K"])
        fname = random.choice(FIRST_NAMES_M if gender == "E" else FIRST_NAMES_F)
        lname = random.choice(LAST_NAMES)
        tckn = f"{1000000 + pid}{random.randint(1000, 9999)}"[:11]
        birth_year = random.randint(1940, 2005)
        birth_date = f"{birth_year}-{random.randint(1,12):02d}-{random.randint(1,28):02d}"
        phone = f"05{random.randint(30,59)}{random.randint(1000000,9999999)}"
        city = random.choice(CITIES)
        blood = random.choice(BLOOD_TYPES)
        sql_lines.append(
            f"INSERT INTO patients (patient_id, tckn, first_name, last_name, gender, birth_date, phone, city, blood_type) VALUES "
            f"({pid}, {sql_escape(tckn)}, {sql_escape(fname)}, {sql_escape(lname)}, {sql_escape(gender)}, {sql_escape(birth_date)}, {sql_escape(phone)}, {sql_escape(city)}, {sql_escape(blood)});"
        )

    # 3. admissions, diagnoses_icd, prescriptions, labevents, clinical_notes
    adm_id = 1
    diag_id = 1
    presc_id = 1
    lab_id = 1
    note_id = 1
    base_date = datetime(2025, 1, 1, 8, 0, 0)

    for pid in range(1, num_patients + 1):
        num_adms = random.choices([1, 2, 3], weights=[0.5, 0.35, 0.15])[0]
        for _ in range(num_adms):
            primary_term = random.choice(terms)
            admit_dt = base_date + timedelta(days=random.randint(0, 420), hours=random.randint(0, 23))
            stay_days = random.randint(1, 14)
            disch_dt = admit_dt + timedelta(days=stay_days, hours=random.randint(1, 8))
            adm_type = "YOĞUN BAKIM" if primary_term["icd10_code"] in ("I21", "A41") else random.choice(ADMISSION_TYPES[:3])
            disch_status = random.choices(["TABURCU", "SEVK", "EX"], weights=[0.88, 0.08, 0.04])[0]
            cost = round(random.uniform(1200, 45000) if adm_type == "YOĞUN BAKIM" else random.uniform(450, 12500), 2)

            sql_lines.append(
                f"INSERT INTO admissions (admission_id, patient_id, admit_time, discharge_time, admission_type, department, discharge_status, total_cost) VALUES "
                f"({adm_id}, {pid}, {sql_escape(admit_dt.strftime('%Y-%m-%d %H:%M:%S'))}, {sql_escape(disch_dt.strftime('%Y-%m-%d %H:%M:%S'))}, "
                f"{sql_escape(adm_type)}, {sql_escape(primary_term['category'])}, {sql_escape(disch_status)}, {cost});"
            )

            # Primary diagnosis
            sql_lines.append(
                f"INSERT INTO diagnoses_icd (diagnosis_id, admission_id, patient_id, icd10_code, seq_num, is_primary) VALUES "
                f"({diag_id}, {adm_id}, {pid}, {sql_escape(primary_term['icd10_code'])}, 1, TRUE);"
            )
            diag_id += 1

            # Realistic clinical comorbidity modeling (e.g., T2DM + Hypertension, AMI + Heart Failure)
            comorbidity_map = {
                "E11": ["I10", "E78", "N18", "I25"],
                "I10": ["E11", "E78", "I50", "I25"],
                "I21": ["I10", "I50", "E11", "E78"],
                "I50": ["I10", "I48", "N18", "E11"],
                "J44": ["J18", "I10", "I50"],
                "I63": ["I10", "I48", "E11"],
                "N18": ["I10", "E11", "D50"],
                "A41": ["J18", "N17", "E11"],
            }
            if random.random() < 0.55:
                preferred_codes = comorbidity_map.get(primary_term["icd10_code"], [])
                preferred_terms = [t for t in terms if t["icd10_code"] in preferred_codes]
                if preferred_terms and random.random() < 0.75:
                    sec_term = random.choice(preferred_terms)
                else:
                    sec_term = random.choice([t for t in terms if t["icd10_code"] != primary_term["icd10_code"]])
                sql_lines.append(
                    f"INSERT INTO diagnoses_icd (diagnosis_id, admission_id, patient_id, icd10_code, seq_num, is_primary) VALUES "
                    f"({diag_id}, {adm_id}, {pid}, {sql_escape(sec_term['icd10_code'])}, 2, FALSE);"
                )
                diag_id += 1

            proto = CLINICAL_PROTOCOLS.get(primary_term["icd10_code"], DEFAULT_PROTOCOL)

            # Prescriptions
            for drug, atc, dosage, route in proto["drugs"]:
                sql_lines.append(
                    f"INSERT INTO prescriptions (prescription_id, admission_id, patient_id, drug_name, atc_code, dosage, route, start_date, end_date) VALUES "
                    f"({presc_id}, {adm_id}, {pid}, {sql_escape(drug)}, {sql_escape(atc)}, {sql_escape(dosage)}, {sql_escape(route)}, "
                    f"{sql_escape(admit_dt.strftime('%Y-%m-%d'))}, {sql_escape(disch_dt.strftime('%Y-%m-%d'))});"
                )
                presc_id += 1

            # Lab events
            for test_name, loinc, vmin, vmax, unit, rlow, rhigh in proto["labs"]:
                val = round(random.uniform(vmin, vmax), 2)
                flag = "HIGH" if val > rhigh else ("LOW" if val < rlow else "NORMAL")
                chart_dt = admit_dt + timedelta(hours=random.randint(1, 12))
                sql_lines.append(
                    f"INSERT INTO labevents (lab_id, admission_id, patient_id, test_name, loinc_code, value_num, unit, ref_low, ref_high, flag, chart_time) VALUES "
                    f"({lab_id}, {adm_id}, {pid}, {sql_escape(test_name)}, {sql_escape(loinc)}, {val}, {sql_escape(unit)}, {rlow}, {rhigh}, {sql_escape(flag)}, {sql_escape(chart_dt.strftime('%Y-%m-%d %H:%M:%S'))});"
                )
                lab_id += 1

            # Clinical note
            sql_lines.append(
                f"INSERT INTO clinical_notes (note_id, admission_id, patient_id, note_type, author_role, note_text, created_at) VALUES "
                f"({note_id}, {adm_id}, {pid}, 'EPİKRİZ', 'Uzman Doktor', {sql_escape(proto['note'])}, {sql_escape(disch_dt.strftime('%Y-%m-%d %H:%M:%S'))});"
            )
            note_id += 1
            adm_id += 1

    sql_lines.append("COMMIT;\n")
    full_sql = "\n".join(sql_lines)
    with open(SQL_OUT_PATH, "w", encoding="utf-8") as f:
        f.write(full_sql)

    # Also build SQLite DB for immediate local testing & benchmarks
    if os.path.exists(SQLITE_OUT_PATH):
        os.remove(SQLITE_OUT_PATH)
    conn = sqlite3.connect(SQLITE_OUT_PATH)
    conn.executescript(full_sql)
    conn.commit()
    conn.close()

    print(
        f"[AIDB-H Seed] Generated {num_patients} patients, {adm_id-1} admissions, "
        f"{diag_id-1} diagnoses, {presc_id-1} prescriptions, {lab_id-1} labevents, {note_id-1} clinical_notes."
    )
    print(f"  -> PostgreSQL SQL: {SQL_OUT_PATH}")
    print(f"  -> SQLite DB     : {SQLITE_OUT_PATH}")


if __name__ == "__main__":
    generate()
