"""
AIDB-H RBAC & Clinical-Entity Locked Semantic Query Cache.

ChromaDB uzerinde ayri bir 'aidb_h_semantic_cache' koleksiyonu yonetir.
Yalnizca dogrulanmis, salt-okunur (SELECT / WITH) SQL sablonlarini onbellekler;
canli hasta satirlarini asla onbelleklemez (her cache hit'te SQL canli DB'de
calistirilir ve aktif rolun KVKK maskelemesinden gecirilir).

Guvenlik ve Klinik Dogruluk Kilitleri:
  1. Metadata izolasyonu: (db_id, dialect, hospital_role, target_db, allowed_schemas, medical_signature)
     Farkli hastane rolleri veya farkli departman hedefleri arasinda asla cache sizintisi olmaz.
  2. Klinik varlik kilidi: ICD-10 kodlari (E10 vs E11), LOINC kodlari, sayisal esikler,
     ilac adlari, tahlil adlari, cinsiyet/taburcu/modalite belirtecleri ve olumsuzlama
     ekleri birebir eslesmedikce cache hit donmez.
"""

import hashlib
import re
import threading
from typing import Dict, Iterable, Optional, Set


class SemanticCacheManager:
    COLLECTION_NAME = "aidb_h_semantic_cache"
    MAX_COSINE_DISTANCE = 0.03  # >= %97 kosinus benzerligi

    _STARTER_WORDS: Set[str] = {
        "list", "show", "get", "find", "select", "give", "fetch", "display",
        "count", "sum", "average", "avg", "top", "what", "which", "who",
        "how", "where", "when", "all", "total", "calculate", "return",
        "listele", "goster", "göster", "getir", "bul", "sec", "seç", "ver",
        "say", "topla", "ortalama", "en", "son", "ilk", "hangi", "kim",
        "kac", "kaç", "tum", "tüm", "butun", "bütün", "toplam", "hesapla",
        "bana", "lutfen", "lütfen", "hem", "ve", "ile",
    }

    _MONTH_ALIASES: Dict[str, str] = {
        "ocak": "m01", "january": "m01", "jan": "m01",
        "subat": "m02", "şubat": "m02", "february": "m02", "feb": "m02",
        "mart": "m03", "march": "m03", "mar": "m03",
        "nisan": "m04", "april": "m04", "apr": "m04",
        "mayis": "m05", "mayıs": "m05", "may": "m05",
        "haziran": "m06", "june": "m06", "jun": "m06",
        "temmuz": "m07", "july": "m07", "jul": "m07",
        "agustos": "m08", "ağustos": "m08", "august": "m08", "aug": "m08",
        "eylul": "m09", "eylül": "m09", "september": "m09", "sep": "m09",
        "ekim": "m10", "october": "m10", "oct": "m10",
        "kasim": "m11", "kasım": "m11", "november": "m11", "nov": "m11",
        "aralik": "m12", "aralık": "m12", "december": "m12", "dec": "m12",
    }

    # Kritik klinik terimler (yanlis pozitif onlemi: Tip 1 vs Tip 2, Erkek vs Kadin, MR vs BT vb.)
    _CLINICAL_CONCEPT_ALIASES: Dict[str, str] = {
        "diyabet": "diag_diabetes", "diabetes": "diag_diabetes", "seker": "diag_diabetes", "şeker": "diag_diabetes",
        "hipertansiyon": "diag_hypertension", "hypertension": "diag_hypertension", "tansiyon": "diag_hypertension",
        "pnomoni": "diag_pneumonia", "pnömoni": "diag_pneumonia", "zaturre": "diag_pneumonia", "zatürre": "diag_pneumonia", "pneumonia": "diag_pneumonia",
        "enfarktus": "diag_mi", "enfarktüs": "diag_mi", "stemi": "diag_mi", "infarction": "diag_mi",
        "apandisit": "diag_appendicitis", "appendicitis": "diag_appendicitis",
        "anemi": "diag_anemia", "anemia": "diag_anemia",
        "astim": "diag_asthma", "astım": "diag_asthma", "asthma": "diag_asthma",
        "koah": "diag_copd", "copd": "diag_copd",
        "bobrek": "diag_renal", "böbrek": "diag_renal", "renal": "diag_renal", "nefro": "diag_renal",
        "sepsis": "diag_sepsis", "migren": "diag_migraine", "migraine": "diag_migraine",
        "hba1c": "lab_hba1c", "glukoz": "lab_glucose", "glucose": "lab_glucose",
        "crp": "lab_crp", "kreatinin": "lab_creatinine", "creatinine": "lab_creatinine",
        "hemoglobin": "lab_hgb", "lokosit": "lab_wbc", "lökosit": "lab_wbc", "wbc": "lab_wbc",
        "ferritin": "lab_ferritin", "troponin": "lab_troponin", "potasyum": "lab_k", "sodyum": "lab_na",
        "panik": "flag_panic", "panic": "flag_panic", "kritik": "flag_critical", "critical": "flag_critical",
        "metformin": "drug_metformin", "ramipril": "drug_ramipril", "amlodipin": "drug_amlodipine",
        "atorvastatin": "drug_atorvastatin", "amoksisilin": "drug_amoxicillin", "parasetamol": "drug_paracetamol",
        "ibuprofen": "drug_ibuprofen", "insulin": "drug_insulin", "insülin": "drug_insulin",
        "aspirin": "drug_aspirin", "meropenem": "drug_meropenem", "furosemid": "drug_furosemide",
        "salbutamol": "drug_salbutamol", "warfarin": "drug_warfarin",
        "mr": "mod_mr", "mri": "mod_mr", "bt": "mod_bt", "ct": "mod_bt",
        "rontgen": "mod_xray", "röntgen": "mod_xray", "usg": "mod_usg",
        "erkek": "sex_male", "male": "sex_male", "kadin": "sex_female", "kadın": "sex_female", "female": "sex_female",
        "taburcu": "status_discharged", "discharged": "status_discharged",
        "sevk": "status_transferred", "ex": "status_ex", "eksitus": "status_ex", "vefat": "status_ex",
        "sgk": "fin_sgk", "fatura": "fin_billing", "maliyet": "fin_cost", "cost": "fin_cost",
        "stok": "inv_stock", "stock": "inv_stock", "kit": "inv_kit", "etkilesim": "drug_interaction", "etkileşim": "drug_interaction",
    }

    _NEGATION_TOKENS: Set[str] = {
        "degil", "değil", "haric", "hariç", "olmayan", "yok", "disinda", "dışında",
        "not", "without", "except", "exclude", "excluding", "no", "non",
    }

    _ICD10_REGEX = re.compile(r"(?<![A-Za-z0-9_])([A-TV-Z]\d{2}(?:\.\d{1,2})?)(?![A-Za-z0-9_])")
    _LOINC_REGEX = re.compile(r"(?<![A-Za-z0-9-])(\d{3,5}-\d)(?![A-Za-z0-9-])")

    def __init__(self, chroma_client, embedding_function=None, max_distance: float = MAX_COSINE_DISTANCE):
        self.chroma_client = chroma_client
        self.embedding_function = embedding_function
        self.max_distance = max_distance
        self._lock = threading.Lock()
        self.collection = self.chroma_client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            embedding_function=self.embedding_function,
            metadata={"hnsw:space": "cosine"},
        )

    @staticmethod
    def _normalize_meta(
        db_id,
        dialect: str,
        hospital_role: str,
        target_db: str = "auto",
        allowed_schemas: Optional[Iterable[str]] = None,
        medical_codes: Optional[Iterable[str]] = None,
    ):
        norm_db_id = str(db_id if db_id is not None and str(db_id).strip() != "" else "default").strip()
        norm_dialect = str(dialect or "postgresql").strip().lower()
        norm_role = str(hospital_role or "doctor").strip().lower()
        norm_target_db = str(target_db or "auto").strip().lower()
        schemas_list = sorted({str(s).strip().lower() for s in (allowed_schemas or []) if str(s).strip()})
        norm_schemas = ",".join(schemas_list) if schemas_list else "DEFAULT"
        codes_list = sorted({str(c).strip().upper() for c in (medical_codes or []) if str(c).strip()})
        norm_med_sig = ",".join(codes_list) if codes_list else "NONE"
        return norm_db_id, norm_dialect, norm_role, norm_target_db, norm_schemas, norm_med_sig

    @staticmethod
    def _is_safe_select_sql(sql: str) -> bool:
        """Yalnizca tekil, salt-okunur SELECT veya WITH ... SELECT sorgularini kabul eder."""
        if not sql or not isinstance(sql, str):
            return False
        cleaned = re.sub(r"^\s*(?:--[^\n]*\n|\s)+", "", sql).strip().rstrip(";").strip()
        if not cleaned:
            return False
        without_strings = re.sub(r"'(?:''|[^'])*'", "''", cleaned)
        if ";" in without_strings:
            return False
        upper = without_strings.upper()
        if not (upper.startswith("SELECT ") or upper.startswith("SELECT\n") or upper.startswith("WITH ") or upper.startswith("WITH\n")):
            return False
        forbidden = (
            "INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ",
            "TRUNCATE ", "CREATE ", "MERGE ", "EXEC ", "EXECUTE ",
        )
        if any(tok in upper for tok in forbidden):
            return False
        return True

    @classmethod
    def extract_entities(cls, text: str) -> Dict[str, Set[str]]:
        """
        Sorudaki sayilari, tirnak ici degerleri, aylari, ICD-10/LOINC kodlarini,
        klinik terimleri, olumsuzlama belirteclerini ve ozel isimleri cikarir.
        """
        if not text:
            return {
                "numbers": set(),
                "quoted": set(),
                "months": set(),
                "icd10_codes": set(),
                "loinc_codes": set(),
                "clinical_terms": set(),
                "negations": set(),
                "proper_nouns": set(),
            }

        numbers = set(re.findall(r"\b\d+(?:[.,]\d+)?\b", text))
        quoted = {
            m.strip().lower()
            for grp in re.findall(r"'([^']+)'|\"([^\"]+)\"", text)
            for m in grp
            if m and m.strip()
        }
        icd10_codes = {m.upper() for m in cls._ICD10_REGEX.findall(text)}
        loinc_codes = set(cls._LOINC_REGEX.findall(text))

        months: Set[str] = set()
        clinical_terms: Set[str] = set()
        negations: Set[str] = set()
        proper_nouns: Set[str] = set()

        # Tip 1 / Tip 2 diyabet ayirimi icin acik kalip
        if re.search(r"\btip\s*1\b|\btype\s*1\b", text, re.IGNORECASE):
            clinical_terms.add("diabetes_type_1")
        if re.search(r"\btip\s*2\b|\btype\s*2\b", text, re.IGNORECASE):
            clinical_terms.add("diabetes_type_2")

        # Karsilastirma operatorleri (>, <, >=, <=, altinda, ustunde, uzerinde)
        if re.search(r">=|(?:\b(?:en\s+az|uzerinde|üzerinde|ustunde|üstünde|fazla|buyuk|büyük|above|over|greater)\b)|>", text, re.IGNORECASE):
            clinical_terms.add("cmp_gt")
        if re.search(r"<=|(?:\b(?:en\s+fazla|altinda|altında|dusuk|düşük|az|kucuk|küçük|below|under|less)\b)|<", text, re.IGNORECASE):
            clinical_terms.add("cmp_lt")

        tokens = re.findall(r"[A-Za-zÇĞİÖŞÜçğıöşü][A-Za-zÇĞİÖŞÜçğıöşü0-9_'’.-]*", text)
        for idx, raw_tok in enumerate(tokens):
            base = re.split(r"['’]", raw_tok, maxsplit=1)[0]
            if not base:
                continue
            lower = base.lower()

            if lower in cls._MONTH_ALIASES:
                months.add(cls._MONTH_ALIASES[lower])
                continue

            if lower in cls._NEGATION_TOKENS:
                negations.add("NEG")
                continue

            if lower in cls._CLINICAL_CONCEPT_ALIASES:
                clinical_terms.add(cls._CLINICAL_CONCEPT_ALIASES[lower])
                continue

            # Sema.tablo adi dogrudan soruda geciyorsa kilitle
            if "." in base and base.split(".", 1)[0].lower() in {"hbys", "lis", "pharmacy", "radiology", "finance", "cdw", "public"}:
                proper_nouns.add(lower)
                continue

            # Turkce kesme isaretli ozel isimler (orn. Mersin'den, Ankara'daki)
            if ("'" in raw_tok or "’" in raw_tok) and len(base) >= 2:
                proper_nouns.add(lower)
                continue

            # Buyuk harf kisaltma / kod
            if len(base) >= 2 and base.isupper() and lower not in cls._STARTER_WORDS:
                proper_nouns.add(lower)
                continue

            if idx > 0 and base[0].isupper() and len(base) >= 2 and lower not in cls._STARTER_WORDS:
                proper_nouns.add(lower)

        return {
            "numbers": numbers,
            "quoted": quoted,
            "months": months,
            "icd10_codes": icd10_codes,
            "loinc_codes": loinc_codes,
            "clinical_terms": clinical_terms,
            "negations": negations,
            "proper_nouns": proper_nouns,
        }

    @classmethod
    def entities_match(cls, question_a: str, question_b: str) -> bool:
        ent_a = cls.extract_entities(question_a)
        ent_b = cls.extract_entities(question_b)
        return (
            ent_a["numbers"] == ent_b["numbers"]
            and ent_a["quoted"] == ent_b["quoted"]
            and ent_a["months"] == ent_b["months"]
            and ent_a["icd10_codes"] == ent_b["icd10_codes"]
            and ent_a["loinc_codes"] == ent_b["loinc_codes"]
            and ent_a["clinical_terms"] == ent_b["clinical_terms"]
            and ent_a["negations"] == ent_b["negations"]
            and ent_a["proper_nouns"] == ent_b["proper_nouns"]
        )

    def get_cached_sql(
        self,
        question: str,
        db_id,
        dialect: str,
        hospital_role: str,
        target_db: str = "auto",
        allowed_schemas: Optional[Iterable[str]] = None,
        medical_codes: Optional[Iterable[str]] = None,
    ) -> Optional[str]:
        """
        RBAC (hospital_role, target_db, allowed_schemas) ve tibbi imza (medical_signature)
        filtresiyle semantic_cache aramasi yapar.
        """
        if not question or not question.strip():
            return None

        norm_db_id, norm_dialect, norm_role, norm_target_db, norm_schemas, norm_med_sig = self._normalize_meta(
            db_id, dialect, hospital_role, target_db, allowed_schemas, medical_codes
        )
        where_filter = {
            "$and": [
                {"db_id": norm_db_id},
                {"dialect": norm_dialect},
                {"hospital_role": norm_role},
                {"target_db": norm_target_db},
                {"allowed_schemas": norm_schemas},
                {"medical_signature": norm_med_sig},
            ]
        }

        try:
            with self._lock:
                total = self.collection.count()
                if total == 0:
                    return None
                n_results = min(3, total)
                res = self.collection.query(
                    query_texts=[question.strip()],
                    n_results=n_results,
                    where=where_filter,
                    include=["documents", "metadatas", "distances"],
                )

            docs = (res.get("documents") or [[]])[0]
            metas = (res.get("metadatas") or [[]])[0]
            dists = (res.get("distances") or [[]])[0]

            for doc, meta, dist in zip(docs, metas, dists):
                if dist is None or dist > self.max_distance:
                    continue
                if not self.entities_match(question, doc or ""):
                    continue
                cached_sql = (meta or {}).get("sql")
                if cached_sql and self._is_safe_select_sql(cached_sql):
                    print(
                        f"[SemanticCache] CACHE HIT (distance={dist:.4f}, role={norm_role}, "
                        f"target_db={norm_target_db}, schemas={norm_schemas}, med={norm_med_sig})"
                    )
                    return cached_sql
            return None
        except Exception as e:
            print(f"[SemanticCache] Okuma uyarisi: {e}")
            return None

    def save_to_cache(
        self,
        question: str,
        sql: str,
        db_id,
        dialect: str,
        hospital_role: str,
        target_db: str = "auto",
        allowed_schemas: Optional[Iterable[str]] = None,
        medical_codes: Optional[Iterable[str]] = None,
    ) -> bool:
        """Yalnizca hatasiz calisan salt-okunur SELECT/WITH sorgu sablonlarini kaydeder."""
        if not question or not question.strip():
            return False
        if not self._is_safe_select_sql(sql):
            return False

        norm_q = question.strip()
        clean_sql = sql.strip().rstrip(";").strip()
        norm_db_id, norm_dialect, norm_role, norm_target_db, norm_schemas, norm_med_sig = self._normalize_meta(
            db_id, dialect, hospital_role, target_db, allowed_schemas, medical_codes
        )
        doc_id = hashlib.sha256(
            f"{norm_db_id}|{norm_dialect}|{norm_role}|{norm_target_db}|{norm_schemas}|{norm_med_sig}|{norm_q.lower()}".encode("utf-8")
        ).hexdigest()

        metadata = {
            "db_id": norm_db_id,
            "dialect": norm_dialect,
            "hospital_role": norm_role,
            "target_db": norm_target_db,
            "allowed_schemas": norm_schemas,
            "medical_signature": norm_med_sig,
            "sql": clean_sql,
        }

        try:
            with self._lock:
                self.collection.upsert(
                    ids=[doc_id],
                    documents=[norm_q],
                    metadatas=[metadata],
                )
            print(
                f"[SemanticCache] SQL onbellege kaydedildi (role={norm_role}, "
                f"target_db={norm_target_db}, schemas={norm_schemas}, med={norm_med_sig})"
            )
            return True
        except Exception as e:
            print(f"[SemanticCache] Kayit uyarisi: {e}")
            return False
