"""
AIDB-H KVKK / HIPAA PII Anonymization & Masking Agent
Automatically detects and masks Personally Identifiable Information (PII) in query results
before returning data to non-privileged users or passing sample rows to external LLM APIs.
"""

import re
from typing import Any, Dict, List, Tuple


PII_COLUMN_PATTERNS = {
    "tckn": re.compile(r"(tckn|tc_kimlik|tcno|national_id|ssn|kimlik_no)", re.IGNORECASE),
    "name": re.compile(r"(first_name|last_name|full_name|ad_soyad|hasta_adi|patient_name|^ad$|^soyad$|^isim$)", re.IGNORECASE),
    "phone": re.compile(r"(phone|telefon|gsm|mobile|cep_tel)", re.IGNORECASE),
    "email": re.compile(r"(email|e_mail|eposta|mail)", re.IGNORECASE),
    "birth_date": re.compile(r"(birth_date|dogum_tarihi|dob)", re.IGNORECASE),
    "address": re.compile(r"(address|adres)", re.IGNORECASE),
}


def _mask_value(pii_type: str, val: Any) -> Any:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return val

    if pii_type == "tckn":
        if len(s) >= 5:
            return f"{s[:3]}{'*' * (len(s) - 5)}{s[-2:]}"
        return "***"

    if pii_type == "name":
        parts = s.split()
        masked_parts = [f"{p[:2]}***" if len(p) > 2 else f"{p[0]}*" for p in parts]
        return " ".join(masked_parts)

    if pii_type == "phone":
        if len(s) >= 6:
            return f"{s[:4]}***{s[-2:]}"
        return "***"

    if pii_type == "email":
        if "@" in s:
            user, domain = s.split("@", 1)
            return f"{user[:2]}***@{domain}"
        return "***"

    if pii_type == "birth_date":
        # Preserve birth year for clinical age analytics while masking exact day/month
        m = re.match(r"^(\d{4})[-/.]", s)
        if m:
            return f"{m.group(1)}-**-**"
        return "****-**-**"

    if pii_type == "address":
        return "[KVKK MASKELENDİ]"

    return "***"


class KvkkPiiMasker:
    def detect_pii_columns(self, columns: List[str]) -> Dict[str, str]:
        detected: Dict[str, str] = {}
        for col in columns:
            for pii_type, pattern in PII_COLUMN_PATTERNS.items():
                if pattern.search(col):
                    detected[col] = pii_type
                    break
        return detected

    def mask_records(self, rows: List[Dict[str, Any]], enabled: bool = True) -> Tuple[List[Dict[str, Any]], List[str]]:
        """Masks PII fields in a list of dict rows. Returns (masked_rows, list_of_masked_columns)."""
        if not enabled or not rows:
            return rows, []

        pii_cols = self.detect_pii_columns(list(rows[0].keys()))
        if not pii_cols:
            return rows, []

        masked_rows: List[Dict[str, Any]] = []
        for row in rows:
            new_row = dict(row)
            for col, pii_type in pii_cols.items():
                if col in new_row:
                    new_row[col] = _mask_value(pii_type, new_row[col])
            masked_rows.append(new_row)

        return masked_rows, list(pii_cols.keys())
