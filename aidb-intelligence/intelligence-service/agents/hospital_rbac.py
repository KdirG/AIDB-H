"""
AIDB-H 6-Role Hospital RBAC & KVKK Masking Policy Engine
Defines strict department-level schema access and role-specific KVKK/Blind-DBA masking rules:
  1. doctor         -> hbys, lis, radiology                  (KVKK: none - authorized clinician)
  2. researcher     -> cdw, lis, hbys                        (KVKK: full anonymization)
  3. lab_specialist -> lis, hbys                             (KVKK: full PII masking)
  4. pharmacist     -> pharmacy, lis                         (KVKK: contact & ID masking)
  5. executive      -> finance, cdw                          (KVKK: full PII masking)
  6. admin          -> hbys, lis, pharmacy, radiology, finance, cdw (KVKK: blind_dba)
"""

from typing import Any, Dict, List, Tuple
from agents.kvkk_masker import KvkkPiiMasker, _mask_value

ALL_HOSPITAL_SCHEMAS = ["hbys", "lis", "pharmacy", "radiology", "finance", "cdw"]

SCHEMA_LABELS_TR = {
    "hbys": "HBYS (Klinik & Tanı)",
    "lis": "Laboratuvar (LIS)",
    "pharmacy": "Eczane & Stok",
    "radiology": "Radyoloji (PACS)",
    "finance": "Finans & SGK",
    "cdw": "Klinik Veri Ambarı (CDW)",
}

ROLE_POLICIES: Dict[str, Dict[str, Any]] = {
    "doctor": {
        "label_tr": "Hekim / Klinisyen",
        "allowed_schemas": ["hbys", "lis", "radiology"],
        "kvkk_mode": "none",
        "can_ingest_note": True,
        "can_ingest_synthea": True,
        "can_manage_dba": False,
    },
    "researcher": {
        "label_tr": "Klinik Araştırmacı",
        "allowed_schemas": ["cdw", "lis", "hbys"],
        "kvkk_mode": "full",
        "can_ingest_note": False,
        "can_ingest_synthea": True,
        "can_manage_dba": False,
    },
    "lab_specialist": {
        "label_tr": "Laboratuvar Uzmanı",
        "allowed_schemas": ["lis", "hbys"],
        "kvkk_mode": "full",
        "can_ingest_note": False,
        "can_ingest_synthea": False,
        "can_manage_dba": False,
    },
    "pharmacist": {
        "label_tr": "Eczacı / İlaç Yönetimi",
        "allowed_schemas": ["pharmacy", "lis"],
        "kvkk_mode": "contact_id",
        "can_ingest_note": False,
        "can_ingest_synthea": False,
        "can_manage_dba": False,
    },
    "executive": {
        "label_tr": "Başhekimlik / Yönetici",
        "allowed_schemas": ["finance", "cdw"],
        "kvkk_mode": "full",
        "can_ingest_note": False,
        "can_ingest_synthea": False,
        "can_manage_dba": False,
    },
    "admin": {
        "label_tr": "Sistem Yöneticisi (DBA)",
        "allowed_schemas": list(ALL_HOSPITAL_SCHEMAS),
        "kvkk_mode": "blind_dba",
        "can_ingest_note": False,
        "can_ingest_synthea": False,
        "can_manage_dba": True,
    },
}

BLIND_DBA_SENSITIVE_COLUMNS = {
    "full_name", "first_name", "last_name", "tckn", "phone", "birth_date", "email", "address",
    "findings_text", "impression", "note_text", "diagnosis_name", "drug_name", "active_ingredient",
}

CONTACT_ID_PII_TYPES = {"tckn", "phone", "email", "address"}


def normalize_role(role: str) -> str:
    r = (role or "doctor").strip().lower()
    if r in ROLE_POLICIES:
        return r
    if "admin" in r:
        return "admin"
    return "doctor"


def resolve_allowed_schemas(hospital_role: str, target_db: str = "auto", is_en: bool = False) -> List[str]:
    """Returns authorized schemas for (hospital_role, target_db), raising PermissionError on violation."""
    role = normalize_role(hospital_role)
    policy = ROLE_POLICIES[role]
    allowed = list(policy["allowed_schemas"])
    target = (target_db or "auto").strip().lower()

    if target in ("", "auto", "all"):
        return allowed

    if target not in ALL_HOSPITAL_SCHEMAS:
        return allowed

    if target not in allowed:
        role_lbl = policy["label_tr"]
        sch_lbl = SCHEMA_LABELS_TR.get(target, target)
        msg = (
            f"Access denied: Role '{role}' is not authorized to query '{target}'."
            if is_en
            else f"Yetkisiz Erişim (RBAC): '{role_lbl}' rolü '{sch_lbl}' veritabanını sorgulama yetkisine sahip değildir."
        )
        raise PermissionError(msg)

    return [target]


def apply_role_kvkk_masking(
    rows: List[Dict[str, Any]],
    hospital_role: str,
    masker: KvkkPiiMasker,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    """Applies role-specific KVKK anonymization (none, contact_id, full, blind_dba)."""
    if not rows:
        return rows, []

    role = normalize_role(hospital_role)
    mode = ROLE_POLICIES[role]["kvkk_mode"]

    if mode == "none":
        return rows, []

    if mode == "full":
        return masker.mask_records(rows, enabled=True)

    if mode == "contact_id":
        pii_cols = masker.detect_pii_columns(list(rows[0].keys()))
        filtered = {c: t for c, t in pii_cols.items() if t in CONTACT_ID_PII_TYPES}
        if not filtered:
            return rows, []
        out = []
        for row in rows:
            nr = dict(row)
            for col, ptype in filtered.items():
                if col in nr:
                    nr[col] = _mask_value(ptype, nr[col])
            out.append(nr)
        return out, list(filtered.keys())

    if mode == "blind_dba":
        # Blind DBA Principle: mask all PII + clinical narrative/identity columns
        pii_cols = masker.detect_pii_columns(list(rows[0].keys()))
        masked_cols = set(pii_cols.keys())
        for col in rows[0].keys():
            if col.lower() in BLIND_DBA_SENSITIVE_COLUMNS:
                masked_cols.add(col)
        if not masked_cols:
            return rows, []
        out = []
        for row in rows:
            nr = dict(row)
            for col in masked_cols:
                if col in nr and nr[col] is not None:
                    if col in pii_cols:
                        nr[col] = _mask_value(pii_cols[col], nr[col])
                    else:
                        nr[col] = "[KÖR DBA — GİZLENDİ]"
            out.append(nr)
        return out, sorted(masked_cols)

    return masker.mask_records(rows, enabled=True)
