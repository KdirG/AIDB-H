import os
import sys
import unittest
from sqlalchemy import create_engine

SERVICE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ROOT_DIR = os.path.abspath(os.path.join(SERVICE_DIR, "..", ".."))
DB_PATH = os.path.join(ROOT_DIR, "clinical-data", "aidb_h_clinical.db")

if SERVICE_DIR not in sys.path:
    sys.path.insert(0, SERVICE_DIR)

from agents.medical_rag import MedicalTerminologyRAG
from agents.kvkk_masker import KvkkPiiMasker
from agents.optimization_agent import OptimizationAgent
from agents.fhir_adapter import FhirAdapter
from agents.clinical_analysis import ClinicalAnalysisAgent
from agents.clinical_ingestion_agent import ClinicalIngestionAgent
from agents.hospital_rbac import ROLE_POLICIES, resolve_allowed_schemas, apply_role_kvkk_masking
from agents.synthea_generator import generate_synthea_bundle
from agents.llm_factory import (
    DEFAULT_OLLAMA_OPTIONS,
    ResilientOllamaChatCompletionClient,
    is_ollama_cuda_or_response_error,
)
from agents.privacy_shield import PiiPrivacyShield, is_cloud_llm, can_rehydrate_for_role
from agents.translator import TranslatorAgent
from agents.semantic_cache import SemanticCacheManager
from agents.temporal_manager import (
    build_audit_trigger_statements,
    build_archive_sql,
    build_row_history_sql,
    extract_table_name_from_sql,
)
from agents.clinical_ocr import DocumentLayoutExtractor


class TestAidbHModules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.exists(DB_PATH):
            import subprocess
            seed_script = os.path.join(ROOT_DIR, "clinical-data", "seed_clinical_db.py")
            if os.path.exists(seed_script):
                subprocess.run([sys.executable, seed_script], check=True)

    def test_medical_terminology_rag_turkish_and_english(self):
        rag = MedicalTerminologyRAG()
        res_tr = rag.enrich_prompt("Tip 2 diyabet ve yüksek tansiyon hastalarını getir")
        codes_tr = {m["icd10_code"] for m in res_tr["matched_terms"]}
        self.assertIn("E11", codes_tr)
        self.assertIn("I10", codes_tr)
        self.assertIn("E11", res_tr["clinical_context"])

        res_en = rag.enrich_prompt("Show patients admitted with acute myocardial infarction", is_en=True)
        codes_en = {m["icd10_code"] for m in res_en["matched_terms"]}
        self.assertIn("I21", codes_en)

    def test_kvkk_pii_masker(self):
        masker = KvkkPiiMasker()
        rows = [
            {
                "patient_id": 1,
                "tckn": "12345678901",
                "first_name": "Ahmet",
                "last_name": "Yılmaz",
                "phone": "05321234567",
                "birth_date": "1985-04-12",
                "icd10_code": "E11",
            }
        ]
        masked, cols = masker.mask_records(rows, enabled=True)
        self.assertEqual(masked[0]["tckn"], "123******01")
        self.assertEqual(masked[0]["first_name"], "Ah***")
        self.assertEqual(masked[0]["last_name"], "Yı***")
        self.assertEqual(masked[0]["phone"], "0532***67")
        self.assertEqual(masked[0]["birth_date"], "1985-**-**")
        self.assertEqual(masked[0]["icd10_code"], "E11")
        self.assertIn("tckn", cols)

    def test_optimization_agent_on_synthetic_clinical_db(self):
        self.assertTrue(os.path.exists(DB_PATH), "Synthetic clinical DB must exist")
        engine = create_engine(f"sqlite:///{DB_PATH}")
        opt = OptimizationAgent()
        sql = "SELECT * FROM diagnoses_icd d JOIN patients p ON d.patient_id = p.patient_id WHERE d.icd10_code = 'E11'"
        report = opt.analyze_query(engine, sql, dialect="sqlite", execution_ms=12.4)
        self.assertTrue(report["has_full_scan"])
        self.assertGreater(len(report["recommendations"]), 0)
        suggested_sqls = [r["suggested_sql"] for r in report["recommendations"]]
        self.assertTrue(any("CREATE INDEX" in s for s in suggested_sqls))

    def test_fhir_adapter_parses_r4_bundle(self):
        adapter = FhirAdapter()
        sample_bundle = {
            "resourceType": "Bundle",
            "entry": [
                {
                    "resource": {
                        "resourceType": "Patient",
                        "id": "pat-1",
                        "name": [{"given": ["Zeynep"], "family": "Kaya"}],
                        "gender": "female",
                        "birthDate": "1979-06-15",
                    }
                },
                {
                    "resource": {
                        "resourceType": "Condition",
                        "subject": {"reference": "Patient/pat-1"},
                        "code": {
                            "coding": [
                                {"system": "http://hl7.org/fhir/sid/icd-10", "code": "E11", "display": "Type 2 diabetes mellitus"},
                                {"system": "http://snomed.info/sct", "code": "44054006"},
                            ]
                        },
                    }
                },
                {
                    "resource": {
                        "resourceType": "Observation",
                        "subject": {"reference": "Patient/pat-1"},
                        "code": {"coding": [{"code": "4548-4", "display": "HbA1c"}]},
                        "valueQuantity": {"value": 8.2, "unit": "%"},
                    }
                },
            ],
        }
        parsed = adapter.parse_fhir_bundle(sample_bundle)
        self.assertEqual(len(parsed["patients"]), 1)
        self.assertEqual(parsed["diagnoses"][0]["icd10_code"], "E11")
        self.assertEqual(parsed["diagnoses"][0]["snomed_code"], "44054006")
        self.assertEqual(parsed["observations"][0]["value_num"], 8.2)

    def test_clinical_analysis_agent_insights_and_notes(self):
        analyst = ClinicalAnalysisAgent()
        insight = analyst.generate_clinical_insights(
            [{"flag": "HIGH", "total_cost": 4500.0}, {"flag": "NORMAL", "total_cost": 1500.0}],
            [{"category": "Kardiyoloji"}],
            is_en=False,
        )
        self.assertIn("1 YÜKSEK", insight)
        self.assertIn("3,000.00 TL", insight)

        engine = create_engine(f"sqlite:///{DB_PATH}")
        notes = analyst.search_clinical_notes(engine, ["diyabet", "E11"], limit=2)
        self.assertGreater(len(notes), 0)

    def test_clinical_ingestion_agent_turkish_note_to_fhir_r4(self):
        agent = ClinicalIngestionAgent()
        note = "52 yaşında erkek hasta Ahmet Yılmaz (TCKN: 13948271661), Mersin'den Tip 2 diyabet ve yüksek tansiyon şikayetiyle başvurdu. HbA1c 8.9%, Metformin 1000mg başlandı. 4500 TL maliyetle taburcu edildi."
        out = agent.ingest_clinical_note(note)
        codes = {d["icd10_code"] for d in out["extracted_entities"]["diagnoses"]}
        self.assertIn("E11", codes)
        self.assertIn("I10", codes)
        self.assertEqual(out["db_records"]["patients"]["tckn"], "139******61")
        self.assertEqual(out["db_records"]["patients"]["first_name"], "Ah***")
        self.assertEqual(out["db_records"]["patients"]["last_name"], "Yı***")
        self.assertEqual(out["db_records"]["admissions"]["total_cost"], 4500.0)
        self.assertEqual(out["fhir_bundle"]["resourceType"], "Bundle")
        self.assertEqual(out["fhir_bundle"]["type"], "transaction")

    def test_hospital_rbac_6_roles_and_schema_filtering(self):
        self.assertEqual(set(ROLE_POLICIES.keys()), {"doctor", "researcher", "lab_specialist", "pharmacist", "executive", "admin"})
        # Doctor: allowed hbys, lis, radiology; denied finance & pharmacy
        self.assertEqual(resolve_allowed_schemas("doctor", "auto"), ["hbys", "lis", "radiology"])
        self.assertEqual(resolve_allowed_schemas("doctor", "lis"), ["lis"])
        with self.assertRaises(PermissionError):
            resolve_allowed_schemas("doctor", "finance")
        # Executive: allowed finance, cdw; denied hbys
        self.assertEqual(resolve_allowed_schemas("executive", "auto"), ["finance", "cdw"])
        with self.assertRaises(PermissionError):
            resolve_allowed_schemas("executive", "hbys")
        # Pharmacist: allowed pharmacy, lis; denied radiology
        self.assertEqual(resolve_allowed_schemas("pharmacist", "pharmacy"), ["pharmacy"])
        with self.assertRaises(PermissionError):
            resolve_allowed_schemas("pharmacist", "radiology")
        # Admin: all 6 schemas
        self.assertEqual(len(resolve_allowed_schemas("admin", "auto")), 6)

    def test_hospital_rbac_kvkk_masking_levels(self):
        masker = KvkkPiiMasker()
        sample = [{
            "patient_id": 7,
            "full_name": "Ahmet Yılmaz",
            "tckn": "13948271661",
            "phone": "05321234567",
            "diagnosis_name": "Tip 2 diabetes mellitus",
            "findings_text": "Bilateral bazal infiltrasyon",
        }]
        # 1. Doctor: none (unmasked)
        d_rows, d_cols = apply_role_kvkk_masking(sample, "doctor", masker)
        self.assertEqual(d_cols, [])
        self.assertEqual(d_rows[0]["full_name"], "Ahmet Yılmaz")
        # 2. Pharmacist: contact_id only (tckn & phone masked, full_name kept)
        p_rows, p_cols = apply_role_kvkk_masking(sample, "pharmacist", masker)
        self.assertEqual(p_rows[0]["tckn"], "139******61")
        self.assertEqual(p_rows[0]["phone"], "0532***67")
        self.assertEqual(p_rows[0]["full_name"], "Ahmet Yılmaz")
        self.assertIn("tckn", p_cols)
        # 3. Researcher: full PII masking
        r_rows, r_cols = apply_role_kvkk_masking(sample, "researcher", masker)
        self.assertEqual(r_rows[0]["tckn"], "139******61")
        self.assertNotEqual(r_rows[0]["full_name"], "Ahmet Yılmaz")
        # 4. Admin: Blind DBA Principle (PII + clinical narrative masked)
        a_rows, a_cols = apply_role_kvkk_masking(sample, "admin", masker)
        self.assertEqual(a_rows[0]["tckn"], "139******61")
        self.assertEqual(a_rows[0]["findings_text"], "[KÖR DBA — GİZLENDİ]")
        self.assertEqual(a_rows[0]["diagnosis_name"], "[KÖR DBA — GİZLENDİ]")
        self.assertIn("findings_text", a_cols)

    def test_synthea_generator_produces_valid_fhir_r4_bundle(self):
        bundle = generate_synthea_bundle(index=0)
        self.assertEqual(bundle["resourceType"], "Bundle")
        meta = bundle.get("_aidb_synthea_meta") or {}
        self.assertEqual(meta.get("source_portal"), "https://synthea.mitre.org/downloads")
        self.assertEqual(meta.get("source_repo"), "https://github.com/synthetichealth/synthea")
        self.assertGreater(meta.get("total_available_patients", 0), 10)
        res_types = {e["resource"]["resourceType"] for e in bundle["entry"] if "resource" in e}
        self.assertTrue({"Patient", "Condition", "Observation", "Encounter"}.issubset(res_types))
        patient_res = next(e["resource"] for e in bundle["entry"] if e.get("resource", {}).get("resourceType") == "Patient")
        self.assertIn("https://github.com/synthetichealth/synthea", str(patient_res))
        # Also verify end-to-end FhirAdapter parsing on the real MITRE Synthea bundle
        parsed = FhirAdapter().parse_fhir_bundle(bundle)
        self.assertEqual(len(parsed["patients"]), 1)
        self.assertGreaterEqual(len(parsed["diagnoses"]), 1)
        self.assertGreaterEqual(len(parsed["observations"]), 1)

    def test_resilient_ollama_cuda_error_detection_and_options(self):
        self.assertEqual(DEFAULT_OLLAMA_OPTIONS["num_ctx"], 4096)
        self.assertEqual(DEFAULT_OLLAMA_OPTIONS["num_gpu"], 20)
        self.assertTrue(is_ollama_cuda_or_response_error(RuntimeError("CUDA out of memory 0xc0000409")))
        self.assertTrue(is_ollama_cuda_or_response_error(RuntimeError("llama-server status code: 500")))
        self.assertFalse(is_ollama_cuda_or_response_error(ValueError("normal validation error")))
        self.assertTrue(hasattr(ResilientOllamaChatCompletionClient, "_build_cpu_fallback_extra_args"))

    def test_cloud_privacy_shield_healthcare_and_role_rehydration(self):
        self.assertFalse(is_cloud_llm({"provider": "ollama", "model": "qwen2.5-coder:latest"}))
        self.assertTrue(is_cloud_llm({"provider": "gemini", "model": "gemini-2.5-flash", "apiKey": "test-key"}))
        self.assertTrue(can_rehydrate_for_role("doctor"))
        self.assertFalse(can_rehydrate_for_role("researcher"))
        self.assertFalse(can_rehydrate_for_role("executive"))
        self.assertFalse(can_rehydrate_for_role("admin"))

        shield = PiiPrivacyShield()
        rows = [{
            "patient_id": 42,
            "full_name": "Ahmet Yilmaz",
            "tckn": "10000000146",
            "phone": "05321234567",
            "birth_date": "1974-03-11",
            "icd10_code": "E11",
        }]
        masked = shield.mask_rows(rows)
        self.assertTrue(str(masked[0]["full_name"]).startswith("[PATIENT_NAME_"))
        self.assertTrue(str(masked[0]["tckn"]).startswith("[TCKN_"))
        self.assertTrue(str(masked[0]["phone"]).startswith("[PHONE_"))
        self.assertTrue(str(masked[0]["birth_date"]).startswith("[BIRTH_DATE_"))
        self.assertEqual(masked[0]["icd10_code"], "E11")

        cloud_reply = f"Hasta {masked[0]['full_name']} ({masked[0]['tckn']}) icin E11 tanisi bulundu."
        # Doctor rolunde re-hydrate izni var
        self.assertIn("Ahmet Yilmaz", shield.rehydrate(cloud_reply, hospital_role="doctor"))
        # Arastirmaci ve Kor DBA rollerinde yer tutucular asla geri acilmaz
        self.assertNotIn("Ahmet Yilmaz", shield.rehydrate(cloud_reply, hospital_role="researcher"))
        self.assertNotIn("10000000146", shield.rehydrate(cloud_reply, hospital_role="admin"))
        shield.clear()
        self.assertEqual(shield.masked_count, 0)

    def test_translator_preserves_medical_codes_drugs_and_schema_tables(self):
        raw = "hbys.patients tablosunda E11 ve K35.8 tanili, HbA1c 4548-4 yuksek ve Metformin kullanan hastalar"
        protected, token_map = TranslatorAgent._protect_medical_tokens(raw)
        self.assertNotIn("hbys.patients", protected)
        self.assertNotIn("E11", protected)
        self.assertNotIn("K35.8", protected)
        self.assertNotIn("4548-4", protected)
        self.assertNotIn("Metformin", protected)
        restored = TranslatorAgent._restore_medical_tokens(protected.lower(), token_map)
        for expected in ("hbys.patients", "E11", "K35.8", "4548-4", "HbA1c", "Metformin"):
            self.assertIn(expected, restored)

    def test_semantic_cache_rbac_and_clinical_entity_locks(self):
        # Farkli klinik varliklar eslesmemeli (Tip 1 vs Tip 2, E10 vs E11, erkek vs kadin, olumsuzlama)
        self.assertFalse(SemanticCacheManager.entities_match(
            "Tip 1 diyabet hastalarini listele",
            "Tip 2 diyabet hastalarini listele",
        ))
        self.assertFalse(SemanticCacheManager.entities_match(
            "ICD-10 kodu E10 olan hastalar",
            "ICD-10 kodu E11 olan hastalar",
        ))
        self.assertFalse(SemanticCacheManager.entities_match(
            "HbA1c degeri 8 uzerinde olan erkek hastalar",
            "HbA1c degeri 8 uzerinde olan kadin hastalar",
        ))
        self.assertFalse(SemanticCacheManager.entities_match(
            "Diyabet tanisi olan hastalar",
            "Diyabet tanisi olmayan hastalar",
        ))
        self.assertTrue(SemanticCacheManager.entities_match(
            "Tip 2 diyabet hastalarini getir",
            "Tip 2 diyabet hastalarini listele",
        ))
        # DML asla onbellege alinmamali
        self.assertFalse(SemanticCacheManager._is_safe_select_sql("DELETE FROM hbys.patients"))
        self.assertFalse(SemanticCacheManager._is_safe_select_sql("SELECT * FROM hbys.patients; DROP TABLE hbys.patients"))
        self.assertTrue(SemanticCacheManager._is_safe_select_sql("WITH c AS (SELECT 1) SELECT * FROM c"))

        # In-memory ChromaDB ile rol ve departman izolasyonu testi
        import chromadb
        client = chromadb.EphemeralClient()
        cache = SemanticCacheManager(chroma_client=client)
        q = "Tip 2 diyabet tanili hastalarin sayisi"
        sql = "SELECT COUNT(*) FROM hbys.diagnoses_icd WHERE icd10_code = 'E11'"
        saved = cache.save_to_cache(
            question=q,
            sql=sql,
            db_id="aidb_clinical",
            dialect="postgresql",
            hospital_role="doctor",
            target_db="hbys",
            allowed_schemas=["hbys"],
            medical_codes=["E11"],
        )
        self.assertTrue(saved)
        # Ayni rol + ayni sema + ayni ICD imzasi -> CACHE HIT
        hit = cache.get_cached_sql(
            question=q,
            db_id="aidb_clinical",
            dialect="postgresql",
            hospital_role="doctor",
            target_db="hbys",
            allowed_schemas=["hbys"],
            medical_codes=["E11"],
        )
        self.assertEqual(hit, sql)
        # Farkli rol (executive) -> CACHE MISS (RBAC sizintisi yok)
        miss_role = cache.get_cached_sql(
            question=q,
            db_id="aidb_clinical",
            dialect="postgresql",
            hospital_role="executive",
            target_db="hbys",
            allowed_schemas=["hbys"],
            medical_codes=["E11"],
        )
        self.assertIsNone(miss_role)
        # Farkli ICD imzasi (E10) -> CACHE MISS
        miss_icd = cache.get_cached_sql(
            question=q,
            db_id="aidb_clinical",
            dialect="postgresql",
            hospital_role="doctor",
            target_db="hbys",
            allowed_schemas=["hbys"],
            medical_codes=["E10"],
        )
        self.assertIsNone(miss_icd)

    def test_temporal_manager_schema_qualified_readonly_audit(self):
        tbl = extract_table_name_from_sql("SELECT * FROM hbys.patients WHERE city = 'Mersin'")
        self.assertEqual(tbl, "hbys.patients")
        stmts = build_audit_trigger_statements("hbys.patients", ["patient_id", "full_name"], "postgresql")
        self.assertEqual(len(stmts), 4)
        self.assertIn('"hbys"."patients_history"', stmts[0])
        archive_sql = build_archive_sql("hbys.patients", "postgresql", limit=50)
        self.assertIn('"hbys"."patients_history"', archive_sql)
        row_sql = build_row_history_sql("hbys.patients", "patient_id", 7, "postgresql")
        self.assertIn('"patient_id" = 7', row_sql)

    def test_clinical_ocr_layout_table_reconstruction(self):
        mock_ocr = [
            ([[10, 10], [100, 10], [100, 26], [10, 26]], "Parametre"),
            ([[150, 10], [230, 10], [230, 26], [150, 26]], "Yatis"),
            ([[280, 10], [380, 10], [380, 26], [280, 26]], "Taburculuk"),
            ([[10, 42], [100, 42], [100, 58], [10, 58]], "Lokosit"),
            ([[150, 42], [230, 42], [230, 58], [150, 58]], "14200"),
            ([[280, 42], [380, 42], [380, 58], [280, 58]], "8100"),
        ]
        md, tables, _ = DocumentLayoutExtractor._reconstruct_ocr_layout(mock_ocr)
        self.assertEqual(len(tables), 1)
        self.assertIn("| Parametre | Yatis | Taburculuk |", md)
        self.assertIn("| Lokosit | 14200 | 8100 |", md)


if __name__ == "__main__":
    unittest.main()
