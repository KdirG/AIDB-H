import re
import asyncio
from typing import Optional, Sequence
from autogen_agentchat.agents import AssistantAgent, BaseChatAgent
from autogen_agentchat.base import Response
from autogen_agentchat.messages import ChatMessage, TextMessage
from autogen_agentchat.teams import RoundRobinGroupChat
from autogen_agentchat.conditions import TextMentionTermination, MaxMessageTermination
from autogen_core import CancellationToken
from sqlalchemy import text
from agents.vanna_agent import vn as vanna
from agents.kvkk_masker import KvkkPiiMasker
from agents.hospital_rbac import apply_role_kvkk_masking, normalize_role
from agents.privacy_shield import PiiPrivacyShield, is_cloud_llm


def send_report_to_channels(report: str) -> None:
    """Hazirlanan klinik analiz raporunu konsola loglar."""
    print(
        f"\n[Operation] Klinik analiz raporu hazirlandi:\n"
        f"------------------ RAPOR ------------------\n"
        f"{report}\n"
        f"-------------------------------------------\n"
    )


class DatabaseExecutorAgent(BaseChatAgent):
    """
    AIDB-H Salt-Okunur (SELECT-only) SQL dogrulama ajani.
    Sorgulari guvenli bir transaction rollback icinde test eder; fiziksel (Syntax/Sema)
    ve mantiksal (Bos Sonuc) hatalari raporlar.
    Veri orneklerini LLM'e gondermeden once rol bazli KVKK maskelemesinden ve bulut
    LLM kullaniliyorsa PiiPrivacyShield kalkanindan gecirir.
    """

    _FORBIDDEN_WRITE_TOKENS = (
        "INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ",
        "TRUNCATE ", "CREATE ", "MERGE ", "EXEC ", "EXECUTE ",
    )

    def __init__(
        self,
        name: str,
        engine=None,
        hospital_role: str = "doctor",
        privacy_shield: Optional[PiiPrivacyShield] = None,
    ):
        super().__init__(name, "Sorgulari salt-okunur transaction rollback ile dogrulayan ajan.")
        self._engine = engine
        self._hospital_role = normalize_role(hospital_role)
        self._privacy_shield = privacy_shield
        self._kvkk_masker = KvkkPiiMasker()

    @property
    def produced_message_types(self) -> Sequence[type[ChatMessage]]:
        return (TextMessage,)

    @classmethod
    def _is_read_only_sql(cls, sql: str) -> bool:
        cleaned = re.sub(r"^\s*(?:--[^\n]*\n|\s)+", "", sql or "").strip().rstrip(";").strip()
        if not cleaned:
            return False
        without_strings = re.sub(r"'(?:''|[^'])*'", "''", cleaned)
        if ";" in without_strings:
            return False
        upper = without_strings.upper()
        if not (upper.startswith("SELECT ") or upper.startswith("SELECT\n") or upper.startswith("WITH ") or upper.startswith("WITH\n")):
            return False
        return not any(tok in upper for tok in cls._FORBIDDEN_WRITE_TOKENS)

    async def on_messages(self, messages: Sequence[ChatMessage], cancellation_token: CancellationToken) -> Response:
        if cancellation_token.is_cancelled():
            raise asyncio.CancelledError("Islem kullanici tarafindan iptal edildi.")

        sql_query = None
        for msg in reversed(messages):
            if msg.source == "SQL_Expert_Agent" and isinstance(msg.content, str):
                match = re.search(r"```sql\s*(.*?)\s*```", msg.content, re.DOTALL | re.IGNORECASE)
                if match:
                    sql_query = match.group(1).strip()
                    break
                content_upper = msg.content.upper()
                if any(k in content_upper for k in ["SELECT", "WITH", "UPDATE", "DELETE", "INSERT"]):
                    sql_query = msg.content.strip()
                    break

        if not sql_query:
            return Response(chat_message=TextMessage(
                content="DATABASE_ERROR: Gecerli bir SQL sorgusu bulunamadi. Lutfen sorguyu ```sql ... ``` blogu icinde yazin.",
                source=self.name,
            ))

        clean_sql = re.sub(r"^```sql\s*|\s*```$", "", sql_query, flags=re.IGNORECASE).strip().strip(";")

        # AIDB-H Guvenlik Kurali: Ana sohbette yalnizca SELECT / WITH okuma sorgularina izin verilir
        if not self._is_read_only_sql(clean_sql):
            return Response(chat_message=TextMessage(
                content=(
                    "DATABASE_ERROR: AIDB-H ana sohbet ekrani yalnizca salt-okunur (SELECT) sorgulari destekler. "
                    "INSERT, UPDATE, DELETE veya DDL ifadeleri yasaktir. Lutfen salt-okunur bir SELECT sorgusu yazin."
                ),
                source=self.name,
            ))

        exec_sql = (
            self._privacy_shield.rehydrate(clean_sql, hospital_role="doctor")
            if self._privacy_shield is not None
            else clean_sql
        )
        print(f"\n[{self.name}] Veritabaninda salt-okunur SQL dogrulaniyor:\n{clean_sql}\n")

        db_engine = self._engine or vanna.engine
        if not db_engine:
            return Response(chat_message=TextMessage(
                content="DATABASE_ERROR: Veritabani baglantisi henuz kurulmadi. Lutfen once baglantiyi saglayin.",
                source=self.name,
            ))

        try:
            with db_engine.connect() as conn:
                trans = conn.begin()
                try:
                    result = conn.execute(text(exec_sql))
                    rows = result.fetchall()
                    column_names = list(result.keys())
                    trans.rollback()

                    if len(rows) == 0:
                        feedback = (
                            "LOGICAL_ERROR: Sorgu calisti ama 0 satir dondu (Empty Result). "
                            "Filtre degerlerini, WHERE kosullarini, sema adlarini veya tarih formatlarini semaya bakarak duzeltin."
                        )
                    else:
                        sample_data = [dict(zip(column_names, row)) for row in rows[:3]]
                        # 1. Rol bazli KVKK / Kor DBA maskelemesi
                        sample_data, _ = apply_role_kvkk_masking(sample_data, self._hospital_role, self._kvkk_masker)
                        # 2. Bulut LLM kullaniliyorsa dis API'ye gitmeden once PiiPrivacyShield uygula
                        if self._privacy_shield is not None:
                            sample_data = self._privacy_shield.mask_rows(sample_data)

                        feedback = (
                            f"SUCCESS: Sorgu basariyla calistirildi ve {len(rows)} satir veri dondu.\n"
                            f"Veri Ornegi (Ilk 3 Satir):\n{sample_data}"
                        )

                    return Response(chat_message=TextMessage(content=feedback, source=self.name))
                except Exception as inner_e:
                    try:
                        trans.rollback()
                    except Exception:
                        pass
                    raise inner_e

        except Exception as e:
            feedback = f"DATABASE_ERROR: SQL calistirilirken veritabani hatasi alindi. Mesaj: {str(e)}"
            return Response(chat_message=TextMessage(content=feedback, source=self.name))

    async def on_reset(self, cancellation_token: CancellationToken) -> None:
        pass


DIALECT_GUIDES = {
    "mssql": ("MSSQL (T-SQL)", "Use TOP N instead of LIMIT. Quote identifiers with [brackets] if needed."),
    "postgresql": ("PostgreSQL", "Use LIMIT N instead of TOP. Quote identifiers with double quotes \"name\" if needed. Use ILIKE for case-insensitive matching."),
    "mysql": ("MySQL", "Use LIMIT N instead of TOP. Quote identifiers with backticks `name` if needed."),
    "oracle": ("Oracle SQL", "Use FETCH FIRST N ROWS ONLY (or ROWNUM) instead of TOP/LIMIT. Quote identifiers with double quotes \"name\" if needed."),
    "firebird": ("Firebird SQL", "Use SELECT FIRST N ... or FETCH FIRST N ROWS ONLY instead of TOP/LIMIT. Quote identifiers with double quotes \"name\" if needed."),
}


async def run_aidb_agent_workflow(
    user_query: str,
    schema_context: str,
    request_id: str = None,
    cancel_check=None,
    language: str = "tr",
    engine=None,
    dialect: str = "mssql",
    llm_config: dict = None,
    hospital_role: str = "doctor",
) -> dict:
    """
    AIDB-H AutoGen v0.4+ asenkron is akisi.
    Dayanikli Ollama CPU fallback, salt-okunur dogrulama ve bulut LLM KVKK kalkanini birlestirir.
    """
    is_en = (language or "tr").lower() == "en"
    dialect_key = (dialect or "mssql").lower()
    dialect_name, dialect_rule = DIALECT_GUIDES.get(dialect_key, DIALECT_GUIDES["mssql"])
    norm_role = normalize_role(hospital_role)
    cloud_mode = is_cloud_llm(llm_config)
    privacy_shield = PiiPrivacyShield() if cloud_mode else None

    print(
        f"[*] AIDB-H AutoGen Is Akisi Baslatildi ({'EN' if is_en else 'TR'}, {dialect_name}, "
        f"role={norm_role}, cloud_privacy_shield={'ON' if cloud_mode else 'BYPASS'}). Soru: {user_query}"
    )

    cancellation_token = CancellationToken()

    async def _watch_cancellation():
        if not cancel_check:
            return
        while not cancellation_token.is_cancelled():
            try:
                if cancel_check(request_id):
                    print(f"[AutoGen] Iptal sinyali alindi, ajan durduruluyor: {request_id}")
                    cancellation_token.cancel()
                    break
            except Exception:
                pass
            await asyncio.sleep(0.2)

    watcher_task = asyncio.create_task(_watch_cancellation())

    try:
        from agents.llm_factory import create_autogen_model_client
        client = create_autogen_model_client(llm_config)

        safe_user_query = privacy_shield.mask_text(user_query) if privacy_shield is not None else user_query

        sql_expert = AssistantAgent(
            name="SQL_Expert_Agent",
            model_client=client,
            system_message=f"""You are a Clinical SQL Expert specializing in {dialect_name}.
Your only job is to write a valid, strictly read-only (SELECT / WITH) {dialect_name} query based on the user request and the DB schema.
SECURITY RULE: NEVER output INSERT, UPDATE, DELETE, DROP, ALTER, or TRUNCATE statements. Only read-only SELECT queries are permitted.
DIALECT RULES: {dialect_rule}
You MUST ONLY use table and column names that explicitly exist in DB SCHEMA below. NEVER invent, guess, or alter table/column names that are not explicitly listed in DB SCHEMA.
COLUMN PRECISION: SELECT ONLY the exact columns requested by the user. Do NOT add extra ID columns unless explicitly asked.
You MUST ALWAYS output your SQL query in a ```sql ... ``` block. Do NOT write any other text or explanation outside the code block.

DB SCHEMA:
{schema_context}

If the last message from DatabaseExecutorAgent contains an error:
- For DATABASE_ERROR (syntax/columns/tables errors):
  1. Analyze the syntax or schema error carefully.
  2. Cross-reference the database schema columns and tables.
  3. Correct the SQL query and output it.

- For LOGICAL_ERROR (query ran successfully but returned 0 rows/empty results):
  1. This means your search filter value or casing is incorrect.
  2. Modify the filter to be case-insensitive (e.g., use ILIKE / UPPER(column) = 'VALUE') or check Turkish status values such as 'TABURCU', 'SEVK', 'EX'.
  3. Or relax unnecessary WHERE constraints.
  4. Generate the modified SQL query.
""",
        )

        db_executor = DatabaseExecutorAgent(
            name="DatabaseExecutorAgent",
            engine=engine,
            hospital_role=norm_role,
            privacy_shield=privacy_shield,
        )

        analyst_system_message = (
            """You are a Clinical Data Analyst.
Analyze the database query results and prepare a clear, concise summary report strictly in English.
Focus purely on explaining what the query retrieved and summarizing the data sample.
Do NOT use Turkish. Do NOT use emojis. Do NOT mention communication channels. Preserve any masked placeholders verbatim.
"""
            if is_en
            else """You are a Clinical Data Analyst.
Analyze the database query results and prepare a clear, professional Turkish summary report.
Focus purely on explaining what the query retrieved and summarizing the data sample.
Do NOT use emojis. Do NOT mention communication channels. Preserve any masked placeholders verbatim.
"""
        )
        operation_analyst = AssistantAgent(
            name="Operation_Analyst_Agent",
            model_client=client,
            system_message=analyst_system_message,
        )

        termination = TextMentionTermination("SUCCESS") | MaxMessageTermination(8)
        team = RoundRobinGroupChat(
            [sql_expert, db_executor],
            termination_condition=termination,
        )

        task_prompt = f"User Request: {safe_user_query}"
        result = await team.run(task=task_prompt, cancellation_token=cancellation_token)

        if cancellation_token.is_cancelled():
            return {"generatedSql": "", "report": "", "cancelled": True}

        final_sql = ""
        last_msg = result.messages[-1].content if result.messages else ""
        is_success = "SUCCESS" in last_msg

        for msg in reversed(result.messages):
            if msg.source == "SQL_Expert_Agent" and isinstance(msg.content, str):
                match = re.search(r"```sql\s*(.*?)\s*```", msg.content, re.DOTALL | re.IGNORECASE)
                if match:
                    final_sql = match.group(1).strip()
                    break
                elif any(k in msg.content.upper() for k in ["SELECT", "WITH"]):
                    final_sql = msg.content.strip()
                    break

        # Bulut LLM kullanildiysa SQL icindeki yer tutuculari calistirma icin coz,
        # ancak analist ajanina maskeli SQL gondererek dis API sizintisini onle.
        safe_sql_for_analyst = final_sql
        if privacy_shield is not None and final_sql:
            safe_sql_for_analyst = privacy_shield.mask_text(final_sql)
            final_sql = privacy_shield.rehydrate(final_sql, hospital_role="doctor")

        analyst_report = ""
        if is_success:
            print("[*] SQL basariyla dogrulandi. Klinik analist rapor hazirliyor...")
            if is_en:
                analyst_task = f"""Prepare a clear, concise summary report in English using the SQL query and sample data returned from the database below.
Query: {safe_sql_for_analyst}
Sample Data: {last_msg}"""
            else:
                analyst_task = f"""Asagidaki SQL sorgusu ve veritabanindan donen veri ornegini kullanarak Turkce net ve profesyonel bir klinik ozet raporu hazirla.
Sorgu: {safe_sql_for_analyst}
Veri Ornegi: {last_msg}"""

            analyst_result = await operation_analyst.run(
                task=analyst_task,
                cancellation_token=cancellation_token,
            )
            if cancellation_token.is_cancelled():
                return {"generatedSql": "", "report": "", "cancelled": True}

            analyst_report = analyst_result.messages[-1].content if analyst_result.messages else ""

            # Bulut LLM yanitini yalnizca yetkili 'doctor' rolunde re-hydrate et; maskeli rollerde yer tutuculari koru
            if privacy_shield is not None and analyst_report:
                analyst_report = privacy_shield.rehydrate(analyst_report, hospital_role=norm_role)

            if analyst_report:
                send_report_to_channels(analyst_report)
        else:
            analyst_report = (
                f"Query validation failed. Error details:\n{last_msg}"
                if is_en
                else f"Sorgu dogrulama basarisiz oldu. Hata ayrintisi:\n{last_msg}"
            )

        return {
            "generatedSql": final_sql if final_sql else ("Could not generate SQL." if is_en else "Sorgu uretilemedi."),
            "report": analyst_report,
            "cancelled": False,
        }
    except asyncio.CancelledError:
        print(f"[AutoGen] Is akisi iptal edildi: {request_id}")
        return {"generatedSql": "", "report": "", "cancelled": True}
    finally:
        watcher_task.cancel()
        if privacy_shield is not None:
            privacy_shield.clear()


def run_aidb_agent_workflow_sync(
    user_query: str,
    schema_context: str,
    request_id: str = None,
    cancel_check=None,
    language: str = "tr",
    engine=None,
    dialect: str = "mssql",
    llm_config: dict = None,
    hospital_role: str = "doctor",
) -> dict:
    """Senkron worker.py cagrilarina uygun nest_asyncio wrapper."""
    import nest_asyncio
    nest_asyncio.apply()

    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    return loop.run_until_complete(
        run_aidb_agent_workflow(
            user_query,
            schema_context,
            request_id=request_id,
            cancel_check=cancel_check,
            language=language,
            engine=engine,
            dialect=dialect,
            llm_config=llm_config,
            hospital_role=hospital_role,
        )
    )
