# AIDB-H: RAG ve Çoklu Ajan Mimarisiyle Geliştirilmiş, Tıbbi Terminolojiye Duyarlı Akıllı Sağlık Veritabanı Yönetim Sistemi

**TÜBİTAK 2209-A Üniversite Öğrencileri Araştırma Projeleri Destekleme Programı**  
**Proje Yürütücüsü:** Muhammet Kadir Göçer — Mersin Üniversitesi, Bilgisayar Mühendisliği  
**Danışman:** Dr. Öğr. Üyesi Furkan GÖZÜKARA

---

## Genel Bakış

**AIDB-H**, genel amaçlı Otonom Veritabanı Yöneticisi (**AIDB**) çekirdeği üzerine inşa edilmiş; **Sağlık Bilişimi** alanına özelleştirilmiş, **ICD-10, SNOMED-CT, LOINC ve HL7 FHIR R4** standartlarına uyumlu, 6 departmanlı hastane veritabanı mimarisi, 6 rollü **RBAC / KVKK / Kör DBA** güvenlik politikası ve çoklu ajan (**AutoGen**) koordinasyonu sunan akıllı sağlık veritabanı ve klinik karar destek sistemidir.

---

## Temel Mimari Bileşenler

1. **Çoklu Hastane Departman Şemaları (`clinical-data/hospital_6_schemas_seed.sql`):**
   - `hbys` (HBYS / Çekirdek Klinik & Tanı)
   - `lis` (Laboratuvar Bilgi Sistemi — panik değerler & kit stokları)
   - `pharmacy` (Eczane, reçete, ilaç etkileşimleri & kritik stoklar)
   - `radiology` (Radyoloji — PACS / RIS raporları)
   - `finance` (Finans & SGK faturalandırma)
   - `cdw` (Klinik Veri Ambarı — anonim epidemiyolojik kohortlar)

2. **6 Rollü Hastane RBAC ve KVKK / Kör DBA Politikası (`agents/hospital_rbac.py`, `agents/kvkk_masker.py`):**
   - `doctor`, `researcher`, `lab_specialist`, `pharmacist`, `executive`, `admin` (Kör DBA).
   - Ana sohbet ekranı kesinlikle **salt-okunur (`SELECT`-only)** çalışır; `INSERT`, `UPDATE`, `DELETE`, `DROP` ve sohbet içi geri yükleme (`RESTORE`) engellenir.

3. **Bulut LLM KVKK Gizlilik Kalkanı (`agents/privacy_shield.py`):**
   - Harici bulut LLM API'lerine (OpenAI, Gemini, Groq) giden örnek satırlardaki TCKN, hasta adı, telefon, doğum tarihi, adres ve e-posta verilerini istek-içi bellekte maskeler; yerel Ollama kullanılırken 0 ms ek yükle devre dışı kalır.
   - Rol bazlı geri yükleme kuralı: Yalnızca yetkili `doctor` rolünde yer tutucular açılır; maskeli rollerde ve Kör DBA'da asla geri açılmaz.

4. **Tıbbi Terminoloji RAG ve Korumalı Çevirmen (`agents/medical_rag.py`, `agents/translator.py`):**
   - Türkçe/İngilizce klinik ifadeleri standart **ICD-10** ve **SNOMED-CT** kodlarıyla eşleştirerek SQL ajanına bağlam enjekte eder.
   - `TranslatorAgent`, çeviri sırasında ICD-10 (`E11`, `K35.8`), LOINC (`4548-4`), şema.tablo adları (`hbys.patients`) ve ilaç/biyobelirteç adlarını (`HbA1c`, `Metformin`) korur.

5. **RBAC ve ICD-10 Kilitli Anlamsal Önbellek (`agents/semantic_cache.py`):**
   - Yalnızca doğrulanmış salt-okunur `SELECT` şablonlarını ChromaDB üzerinde önbellekler; canlı hasta satırlarını asla önbelleklemez.
   - Önbellek anahtarı `(db_id, dialect, hospital_role, target_db, allowed_schemas, medical_signature)` ile izole edilir ve ICD-10/LOINC/sayısal eşik/olumsuzlama varlık kilidi uygular.

6. **Dayanıklı Ollama İstemcisi ve VRAM / CPU Fallback (`agents/llm_factory.py`):**
   - `num_ctx=4096` ve `num_gpu=20` ile VRAM kararlılığı sağlar; CUDA/VRAM hatasında sorguyu kaybetmeden otomatik olarak `num_gpu=0` (CPU) ile tekrar dener.

7. **HL7 / FHIR R4 Klinik Veri Merkezi, Layout-Aware OCR ve MITRE Synthea (`ClinicalIngestController.java`, `agents/clinical_ocr.py`, `fhir-import-modal.tsx`):**
   - Serbest Türkçe epikriz, sesli dikte (Web Speech API `tr-TR`), metin-tabanlı PDF (Apache PDFBox) ve taranmış PDF / fotoğraflı tahlil görselleri (`.png`/`.jpg` için geçici dosyasız `PyMuPDF + RapidOCR` yerleşim duyarlı OCR) destekler.
   - Resmi [MITRE Synthea](https://synthea.mitre.org/downloads) HL7 FHIR R4 hasta paketlerini indirip ayrıştırır ve KVKK maskeli olarak PostgreSQL çoklu şemalarına transactional olarak kaydeder.

8. **Optimization Agent, SSE Erken Yanıt Tamponu, Salt-Okunur Denetim İzi ve Çoklu Diyalekt Stratejisi:**
   - `OptimizationAgent` (`EXPLAIN` + `CREATE INDEX` önerilerini arka planda Admin DBA paneline toplar).
   - `SseController` 60 saniyelik erken yanıt tamponu ile hızlı önbellek/hata yanıtlarında SSE yarış durumunu önler.
   - `temporal_manager.py` ve `DatabaseStrategy` (PostgreSQL, MSSQL, MySQL, Oracle, Firebird) çoklu HBYS desteği ve salt-okunur denetim izi sağlar.

---

## Hızlı Başlangıç

### 1. Sentetik Klinik Veritabanını ve 6 Hastane Şemasını Oluştur
```bash
python clinical-data/seed_clinical_db.py
python clinical-data/seed_hospital_schemas.py
```

### 2. Birim Testlerini Çalıştır
```bash
# Python testleri
cd aidb-intelligence/intelligence-service
python -m unittest tests/test_aidb_h_modules.py -v

# Java Orchestrator testleri
cd aidb-orchestrator/aidb-orchestrator
mvn test -Dtest=AidbHCoreComponentsTest

# Frontend TypeScript kontrolü
cd aidb-frontend/frontend/frontend
npx tsc --noEmit
```

### 3. Docker Compose ile Çalıştır
```bash
cp .env.docker.example .env
docker compose up -d --build
```
