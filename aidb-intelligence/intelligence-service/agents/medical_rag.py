"""
AIDB-H Medical Terminology RAG Agent (ICD-10 & SNOMED-CT)
Maps natural language Turkish/English clinical terms to standardized ICD-10 & SNOMED-CT codes
using a hybrid deterministic synonym index + ChromaDB semantic vector collection.
"""

import json
import os
import re
from typing import Dict, List, Optional


def _normalize_tr(text: str) -> str:
    if not text:
        return ""
    mapping = str.maketrans("İIĞÜŞÖÇığüşöç", "iigusocigusoc")
    cleaned = text.translate(mapping).lower()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


class MedicalTerminologyRAG:
    def __init__(self, terminology_path: Optional[str] = None, chroma_path: Optional[str] = None):
        if terminology_path is None:
            # Resolve relative to project root (../../clinical-data/medical_terminology.json)
            here = os.path.dirname(os.path.abspath(__file__))
            terminology_path = os.path.abspath(
                os.path.join(here, "..", "..", "..", "clinical-data", "medical_terminology.json")
            )
        self.terminology_path = terminology_path
        self.terms: List[Dict] = []
        self._by_code: Dict[str, Dict] = {}
        self._collection = None

        self._load_terms()
        self._init_vector_store(chroma_path)

    def _load_terms(self):
        if not os.path.exists(self.terminology_path):
            print(f"[MedicalRAG] Uyarı: Tıbbi terminoloji dosyası bulunamadı: {self.terminology_path}")
            return
        with open(self.terminology_path, "r", encoding="utf-8") as f:
            self.terms = json.load(f)
        for item in self.terms:
            self._by_code[item["icd10_code"].upper()] = item

    def _init_vector_store(self, chroma_path: Optional[str]):
        if not self.terms:
            return
        try:
            import chromadb

            path = chroma_path or os.environ.get("CHROMA_PATH") or os.path.join(
                os.path.dirname(os.path.abspath(__file__)), "..", "vanna_storage"
            )
            client = chromadb.PersistentClient(path=path)
            self._collection = client.get_or_create_collection(name="aidb_h_medical_terminology")
            if self._collection.count() < len(self.terms):
                ids, docs, metas = [], [], []
                for item in self.terms:
                    code = item["icd10_code"]
                    syns = ", ".join(item.get("synonyms", []))
                    doc = (
                        f"ICD-10: {code} | SNOMED-CT: {item['snomed_code']} | "
                        f"TR: {item['title_tr']} | EN: {item['title_en']} | "
                        f"Kategori: {item['category']} | Eş anlamlılar: {syns}"
                    )
                    ids.append(f"icd10_{code}")
                    docs.append(doc)
                    metas.append({
                        "icd10_code": code,
                        "snomed_code": item["snomed_code"],
                        "category": item["category"],
                    })
                self._collection.upsert(ids=ids, documents=docs, metadatas=metas)
        except Exception as e:
            print(f"[MedicalRAG] ChromaDB vektör koleksiyonu opsiyonel fallback modunda: {e}")
            self._collection = None

    def retrieve_terms(self, user_prompt: str, top_k: int = 4) -> List[Dict]:
        """Hybrid retrieval: exact/synonym match first, then ChromaDB semantic similarity."""
        if not user_prompt or not self.terms:
            return []

        norm_prompt = f" {_normalize_tr(user_prompt)} "
        matched: Dict[str, Dict] = {}

        # 1. Exact ICD-10 / SNOMED code or Turkish/English synonym match
        for item in self.terms:
            code = item["icd10_code"]
            code_norm = _normalize_tr(code)
            snomed_norm = _normalize_tr(item["snomed_code"])

            if f" {code_norm} " in norm_prompt or f" {snomed_norm} " in norm_prompt:
                matched[code] = {**item, "match_type": "exact_code"}
                continue

            for syn in item.get("synonyms", []):
                syn_norm = _normalize_tr(syn)
                if len(syn_norm) >= 3 and f" {syn_norm} " in norm_prompt:
                    matched[code] = {**item, "match_type": "synonym"}
                    break
                # Substring support for Turkish suffixes (e.g., "diyabetli", "hipertansiyonu", "pnomonili")
                if len(syn_norm) >= 5 and syn_norm in norm_prompt:
                    matched[code] = {**item, "match_type": "synonym_stem"}
                    break

        # 2. Semantic fallback via ChromaDB ONLY when exact/synonym search found nothing
        if self._collection is not None and len(matched) == 0:
            try:
                res = self._collection.query(query_texts=[user_prompt], n_results=min(2, len(self.terms)))
                metadatas = (res.get("metadatas") or [[]])[0]
                distances = (res.get("distances") or [[]])[0]
                for meta, dist in zip(metadatas, distances):
                    # Strict threshold to prevent unrelated clinical noise
                    if dist is not None and dist > 0.80:
                        continue
                    code = meta.get("icd10_code")
                    if code and code not in matched and code in self._by_code:
                        matched[code] = {**self._by_code[code], "match_type": "semantic_rag"}
            except Exception:
                pass

        return list(matched.values())[:top_k]

    def enrich_prompt(self, user_prompt: str, is_en: bool = False) -> Dict:
        """Returns matched medical concepts and a structured prompt context block for Query Agent."""
        matches = self.retrieve_terms(user_prompt)
        if not matches:
            return {"matched_terms": [], "clinical_context": ""}

        lines = [
            "=== MEDICAL TERMINOLOGY CONTEXT (ICD-10 & SNOMED-CT RAG) ==="
            if is_en
            else "=== TIBBİ TERMİNOLOJİ BAĞLAMI (ICD-10 & SNOMED-CT RAG) ==="
        ]
        for m in matches:
            lines.append(
                f"- {m['title_tr']} / {m['title_en']} => "
                f"icd10_code = '{m['icd10_code']}', snomed_code = '{m['snomed_code']}', "
                f"department/category = '{m['category']}'"
            )
        if len(matches) >= 2:
            codes_in = ", ".join(f"'{m['icd10_code']}'" for m in matches)
            lines.append(
                f"IMPORTANT: Filter diagnoses using exact icd10_code values ({codes_in}). "
                f"For comorbidity queries (patients having ALL of these diagnoses together), NEVER write "
                f"WHERE icd10_code = '{matches[0]['icd10_code']}' AND icd10_code = '{matches[1]['icd10_code']}' on the same row; "
                f"instead use a CTE or subquery: SELECT patient_id FROM diagnoses_icd WHERE icd10_code IN ({codes_in}) "
                f"GROUP BY patient_id HAVING COUNT(DISTINCT icd10_code) = {len(matches)}."
            )
        else:
            lines.append(
                f"IMPORTANT: Filter diagnoses using exact icd10_code = '{matches[0]['icd10_code']}' "
                f"(no need to redundantly filter by snomed_code or LIKE '%')."
            )
        lines.append(
            "CLINICAL VALUE CONVENTIONS: discharge_status uses ('TABURCU', 'SEVK', 'EX'); "
            "admission_type uses ('ACİL', 'POLİKLİNİK', 'PLANLI YATIŞ', 'YOĞUN BAKIM'); "
            "gender uses ('E', 'K'). NEVER use English literals like 'Discharged', and "
            "NEVER add a discharge_status filter unless the user explicitly asks for it."
        )
        return {
            "matched_terms": matches,
            "clinical_context": "\n".join(lines),
        }
