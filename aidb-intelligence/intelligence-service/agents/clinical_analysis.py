"""
AIDB-H Clinical Analysis Agent
Produces structured clinical insights from SQL query outputs (abnormal lab flags,
diagnosis distributions, cost/length-of-stay metrics) and searches unstructured clinical_notes.
"""

from typing import Any, Dict, List
from sqlalchemy import text


class ClinicalAnalysisAgent:
    def generate_clinical_insights(
        self,
        rows: List[Dict[str, Any]],
        matched_terms: List[Dict[str, Any]],
        is_en: bool = False,
    ) -> str:
        """Generates concise, deterministic clinical decision-support highlights from result rows."""
        if not rows:
            return ""

        insights: List[str] = []
        cols = {k.lower(): k for k in rows[0].keys()}

        # 1. Detect abnormal lab flags (HIGH / LOW)
        if "flag" in cols:
            flag_col = cols["flag"]
            high_cnt = sum(1 for r in rows if str(r.get(flag_col, "")).upper() == "HIGH")
            low_cnt = sum(1 for r in rows if str(r.get(flag_col, "")).upper() == "LOW")
            if high_cnt or low_cnt:
                insights.append(
                    f"Abnormal lab findings: {high_cnt} HIGH, {low_cnt} LOW out of {len(rows)} records."
                    if is_en
                    else f"Anormal laboratuvar bulgusu: {len(rows)} kayıtta {high_cnt} YÜKSEK (HIGH), {low_cnt} DÜŞÜK (LOW) değer."
                )

        # 2. Detect ICU / EX (mortality) signals in admissions
        if "discharge_status" in cols:
            st_col = cols["discharge_status"]
            ex_cnt = sum(1 for r in rows if str(r.get(st_col, "")).upper() == "EX")
            if ex_cnt:
                rate = (ex_cnt / len(rows)) * 100.0
                insights.append(
                    f"Mortality indicator: {ex_cnt} EX cases ({rate:.1f}% of returned cohort)."
                    if is_en
                    else f"Mortalite göstergesi: Dönen kohortta {ex_cnt} EX vakası (%{rate:.1f})."
                )

        # 3. Detect cost summary
        if "total_cost" in cols:
            c_col = cols["total_cost"]
            vals = [float(r[c_col]) for r in rows if r.get(c_col) is not None]
            if vals:
                avg_c = sum(vals) / len(vals)
                insights.append(
                    f"Average admission cost: {avg_c:,.2f} TL (max: {max(vals):,.2f} TL)."
                    if is_en
                    else f"Ortalama yatış maliyeti: {avg_c:,.2f} TL (en yüksek: {max(vals):,.2f} TL)."
                )

        # 4. Highlight matched clinical taxonomy
        if matched_terms and not insights:
            cats = sorted({m.get("category", "") for m in matched_terms if m.get("category")})
            if cats:
                insights.append(
                    f"Clinical scope: {', '.join(cats)} ({len(rows)} records analyzed)."
                    if is_en
                    else f"Klinik kapsam: {', '.join(cats)} ({len(rows)} kayıt analiz edildi)."
                )

        return " ".join(insights)

    def search_clinical_notes(self, engine, keywords: List[str], limit: int = 3) -> List[Dict[str, Any]]:
        """Searches unstructured clinical_notes table for matching terms when present."""
        if engine is None or not keywords:
            return []
        try:
            like_clauses = " OR ".join([f"LOWER(note_text) LIKE :kw{i}" for i in range(len(keywords[:4]))])
            params = {f"kw{i}": f"%{kw.lower()}%" for i, kw in enumerate(keywords[:4])}
            params["lim"] = limit
            sql = text(
                f"SELECT note_id, admission_id, note_type, note_text FROM clinical_notes "
                f"WHERE {like_clauses} LIMIT :lim"
            )
            with engine.connect() as conn:
                rows = conn.execute(sql, params).fetchall()
                return [
                    {"note_id": r[0], "admission_id": r[1], "note_type": r[2], "note_text": r[3]}
                    for r in rows
                ]
        except Exception:
            return []
