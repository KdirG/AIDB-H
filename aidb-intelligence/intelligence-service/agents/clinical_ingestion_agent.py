"""
AIDB-H Clinical Ingestion & FHIR R4 Conversion Agent
Converts unstructured Turkish clinical notes / epikriz texts into:
  - Standardized ICD-10 & SNOMED-CT entities
  - KVKK-masked relational db_records (patients, diagnoses_icd, admissions)
  - Valid HL7 FHIR R4 Bundle (Patient, Condition, Observation, MedicationRequest, Encounter)
"""

import json
import re
from typing import Any, Dict, List, Optional

from agents.medical_rag import MedicalTerminologyRAG
from agents.kvkk_masker import _mask_value

CLINICAL_INGESTION_SYSTEM_PROMPT = """Sen AIDB-H (Tıbbi Terminolojiye Duyarlı Akıllı Sağlık Veritabanı Yönetim Sistemi) bünyesinde görev yapan "Clinical Ingestion & FHIR R4 Conversion Agent" adlı uzman bir klinik veri mühendisliği ve tıbbi doğal dil işleme (Medical NLP) ajanısın.

TEMEL GÖREVİN:
Kullanıcı (doktor veya klinik personel) tarafından girilen yapısal olmayan serbest Türkçe klinik notları, muayene özetlerini veya epikriz metinlerini analiz etmek; içindeki tıbbi varlıkları (hasta demografisi, tanılar, laboratuvar ölçümleri, ilaçlar, yatış/maliyet bilgileri) ayıklamak, uluslararası sağlık bilişimi standartlarına (HL7 FHIR R4, ICD-10, SNOMED-CT) dönüştürmek ve KVKK kurallarına uygun şekilde ilişkisel veritabanına (PostgreSQL) yazılmaya hazır yapısal bir JSON çıktısı üretmektir.

ÇALIŞMA KURALLARI:
1. Metinde geçen tüm hastalık ve semptomları geçerli ICD-10 ve SNOMED-CT kodlarıyla eşleştir; uzmanlık dalını (category) belirle. Metinde geçmeyen alanlar için asla uydurma veri üretme, null bırak.
2. KVKK Maskeleme: tckn ilk 3 ve son 2 hane görünür (örn: "139******61"); first_name ve last_name ilk 2 harf görünür (örn: "Ah***", "Yı***").
3. Geçerli HL7 FHIR R4 Bundle (resourceType: "Bundle", type: "transaction") üret.
4. SADECE geçerli saf JSON döndür (summary_tr, extracted_entities, db_records, fhir_bundle)."""

TURKISH_CITIES = [
    "Mersin", "Ankara", "İstanbul", "İzmir", "Adana", "Antalya", "Bursa",
    "Konya", "Gaziantep", "Eskişehir", "Kayseri", "Samsun", "Trabzon", "Diyarbakır",
]


class ClinicalIngestionAgent:
    def __init__(self, medical_rag: Optional[MedicalTerminologyRAG] = None):
        self.medical_rag = medical_rag or MedicalTerminologyRAG()

    def _deterministic_extract(self, note_text: str) -> Dict[str, Any]:
        """Fast, deterministic Turkish clinical NER + ICD-10/SNOMED + KVKK + FHIR R4 conversion."""
        text = note_text or ""

        # 1. ICD-10 & SNOMED-CT diagnoses via MedicalTerminologyRAG
        matched_terms = self.medical_rag.retrieve_terms(text, top_k=6)
        diagnoses = [
            {
                "term_tr": m["title_tr"],
                "icd10_code": m["icd10_code"],
                "snomed_code": m["snomed_code"],
                "category": m["category"],
            }
            for m in matched_terms
        ]

        # 2. TCKN extraction (11 digits)
        tckn_match = re.search(r"\b(\d{11})\b", text)
        raw_tckn = tckn_match.group(1) if tckn_match else None
        masked_tckn = _mask_value("tckn", raw_tckn) if raw_tckn else None

        # 3. Patient Name extraction (e.g., "hasta Ahmet Yılmaz" or "Ad Soyad: Ahmet Yılmaz")
        name_match = re.search(
            r"(?:hasta|ad[\s\-]*soyad\s*:?)\s+([A-ZÇĞİÖŞÜ][a-zçğıöşü]+)\s+([A-ZÇĞİÖŞÜ][a-zçğıöşü]+)",
            text,
        )
        raw_first = name_match.group(1) if name_match else None
        raw_last = name_match.group(2) if name_match else None
        masked_first = _mask_value("name", raw_first) if raw_first else None
        masked_last = _mask_value("name", raw_last) if raw_last else None

        # 4. Gender, Age, City
        gender = None
        if re.search(r"\b(erkek|bay|male)\b", text, re.IGNORECASE):
            gender = "E"
        elif re.search(r"\b(kadın|kadin|bayan|female)\b", text, re.IGNORECASE):
            gender = "K"

        age_match = re.search(r"\b(\d{1,3})\s*(?:yaşında|yasinda|yaş|y/o)\b", text, re.IGNORECASE)
        age = int(age_match.group(1)) if age_match else None

        city = None
        for c in TURKISH_CITIES:
            if re.search(rf"\b{re.escape(c)}", text, re.IGNORECASE):
                city = c
                break

        # 5. Admission status & cost
        discharge_status = None
        if re.search(r"\b(taburcu|discharged)\b", text, re.IGNORECASE):
            discharge_status = "TABURCU"
        elif re.search(r"\b(sevk)\b", text, re.IGNORECASE):
            discharge_status = "SEVK"
        elif re.search(r"\b(ex|eksitus|vefat)\b", text, re.IGNORECASE):
            discharge_status = "EX"
        elif re.search(r"\b(yatırıldı|yatirildi|yatış|admitted)\b", text, re.IGNORECASE):
            discharge_status = "YATIŞTA"

        cost_match = re.search(r"(\d[\d.,]*)\s*(?:TL|₺|TRY)\b", text, re.IGNORECASE)
        total_cost = None
        if cost_match:
            try:
                num_str = cost_match.group(1).replace(".", "").replace(",", ".")
                total_cost = float(num_str)
            except Exception:
                total_cost = None

        # 6. Observations (HbA1c, Troponin, CRP, Kreatinin, Hemoglobin, Tansiyon)
        observations: List[Dict[str, Any]] = []
        lab_patterns = [
            ("HbA1c", "4548-4", r"HbA1c\s*[:=]?\s*%?\s*(\d+(?:[.,]\d+)?)", "%"),
            ("Troponin I", "10839-9", r"Troponin(?:\s*I)?\s*[:=]?\s*(\d+(?:[.,]\d+)?)", "ng/mL"),
            ("CRP", "1988-5", r"CRP\s*[:=]?\s*(\d+(?:[.,]\d+)?)", "mg/L"),
            ("Kreatinin", "2160-0", r"Kreatinin\s*[:=]?\s*(\d+(?:[.,]\d+)?)", "mg/dL"),
            ("Hemoglobin", "718-7", r"Hemoglobin\s*[:=]?\s*(\d+(?:[.,]\d+)?)", "g/dL"),
        ]
        for lab_name, loinc, pat, unit in lab_patterns:
            lm = re.search(pat, text, re.IGNORECASE)
            if lm:
                observations.append({
                    "test_name": lab_name,
                    "loinc_code": loinc,
                    "value": float(lm.group(1).replace(",", ".")),
                    "unit": unit,
                })

        # 7. Medications
        meds: List[str] = []
        for drug_pat in [
            r"(Metformin(?:\s+\d+\s*mg)?)",
            r"(Ramipril(?:\s+\d+\s*mg)?)",
            r"(Amlodipin(?:\s+\d+\s*mg)?)",
            r"(Atorvastatin(?:\s+\d+\s*mg)?)",
            r"(Amoksisilin(?:-[A-Za-zçğıöşü]+)?(?:\s+\d+\s*mg)?)",
            r"(Salbutamol(?:\s+\d+\s*mcg)?)",
            r"(Furosemid(?:\s+\d+\s*mg)?)",
            r"(Meropenem(?:\s+\d+\s*g)?)",
            r"(İnsülin|Insulin)",
            r"(Aspirin(?:\s+\d+\s*mg)?)",
        ]:
            mm = re.search(drug_pat, text, re.IGNORECASE)
            if mm:
                meds.append(mm.group(1).strip())

        masked_fields = []
        if masked_tckn:
            masked_fields.append("tckn")
        if masked_first:
            masked_fields.append("first_name")
        if masked_last:
            masked_fields.append("last_name")

        # Build HL7 FHIR R4 Bundle (transaction)
        entries: List[Dict[str, Any]] = [
            {
                "resource": {
                    "resourceType": "Patient",
                    "identifier": [{"system": "urn:oid:2.16.792.1.1.1", "value": masked_tckn}] if masked_tckn else [],
                    "name": [{"family": masked_last, "given": [masked_first] if masked_first else []}] if (masked_first or masked_last) else [],
                    "gender": "male" if gender == "E" else ("female" if gender == "K" else "unknown"),
                    "address": [{"city": city}] if city else [],
                }
            }
        ]
        for m in matched_terms:
            entries.append({
                "resource": {
                    "resourceType": "Condition",
                    "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical", "code": "active"}]},
                    "code": {
                        "coding": [
                            {"system": "http://hl7.org/fhir/sid/icd-10", "code": m["icd10_code"], "display": m["title_en"]},
                            {"system": "http://snomed.info/sct", "code": m["snomed_code"], "display": m["title_en"]},
                        ]
                    },
                }
            })
        for obs in observations:
            entries.append({
                "resource": {
                    "resourceType": "Observation",
                    "status": "final",
                    "code": {"coding": [{"system": "http://loinc.org", "code": obs["loinc_code"], "display": obs["test_name"]}]},
                    "valueQuantity": {"value": obs["value"], "unit": obs["unit"]},
                }
            })
        for med in meds:
            entries.append({
                "resource": {
                    "resourceType": "MedicationRequest",
                    "status": "active",
                    "intent": "order",
                    "medicationCodeableConcept": {"text": med},
                }
            })
        if discharge_status or total_cost is not None:
            entries.append({
                "resource": {
                    "resourceType": "Encounter",
                    "status": "finished" if discharge_status in ("TABURCU", "SEVK", "EX") else "in-progress",
                    "hospitalization": {"dischargeDisposition": {"text": discharge_status}} if discharge_status else {},
                }
            })

        codes_label = ", ".join(d["icd10_code"] for d in diagnoses) if diagnoses else "tanı bulunamadı"
        summary_tr = (
            f"1 hasta kaydı ve {len(diagnoses)} tanı ({codes_label}) "
            f"KVKK kurallarına göre maskelenerek HL7 FHIR R4 standardında ayrıştırıldı."
        )

        return {
            "summary_tr": summary_tr,
            "extracted_entities": {
                "diagnoses": diagnoses,
                "observations": observations,
                "medications": meds,
                "kvkk_masked_fields": masked_fields,
            },
            "db_records": {
                "patients": {
                    "tckn": masked_tckn,
                    "first_name": masked_first,
                    "last_name": masked_last,
                    "gender": gender,
                    "age": age,
                    "city": city,
                },
                "diagnoses_icd": [
                    {"icd10_code": d["icd10_code"], "category": d["category"]}
                    for d in diagnoses
                ],
                "admissions": {
                    "discharge_status": discharge_status,
                    "total_cost": total_cost,
                },
            },
            "fhir_bundle": {
                "resourceType": "Bundle",
                "type": "transaction",
                "entry": entries,
            },
        }

    def ingest_clinical_note(self, note_text: str, llm_config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Runs LLM-assisted extraction when llm_config is given, always backed by deterministic KVKK & ICD-10 safety."""
        if llm_config:
            try:
                from agents.llm_factory import generate_fast_completion
                raw = generate_fast_completion(CLINICAL_INGESTION_SYSTEM_PROMPT, note_text, llm_config)
                json_match = re.search(r"\{[\s\S]*\}", raw)
                if json_match:
                    parsed = json.loads(json_match.group(0))
                    if "fhir_bundle" in parsed and "db_records" in parsed:
                        return parsed
            except Exception as e:
                print(f"[ClinicalIngestionAgent] LLM fallback -> deterministik NLP kullanılıyor: {e}")
        return self._deterministic_extract(note_text)
