"""
AIDB-H HL7/FHIR R4 Adapter
Parses HL7/FHIR R4 JSON Bundles or fetches resources from a FHIR REST API
(Patient, Condition, Observation, MedicationRequest) and converts them into
AIDB-H relational clinical tables for unified SQL + RAG querying.
"""

import json
import urllib.request
from typing import Any, Dict, List


class FhirAdapter:
    def fetch_bundle_from_api(self, fhir_url: str, timeout: int = 10) -> Dict[str, Any]:
        """Fetches a FHIR R4 JSON Bundle from an HTTP(S) FHIR endpoint."""
        req = urllib.request.Request(
            fhir_url,
            headers={"Accept": "application/fhir+json, application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def parse_fhir_bundle(self, bundle: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
        """Normalizes a FHIR R4 Bundle into relational patient/diagnosis/observation/medication records."""
        patients: List[Dict[str, Any]] = []
        diagnoses: List[Dict[str, Any]] = []
        observations: List[Dict[str, Any]] = []
        medications: List[Dict[str, Any]] = []

        entries = bundle.get("entry") or []
        for entry in entries:
            res = entry.get("resource") or {}
            rtype = res.get("resourceType")

            if rtype == "Patient":
                name_obj = (res.get("name") or [{}])[0]
                given = " ".join(name_obj.get("given") or [])
                family = name_obj.get("family") or ""
                patients.append({
                    "fhir_id": res.get("id", ""),
                    "first_name": given,
                    "last_name": family,
                    "gender": res.get("gender", "unknown"),
                    "birth_date": res.get("birthDate", ""),
                })

            elif rtype == "Condition":
                codings = (res.get("code") or {}).get("coding") or []
                icd_code, snomed_code, display = "", "", ""
                for c in codings:
                    sys_uri = (c.get("system") or "").lower()
                    if "icd-10" in sys_uri or "icd10" in sys_uri:
                        icd_code = c.get("code", "")
                    elif "snomed" in sys_uri:
                        snomed_code = c.get("code", "")
                    if not display and c.get("display"):
                        display = c["display"]
                diagnoses.append({
                    "patient_ref": (res.get("subject") or {}).get("reference", ""),
                    "icd10_code": icd_code,
                    "snomed_code": snomed_code,
                    "display": display,
                    "onset": res.get("onsetDateTime", ""),
                })

            elif rtype == "Observation":
                codings = (res.get("code") or {}).get("coding") or []
                loinc = codings[0].get("code", "") if codings else ""
                name = codings[0].get("display", "") if codings else ""
                val_qty = res.get("valueQuantity") or {}
                observations.append({
                    "patient_ref": (res.get("subject") or {}).get("reference", ""),
                    "test_name": name,
                    "loinc_code": loinc,
                    "value_num": val_qty.get("value"),
                    "unit": val_qty.get("unit", ""),
                    "effective_time": res.get("effectiveDateTime", ""),
                })

            elif rtype == "MedicationRequest":
                codings = (res.get("medicationCodeableConcept") or {}).get("coding") or []
                drug = codings[0].get("display", "") if codings else ""
                code = codings[0].get("code", "") if codings else ""
                medications.append({
                    "patient_ref": (res.get("subject") or {}).get("reference", ""),
                    "drug_name": drug,
                    "code": code,
                    "authored_on": res.get("authoredOn", ""),
                })

        return {
            "patients": patients,
            "diagnoses": diagnoses,
            "observations": observations,
            "medications": medications,
        }
