import os
import re


class TranslatorAgent:
    """
    AIDB-H Turkce -> Ingilizce ceviri ajani.
    Tibbi kodlarin (ICD-10, LOINC), hastane sema.tablo adlarinin (hbys.patients vb.),
    biyobelirteclerin (HbA1c, CRP, WBC vb.) ve ilac adlarinin (Metformin, Ramipril vb.)
    MarianMT cevirisi sirasinda bozulmasini onlemek icin token koruma katmani uygular.
    """

    # Sema.tablo adlari (orn. hbys.patients, lis.lab_results, pharmacy.pharmacy_stock)
    _SCHEMA_TABLE_RE = re.compile(
        r"\b((?:hbys|lis|pharmacy|radiology|finance|cdw|public)\.[a-z_][a-z0-9_]*)\b",
        re.IGNORECASE,
    )
    # ICD-10 kodlari (orn. E11, E10.9, I10, I21, K35.8, J18, U07.1, D50)
    _ICD10_CODE_RE = re.compile(
        r"(?<![A-Za-z0-9_])([A-TV-Z]\d{2}(?:\.\d{1,2})?)(?![A-Za-z0-9_])"
    )
    # LOINC kodlari (orn. 4548-4, 2339-0, 1988-5)
    _LOINC_CODE_RE = re.compile(
        r"(?<![A-Za-z0-9-])(\d{3,5}-\d)(?![A-Za-z0-9-])"
    )
    # Biyobelirtecler, goruntuleme kisaltmalari ve sik kullanilan ilac/etken madde adlari
    _MEDICAL_TOKEN_RE = re.compile(
        r"\b("
        r"HbA1c|CRP|WBC|RBC|PLT|INR|TSH|LDL|HDL|BMI|AST|ALT|GGT|GFR|eGFR|BUN|BNP|Troponin|"
        r"Metformin|Ramipril|Amlodipin|Atorvastatin|Amoksisilin|Klavulanik|Salbutamol|"
        r"Furosemid|Meropenem|Parasetamol|İbuprofen|Ibuprofen|Ferröz|Ferroz|Aspirin|"
        r"İnsülin|Insulin|Warfarin|Heparin|Klopidogrel|Omeprazol|Pantoprazol|"
        r"Seftriakson|Siprofloksasin|Azitromisin|Levofloksasin|Enoksaparin|Losartan|"
        r"Valsartan|Metoprolol|Bisoprolol|Levotiroksin|Sertralin|Pregabalin|Gabapentin"
        r")\b",
        re.IGNORECASE,
    )

    def __init__(self):
        self.disabled = os.environ.get("DISABLE_LOCAL_TRANSLATOR", "false").lower() in ("1", "true", "yes")
        self.tr_en_model_name = "Helsinki-NLP/opus-mt-tc-big-tr-en"
        self.tr_en_tokenizer = None
        self.tr_en_model = None
        self.device = None
        if self.disabled:
            print("[Translator] DISABLE_LOCAL_TRANSLATOR=true -> Yerel PyTorch ceviri modeli devre disi (hafif mod).")
            return
        import torch
        from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
        self.device = torch.device("cpu")
        print(f"[{self.device}] Ceviri modeli yukleniyor...")
        try:
            self.tr_en_tokenizer = AutoTokenizer.from_pretrained(self.tr_en_model_name, local_files_only=True)
            self.tr_en_model = AutoModelForSeq2SeqLM.from_pretrained(self.tr_en_model_name, local_files_only=True).to(self.device)
        except Exception:
            self.tr_en_tokenizer = AutoTokenizer.from_pretrained(self.tr_en_model_name)
            self.tr_en_model = AutoModelForSeq2SeqLM.from_pretrained(self.tr_en_model_name).to(self.device)

    def _extract_table_hint(self, text: str) -> str:
        pattern = r"([A-Za-z0-9_.]+)\s+tablo(sundaki|sunu|sunda|su|sundan|suna)"
        match = re.search(pattern, text or "", re.IGNORECASE)
        if match:
            table_name = match.group(1)
            return f" Use the table named '{table_name}'."
        return ""

    @classmethod
    def _protect_medical_tokens(cls, text: str):
        """
        ICD-10/LOINC kodlarini, hastane sema.tablo adlarini ve klinik ilac/test adlarini
        Seq2Seq cevirisi oncesinde yer tutucu tokenlarla koruma altina alir.
        """
        if not text:
            return "", {}

        token_map = {}

        def _make_replacer(prefix: str):
            def _replace(match: re.Match) -> str:
                original = match.group(1)
                for tok, existing in token_map.items():
                    if existing == original:
                        return tok
                token = f"{prefix}{len(token_map)}X"
                token_map[token] = original
                return token

            return _replace

        protected = cls._SCHEMA_TABLE_RE.sub(_make_replacer("MEDTBL"), text)
        protected = cls._LOINC_CODE_RE.sub(_make_replacer("MEDLOINC"), protected)
        protected = cls._ICD10_CODE_RE.sub(_make_replacer("MEDICD"), protected)
        protected = cls._MEDICAL_TOKEN_RE.sub(_make_replacer("MEDTERM"), protected)
        return protected, token_map

    @staticmethod
    def _restore_medical_tokens(translated_text: str, token_map: dict) -> str:
        """Ceviri sonrasi korunan tibbi kod, ilac ve sema.tablo adlarini geri yerlestirir."""
        restored = translated_text or ""
        for token, original in token_map.items():
            pattern = re.compile(re.escape(token), re.IGNORECASE)
            if pattern.search(restored):
                restored = pattern.sub(lambda _m, orig=original: orig, restored)
            elif original.lower() not in restored.lower():
                restored = f"{restored} ({original})".strip()
        return restored

    def process(self, command_data):
        """Chain of Responsibility halkasi"""
        raw_text = command_data.get("rawPrompt", "")
        if self.disabled or self.tr_en_model is None or self.tr_en_tokenizer is None:
            command_data["englishPrompt"] = raw_text
            return command_data
        print(f"[Translator] Ceviri baslatiliyor: {raw_text}")

        protected_body, token_map = self._protect_medical_tokens(raw_text)

        if protected_body.strip():
            inputs = self.tr_en_tokenizer(protected_body, return_tensors="pt", padding=True).to(self.device)
            outputs = self.tr_en_model.generate(**inputs)
            translated = self.tr_en_tokenizer.decode(outputs[0], skip_special_tokens=True)

            # Helsinki-NLP modeli bilinmeyen isimlerde bazen HTML tag'leri uretebilir; temizle.
            translated = re.sub(r"<[^>]+>", "", translated)
            translated = re.sub(r'\d+">', "", translated)
            translated = translated.replace('">', "")
        else:
            translated = ""

        restored = self._restore_medical_tokens(translated, token_map)
        hint = self._extract_table_hint(raw_text)
        final_prompt = restored + hint

        command_data["englishPrompt"] = final_prompt
        print(f"[Translator] Ceviri tamamlandi: {final_prompt}")
        return command_data
