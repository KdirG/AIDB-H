import os
import sys
import importlib.util
import subprocess
import redis
import json
import re
import time
import threading
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import datetime
import traceback
import plotly.utils
import plotly.express as px
import random
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import NullPool
from urllib.parse import quote_plus, unquote

def generate_chart_logic(df, query):
    if df is None or df.empty:
        return None
    try:
        num_cols = df.select_dtypes(include=['number']).columns.tolist()
        cat_cols = df.select_dtypes(exclude=['number']).columns.tolist()
        
        if len(num_cols) > 0 and len(cat_cols) > 0:
            fig = px.bar(df, x=cat_cols[0], y=num_cols[0], title="Sonuç Grafiği")
            return json.loads(fig.to_json())
        elif len(num_cols) >= 2:
            fig = px.scatter(df, x=num_cols[0], y=num_cols[1], title="Sonuç Grafiği")
            return json.loads(fig.to_json())
        elif len(num_cols) == 1:
            fig = px.line(df, y=num_cols[0], title="Sonuç Grafiği")
            return json.loads(fig.to_json())
    except Exception as e:
        print(f"[Chart Error] {e}")
    return None


# Ajanlarımız
from agents.translator import TranslatorAgent
from agents.vanna_agent import vn as vanna 
from agents.refiner import RefinerAgent

# --- AYARLAR ---
r = redis.Redis(
    host=os.environ.get("REDIS_HOST", "127.0.0.1"),
    port=int(os.environ.get("REDIS_PORT", "6379")),
    db=0,
    decode_responses=True,
)
REQUEST_CHANNEL = "aidb_prompt_queue"
RESPONSE_CHANNEL = "aidb_response_queue"
CANCEL_CHANNEL = "aidb_cancel_queue"

cancelled_requests = set()
cancel_lock = threading.Lock()

def is_request_cancelled(request_id):
    if not request_id:
        return False
    with cancel_lock:
        if request_id in cancelled_requests:
            return True
    try:
        if r.exists(f"aidb_cancel:{request_id}"):
            with cancel_lock:
                cancelled_requests.add(request_id)
            return True
    except Exception:
        pass
    return False

def _listen_cancellations():
    try:
        pubsub = r.pubsub()
        pubsub.subscribe(CANCEL_CHANNEL)
        for msg in pubsub.listen():
            if msg['type'] == 'message':
                req_id = str(msg['data']).strip()
                if req_id:
                    with cancel_lock:
                        cancelled_requests.add(req_id)
                    print(f"[Worker] İptal sinyali alındı (Pub/Sub): {req_id}")
    except Exception as e:
        print(f"[Worker] İptal dinleyici hatası: {e}")

from agents.medical_rag import MedicalTerminologyRAG
from agents.optimization_agent import OptimizationAgent
from agents.kvkk_masker import KvkkPiiMasker
from agents.clinical_analysis import ClinicalAnalysisAgent
from agents.semantic_cache import SemanticCacheManager
from agents.temporal_manager import (
    extract_table_name_from_sql,
    split_schema_table,
    build_archive_sql,
    build_row_history_sql,
    is_missing_history_error,
)
from agents.hospital_rbac import (
    ALL_HOSPITAL_SCHEMAS,
    resolve_allowed_schemas,
    apply_role_kvkk_masking,
    normalize_role,
)

translator = TranslatorAgent()
refiner = RefinerAgent()
medical_rag = MedicalTerminologyRAG()
optimization_agent = OptimizationAgent()
kvkk_masker = KvkkPiiMasker()
clinical_analyst = ClinicalAnalysisAgent()

try:
    semantic_cache = SemanticCacheManager(
        chroma_client=vanna.chroma_client,
        embedding_function=getattr(vanna, "embedding_function", None),
    )
except Exception as _sc_err:
    print(f"[SemanticCache] Baslatma uyarisi (devre disi devam ediliyor): {_sc_err}")
    semantic_cache = None

ANSWERS_POOL = [
    "İstediğiniz verileri analiz ettim, sonuçlar aşağıda listelenmiştir.",
    "Sorgu başarıyla tamamlandı, ilgili kayıtları hazırladım.",
    "Veritabanı tarandı ve aradığınız bilgilere ulaşıldı.",
    "Analiz sonuçları hazır; detayları aşağıda inceleyebilirsiniz.",
    "Verileriniz başarıyla çekildi, raporunuzu hazırladım."
]

ANSWERS_POOL_EN = [
    "I analyzed the requested data; the results are listed below.",
    "The query completed successfully and the matching records are ready.",
    "The database was scanned and the requested information was retrieved.",
    "Analysis results are ready; you can review the details below.",
    "Your data was fetched successfully and the report has been prepared."
]

SUCCESS_ANSWERS = [
    "İşlem başarıyla tamamlandı, veritabanı güncellendi.",
    "İstediğiniz değişiklik uygulandı, her şey yolunda!",
    "Tablo/Sütun operasyonu başarıyla sonuçlandı.",
    "Hedef operasyon onaylandı ve veritabanına işlendi.",
    "Değişiklikler kalıcı hale getirildi, işlem başarılı."
]

def classify_sql(sql):
    sql_upper = sql.strip().upper()
    # DML: Veri değiştirme
    if any(w in sql_upper for w in ["DELETE ", "UPDATE ", "INSERT ", "TRUNCATE ", "MERGE "]):
        return "DML"
    # DDL: Yapı değiştirme
    if any(w in sql_upper for w in ["DROP ", "CREATE ", "ALTER ", "RENAME "]):
        return "DDL"
    # EXEC: Saklı yordamlar (Genelde DML/DDL etkisi olabilir)
    if sql_upper.startswith("EXEC") or "SP_RENAME" in sql_upper:
        return "DDL"
    # DQL: Okuma
    if sql_upper.startswith("SELECT") or sql_upper.startswith("WITH"):
        return "DQL"
    return "UNKNOWN"

DRIVER_PACKAGES = {
    "mssql": {"module": "pyodbc", "pip": "pyodbc", "label": "Microsoft SQL Server (pyodbc)"},
    "postgresql": {"module": "psycopg2", "pip": "psycopg2-binary", "label": "PostgreSQL (psycopg2-binary)"},
    "mysql": {"module": "pymysql", "pip": "pymysql", "label": "MySQL (pymysql)"},
    "oracle": {"module": "oracledb", "pip": "oracledb", "label": "Oracle (oracledb)"},
    "firebird": {
        "module": "firebirdsql",
        "extra_modules": ["sqlalchemy_firebird"],
        "pip": "firebirdsql",
        "extra_pip": ["sqlalchemy-firebird"],
        "label": "Firebird (firebirdsql)",
    },
}


def get_driver_status() -> dict:
    """Kurulu Python veritabanı sürücülerinin durumunu kontrol eder."""
    drivers = {}
    for db_key, info in DRIVER_PACKAGES.items():
        mods = [info["module"]] + info.get("extra_modules", [])
        installed = all(importlib.util.find_spec(m) is not None for m in mods)
        drivers[db_key] = {
            "installed": installed,
            "package": info["pip"],
            "label": info["label"],
        }
    return drivers


def _select_pypi_wheel(pkg_name: str):
    """PyPI JSON API üzerinden mevcut platforma uygun wheel URL ve boyutunu bulur."""
    import urllib.request
    import platform
    url = f"https://pypi.org/pypi/{pkg_name}/json"
    req = urllib.request.Request(url, headers={"User-Agent": "AIDB-DriverInstaller/1.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        meta = json.loads(resp.read().decode("utf-8"))
    urls = meta.get("urls", [])
    py_ver = f"cp{sys.version_info.major}{sys.version_info.minor}"
    is_win = platform.system().lower() == "windows"
    is_64 = platform.machine().lower() in ("amd64", "x86_64")

    # 1. Tam platform + Python sürümü eşleşen wheel (ör. cp311-win_amd64)
    for item in urls:
        fn = item.get("filename", "")
        if fn.endswith(".whl") and py_ver in fn:
            if (is_win and is_64 and "win_amd64" in fn) or (not is_win and "manylinux" in fn):
                return item.get("url"), int(item.get("size") or 0), fn
    # 2. Pure Python wheel (py3-none-any)
    for item in urls:
        fn = item.get("filename", "")
        if fn.endswith("py3-none-any.whl") or fn.endswith("none-any.whl"):
            return item.get("url"), int(item.get("size") or 0), fn
    return None, 0, None


def install_db_driver(db_type: str, progress_callback=None) -> dict:
    """Seçilen veritabanı için gerekli Python sürücüsünü canlı ilerleme ile indirip pip ile kurar."""
    key = (db_type or "").lower().strip()
    info = DRIVER_PACKAGES.get(key)
    if not info:
        return {"success": False, "message": f"Desteklenmeyen veritabanı tipi: {db_type}"}
    if importlib.util.find_spec(info["module"]) is not None:
        return {"success": True, "package": info["pip"], "message": f"{info['label']} zaten kurulu."}

    import tempfile
    import urllib.request

    pkg = info["pip"]
    downloaded_whl = None
    tmp_dir = None

    try:
        if progress_callback:
            progress_callback({"phase": "resolving", "percent": 0, "downloadedBytes": 0, "totalBytes": 0, "package": pkg})

        try:
            whl_url, total_bytes, whl_name = _select_pypi_wheel(pkg)
        except Exception:
            whl_url, total_bytes, whl_name = None, 0, None

        if whl_url and whl_name:
            tmp_dir = tempfile.mkdtemp(prefix="aidb_drv_")
            downloaded_whl = os.path.join(tmp_dir, whl_name)
            req = urllib.request.Request(whl_url, headers={"User-Agent": "AIDB-DriverInstaller/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(downloaded_whl, "wb") as out_f:
                if not total_bytes:
                    total_bytes = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                last_emit = 0.0
                while True:
                    chunk = resp.read(32768)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    downloaded += len(chunk)
                    now = time.time()
                    if progress_callback and (now - last_emit >= 0.15 or (total_bytes and downloaded >= total_bytes)):
                        pct = int((downloaded / total_bytes) * 100) if total_bytes > 0 else 0
                        progress_callback({
                            "phase": "downloading",
                            "percent": min(pct, 100),
                            "downloadedBytes": downloaded,
                            "totalBytes": total_bytes,
                            "package": pkg,
                        })
                        last_emit = now

        if progress_callback:
            progress_callback({
                "phase": "installing",
                "percent": 100,
                "downloadedBytes": total_bytes,
                "totalBytes": total_bytes,
                "package": pkg,
            })

        target_install = downloaded_whl if downloaded_whl else pkg
        extra_pip = info.get("extra_pip", [])
        proc = subprocess.run(
            [sys.executable, "-m", "pip", "install", target_install, *extra_pip],
            capture_output=True,
            text=True,
            timeout=180,
        )
        if proc.returncode == 0:
            importlib.invalidate_caches()
            return {"success": True, "package": pkg, "message": f"{info['label']} başarıyla kuruldu."}
        err_tail = (proc.stderr or proc.stdout or "").strip()[-400:]
        return {"success": False, "package": pkg, "message": f"Kurulum başarısız ({pkg}): {err_tail}"}
    except Exception as ex:
        return {"success": False, "package": pkg, "message": f"Kurulum hatası: {str(ex)}"}
    finally:
        if tmp_dir and os.path.isdir(tmp_dir):
            try:
                import shutil
                shutil.rmtree(tmp_dir, ignore_errors=True)
            except Exception:
                pass


def detect_db_dialect(engine=None, data=None) -> str:
    """Engine veya payload üzerinden veritabanı lehçesini (mssql/postgresql/mysql/oracle/firebird) tespit eder."""
    if engine is not None:
        name = getattr(getattr(engine, "dialect", None), "name", "") or ""
        name = name.lower()
        if "postgres" in name:
            return "postgresql"
        if "mysql" in name:
            return "mysql"
        if "oracle" in name:
            return "oracle"
        if "firebird" in name:
            return "firebird"
        if "mssql" in name:
            return "mssql"
    if data:
        db_type = (data.get("dbType") or "").lower()
        conn_url = (data.get("connectionUrl") or "").lower()
        if "postgres" in db_type or "jdbc:postgresql:" in conn_url:
            return "postgresql"
        if "mysql" in db_type or "jdbc:mysql:" in conn_url:
            return "mysql"
        if "oracle" in db_type or "jdbc:oracle:" in conn_url:
            return "oracle"
        if "firebird" in db_type or "jdbc:firebirdsql:" in conn_url:
            return "firebird"
    return "mssql"


def quote_identifier(name: str, dialect: str) -> str:
    if dialect == "mysql":
        return f"`{name}`"
    if dialect in ("postgresql", "oracle", "firebird"):
        return f'"{name}"'
    return f"[{name}]"


def limit_preview_sql(table_name: str, dialect: str, limit: int = 100) -> str:
    q = quote_identifier(table_name, dialect)
    if dialect in ("postgresql", "mysql"):
        return f"SELECT * FROM {q} LIMIT {limit}"
    if dialect == "oracle":
        return f"SELECT * FROM {q} FETCH FIRST {limit} ROWS ONLY"
    if dialect == "firebird":
        return f"SELECT FIRST {limit} * FROM {q}"
    return f"SELECT TOP {limit} * FROM {q}"


def build_conn_str(data):
    """
    Java'dan gelen JDBC URL'ini Python SQLAlchemy formatına çevirir.
    MSSQL, PostgreSQL, MySQL ve Oracle desteklenir.
    """
    jdbc_url = data.get("connectionUrl", "") or ""
    db_type = (data.get("dbType") or "mssql").lower()
    database_name = data.get("databaseName", "") or ""

    # GÜVENLİK: Eğer hiçbir bağlantı parametresi yoksa (ör. EXECUTE_CONFIRMED adımında), halihazırdaki bağlantıyı (vanna.db_url) koru.
    if not jdbc_url and not database_name:
        return ""

    # 1. Senaryo: JDBC URL gelmişse
    if jdbc_url.startswith("jdbc:sqlserver://"):
        try:
            clean_url = jdbc_url.replace("jdbc:sqlserver://", "")
            main_parts = clean_url.split(';')
            server_host = main_parts[0]
            params = {}
            for p in main_parts[1:]:
                if '=' in p:
                    k, v = p.split('=', 1)
                    params[k.lower()] = v.strip()

            db_name = params.get("databasename", "") or "master"
            driver = quote_plus("ODBC Driver 17 for SQL Server")

            if params.get("integratedsecurity", "").lower() == "true":
                base_str = f"mssql+pyodbc://{server_host}/{db_name}?driver={driver}&trusted_connection=yes"
            else:
                user = params.get("user", "")
                pwd = quote_plus(params.get("password", ""))
                base_str = f"mssql+pyodbc://{user}:{pwd}@{server_host}/{db_name}?driver={driver}"

            if params.get("encrypt", "").lower() in ["true", "mandatory", "yes"]:
                base_str += "&Encrypt=yes"
            elif params.get("encrypt", "").lower() in ["false", "no"]:
                base_str += "&Encrypt=no"

            if params.get("trustservercertificate", "").lower() in ["true", "yes"]:
                base_str += "&TrustServerCertificate=yes"
            return base_str
        except Exception as e:
            print(f"[Worker] MSSQL JDBC Parsing Hatası: {e}")

    elif jdbc_url.startswith("jdbc:postgresql://"):
        try:
            from urllib.parse import urlparse, parse_qs
            parsed = urlparse(jdbc_url.replace("jdbc:", "", 1))
            qs = parse_qs(parsed.query)
            user = quote_plus(qs.get("user", [""])[0])
            pwd = quote_plus(qs.get("password", [""])[0])
            host = parsed.hostname or "localhost"
            port = parsed.port or 5432
            db_name = parsed.path.lstrip("/") or "postgres"
            return f"postgresql+psycopg2://{user}:{pwd}@{host}:{port}/{db_name}"
        except Exception as e:
            print(f"[Worker] PostgreSQL JDBC Parsing Hatası: {e}")

    elif jdbc_url.startswith("jdbc:mysql://"):
        try:
            from urllib.parse import urlparse, parse_qs
            parsed = urlparse(jdbc_url.replace("jdbc:", "", 1))
            qs = parse_qs(parsed.query)
            user = quote_plus(qs.get("user", [""])[0])
            pwd = quote_plus(qs.get("password", [""])[0])
            host = parsed.hostname or "localhost"
            port = parsed.port or 3306
            db_name = parsed.path.lstrip("/") or "mysql"
            return f"mysql+pymysql://{user}:{pwd}@{host}:{port}/{db_name}"
        except Exception as e:
            print(f"[Worker] MySQL JDBC Parsing Hatası: {e}")

    elif jdbc_url.startswith("jdbc:oracle:thin:@"):
        try:
            # Format: jdbc:oracle:thin:@host:port:sid  OR  jdbc:oracle:thin:@//host:port/service?user=...&password=...
            rest = jdbc_url.replace("jdbc:oracle:thin:@", "")
            user = quote_plus(data.get("username") or "")
            pwd = quote_plus(data.get("password") or "")
            if "?" in rest:
                host_part, query_part = rest.split("?", 1)
                from urllib.parse import parse_qs
                qs = parse_qs(query_part)
                if qs.get("user"):
                    user = quote_plus(qs["user"][0] or "")
                if qs.get("password"):
                    pwd = quote_plus(qs["password"][0] or "")
            else:
                host_part = rest
            host_part = host_part.lstrip("/")
            parts = host_part.replace("/", ":").split(":")
            host = parts[0] if len(parts) > 0 and parts[0] else "localhost"
            port = parts[1] if len(parts) > 1 and parts[1].isdigit() else "1521"
            service = parts[2] if len(parts) > 2 else (database_name or "ORCL")
            return f"oracle+oracledb://{user}:{pwd}@{host}:{port}/?service_name={service}"
        except Exception as e:
            print(f"[Worker] Oracle JDBC Parsing Hatası: {e}")

    elif jdbc_url.startswith("jdbc:firebirdsql://"):
        try:
            from urllib.parse import urlparse, parse_qs
            parsed = urlparse(jdbc_url.replace("jdbc:firebirdsql://", "http://", 1))
            qs = parse_qs(parsed.query)
            user = quote_plus((qs.get("user") or [data.get("username") or "SYSDBA"])[0] or "SYSDBA")
            pwd = quote_plus((qs.get("password") or [data.get("password") or "masterkey"])[0] or "masterkey")
            host = parsed.hostname or "localhost"
            port = parsed.port or 3050
            db_path = parsed.path.lstrip("/") or database_name or "employee"
            return f"firebird+firebirdsql://{user}:{pwd}@{host}:{port}/{db_path}"
        except Exception as e:
            print(f"[Worker] Firebird JDBC Parsing Hatası: {e}")

    # 2. Senaryo: Manuel Bilgiler (Yedek)
    server = data.get("serverName") or data.get("host") or "localhost"
    user = data.get("username", "") or ""
    pwd = data.get("password", "") or ""

    if "mssql" in db_type:
        database = database_name or "master"
        driver = quote_plus("ODBC Driver 17 for SQL Server")
        suffix = f"&driver={driver}&TrustServerCertificate=yes"
        if not user.strip():
            return f"mssql+pyodbc://{server}/{database}?trusted_connection=yes{suffix}"
        return f"mssql+pyodbc://{user}:{quote_plus(pwd)}@{server}/{database}?{suffix}"

    if "postgres" in db_type:
        database = database_name or "postgres"
        host_port = server if ":" in server else f"{server}:5432"
        return f"postgresql+psycopg2://{quote_plus(user)}:{quote_plus(pwd)}@{host_port}/{database}"

    if "mysql" in db_type:
        database = database_name or "mysql"
        host_port = server if ":" in server else f"{server}:3306"
        return f"mysql+pymysql://{quote_plus(user)}:{quote_plus(pwd)}@{host_port}/{database}"

    if "oracle" in db_type:
        service = database_name or "ORCL"
        host_port = server if ":" in server else f"{server}:1521"
        return f"oracle+oracledb://{quote_plus(user)}:{quote_plus(pwd)}@{host_port}/?service_name={service}"

    if "firebird" in db_type:
        db_path = (database_name or "employee").lstrip("/")
        host_port = server if ":" in server else f"{server}:3050"
        fb_user = user or "SYSDBA"
        fb_pwd = pwd or "masterkey"
        return f"firebird+firebirdsql://{quote_plus(fb_user)}:{quote_plus(fb_pwd)}@{host_port}/{db_path}"

    return ""

SCHEMA_CACHE = {}
SCHEMA_CACHE_TTL_SECONDS = 300  # 5 dakika
HYBRID_RAG_TABLE_THRESHOLD = 25

ENGINE_CACHE = {}
engine_lock = threading.Lock()
schema_lock = threading.Lock()
translator_lock = threading.Lock()

def get_or_create_engine(conn_str: str):
    if not conn_str:
        return None
    with engine_lock:
        eng = ENGINE_CACHE.get(conn_str)
        if eng is not None:
            vanna.engine = eng
            vanna.db_url = conn_str
            return eng
        print(f"[Worker] Bağlantı Hazırlanıyor: {conn_str}")
        conn_lower = conn_str.lower()
        is_oracle = conn_lower.startswith("oracle")
        is_firebird = conn_lower.startswith("firebird")
        if is_oracle or is_firebird:
            eng = create_engine(conn_str)
        else:
            eng = create_engine(conn_str, isolation_level="AUTOCOMMIT")
        ping_sql = "SELECT 1 FROM DUAL" if is_oracle else ("SELECT 1 FROM RDB$DATABASE" if is_firebird else "SELECT 1")
        with eng.connect() as conn:
            conn.execute(text(ping_sql))
        ENGINE_CACHE[conn_str] = eng
        vanna.engine = eng
        vanna.db_url = conn_str
        return eng

def run_sql_with_engine(engine, sql: str) -> pd.DataFrame:
    sql_upper = sql.strip().upper()
    if not (sql_upper.startswith("SELECT") or sql_upper.startswith("WITH")):
        with engine.begin() as conn:
            conn.execute(text(sql))
        return pd.DataFrame()
    with engine.connect() as conn:
        result = conn.execute(text(sql))
        return pd.DataFrame(result.fetchall(), columns=list(result.keys()))


def format_user_friendly_db_error(err_str: str, language: str = "tr") -> str:
    """Ham SQLAlchemy/pyodbc veritabanı hatalarını kullanıcı dostu mesaja çevirir."""
    is_en = (language or "tr").lower() == "en"
    raw = str(err_str or "")

    # 0. Bağlantı & Kimlik Doğrulama Hataları (MSSQL / PostgreSQL / MySQL / Oracle)
    raw_lower = raw.lower()
    if any(k in raw_lower for k in [
        "password authentication failed",
        "login failed for user",
        "access denied for user",
        "ora-01017",
        "your user name and password are not defined",
    ]):
        return (
            "Invalid username or password. Please check your credentials."
            if is_en
            else "Kullanıcı adı veya şifre hatalı. Lütfen giriş bilgilerinizi kontrol edin."
        )

    if any(k in raw_lower for k in [
        "does not exist" if "database " in raw_lower else "__never__",
        "cannot open database",
        "unknown database",
        "ora-12514",
        "ora-12505",
    ]):
        return (
            "The specified database could not be found. Please check the database name."
            if is_en
            else "Belirtilen veritabanı bulunamadı. Veritabanı adını (Oracle için Service Name) kontrol edin."
        )

    if "no module named" in raw_lower and any(m in raw_lower for m in ["psycopg2", "pymysql", "oracledb", "pyodbc", "firebirdsql", "sqlalchemy_firebird"]):
        return (
            "Required database driver is not installed. Use the 'Download & Install Driver' button above."
            if is_en
            else "Bu veritabanı için gerekli sürücü kurulu değil. Yukarıdaki 'Sürücüyü İndir ve Kur' butonunu kullanabilirsiniz."
        )

    if any(k in raw_lower for k in [
        "connection refused",
        "could not connect to server",
        "can't connect to mysql server",
        "tcp provider",
        "named pipes provider",
        "dpy-6005",
        "ora-12541",
        "getaddrinfo failed",
        "name or service not known",
        "etkin olarak reddetti",
    ]):
        return (
            "Could not reach the database server. Please check the host, port, and ensure the server is running."
            if is_en
            else "Veritabanı sunucusuna ulaşılamadı. Sunucu adresini, port bilgisini ve servisin açık olduğunu kontrol edin."
        )

    if "timed out" in raw_lower or "timeout expired" in raw_lower:
        return (
            "Connection timed out. Please check the server address or network."
            if is_en
            else "Bağlantı zaman aşımına uğradı. Sunucu adresini veya ağ bağlantınızı kontrol edin."
        )

    # 1. Geçersiz / Bulunamayan Sütun (MSSQL 207 / PostgreSQL / MySQL / Oracle ORA-00904 / Firebird)
    col_match = (
        re.search(r"Invalid column name '([^']+)'", raw, re.IGNORECASE)
        or re.search(r'column "([^"]+)" does not exist', raw, re.IGNORECASE)
        or re.search(r"Unknown column '([^']+)'", raw, re.IGNORECASE)
        or re.search(r'ORA-00904:\s*(?:"[^"]+"\.)?"?([^":\s]+)"?:\s*invalid identifier', raw, re.IGNORECASE)
        or re.search(r"Column unknown\s+([A-Za-z0-9_]+)", raw, re.IGNORECASE)
    )
    if col_match:
        col_name = col_match.group(1)
        if is_en:
            return (
                f"There is no column named '{col_name}' in the connected database. "
                "This information may not exist in the current schema."
            )
        return (
            f"Veritabanında '{col_name}' adında bir sütun bulunamadı. "
            "Sorduğunuz bilgi bağlı veritabanındaki tablolarda yer almıyor olabilir."
        )

    # 2. Geçersiz / Bulunamayan Tablo (MSSQL 208 / PostgreSQL / MySQL / Oracle ORA-00942)
    tbl_match = (
        re.search(r"Invalid object name '([^']+)'", raw, re.IGNORECASE)
        or re.search(r'relation "([^"]+)" does not exist', raw, re.IGNORECASE)
        or re.search(r"Table '([^']+)' doesn't exist", raw, re.IGNORECASE)
    )
    if tbl_match:
        tbl_name = tbl_match.group(1)
        if is_en:
            return f"There is no table named '{tbl_name}' in the connected database."
        return f"Veritabanında '{tbl_name}' adında bir tablo bulunamadı."
    if "ORA-00942" in raw.upper():
        if is_en:
            return "The queried table or view does not exist in the connected Oracle database."
        return "Sorgulanan tablo veya görünüm bağlı Oracle veritabanında bulunamadı."

    # 3. SQL Sözdizimi Hatası (MSSQL 102)
    syn_match = re.search(r"Incorrect syntax near '([^']+)'", raw, re.IGNORECASE)
    if syn_match:
        near_tok = syn_match.group(1)
        if is_en:
            return f" SQL syntax error near '{near_tok}'. Please rephrase your question and try again."
        return f" Üretilen SQL sorgusunda '{near_tok}' yakınında sözdizimi hatası oluştu. Lütfen sorunuzu daha açık ifade ederek tekrar deneyin."

    # 4. SQLAlchemy [SQL: ...] ve (Background on this error...) gürültüsünü temizle
    cleaned = re.sub(r"\[SQL:.*?\]", "", raw, flags=re.DOTALL)
    cleaned = re.sub(r"\(Background on this error at:.*?\)", "", cleaned, flags=re.DOTALL).strip()
    return cleaned or raw

def _build_oracle_table_catalog(engine):
    """Oracle USER_* sözlük görünümlerinden tablo, kolon, PK ve FK bilgilerini doğrudan çeker."""
    tables_info = {}
    with engine.connect() as conn:
        tbl_rows = conn.execute(text("SELECT table_name FROM user_tables ORDER BY table_name")).fetchall()
        table_names = [r[0] for r in tbl_rows]
        if not table_names:
            return tables_info

        col_rows = conn.execute(
            text("SELECT table_name, column_name FROM user_tab_columns ORDER BY table_name, column_id")
        ).fetchall()
        cols_by_tbl = {}
        for t, c in col_rows:
            cols_by_tbl.setdefault(t, []).append(c)

        pk_rows = conn.execute(
            text("""
                SELECT ac.table_name, acc.column_name
                FROM user_constraints ac
                JOIN user_cons_columns acc ON ac.constraint_name = acc.constraint_name
                WHERE ac.constraint_type = 'P'
                ORDER BY ac.table_name, acc.position
            """)
        ).fetchall()
        pks_by_tbl = {}
        for t, c in pk_rows:
            pks_by_tbl.setdefault(t, []).append(c)

        fk_rows = conn.execute(
            text("""
                SELECT a.table_name, a.column_name, c_pk.table_name AS r_table_name, b.column_name AS r_column_name
                FROM user_cons_columns a
                JOIN user_constraints c ON a.constraint_name = c.constraint_name
                JOIN user_constraints c_pk ON c.r_constraint_name = c_pk.constraint_name
                JOIN user_cons_columns b ON c_pk.constraint_name = b.constraint_name AND a.position = b.position
                WHERE c.constraint_type = 'R'
            """)
        ).fetchall()
        fks_by_tbl = {}
        refs_by_tbl = {}
        for t, col, rt, rcol in fk_rows:
            fks_by_tbl.setdefault(t, []).append(f"{col} -> {rt}.{rcol}")
            refs_by_tbl.setdefault(t, set()).add(rt)

    for table in table_names:
        cols = cols_by_tbl.get(table, [])
        pks = pks_by_tbl.get(table, [])
        fk_strs = fks_by_tbl.get(table, [])
        ref_tables = refs_by_tbl.get(table, set())
        pk_part = f" (PK: {', '.join(pks)})" if pks else ""
        fk_part = f" | FK: [{'; '.join(fk_strs)}]" if fk_strs else ""
        summary = f"Table {table}{pk_part} Columns: {cols}{fk_part}"
        tables_info[table] = {
            "columns": cols,
            "pks": pks,
            "fks": fk_strs,
            "ref_tables": ref_tables,
            "summary": summary,
        }
    return tables_info


def _build_table_catalog(engine, allowed_schemas=None):
    inspector = inspect(engine)

    # AIDB-H Multi-Schema Hospital Introspection (hbys, lis, pharmacy, radiology, finance, cdw)
    if allowed_schemas:
        try:
            existing_schemas = set(inspector.get_schema_names())
        except Exception:
            existing_schemas = set()
        active_hospital_schemas = [s for s in allowed_schemas if s in existing_schemas]
        if active_hospital_schemas:
            tables_info = {}
            for sch in active_hospital_schemas:
                for table in inspector.get_table_names(schema=sch):
                    fq_name = f"{sch}.{table}"
                    cols = [c['name'] for c in inspector.get_columns(table, schema=sch)]
                    pks = []
                    try:
                        pk_info = inspector.get_pk_constraint(table, schema=sch)
                        pks = pk_info.get('constrained_columns') or []
                    except Exception:
                        pass
                    fk_strs = []
                    ref_tables = set()
                    try:
                        for fk in inspector.get_foreign_keys(table, schema=sch):
                            referred_table = fk.get('referred_table')
                            referred_schema = fk.get('referred_schema') or sch
                            constrained_cols = fk.get('constrained_columns') or []
                            referred_cols = fk.get('referred_columns') or []
                            if referred_table:
                                fq_ref = f"{referred_schema}.{referred_table}"
                                ref_tables.add(fq_ref)
                                fk_strs.append(f"{', '.join(constrained_cols)} -> {fq_ref}.{', '.join(referred_cols)}")
                    except Exception:
                        pass
                    pk_part = f" (PK: {', '.join(pks)})" if pks else ""
                    fk_part = f" | FK: [{'; '.join(fk_strs)}]" if fk_strs else ""
                    summary = f"Table [{fq_name}]{pk_part} Columns: {cols}{fk_part}"
                    tables_info[fq_name] = {
                        "columns": cols,
                        "pks": pks,
                        "fks": fk_strs,
                        "ref_tables": ref_tables,
                        "summary": summary,
                    }
            if tables_info:
                return tables_info

    table_names = inspector.get_table_names()
    if not table_names and detect_db_dialect(engine) == "oracle":
        return _build_oracle_table_catalog(engine)

    tables_info = {}
    for table in table_names:
        cols = [c['name'] for c in inspector.get_columns(table)]
        pks = []
        try:
            pk_info = inspector.get_pk_constraint(table)
            pks = pk_info.get('constrained_columns') or []
        except Exception:
            pass

        fk_strs = []
        ref_tables = set()
        try:
            for fk in inspector.get_foreign_keys(table):
                referred_table = fk.get('referred_table')
                constrained_cols = fk.get('constrained_columns') or []
                referred_cols = fk.get('referred_columns') or []
                if referred_table:
                    ref_tables.add(referred_table)
                    left = ", ".join(constrained_cols)
                    right = ", ".join(referred_cols)
                    fk_strs.append(f"{left} -> {referred_table}.{right}")
        except Exception:
            pass

        pk_part = f" (PK: {', '.join(pks)})" if pks else ""
        fk_part = f" | FK: [{'; '.join(fk_strs)}]" if fk_strs else ""
        summary = f"Table [{table}]{pk_part} Columns: {cols}{fk_part}"

        tables_info[table] = {
            "columns": cols,
            "pks": pks,
            "fks": fk_strs,
            "ref_tables": ref_tables,
            "summary": summary,
        }
    return tables_info

def generate_schema_suggestions(tables_info: dict) -> list:
    """Bağlı veritabanının gerçek tabloları, sütunları ve FK ilişkilerinden 3-4 akıllı öneri üretir."""
    if not tables_info:
        return []

    # Partition / sistem benzeri tabloları ayıkla (ör. payment_p2022_01, _history)
    core_tables = [
        t for t in tables_info.keys()
        if not re.search(r"_p\d{4}_\d{2}$|_history$|_backup$|sysdiagrams", t, re.IGNORECASE)
    ]
    if not core_tables:
        core_tables = list(tables_info.keys())

    suggestions = []
    used_tables = set()

    # 1. İlişkisel (FK) Öneri: En çok ilişkili kayda sahip üst tablo analizi
    for child in core_tables:
        refs = list(tables_info[child].get("ref_tables") or [])
        valid_refs = [rt for rt in refs if rt in core_tables and rt.lower() != child.lower()]
        if valid_refs:
            parent = valid_refs[0]
            suggestions.append({
                "icon": "link",
                "labelTr": f"{parent} & {child} Analizi",
                "labelEn": f"{parent} & {child} Analysis",
                "promptTr": f"En çok {child} kaydına sahip ilk 5 {parent} kaydını listele",
                "promptEn": f"List the top 5 {parent} records with the most {child} entries",
            })
            used_tables.add(child)
            used_tables.add(parent)
            break

    # 2. Sayısal / Sıralama Önerisi (Tutar, Fiyat, Süre, Miktar vb.)
    numeric_keywords = ("total", "amount", "price", "fiyat", "tutar", "ucret", "salary", "maas", "length", "duration", "quantity", "adet", "score", "rate")
    for tbl in core_tables:
        cols = tables_info[tbl].get("columns") or []
        match_col = next((c for c in cols if any(k in c.lower() for k in numeric_keywords)), None)
        if match_col:
            suggestions.append({
                "icon": "chart",
                "labelTr": f"En Yüksek {tbl} ({match_col})",
                "labelEn": f"Top {tbl} by {match_col}",
                "promptTr": f"{tbl} tablosunda {match_col} değerine göre en yüksek ilk 10 kaydı sırala",
                "promptEn": f"List the top 10 records from {tbl} ordered by highest {match_col}",
            })
            used_tables.add(tbl)
            break

    # 3. Gruplama / Dağılım Önerisi (Ülke, Şehir, Kategori, Tür, Durum vb.)
    group_keywords = ("country", "city", "ulke", "sehir", "category", "kategori", "genre", "rating", "status", "durum", "type", "tur", "department")
    for tbl in core_tables:
        cols = tables_info[tbl].get("columns") or []
        match_col = next((c for c in cols if any(k in c.lower() for k in group_keywords)), None)
        if match_col:
            suggestions.append({
                "icon": "users",
                "labelTr": f"{tbl} ({match_col} Dağılımı)",
                "labelEn": f"{tbl} by {match_col}",
                "promptTr": f"{tbl} tablosundaki kayıtları {match_col} değerine göre gruplayıp sayılarıyla sırala",
                "promptEn": f"Group {tbl} records by {match_col} and order by count descending",
            })
            used_tables.add(tbl)
            break

    # 4. Hızlı Genel Önizleme (Henüz kullanılmamış ilk ana tablo)
    remaining = [t for t in core_tables if t not in used_tables] or core_tables
    if remaining and len(suggestions) < 4:
        tbl = remaining[0]
        suggestions.append({
            "icon": "table",
            "labelTr": f"{tbl} Kayıtları",
            "labelEn": f"Browse {tbl}",
            "promptTr": f"{tbl} tablosundaki ilk 10 kaydı listele",
            "promptEn": f"List the first 10 records from {tbl}",
        })

    return suggestions[:4]


def get_schema_meta(engine, user_query: str = "", db_url: str = None, allowed_schemas=None):
    try:
        base_key = db_url or str(getattr(engine, 'url', 'default'))
        schema_suffix = "|" + ",".join(sorted(allowed_schemas)) if allowed_schemas else ""
        cache_key = f"{base_key}{schema_suffix}"
        now = time.time()
        with schema_lock:
            cached = SCHEMA_CACHE.get(cache_key)
            if cached and (now - cached["ts"] < SCHEMA_CACHE_TTL_SECONDS):
                tables_info = cached["tables"]
            else:
                tables_info = None

        just_indexed = False
        if tables_info is None:
            tables_info = _build_table_catalog(engine, allowed_schemas=allowed_schemas)
            with schema_lock:
                SCHEMA_CACHE[cache_key] = {"tables": tables_info, "ts": now}
            # Başlangıçta / ilk erişimde vektör hafızasına indeksle
            try:
                vanna.index_schema_summaries(cache_key, tables_info)
                just_indexed = True
            except Exception:
                pass

        all_table_names = list(tables_info.keys())

        # Kucuk/Orta veritabanlari (<= 25 tablo): Sifir eksik tablo riski icin tum sema + FK'lar
        if len(all_table_names) <= HYBRID_RAG_TABLE_THRESHOLD or not user_query:
            meta = "### DATABASE SCHEMA & RELATIONSHIPS:\n"
            for info in tables_info.values():
                meta += info["summary"] + "\n"
            if any("." in t for t in all_table_names):
                meta += "\nIMPORTANT: ALWAYS use schema-qualified table names exactly as listed above (e.g., hbys.patients, lis.lab_results, pharmacy.pharmacy_stock, radiology.radiology_reports, finance.billing_records, cdw.anonymized_cohort).\n"
            return meta

        # Buyuk veritabanlari (> 25 tablo): ChromaDB RAG + 1-hop FK komsulugu + Tum tablo listesi
        if not just_indexed:
            vanna.index_schema_summaries(cache_key, tables_info)
        related_docs = vanna.retrieve_relevant_tables(user_query, n_results=10)

        selected_tables = set()
        for doc in related_docs:
            m = re.search(r'Table\s+\[([^\]]+)\]', str(doc))
            if m and m.group(1) in tables_info:
                selected_tables.add(m.group(1))

        # 1-hop FK komsularini (hem parent hem child) ekle
        neighbors = set()
        for t in selected_tables:
            neighbors.update(tables_info[t]["ref_tables"])
            for other_t, other_info in tables_info.items():
                if t in other_info["ref_tables"]:
                    neighbors.add(other_t)
        selected_tables.update(t for t in neighbors if t in tables_info)

        if not selected_tables:
            selected_tables = set(all_table_names[:HYBRID_RAG_TABLE_THRESHOLD])

        meta = f"### ALL TABLE NAMES ({len(all_table_names)}): {all_table_names}\n"
        meta += "### RELEVANT DATABASE SCHEMA & RELATIONSHIPS:\n"
        for t in all_table_names:
            if t in selected_tables:
                meta += tables_info[t]["summary"] + "\n"
        return meta
    except Exception as e:
        return f"Schema Error: {str(e)}"

def clean_sql(sql_to_run):
    if not sql_to_run: return ""
    sql_to_run = re.sub(r'```sql|```', '', sql_to_run, flags=re.IGNORECASE)
    sql_to_run = sql_to_run.strip().strip(';')
    return sql_to_run

def extract_dml_info(sql):
    """
    Sorgudan tablo adını ve WHERE koşulunu ayıklar.
    Unicode (Türkçe karakter vb.) destekli.
    """
    sql_clean = sql.strip().replace('\n', ' ')
    table_name = None
    where_clause = ""
    
    # UPDATE [Table] / "Table" / `Table` SET ...
    match_update = re.search(r'UPDATE\s+(?:[\["`]?([\w\u00C0-\u017F]+)[\]"`]?)\s+SET', sql_clean, re.IGNORECASE | re.UNICODE)
    if match_update: 
        table_name = match_update.group(1)
        
    # DELETE FROM [Table] / "Table" / `Table` ...
    elif re.search(r'DELETE\s+FROM\s+(?:[\["`]?([\w\u00C0-\u017F]+)[\]"`]?)', sql_clean, re.IGNORECASE | re.UNICODE):
        match_delete = re.search(r'DELETE\s+FROM\s+(?:[\["`]?([\w\u00C0-\u017F]+)[\]"`]?)', sql_clean, re.IGNORECASE | re.UNICODE)
        if match_delete: table_name = match_delete.group(1)
        
    # WHERE kısmını yakala
    where_match = re.search(r'\s+(WHERE\s+.*)', sql_clean, re.IGNORECASE)
    if where_match:
        where_clause = where_match.group(1)
        
    return table_name, where_clause

def handle_request(message):
    try:
        raw_payload = json.loads(message['data'])
        request_type = raw_payload.get("type", "QUERY")
        request_id = raw_payload.get("requestId")

        if is_request_cancelled(request_id):
            print(f"[Worker] İstek başlamadan iptal edildi, atlanıyor: {request_id}")
            return
        user_prompt = raw_payload.get("rawPrompt") or raw_payload.get("prompt") or ""
        confirmed_sql = raw_payload.get("generatedSql", "")
        
        # Java'dan gelen canModify (DML) yetkisini al
        user_can_modify = raw_payload.get("allowDdl", False)

        final_response = {
            "requestId": request_id, "status": "PENDING", "type": request_type,
            "sqlType": "UNKNOWN", "rawPrompt": user_prompt, "generatedSql": confirmed_sql,
            "resultData": [], "chart": None, "answer": "", "errorMessage": "",
            "cacheHit": False, "totalTime": 0
        }

        # 0. SÜRÜCÜ DURUMU KONTROLÜ & TEK TIKLA KURULUM (DB Bağlantısı gerektirmez)
        if request_type == "DRIVER_STATUS":
            time.sleep(0.3)
            drivers = get_driver_status()
            final_response.update({
                "status": "SUCCESS",
                "resultData": [drivers],
                "answer": "Driver status checked."
            })
            r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
            return

        if request_type == "INSTALL_DRIVER":
            time.sleep(0.3)
            target_db_type = raw_payload.get("dbType", "")

            def _emit_progress(prog: dict):
                r.publish(RESPONSE_CHANNEL, json.dumps({
                    "requestId": request_id,
                    "status": "PROGRESS",
                    "type": "INSTALL_DRIVER",
                    "resultData": [prog],
                }, default=str))

            res = install_db_driver(target_db_type, progress_callback=_emit_progress)
            drivers = get_driver_status()
            final_response.update({
                "status": "SUCCESS" if res.get("success") else "ERROR",
                "resultData": [drivers],
                "answer": res.get("message", ""),
                "errorMessage": "" if res.get("success") else res.get("message", "")
            })
            r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
            return

        # Thread-safe Baglanti Cozumu
        new_conn_str = build_conn_str(raw_payload)
        try:
            target_engine = get_or_create_engine(new_conn_str) if new_conn_str else vanna.engine
        except Exception as conn_err:
            if request_type == "CONNECT":
                time.sleep(0.5)
                req_lang = (raw_payload.get("language") or "tr").lower()
                final_response["status"] = "ERROR"
                final_response["errorMessage"] = format_user_friendly_db_error(str(conn_err), req_lang)
                r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
                return
            raise conn_err
        target_url = new_conn_str or getattr(vanna, 'db_url', None)

        # 1. CONNECT ISLEMI
        if request_type == "CONNECT":
            if not target_engine:
                final_response["status"] = "ERROR"
                final_response["errorMessage"] = "Gerçek bağlantı kurulamadı (ODBC/TCP Hatası veya Sunucu Yanıt Vermedi)."
            else:
                # Baglanti aninda semayi (ve >25 tabloysa ChromaDB'yi) onbellege al
                get_schema_meta(target_engine, db_url=target_url)
                cache_key = target_url or str(getattr(target_engine, 'url', 'default'))
                with schema_lock:
                    cached_tables = (SCHEMA_CACHE.get(cache_key) or {}).get("tables") or {}
                suggestions = generate_schema_suggestions(cached_tables)
                final_response["status"] = "SUCCESS"
                final_response["resultData"] = suggestions
                final_response["answer"] = "Veritabanı profili hazır ve bağlantısı doğrulandı."
            r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
            return

        # 2. ONAYLANMIS SORGULAR (AIDB-H: Ana sohbette DML/DDL kesinlikle engellidir)
        elif request_type == "EXECUTE_CONFIRMED":
            sql_type = classify_sql(confirmed_sql)
            if sql_type != "DQL":
                final_response.update({
                    "status": "ERROR",
                    "errorMessage": (
                        f"Güvenlik Politikası: AIDB-H sohbet kanalı salt-okunurdur ({sql_type} engellendi). "
                        "Klinik kayıt eklemek için HL7 / FHIR R4 Klinik Veri Merkezi'ni kullanın."
                    )
                })
                r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
                return

            if not target_url or not target_engine:
                final_response.update({"status": "ERROR", "errorMessage": "Bağlantı koptu. Lütfen veritabanını tekrar seçip işlemi yeniden deneyin."})
                r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
                return

            try:
                start_exec = time.time()
                df = run_sql_with_engine(target_engine, confirmed_sql)
                exec_duration = int((time.time() - start_exec) * 1000)
                hospital_role = normalize_role(raw_payload.get("hospitalRole") or "doctor")
                raw_records = df.to_dict(orient="records") if df is not None and not df.empty else []
                safe_records, masked_cols = apply_role_kvkk_masking(raw_records, hospital_role, kvkk_masker)
                final_response.update({
                    "status": "SUCCESS",
                    "answer": random.choice(ANSWERS_POOL),
                    "resultData": safe_records,
                    "generatedSql": confirmed_sql,
                    "sqlType": "DQL",
                    "executionTime": exec_duration,
                    "totalTime": exec_duration,
                    "kvkkMaskedColumns": masked_cols,
                })
            except Exception as e:
                req_lang = (raw_payload.get("language") or "tr").lower()
                final_response.update({"status": "ERROR", "errorMessage": format_user_friendly_db_error(str(e), req_lang)})
            r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
            return

        # 3. SALT-OKUNUR DENETIM IZI GECMISI (CROSS-DIALECT AUDIT TRAIL)
        elif request_type == "HISTORY_QUERY":
            if not target_engine:
                final_response.update({"status": "ERROR", "errorMessage": "Veritabanı bağlantısı kurulamadı."})
                r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
                return

            dialect = detect_db_dialect(target_engine, raw_payload)
            row_data = raw_payload.get("rowData", {}) or {}
            original_sql = raw_payload.get("originalSql", "")
            hospital_role = normalize_role(raw_payload.get("hospitalRole") or "doctor")

            table_ref = extract_table_name_from_sql(original_sql)
            if not table_ref:
                final_response.update({"status": "ERROR", "errorMessage": "Orijinal sorgudan tablo adı çıkarılamadı."})
                r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
                return

            sch_name, tbl_only = split_schema_table(table_ref)
            inspector = inspect(target_engine)
            pk_col = None
            pk_val = None
            try:
                pk_info = inspector.get_pk_constraint(tbl_only, schema=sch_name)
                if pk_info and pk_info.get("constrained_columns"):
                    pk_col_real = pk_info["constrained_columns"][0]
                    for k, v in row_data.items():
                        if k.lower() == pk_col_real.lower():
                            pk_col = pk_col_real
                            pk_val = v
                            break
            except Exception as e:
                print(f"[Worker] PK Constraint bulunamadı: {e}")

            if not pk_col:
                for k, v in row_data.items():
                    if k.lower() == "id" or k.lower().endswith("_id"):
                        pk_col = k
                        pk_val = v
                        break
            if not pk_col and row_data:
                pk_col = list(row_data.keys())[0]
                pk_val = list(row_data.values())[0]

            if not pk_col or pk_val is None:
                final_response.update({"status": "ERROR", "errorMessage": "Kayıt geçmişi için birincil anahtar (PK) değeri bulunamadı."})
                r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
                return

            history_sql = build_row_history_sql(table_ref, pk_col, pk_val, dialect)
            print(f"[Worker] Çalıştırılacak Salt-Okunur Audit History SQL ({dialect}): {history_sql}")

            try:
                df = run_sql_with_engine(target_engine, history_sql)
                for col in df.select_dtypes(include=['datetime64', 'datetime', 'datetimetz']).columns:
                    df[col] = df[col].dt.strftime('%Y-%m-%d %H:%M:%S')
                raw_hist = df.to_dict(orient="records") if df is not None and not df.empty else []
                safe_hist, masked_cols = apply_role_kvkk_masking(raw_hist, hospital_role, kvkk_masker)
                final_response.update({
                    "status": "SUCCESS",
                    "resultData": safe_hist,
                    "generatedSql": history_sql,
                    "kvkkMaskedColumns": masked_cols,
                })
            except Exception as e:
                err_str = str(e)
                if is_missing_history_error(err_str):
                    final_response.update({
                        "status": "ERROR",
                        "errorMessage": f"[{table_ref}] tablosu için henüz denetim izi (_history) kaydı bulunmamaktadır. Arşiv yalnızca DBA denetim tetikleyicisi aktifken ve değişiklik oluştuğunda tutulur."
                    })
                else:
                    final_response.update({"status": "ERROR", "errorMessage": err_str})

            r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
            return

        # 4. NORMAL QUERY (Salt-Okunur Klinik Sorgu) VEYA DENETIM ARŞIVI
        elif request_type == "QUERY":
            if not target_engine:
                raise Exception("Veritabanı bağlantısı kurulamadı. URL eksik veya hatalı.")

            # Klinik Degistirilemezlik Ilkesi: Sohbet uzerinden [SYSTEM_RESTORE] yasaktir
            if user_prompt.startswith("[SYSTEM_RESTORE]"):
                final_response.update({
                    "status": "ERROR",
                    "errorMessage": (
                        "Klinik Kayıt Değiştirilemezlik Politikası: Sağlık kayıtları salt-eklemeli (append-only) "
                        "ilkesine tabidir; sohbet üzerinden eski sürüme geri yükleme (RESTORE) yapılamaz. "
                        "Düzeltme için HL7 / FHIR R4 Klinik Veri Merkezi üzerinden yeni bir klinik kayıt oluşturun."
                    ),
                    "connectionUrl": new_conn_str,
                    "dbId": raw_payload.get("dbId"),
                    "rawPrompt": "Klinik Geri Yükleme Engellendi",
                })
                r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
                return

            # DETERMINISTIC READ-ONLY AUDIT ARCHIVE LISTING (CROSS-DIALECT)
            if user_prompt.startswith("[SYSTEM_ARCHIVE]"):
                dialect = detect_db_dialect(target_engine, raw_payload)
                hospital_role = normalize_role(raw_payload.get("hospitalRole") or "doctor")
                payload_str = user_prompt.replace("[SYSTEM_ARCHIVE]", "").strip()
                payload = json.loads(payload_str)

                table_ref = extract_table_name_from_sql(payload.get("originalSql", ""))
                if not table_ref:
                    raise Exception("Sorgudan tablo adı çıkarılamadı.")

                archive_sql = build_archive_sql(table_ref, dialect, limit=100)
                start_exec = time.time()
                try:
                    df = run_sql_with_engine(target_engine, archive_sql)
                    exec_duration = int((time.time() - start_exec) * 1000)

                    if df is not None and not df.empty:
                        for col in df.select_dtypes(include=['datetime64', 'datetime', 'datetimetz']).columns:
                            df[col] = df[col].dt.strftime('%Y-%m-%d %H:%M:%S')

                    raw_arch = df.to_dict(orient="records") if df is not None and not df.empty else []
                    safe_arch, masked_cols = apply_role_kvkk_masking(raw_arch, hospital_role, kvkk_masker)
                    final_response.update({
                        "status": "SUCCESS",
                        "resultData": safe_arch,
                        "generatedSql": archive_sql,
                        "sqlType": "DQL",
                        "executionTime": exec_duration,
                        "totalTime": exec_duration,
                        "kvkkMaskedColumns": masked_cols,
                        "answer": f"{table_ref} tablosuna ait salt-okunur denetim izi arşivi (Audit Trail) başarıyla getirildi."
                    })
                except Exception as e:
                    err_str = str(e)
                    if is_missing_history_error(err_str):
                        final_response.update({
                            "status": "ERROR",
                            "errorMessage": f"[{table_ref}] tablosu için henüz denetim izi (_history) tablosu veya değişiklik kaydı bulunmamaktadır."
                        })
                    else:
                        final_response.update({"status": "ERROR", "errorMessage": "Denetim arşivi listelenirken hata oluştu: " + err_str})

                final_response.update({
                    "connectionUrl": new_conn_str,
                    "dbId": raw_payload.get("dbId"),
                    "allowDdl": False,
                    "rawPrompt": "Salt-Okunur Tablo Denetim Arşivi (Audit Trail)"
                })
                r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
                return

            # STANDART AI SORGUSU (RBAC + ICD-10 Semantic Cache + AutoGen Self-Correction + Cloud Privacy Shield)
            query_start_ts = time.time()
            mode = raw_payload.get("needsRefinement", True)
            language = (raw_payload.get("language") or "tr").lower()
            is_en = language == "en"
            try:
                # 1. AIDB-H: 6-Rol RBAC & target_db Departman Sema Filtreleme (Cache oncesinde zorunlu!)
                hospital_role = normalize_role(raw_payload.get("hospitalRole") or ("admin" if user_can_modify else "doctor"))
                target_db = (raw_payload.get("targetDb") or "auto").strip().lower()
                try:
                    allowed_schemas = resolve_allowed_schemas(hospital_role, target_db, is_en=is_en)
                except PermissionError as perm_err:
                    final_response.update({
                        "status": "ERROR",
                        "errorMessage": str(perm_err),
                        "connectionUrl": new_conn_str,
                        "rawPrompt": user_prompt,
                    })
                    r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
                    return

                dialect = detect_db_dialect(target_engine, raw_payload)
                cache_db_key = raw_payload.get("dbId") or target_url or "aidb_clinical"

                # 2. AIDB-H: Tibbi Terminoloji RAG (ICD-10 & SNOMED-CT) — hem cache imzasi hem sema zenginlestirme icin
                med_enrichment = medical_rag.enrich_prompt(user_prompt, is_en=is_en)
                matched_icd_codes = [m["icd10_code"] for m in med_enrichment.get("matched_terms", [])]

                # 3. RBAC + ICD-10 Kilitli Semantic Cache Kontrolu (Sadece SQL sablonu; veri her zaman canli cekilir)
                cache_hit = False
                generated_sql = ""
                analyst_report = ""
                eng_query = user_prompt

                if semantic_cache is not None:
                    cached_sql = semantic_cache.get_cached_sql(
                        question=user_prompt,
                        db_id=cache_db_key,
                        dialect=dialect,
                        hospital_role=hospital_role,
                        target_db=target_db,
                        allowed_schemas=allowed_schemas,
                        medical_codes=matched_icd_codes,
                    )
                    if cached_sql:
                        generated_sql = clean_sql(cached_sql)
                        cache_hit = True

                if not cache_hit:
                    if is_en:
                        eng_query = user_prompt
                    else:
                        with translator_lock:
                            t_res = translator.process({"rawPrompt": user_prompt})
                        eng_query = t_res.get("englishPrompt", "").strip() or user_prompt

                    if is_request_cancelled(request_id):
                        print(f"[Worker] Ceviri sonrasi istek iptal edildi: {request_id}")
                        return

                    schema = get_schema_meta(
                        target_engine,
                        user_query=eng_query,
                        db_url=target_url,
                        allowed_schemas=allowed_schemas,
                    )

                    if med_enrichment["clinical_context"]:
                        schema = f"{schema}\n\n{med_enrichment['clinical_context']}"
                        print(f"[AIDB-H MedicalRAG] Eslesen tibbi terimler: {matched_icd_codes}")

                    llm_config = {
                        "provider": raw_payload.get("llmProvider") or "ollama",
                        "model": raw_payload.get("llmModel") or "qwen2.5-coder:latest",
                        "baseUrl": raw_payload.get("llmBaseUrl") or "",
                        "apiKey": raw_payload.get("llmApiKey") or "",
                    }

                    if mode:
                        print(f"[Worker] AutoGen Self-Correction Is Akisi Baslatiliyor ({dialect}, {llm_config['provider']}/{llm_config['model']}, role={hospital_role})...")
                        from agents.autogen_refiner import run_aidb_agent_workflow_sync
                        workflow_res = run_aidb_agent_workflow_sync(
                            eng_query,
                            schema,
                            request_id=request_id,
                            cancel_check=is_request_cancelled,
                            language=language,
                            engine=target_engine,
                            dialect=dialect,
                            llm_config=llm_config,
                            hospital_role=hospital_role,
                        )
                        if workflow_res.get("cancelled") or is_request_cancelled(request_id):
                            print(f"[Worker] AutoGen is akisi kullanici tarafindan durduruldu: {request_id}")
                            return
                        generated_sql = clean_sql(workflow_res.get("generatedSql", ""))
                        analyst_report = workflow_res.get("report", "")
                    else:
                        refiner_res = refiner.process({"translatedPrompt": eng_query, "dbSchema": schema, "useSmartMode": False, "dialect": dialect, "llmConfig": llm_config})
                        if is_request_cancelled(request_id):
                            print(f"[Worker] Refiner sonrasi istek iptal edildi: {request_id}")
                            return
                        if refiner_res.get("status") == "REFINER_ERROR" and refiner_res.get("errorMessage"):
                            raw_ref_err = str(refiner_res.get("errorMessage"))
                            if "401" in raw_ref_err or "Unauthorized" in raw_ref_err:
                                raise Exception(
                                    "Active AI model API key is invalid or unauthorized (401). Please check your API key in System Admin."
                                    if is_en
                                    else "Aktif yapay zeka modelinin API anahtarı geçersiz veya yetkisiz (401 Unauthorized). Lütfen Sistem Yönetim Merkezi > Yapay Zeka Model Yönetimi bölümünden kontrol edin."
                                )
                            raise Exception(raw_ref_err)
                        generated_sql = clean_sql(refiner_res.get("generatedSql", ""))

                if not generated_sql:
                    raise Exception("Could not generate SQL." if is_en else "SQL üretilemedi.")

                sql_type = classify_sql(generated_sql)
                final_response["sqlType"] = sql_type
                final_response["generatedSql"] = generated_sql

                # A) SELECT Sorgusu
                if sql_type == "DQL":
                    start_exec = time.time()
                    df = run_sql_with_engine(target_engine, generated_sql)
                    exec_duration = int((time.time() - start_exec) * 1000)

                    # Hatasiz calisan yeni SELECT SQL sablonunu RBAC + ICD-10 kilidiyle onbellege kaydet
                    if not cache_hit and semantic_cache is not None:
                        semantic_cache.save_to_cache(
                            question=user_prompt,
                            sql=generated_sql,
                            db_id=cache_db_key,
                            dialect=dialect,
                            hospital_role=hospital_role,
                            target_db=target_db,
                            allowed_schemas=allowed_schemas,
                            medical_codes=matched_icd_codes,
                        )

                    chart_data = None
                    if not df.empty:
                        chart_data = generate_chart_logic(df, eng_query)
                    for col in df.select_dtypes(include=['datetime64', 'datetime']).columns:
                        df[col] = df[col].dt.strftime('%Y-%m-%d %H:%M:%S')

                    raw_records = df.to_dict(orient="records")

                    # AIDB-H: 6-Rol KVKK / Kor DBA Maskeleme Politikasi (Cache hit'te dahi canli uygulanir)
                    safe_records, masked_cols = apply_role_kvkk_masking(raw_records, hospital_role, kvkk_masker)

                    # AIDB-H: Optimization Agent (EXPLAIN + Indeks Onerisi)
                    opt_report = optimization_agent.analyze_query(
                        target_engine,
                        generated_sql,
                        dialect=dialect,
                        execution_ms=exec_duration,
                        is_en=is_en,
                    )

                    # AIDB-H: Klinik Analysis Agent (Klinik Icgoru & Epikriz Ozeti)
                    clinical_insight = clinical_analyst.generate_clinical_insights(
                        safe_records,
                        med_enrichment.get("matched_terms", []),
                        is_en=is_en,
                    )

                    fallback_answer = (
                        (
                            "Matched a verified query template from the RBAC-protected semantic cache and executed it live against the database."
                            if is_en
                            else "Yetkili anlamsal önbellekteki doğrulanmış sorgu şablonu kullanılarak güncel veritabanı sonuçları anlık olarak getirildi."
                        )
                        if cache_hit
                        else random.choice(ANSWERS_POOL_EN if is_en else ANSWERS_POOL)
                    )
                    clean_report = analyst_report
                    if clean_report and (
                        clean_report.startswith("Sorgu doğrulama başarısız oldu")
                        or clean_report.startswith("Sorgu dogrulama basarisiz oldu")
                        or clean_report.startswith("Query validation failed")
                    ):
                        clean_report = ""
                    answer_parts = [clean_report if clean_report else fallback_answer]
                    if clinical_insight:
                        answer_parts.append(
                            f"\n\nKlinik İçgörü: {clinical_insight}"
                            if not is_en
                            else f"\n\nClinical Insight: {clinical_insight}"
                        )

                    total_duration = int((time.time() - query_start_ts) * 1000)
                    final_response.update({
                        "status": "SUCCESS",
                        "resultData": safe_records,
                        "chart": chart_data,
                        "answer": "".join(answer_parts),
                        "executionTime": exec_duration,
                        "totalTime": total_duration,
                        "cacheHit": cache_hit,
                        "medicalTerms": med_enrichment.get("matched_terms", []),
                        "kvkkMaskedColumns": masked_cols,
                        "optimizationReport": opt_report,
                    })

                # B) Ana Sohbet Ekranı Güvenlik Kuralı: Yalnızca SELECT (DQL) izinli
                else:
                    final_response.update({
                        "status": "ERROR",
                        "errorMessage": (
                            f"Security Policy: Main clinical chat is strictly read-only (SELECT only). Blocked {sql_type} operation. Use the HL7/FHIR Clinical Ingestion Center to insert records."
                            if is_en
                            else f"Güvenlik Politikası: Ana sohbet ekranında yalnızca okuma (SELECT) sorguları çalıştırılabilir ({sql_type} engellendi). Veri eklemek için HL7 / FHIR Klinik Veri Merkezi'ni kullanın."
                        )
                    })
                
                if is_request_cancelled(request_id):
                    print(f"[Worker] Yanıt yayınlanmadan önce istek iptal edildi: {request_id}")
                    return

                final_response.update({
                    "connectionUrl": new_conn_str,
                    "dbId": raw_payload.get("dbId"),
                    "allowDdl": user_can_modify,
                    "rawPrompt": user_prompt
                })
                r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))
            except Exception as e:
                print(f"[Worker Inner Error] QUERY error: {str(e)}")
                traceback.print_exc()
                friendly_err = format_user_friendly_db_error(str(e), language)
                final_response.update({"status": "ERROR", "errorMessage": friendly_err, "connectionUrl": new_conn_str})
                r.publish(RESPONSE_CHANNEL, json.dumps(final_response, default=str))

    except Exception as e:
        print(f"[KRİTİK HATA]: {str(e)}")
        print(f"DEBUG Payload: {raw_payload if 'raw_payload' in locals() else 'Payload okunamadı'}")
        traceback.print_exc()

def main():
    max_workers = int(os.environ.get("AIDB_WORKER_THREADS", "4"))
    redis_host = os.environ.get("REDIS_HOST", "127.0.0.1")
    redis_port = os.environ.get("REDIS_PORT", "6379")
    print(f"[*] AIDB-H Worker Başlatılıyor (ThreadPool={max_workers}). Redis ({redis_host}:{redis_port}) bekleniyor...")
    while True:
        try:
            r.ping()
            print(f"[*] Redis bağlantısı kuruldu ({redis_host}:{redis_port}). AIDB-H Worker Aktif!")
            break
        except Exception:
            time.sleep(2)
    cancel_thread = threading.Thread(target=_listen_cancellations, daemon=True)
    cancel_thread.start()
    p = r.pubsub()
    p.subscribe(REQUEST_CHANNEL)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for message in p.listen():
            if message['type'] == 'message':
                executor.submit(handle_request, message)

if __name__ == "__main__":
    main()