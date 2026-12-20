"""
AIDB-H Read-Only Clinical Audit Trail & Cross-Dialect Temporal Manager.

Saglik veritabanlarinda yasal denetim izi (Audit Trail) icin coklu veritabani
lehcesinde (PostgreSQL, MSSQL, MySQL, Oracle, Firebird) sema-nitelikli tablo
gecmisi (orn. hbys.patients -> hbys.patients_history) ve arka plan DBA audit
trigger DDL uretimi saglar.

Klinik degistirilemezlik (append-only) ilkesi geregi sohbet uzerinden satir
geri yukleme (RESTORE / UPDATE) fonksiyonu icermez.
"""

import re
from typing import List, Optional, Tuple
from sqlalchemy import inspect, text


def quote_id(name: str, dialect: str) -> str:
    d = (dialect or "postgresql").lower()
    if d == "mysql":
        return f"`{name}`"
    if d in ("postgresql", "oracle", "firebird"):
        return f'"{name}"'
    return f"[{name}]"


def _strip_quotes(name: str) -> str:
    if not name:
        return ""
    s = name.strip()
    if (s.startswith("[") and s.endswith("]")) or (s.startswith('"') and s.endswith('"')) or (s.startswith("`") and s.endswith("`")):
        return s[1:-1]
    return s


def split_schema_table(table_ref: str) -> Tuple[Optional[str], str]:
    """'hbys.patients' -> ('hbys', 'patients'), 'patients' -> (None, 'patients')."""
    if not table_ref:
        return None, ""
    raw = table_ref.strip()
    if "." in raw:
        sch, tbl = raw.split(".", 1)
        return _strip_quotes(sch), _strip_quotes(tbl)
    return None, _strip_quotes(raw)


def format_qualified_table(table_ref: str, dialect: str) -> str:
    sch, tbl = split_schema_table(table_ref)
    if sch:
        return f"{quote_id(sch, dialect)}.{quote_id(tbl, dialect)}"
    return quote_id(tbl, dialect)


def history_table_ref(table_ref: str, dialect: str) -> str:
    d = (dialect or "postgresql").lower()
    sch, tbl = split_schema_table(table_ref)
    if d in ("oracle", "firebird"):
        hist_tbl = f"{tbl}_HISTORY"
    elif d == "mssql":
        hist_tbl = f"{tbl}_History"
    else:
        hist_tbl = f"{tbl}_history"
    return f"{sch}.{hist_tbl}" if sch else hist_tbl


def extract_table_name_from_sql(sql: str) -> Optional[str]:
    """Sorgudan sema-nitelikli tablo adini (orn. hbys.patients) veya yalin tablo adini cikarir."""
    if not sql:
        return None
    ident = r'[\["`]?[A-Za-z_\u00C0-\u017F][\w\u00C0-\u017F]*[\]"`]?'
    m_from = re.search(
        rf"\bFROM\s+({ident}(?:\.{ident})?)",
        sql,
        re.IGNORECASE | re.UNICODE,
    )
    if m_from:
        sch, tbl = split_schema_table(m_from.group(1))
        return f"{sch}.{tbl}" if sch else tbl
    m_dml = re.search(
        rf"\b(?:UPDATE|INTO)\s+({ident}(?:\.{ident})?)",
        sql,
        re.IGNORECASE | re.UNICODE,
    )
    if m_dml:
        sch, tbl = split_schema_table(m_dml.group(1))
        return f"{sch}.{tbl}" if sch else tbl
    return None


def _get_table_columns(engine, table_ref: str, dialect: str) -> List[str]:
    d = (dialect or "postgresql").lower()
    sch, tbl = split_schema_table(table_ref)
    try:
        inspector = inspect(engine)
        cols = [c["name"] for c in inspector.get_columns(tbl, schema=sch)]
        if cols:
            return cols
    except Exception:
        pass

    if d == "oracle":
        try:
            with engine.connect() as conn:
                rows = conn.execute(
                    text("SELECT column_name FROM user_tab_columns WHERE UPPER(table_name) = UPPER(:t) ORDER BY column_id"),
                    {"t": tbl},
                ).fetchall()
                return [r[0] for r in rows]
        except Exception:
            pass
    return []


def build_audit_trigger_statements(table_ref: str, columns: List[str], dialect: str) -> List[str]:
    """
    Arka plan DBA denetim izi (Audit Trail) icin lehceye uygun _history tablosu
    ve BEFORE UPDATE / DELETE tetikleyici DDL ifadelerini uretir.
    """
    d = (dialect or "postgresql").lower()
    sch, tbl = split_schema_table(table_ref)
    q_tbl = format_qualified_table(table_ref, d)
    hist_ref = history_table_ref(table_ref, d)
    q_hist = format_qualified_table(hist_ref, d)
    safe_ident = re.sub(r"[^A-Za-z0-9_]", "_", f"{sch}_{tbl}" if sch else tbl)

    if d == "mssql":
        hist_schema = sch or "dbo"
        _, hist_tbl_only = split_schema_table(hist_ref)
        return [
            (
                f"ALTER TABLE {q_tbl} ADD "
                "SysStartTime DATETIME2 GENERATED ALWAYS AS ROW START HIDDEN NOT NULL DEFAULT SYSUTCDATETIME(), "
                "SysEndTime DATETIME2 GENERATED ALWAYS AS ROW END HIDDEN NOT NULL DEFAULT CONVERT(DATETIME2, '9999-12-31 23:59:59.9999999'), "
                "PERIOD FOR SYSTEM_TIME (SysStartTime, SysEndTime);"
            ),
            f"ALTER TABLE {q_tbl} SET (SYSTEM_VERSIONING = ON (HISTORY_TABLE = {quote_id(hist_schema, d)}.{quote_id(hist_tbl_only, d)}));",
        ]

    if d == "postgresql":
        col_list = ", ".join(quote_id(c, d) for c in columns)
        old_list = ", ".join(f"OLD.{quote_id(c, d)}" for c in columns)
        fn_prefix = f"{quote_id(sch, d)}." if sch else ""
        fn_name = f"{fn_prefix}aidb_h_audit_fn_{safe_ident.lower()}"
        trg_name = f"aidb_h_audit_trg_{safe_ident.lower()}"
        return [
            (
                f"CREATE TABLE IF NOT EXISTS {q_hist} AS "
                f'SELECT *, NOW()::timestamp AS "SysStartTime", NOW()::timestamp AS "SysEndTime", '
                f"'UPDATE'::varchar(16) AS \"AuditOp\" "
                f"FROM {q_tbl} WHERE 1 = 0"
            ),
            (
                f"CREATE OR REPLACE FUNCTION {fn_name}() RETURNS TRIGGER AS $$ "
                f"BEGIN "
                f'INSERT INTO {q_hist} ({col_list}, "SysStartTime", "SysEndTime", "AuditOp") '
                f"VALUES ({old_list}, NOW()::timestamp, NOW()::timestamp, TG_OP); "
                f"IF TG_OP = 'DELETE' THEN RETURN OLD; END IF; "
                f"RETURN NEW; "
                f"END; $$ LANGUAGE plpgsql"
            ),
            f"DROP TRIGGER IF EXISTS {trg_name} ON {q_tbl}",
            (
                f"CREATE TRIGGER {trg_name} "
                f"BEFORE UPDATE OR DELETE ON {q_tbl} "
                f"FOR EACH ROW EXECUTE FUNCTION {fn_name}()"
            ),
        ]

    if d == "mysql":
        col_list = ", ".join(quote_id(c, d) for c in columns)
        old_list = ", ".join(f"OLD.{quote_id(c, d)}" for c in columns)
        trg_upd = f"aidb_h_audit_upd_{safe_ident.lower()}"
        trg_del = f"aidb_h_audit_del_{safe_ident.lower()}"
        return [
            (
                f"CREATE TABLE IF NOT EXISTS {q_hist} AS "
                f"SELECT t.*, CURRENT_TIMESTAMP AS `SysStartTime`, CURRENT_TIMESTAMP AS `SysEndTime` "
                f"FROM {q_tbl} t WHERE 1 = 0"
            ),
            f"DROP TRIGGER IF EXISTS `{trg_upd}`",
            (
                f"CREATE TRIGGER `{trg_upd}` BEFORE UPDATE ON {q_tbl} "
                f"FOR EACH ROW "
                f"INSERT INTO {q_hist} ({col_list}, `SysStartTime`, `SysEndTime`) "
                f"VALUES ({old_list}, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            f"DROP TRIGGER IF EXISTS `{trg_del}`",
            (
                f"CREATE TRIGGER `{trg_del}` BEFORE DELETE ON {q_tbl} "
                f"FOR EACH ROW "
                f"INSERT INTO {q_hist} ({col_list}, `SysStartTime`, `SysEndTime`) "
                f"VALUES ({old_list}, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
        ]

    if d == "oracle":
        col_list = ", ".join(quote_id(c, d) for c in columns)
        old_list = ", ".join(f":OLD.{quote_id(c, d)}" for c in columns)
        trg_name = f"AIDBH_AUD_{safe_ident.upper()[:18]}"
        return [
            (
                f"CREATE TABLE {q_hist} AS "
                f'SELECT t.*, CAST(SYSTIMESTAMP AS TIMESTAMP) AS "SysStartTime", CAST(SYSTIMESTAMP AS TIMESTAMP) AS "SysEndTime" '
                f"FROM {q_tbl} t WHERE 1 = 0"
            ),
            (
                f"CREATE OR REPLACE TRIGGER {trg_name} "
                f"BEFORE UPDATE OR DELETE ON {q_tbl} "
                f"FOR EACH ROW "
                f"BEGIN "
                f'INSERT INTO {q_hist} ({col_list}, "SysStartTime", "SysEndTime") '
                f"VALUES ({old_list}, SYSTIMESTAMP, SYSTIMESTAMP); "
                f"END;"
            ),
        ]

    if d == "firebird":
        col_list = ", ".join(quote_id(c, d) for c in columns)
        old_list = ", ".join(f"OLD.{quote_id(c, d)}" for c in columns)
        trg_name = f"AIDBH_AUD_{safe_ident.upper()[:18]}"
        col_defs = ", ".join(f"{quote_id(c, d)} VARCHAR(500)" for c in columns)
        return [
            (
                f"CREATE TABLE {q_hist} ({col_defs}, "
                '"SysStartTime" TIMESTAMP, "SysEndTime" TIMESTAMP)'
            ),
            (
                f"CREATE OR ALTER TRIGGER {trg_name} FOR {q_tbl} "
                f"ACTIVE BEFORE UPDATE OR DELETE POSITION 0 AS "
                f"BEGIN "
                f'INSERT INTO {q_hist} ({col_list}, "SysStartTime", "SysEndTime") '
                f"VALUES ({old_list}, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP); "
                f"END"
            ),
        ]

    return []


def ensure_audit_trigger(engine, table_ref: str, dialect: str) -> bool:
    """
    DBA arka plan denetim izi tetikleyicisini kurar (salt arka plan audit amacli).
    """
    d = (dialect or "postgresql").lower()
    try:
        if d == "mssql":
            with engine.begin() as conn:
                res = conn.execute(
                    text("SELECT temporal_type FROM sys.tables WHERE object_id = OBJECT_ID(:t)"),
                    {"t": table_ref},
                ).scalar()
                if res == 0:
                    for stmt in build_audit_trigger_statements(table_ref, [], d):
                        conn.execute(text(stmt))
            return True

        columns = _get_table_columns(engine, table_ref, d)
        if not columns:
            return False

        stmts = build_audit_trigger_statements(table_ref, columns, d)
        if not stmts:
            return False

        if d in ("oracle", "firebird"):
            _, hist_tbl = split_schema_table(history_table_ref(table_ref, d))
            with engine.begin() as conn:
                check_q = (
                    "SELECT COUNT(*) FROM user_tables WHERE UPPER(table_name) = UPPER(:t)"
                    if d == "oracle"
                    else "SELECT COUNT(*) FROM RDB$RELATIONS WHERE TRIM(UPPER(RDB$RELATION_NAME)) = UPPER(:t)"
                )
                exists = conn.execute(text(check_q), {"t": hist_tbl}).scalar()
                if not exists:
                    conn.execute(text(stmts[0]))
                conn.execute(text(stmts[1]))
            return True

        with engine.begin() as conn:
            for stmt in stmts:
                conn.execute(text(stmt))
        return True
    except Exception as e:
        print(f"[AuditTemporal] Denetim izi yapilandirma uyarisi ({d}/{table_ref}): {e}")
        return False


def build_archive_sql(table_ref: str, dialect: str, limit: int = 100) -> str:
    """Tum tablonun salt-okunur denetim izi arsivini (canli + gecmis satirlar) getirir."""
    d = (dialect or "postgresql").lower()
    q_tbl = format_qualified_table(table_ref, d)
    q_hist = format_qualified_table(history_table_ref(table_ref, d), d)

    if d == "mssql":
        return (
            f"SELECT TOP {limit} *, SysStartTime, SysEndTime FROM {q_tbl} FOR SYSTEM_TIME ALL "
            "ORDER BY CASE WHEN SysEndTime >= '9999-12-31' THEN SysStartTime ELSE SysEndTime END DESC"
        )

    if d == "postgresql":
        return (
            f"SELECT * FROM ("
            f"SELECT *, NOW()::timestamp AS \"SysStartTime\", TIMESTAMP '9999-12-31 23:59:59' AS \"SysEndTime\", 'CURRENT'::varchar(16) AS \"AuditOp\" FROM {q_tbl} "
            f"UNION ALL "
            f"SELECT * FROM {q_hist}"
            f") AS _aidb_audit "
            f'ORDER BY "SysEndTime" DESC LIMIT {limit}'
        )

    if d == "mysql":
        return (
            f"SELECT * FROM ("
            f"SELECT t.*, CURRENT_TIMESTAMP AS `SysStartTime`, TIMESTAMP('9999-12-31 23:59:59') AS `SysEndTime` FROM {q_tbl} t "
            f"UNION ALL "
            f"SELECT * FROM {q_hist}"
            f") AS _aidb_audit "
            f"ORDER BY `SysEndTime` DESC LIMIT {limit}"
        )

    if d == "oracle":
        return (
            f"SELECT * FROM ("
            f'SELECT t.*, CAST(SYSTIMESTAMP AS TIMESTAMP) AS "SysStartTime", TIMESTAMP \'9999-12-31 23:59:59\' AS "SysEndTime" FROM {q_tbl} t '
            f"UNION ALL "
            f"SELECT * FROM {q_hist}"
            f') ORDER BY "SysEndTime" DESC FETCH FIRST {limit} ROWS ONLY'
        )

    if d == "firebird":
        return (
            f"SELECT FIRST {limit} * FROM ("
            f'SELECT t.*, CURRENT_TIMESTAMP AS "SysStartTime", TIMESTAMP \'9999-12-31 23:59:59\' AS "SysEndTime" FROM {q_tbl} t '
            f"UNION ALL "
            f"SELECT * FROM {q_hist}"
            f') ORDER BY "SysEndTime" DESC'
        )

    return f"SELECT * FROM {q_tbl}"


def _format_pk_literal(pk_val) -> str:
    if isinstance(pk_val, str):
        clean = pk_val.replace("'", "''")
        return f"'{clean}'"
    return str(pk_val)


def build_row_history_sql(table_ref: str, pk_col: str, pk_val, dialect: str) -> str:
    """Tek bir kaydin salt-okunur denetim izi gecmisini getirir."""
    d = (dialect or "postgresql").lower()
    q_tbl = format_qualified_table(table_ref, d)
    q_hist = format_qualified_table(history_table_ref(table_ref, d), d)
    q_pk = quote_id(pk_col, d)
    val_sql = _format_pk_literal(pk_val)

    if d == "mssql":
        return (
            f"SELECT *, SysStartTime, SysEndTime FROM {q_tbl} FOR SYSTEM_TIME ALL "
            f"WHERE {q_pk} = {val_sql} "
            "ORDER BY CASE WHEN SysEndTime >= '9999-12-31' THEN SysStartTime ELSE SysEndTime END DESC"
        )

    if d == "postgresql":
        return (
            f"SELECT * FROM ("
            f'SELECT *, NOW()::timestamp AS "SysStartTime", TIMESTAMP \'9999-12-31 23:59:59\' AS "SysEndTime", \'CURRENT\'::varchar(16) AS "AuditOp" FROM {q_tbl} WHERE {q_pk} = {val_sql} '
            f"UNION ALL "
            f"SELECT * FROM {q_hist} WHERE {q_pk} = {val_sql}"
            f') AS _aidb_row_audit ORDER BY "SysEndTime" DESC'
        )

    if d == "mysql":
        return (
            f"SELECT * FROM ("
            f"SELECT t.*, CURRENT_TIMESTAMP AS `SysStartTime`, TIMESTAMP('9999-12-31 23:59:59') AS `SysEndTime` FROM {q_tbl} t WHERE {q_pk} = {val_sql} "
            f"UNION ALL "
            f"SELECT * FROM {q_hist} WHERE {q_pk} = {val_sql}"
            f") AS _aidb_row_audit ORDER BY `SysEndTime` DESC"
        )

    if d == "oracle":
        return (
            f"SELECT * FROM ("
            f'SELECT t.*, CAST(SYSTIMESTAMP AS TIMESTAMP) AS "SysStartTime", TIMESTAMP \'9999-12-31 23:59:59\' AS "SysEndTime" FROM {q_tbl} t WHERE {q_pk} = {val_sql} '
            f"UNION ALL "
            f"SELECT * FROM {q_hist} WHERE {q_pk} = {val_sql}"
            f') ORDER BY "SysEndTime" DESC'
        )

    if d == "firebird":
        return (
            f"SELECT * FROM ("
            f'SELECT t.*, CURRENT_TIMESTAMP AS "SysStartTime", TIMESTAMP \'9999-12-31 23:59:59\' AS "SysEndTime" FROM {q_tbl} t WHERE {q_pk} = {val_sql} '
            f"UNION ALL "
            f"SELECT * FROM {q_hist} WHERE {q_pk} = {val_sql}"
            f') ORDER BY "SysEndTime" DESC'
        )

    return f"SELECT * FROM {q_tbl} WHERE {q_pk} = {val_sql}"


def is_missing_history_error(err_str: str) -> bool:
    raw = (err_str or "").lower()
    return any(
        k in raw
        for k in (
            "not a system-versioned table",
            "13544",
            "does not exist",
            "doesn't exist",
            "ora-00942",
            "table unknown",
            "invalid object name",
            "no such table",
        )
    )
