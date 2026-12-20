"""
AIDB-H Optimization Agent (Autonomous Query & Indexing Advisor)
Inspects executed SELECT queries using database EXPLAIN plans and SQL structure
to detect full table scans (Seq Scan / SCAN / ALL) and recommend concrete CREATE INDEX statements.
"""

import re
from typing import Dict, List, Optional
from sqlalchemy import text


class OptimizationAgent:
    def _extract_tables_and_filter_columns(self, sql: str) -> Dict[str, List[str]]:
        """Extracts real referenced tables (excluding CTEs) and WHERE/JOIN filter columns from a SELECT query."""
        alias_to_table: Dict[str, str] = {}
        table_cols: Dict[str, List[str]] = {}

        # Identify CTE names defined via WITH cte_name AS ( ... ) or , cte_name AS ( ... )
        cte_names = {
            m.group(1).lower()
            for m in re.finditer(r"(?:\bWITH|,)\s+([A-Za-z_][A-Za-z0-9_]*)\s+AS\s*\(", sql, re.IGNORECASE)
        }

        # Match FROM table [AS] alias and JOIN table [AS] alias
        for m in re.finditer(
            r"\b(?:FROM|JOIN)\s+([A-Za-z_][A-Za-z0-9_]*)(?:\s+(?:AS\s+)?([A-Za-z_][A-Za-z0-9_]*))?",
            sql,
            re.IGNORECASE,
        ):
            tbl = m.group(1)
            if tbl.lower() in cte_names:
                continue
            alias = m.group(2)
            if alias and alias.upper() not in ("ON", "WHERE", "GROUP", "ORDER", "LIMIT", "INNER", "LEFT", "RIGHT", "JOIN", "SET"):
                alias_to_table[alias.lower()] = tbl
            alias_to_table[tbl.lower()] = tbl
            table_cols.setdefault(tbl, [])

        # Match alias.col in WHERE / ON / ORDER BY / GROUP BY clauses
        clause_match = re.search(r"\b(WHERE|ON|GROUP\s+BY|ORDER\s+BY)\b.*", sql, re.IGNORECASE | re.DOTALL)
        if clause_match:
            clause = clause_match.group(0)
            for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\b", clause):
                prefix, col = m.group(1).lower(), m.group(2)
                tbl = alias_to_table.get(prefix)
                if tbl and col not in table_cols[tbl]:
                    table_cols[tbl].append(col)

            # Single-table unqualified WHERE col = ...
            if len(table_cols) == 1:
                only_tbl = next(iter(table_cols.keys()))
                for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*(?:=|!=|<>|>|<|>=|<=|\bIN\b|\bLIKE\b|\bBETWEEN\b)", clause, re.IGNORECASE):
                    col = m.group(1)
                    if col.upper() not in ("WHERE", "AND", "OR", "NOT", "ON", "SELECT", "CASE", "WHEN", "THEN"):
                        if col not in table_cols[only_tbl]:
                            table_cols[only_tbl].append(col)

        return table_cols

    def _run_explain(self, engine, sql: str, dialect: str) -> List[str]:
        """Executes a read-only EXPLAIN plan for SELECT queries."""
        clean = sql.strip().rstrip(";")
        if not re.match(r"^(SELECT|WITH)\b", clean, re.IGNORECASE):
            return []

        d = (dialect or "").lower()
        if "sqlite" in d:
            explain_sql = f"EXPLAIN QUERY PLAN {clean}"
        elif "postgres" in d:
            explain_sql = f"EXPLAIN (FORMAT TEXT) {clean}"
        elif "mysql" in d:
            explain_sql = f"EXPLAIN {clean}"
        else:
            return []

        try:
            with engine.connect() as conn:
                rows = conn.execute(text(explain_sql)).fetchall()
                return [" | ".join(str(x) for x in r) for r in rows]
        except Exception as e:
            return [f"EXPLAIN unavailable: {e}"]

    def analyze_query(
        self,
        engine,
        sql: str,
        dialect: str = "postgresql",
        execution_ms: float = 0.0,
        is_en: bool = False,
    ) -> Dict:
        """Analyzes query execution plan and returns index/optimization recommendations."""
        plan_lines = self._run_explain(engine, sql, dialect) if engine is not None else []
        plan_text = "\n".join(plan_lines)
        has_full_scan = bool(
            re.search(r"\b(Seq Scan|SCAN\s+[A-Za-z_]|TABLE ACCESS FULL|ALL|Table Scan)\b", plan_text, re.IGNORECASE)
        )

        table_cols = self._extract_tables_and_filter_columns(sql)
        recommendations: List[Dict] = []

        known_pks = {
            ("patients", "patient_id"),
            ("admissions", "admission_id"),
            ("d_icd_diagnoses", "icd10_code"),
            ("diagnoses_icd", "diagnosis_id"),
            ("prescriptions", "prescription_id"),
            ("labevents", "lab_id"),
            ("clinical_notes", "note_id"),
        }

        for tbl, cols in table_cols.items():
            # Skip primary key columns that are already indexed by PK constraint
            candidate_cols = [
                c for c in cols
                if (tbl.lower(), c.lower()) not in known_pks
                and c.lower() != "id"
                and not (c.lower().endswith("_id") and c.lower().replace("_id", "") in tbl.lower())
            ]
            # Prioritize non-PK foreign keys and filter columns (e.g., icd10_code, patient_id in child tables, department)
            for col in candidate_cols[:2]:
                idx_name = f"idx_{tbl.lower()}_{col.lower()}"
                create_sql = f"CREATE INDEX IF NOT EXISTS {idx_name} ON {tbl} ({col});"
                recommendations.append({
                    "table": tbl,
                    "column": col,
                    "index_name": idx_name,
                    "suggested_sql": create_sql,
                    "reason": (
                        f"Column '{tbl}.{col}' is used in WHERE/JOIN filtering and may benefit from a B-Tree index."
                        if is_en
                        else f"'{tbl}.{col}' sütunu WHERE/JOIN filtrelemesinde kullanılıyor; B-Tree indeksi sorgu gecikmesini azaltabilir."
                    ),
                })

        if has_full_scan and recommendations:
            summary = (
                f"Full table scan detected ({execution_ms:.1f} ms). {len(recommendations)} index recommendation(s) generated."
                if is_en
                else f"Tam tablo taraması (Full/Seq Scan) tespit edildi ({execution_ms:.1f} ms). {len(recommendations)} indeks önerisi üretildi."
            )
        elif recommendations:
            summary = (
                f"Query completed in {execution_ms:.1f} ms. {len(recommendations)} preventive index suggestion(s) available."
                if is_en
                else f"Sorgu {execution_ms:.1f} ms içinde tamamlandı. Büyük veri setleri için {len(recommendations)} önleyici indeks önerisi hazır."
            )
        else:
            summary = (
                f"Query plan looks optimal ({execution_ms:.1f} ms). No additional indexes required."
                if is_en
                else f"Sorgu planı verimli görünüyor ({execution_ms:.1f} ms). Ek indeks gerekmiyor."
            )

        return {
            "has_full_scan": has_full_scan,
            "execution_ms": round(execution_ms, 2),
            "explain_plan": plan_lines,
            "recommendations": recommendations,
            "summary": summary,
        }
