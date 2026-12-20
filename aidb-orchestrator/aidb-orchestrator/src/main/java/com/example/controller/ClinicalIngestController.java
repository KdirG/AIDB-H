package com.example.controller;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.pdmodel.encryption.InvalidPasswordException;
import org.apache.pdfbox.text.PDFTextStripper;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.io.*;
import java.math.BigDecimal;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.file.*;
import java.sql.*;
import java.time.LocalDate;
import java.time.LocalDateTime;
import java.time.Period;
import java.util.*;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/**
 * AIDB-H Clinical Document Extraction, Official MITRE Synthea FHIR R4 Loader & Database Persistence Controller
 *  - POST /api/ingest/extract-pdf    : Extracts clean text and page count from uploaded PDFs in-memory.
 *  - GET  /api/ingest/synthea/status : Lists real MITRE Synthea FHIR R4 patient bundles cached locally.
 *  - POST /api/ingest/synthea        : Pulls & parses real HL7 FHIR R4 patient bundles from MITRE Synthea
 *                                      (https://synthea.mitre.org/downloads & https://github.com/synthetichealth/synthea).
 *  - POST /api/ingest/save           : Persists approved KVKK-masked clinical records into PostgreSQL (aidb_clinical).
 */
@RestController
@RequestMapping("/api/ingest")
@CrossOrigin(origins = "*")
public class ClinicalIngestController {

    private static final String SYNTHEA_DOWNLOADS_PAGE = "https://synthea.mitre.org/downloads";
    private static final String SYNTHEA_GITHUB_REPO = "https://github.com/synthetichealth/synthea";
    private static final String[] SYNTHEA_ZIP_URLS = new String[]{
            "https://raw.githubusercontent.com/synthetichealth/synthea-sample-data/main/downloads/latest/synthea_sample_data_fhir_latest.zip",
            "https://synthetichealth.github.io/synthea-sample-data/downloads/latest/synthea_sample_data_fhir_latest.zip"
    };

    private static final ObjectMapper OBJECT_MAPPER = new ObjectMapper();
    private static int syntheaCursor = 0;

    // Official SNOMED-CT -> ICD-10 + Turkish specialty mapping for common MITRE Synthea conditions
    private static final Map<String, String[]> SNOMED_TO_ICD10 = new HashMap<>();
    static {
        SNOMED_TO_ICD10.put("44054006",  new String[]{"E11",   "Endokrinoloji"});      // Diabetes mellitus type 2
        SNOMED_TO_ICD10.put("15777000",  new String[]{"R73.0", "Endokrinoloji"});      // Prediabetes
        SNOMED_TO_ICD10.put("59621000",  new String[]{"I10",   "Kardiyoloji"});        // Essential hypertension
        SNOMED_TO_ICD10.put("38341003",  new String[]{"I10",   "Kardiyoloji"});        // Hypertensive disorder
        SNOMED_TO_ICD10.put("53741008",  new String[]{"I25",   "Kardiyoloji"});        // Coronary arteriosclerosis
        SNOMED_TO_ICD10.put("22298006",  new String[]{"I21",   "Kardiyoloji"});        // Myocardial infarction
        SNOMED_TO_ICD10.put("88805009",  new String[]{"I50",   "Kardiyoloji"});        // Chronic congestive heart failure
        SNOMED_TO_ICD10.put("49436004",  new String[]{"I48",   "Kardiyoloji"});        // Atrial fibrillation
        SNOMED_TO_ICD10.put("230690007", new String[]{"I63",   "Nöroloji"});           // Stroke
        SNOMED_TO_ICD10.put("233604007", new String[]{"J18",   "Göğüs Hastalıkları"}); // Pneumonia
        SNOMED_TO_ICD10.put("195967001", new String[]{"J45",   "Göğüs Hastalıkları"}); // Asthma
        SNOMED_TO_ICD10.put("10509002",  new String[]{"J20",   "Göğüs Hastalıkları"}); // Acute bronchitis
        SNOMED_TO_ICD10.put("195662009", new String[]{"J06",   "Kulak Burun Boğaz"});  // Acute viral pharyngitis
        SNOMED_TO_ICD10.put("43878008",  new String[]{"J02",   "Kulak Burun Boğaz"});  // Streptococcal sore throat
        SNOMED_TO_ICD10.put("444814009", new String[]{"J01",   "Kulak Burun Boğaz"});  // Viral sinusitis
        SNOMED_TO_ICD10.put("40055000",  new String[]{"J32",   "Kulak Burun Boğaz"});  // Chronic sinusitis
        SNOMED_TO_ICD10.put("87433001",  new String[]{"J44",   "Göğüs Hastalıkları"}); // Pulmonary emphysema / COPD
        SNOMED_TO_ICD10.put("185086009", new String[]{"J44",   "Göğüs Hastalıkları"}); // Chronic obstructive bronchitis
        SNOMED_TO_ICD10.put("840539006", new String[]{"U07.1", "Enfeksiyon"});         // COVID-19
        SNOMED_TO_ICD10.put("162864005", new String[]{"E66",   "Endokrinoloji"});      // Body mass index 30+ - obesity
        SNOMED_TO_ICD10.put("55822004",  new String[]{"E78",   "Endokrinoloji"});      // Hyperlipidemia
        SNOMED_TO_ICD10.put("431855005", new String[]{"N18.1", "Nefroloji"});          // CKD stage 1
        SNOMED_TO_ICD10.put("431856006", new String[]{"N18.2", "Nefroloji"});          // CKD stage 2
        SNOMED_TO_ICD10.put("433144002", new String[]{"N18.3", "Nefroloji"});          // CKD stage 3
        SNOMED_TO_ICD10.put("431857002", new String[]{"N18.4", "Nefroloji"});          // CKD stage 4
        SNOMED_TO_ICD10.put("271737000", new String[]{"D64",   "Hematoloji"});         // Anemia
        SNOMED_TO_ICD10.put("69896004",  new String[]{"M06",   "Romatoloji"});         // Rheumatoid arthritis
        SNOMED_TO_ICD10.put("239873007", new String[]{"M17",   "Ortopedi"});           // Osteoarthritis of knee
        SNOMED_TO_ICD10.put("239872002", new String[]{"M16",   "Ortopedi"});           // Osteoarthritis of hip
        SNOMED_TO_ICD10.put("396275006", new String[]{"M19",   "Ortopedi"});           // Osteoarthritis
        SNOMED_TO_ICD10.put("370143000", new String[]{"F32",   "Psikiyatri"});         // Major depression
        SNOMED_TO_ICD10.put("48694002",  new String[]{"F41",   "Psikiyatri"});         // Anxiety
        SNOMED_TO_ICD10.put("37796009",  new String[]{"G43",   "Nöroloji"});           // Migraine
        SNOMED_TO_ICD10.put("235595009", new String[]{"K21",   "Gastroenteroloji"});   // GERD
        SNOMED_TO_ICD10.put("302870006", new String[]{"E78.1", "Endokrinoloji"});      // Hypertriglyceridemia
        SNOMED_TO_ICD10.put("127013003", new String[]{"E11.2", "Nefroloji"});          // Diabetic renal disease
        SNOMED_TO_ICD10.put("90781000119102", new String[]{"E11.2", "Nefroloji"});     // Microalbuminuria due to T2DM
        SNOMED_TO_ICD10.put("1551000119108",  new String[]{"E11.3", "Göz Hastalıkları"}); // Diabetic retinopathy
        SNOMED_TO_ICD10.put("368581000119106", new String[]{"E11.4", "Nöroloji"});     // Diabetic neuropathy
        SNOMED_TO_ICD10.put("68496003",  new String[]{"K63.5", "Gastroenteroloji"});   // Polyp of colon
        SNOMED_TO_ICD10.put("92691004",  new String[]{"C50",   "Onkoloji"});           // Carcinoma in situ of breast
        SNOMED_TO_ICD10.put("254637007", new String[]{"C34",   "Onkoloji"});           // Non-small cell lung cancer
        SNOMED_TO_ICD10.put("126906006", new String[]{"C61",   "Üroloji"});            // Neoplasm of prostate
    }

    private static final Set<String> PRIORITY_LOINC_CODES = new LinkedHashSet<>(Arrays.asList(
            "4548-4",  // Hemoglobin A1c
            "2339-0",  // Glucose
            "2345-7",  // Glucose [Mass/vol] in Serum/Plasma
            "2160-0",  // Creatinine
            "38483-4", // Creatinine [Mass/vol] in Blood
            "2093-3",  // Total Cholesterol
            "2085-9",  // HDL Cholesterol
            "18262-6", // LDL Cholesterol
            "2571-8",  // Triglycerides
            "718-7",   // Hemoglobin
            "6690-2",  // Leukocytes (WBC)
            "777-3",   // Platelets
            "6298-4",  // Potassium
            "2947-0",  // Sodium
            "1988-5",  // CRP
            "8480-6",  // Systolic Blood Pressure
            "8462-4",  // Diastolic Blood Pressure
            "39156-5", // Body Mass Index (BMI)
            "29463-7"  // Body Weight
    ));

    @PostMapping("/extract-pdf")
    public ResponseEntity<Map<String, Object>> extractPdf(@RequestParam("file") MultipartFile file) {
        Map<String, Object> body = new LinkedHashMap<>();
        if (file == null || file.isEmpty()) {
            body.put("error", "Yüklenen klinik belge dosyası boş.");
            return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(body);
        }

        String originalName = file.getOriginalFilename() != null ? file.getOriginalFilename().trim() : "document.pdf";
        String lowerName = originalName.toLowerCase(Locale.ROOT);
        boolean isImage = lowerName.endsWith(".png") || lowerName.endsWith(".jpg") || lowerName.endsWith(".jpeg");
        boolean isPdf = lowerName.endsWith(".pdf");

        if (!isPdf && !isImage) {
            body.put("error", "Yalnızca .pdf, .png, .jpg ve .jpeg klinik belgeleri desteklenmektedir.");
            return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(body);
        }

        byte[] fileBytes;
        try {
            fileBytes = file.getBytes();
        } catch (IOException e) {
            body.put("error", "Belge okunamadı: " + e.getMessage());
            return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(body);
        }

        // 1. Metin katmani iceren PDF'ler icin hizli bellek-ici Apache PDFBox cikartma
        if (isPdf) {
            try (PDDocument doc = PDDocument.load(new ByteArrayInputStream(fileBytes))) {
                if (doc.isEncrypted()) {
                    body.put("error", "Şifreli PDF dosyası okunamadı. Lütfen şifresiz bir belge yükleyin.");
                    return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(body);
                }
                int pageCount = doc.getNumberOfPages();
                PDFTextStripper stripper = new PDFTextStripper();
                String rawText = stripper.getText(doc);
                String cleanedText = rawText == null ? "" : rawText
                        .replaceAll("\\r\\n", "\n")
                        .replaceAll("[ \\t]+", " ")
                        .replaceAll("\\n{3,}", "\n\n")
                        .trim();

                if (cleanedText.replaceAll("\\s+", "").length() >= 40) {
                    body.put("text", cleanedText);
                    body.put("page_count", pageCount);
                    body.put("ocr_used", false);
                    body.put("tables_count", 0);
                    body.put("extraction_mode", "pdfbox");
                    return ResponseEntity.ok(body);
                }
                // Metin katmani cok kisa veya bos -> Taranmis goruntu PDF: Layout-Aware OCR'a dus
            } catch (InvalidPasswordException e) {
                body.put("error", "Şifreli PDF dosyası açılamadı.");
                return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(body);
            } catch (Exception e) {
                body.put("error", "Bozuk veya geçersiz PDF dosyası: " + e.getMessage());
                return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(body);
            }
        }

        // 2. Taranmis PDF veya fotografli epikriz/tahlil goruntusu -> Ephemeral Layout-Aware OCR (PyMuPDF + RapidOCR)
        String suffix = lowerName.endsWith(".png") ? ".png"
                : (lowerName.endsWith(".jpeg") ? ".jpeg" : (lowerName.endsWith(".jpg") ? ".jpg" : ".pdf"));
        return runClinicalLayoutOcr(fileBytes, suffix);
    }

    private ResponseEntity<Map<String, Object>> runClinicalLayoutOcr(byte[] fileBytes, String suffix) {
        Map<String, Object> body = new LinkedHashMap<>();
        Path tempFile = null;
        try {
            tempFile = Files.createTempFile("aidb_h_ocr_", suffix);
            Files.write(tempFile, fileBytes);

            Path serviceDir = resolveIntelligenceServiceDir();
            if (serviceDir == null || !Files.exists(serviceDir.resolve("agents").resolve("clinical_ocr.py"))) {
                body.put("error", "Taranmış belge/görsel okuma için OCR servisi (clinical_ocr.py) bulunamadı.");
                return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(body);
            }

            String pythonExec = resolvePythonExecutable();
            ProcessBuilder pb = new ProcessBuilder(
                    pythonExec, "-m", "agents.clinical_ocr", tempFile.toAbsolutePath().toString()
            );
            pb.directory(serviceDir.toFile());
            pb.environment().put("PYTHONIOENCODING", "utf-8");
            pb.redirectErrorStream(false);

            Process proc = pb.start();
            StringBuilder stdout = new StringBuilder();
            StringBuilder stderr = new StringBuilder();
            try (BufferedReader outReader = new BufferedReader(new InputStreamReader(proc.getInputStream(), "UTF-8"));
                 BufferedReader errReader = new BufferedReader(new InputStreamReader(proc.getErrorStream(), "UTF-8"))) {
                String line;
                while ((line = outReader.readLine()) != null) {
                    stdout.append(line).append("\n");
                }
                while ((line = errReader.readLine()) != null) {
                    stderr.append(line).append("\n");
                }
            }
            int exitCode = proc.waitFor();
            String rawOut = stdout.toString().trim();

            if (!rawOut.isEmpty()) {
                int jsonStart = rawOut.indexOf('{');
                String jsonPart = jsonStart >= 0 ? rawOut.substring(jsonStart) : rawOut;
                Map<String, Object> parsed = OBJECT_MAPPER.readValue(jsonPart, new TypeReference<Map<String, Object>>() {});
                if (exitCode == 0 && parsed.get("text") != null && !String.valueOf(parsed.get("text")).trim().isEmpty()) {
                    body.put("text", String.valueOf(parsed.get("text")).trim());
                    body.put("page_count", parsed.getOrDefault("page_count", 1));
                    body.put("ocr_used", parsed.getOrDefault("ocr_used", true));
                    body.put("tables_count", parsed.getOrDefault("tables_count", 0));
                    body.put("extraction_mode", "layout_ocr");
                    return ResponseEntity.ok(body);
                }
                if (parsed.get("error") != null) {
                    body.put("error", "OCR okuma hatası: " + parsed.get("error"));
                    return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(body);
                }
            }

            body.put("error", "Taranmış belgeden metin çıkarılamadı. OCR paketlerinin (pymupdf, rapidocr-onnxruntime) kurulu olduğundan emin olun. "
                    + (stderr.length() > 0 ? stderr.toString().trim() : ""));
            return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(body);
        } catch (Exception e) {
            body.put("error", "OCR işlemi başarısız oldu: " + e.getMessage());
            return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(body);
        } finally {
            // KVKK guvenligi: Gecici klinik belge kopyasi islem bitiminde diskten derhal silinir
            if (tempFile != null) {
                try {
                    Files.deleteIfExists(tempFile);
                } catch (IOException ignored) {}
            }
        }
    }

    private Path resolveIntelligenceServiceDir() {
        String envDir = System.getenv("AIDB_INTELLIGENCE_DIR");
        if (envDir != null && !envDir.trim().isEmpty()) {
            Path p = Paths.get(envDir.trim());
            if (Files.isDirectory(p)) return p.toAbsolutePath().normalize();
        }
        Path[] candidates = new Path[]{
                Paths.get("aidb-intelligence", "intelligence-service"),
                Paths.get("..", "aidb-intelligence", "intelligence-service"),
                Paths.get("..", "..", "aidb-intelligence", "intelligence-service"),
                Paths.get("C:", "KADIR", "AIDB-H-Project", "aidb-intelligence", "intelligence-service")
        };
        for (Path c : candidates) {
            if (Files.isDirectory(c) && Files.exists(c.resolve("agents").resolve("clinical_ocr.py"))) {
                return c.toAbsolutePath().normalize();
            }
        }
        return null;
    }

    private String resolvePythonExecutable() {
        String envPy = System.getenv("AIDB_PYTHON_EXECUTABLE");
        if (envPy != null && !envPy.trim().isEmpty() && Files.exists(Paths.get(envPy.trim()))) {
            return envPy.trim();
        }
        String userHome = System.getProperty("user.home", "");
        Path condaPy = Paths.get(userHome, ".conda", "envs", "my_opus_env", "python.exe");
        if (Files.exists(condaPy)) {
            return condaPy.toAbsolutePath().toString();
        }
        return System.getProperty("os.name", "").toLowerCase(Locale.ROOT).contains("win") ? "python" : "python3";
    }

    @SuppressWarnings("unchecked")
    @PostMapping("/save")
    public ResponseEntity<Map<String, Object>> saveIngestedClinicalData(@RequestBody Map<String, Object> payload) {
        String dbUrl = System.getenv().getOrDefault("AIDB_CLINICAL_DB_URL", "jdbc:postgresql://localhost:5433/aidb_clinical");
        String dbUser = System.getenv().getOrDefault("AIDB_CLINICAL_DB_USER", "postgres");
        String dbPass = System.getenv().getOrDefault("AIDB_CLINICAL_DB_PASSWORD", "aidb1234");

        Map<String, Object> dbRecords = (Map<String, Object>) payload.getOrDefault("db_records", Collections.emptyMap());
        Map<String, Object> extracted = (Map<String, Object>) payload.getOrDefault("extracted_entities", Collections.emptyMap());
        Map<String, Object> patient = (Map<String, Object>) dbRecords.getOrDefault("patients", Collections.emptyMap());
        Map<String, Object> admission = (Map<String, Object>) dbRecords.getOrDefault("admissions", Collections.emptyMap());
        List<Map<String, Object>> diagnoses = (List<Map<String, Object>>) extracted.getOrDefault("diagnoses", Collections.emptyList());
        List<Map<String, Object>> observations = (List<Map<String, Object>>) extracted.getOrDefault("observations", Collections.emptyList());
        List<String> medications = (List<String>) extracted.getOrDefault("medications", Collections.emptyList());
        String rawNoteText = String.valueOf(payload.getOrDefault("raw_note", ""));

        try (Connection conn = DriverManager.getConnection(dbUrl, dbUser, dbPass)) {
            conn.setAutoCommit(false);
            try {
                int nextPatientId = queryNextId(conn, "SELECT COALESCE(MAX(patient_id), 0) + 1 FROM patients");
                int nextAdmissionId = queryNextId(conn, "SELECT COALESCE(MAX(admission_id), 0) + 1 FROM admissions");
                int nextDiagId = queryNextId(conn, "SELECT COALESCE(MAX(diagnosis_id), 0) + 1 FROM diagnoses_icd");
                int nextLabId = queryNextId(conn, "SELECT COALESCE(MAX(lab_id), 0) + 1 FROM labevents");
                int nextPrescId = queryNextId(conn, "SELECT COALESCE(MAX(prescription_id), 0) + 1 FROM prescriptions");
                int nextNoteId = queryNextId(conn, "SELECT COALESCE(MAX(note_id), 0) + 1 FROM clinical_notes");

                String tckn = patient.get("tckn") != null ? trunc(String.valueOf(patient.get("tckn")), 11) : String.format("999******%02d", nextPatientId % 100);
                try (PreparedStatement chk = conn.prepareStatement("SELECT 1 FROM patients WHERE tckn = ?")) {
                    chk.setString(1, tckn);
                    if (chk.executeQuery().next()) {
                        tckn = trunc(String.format("%s%04d", tckn.substring(0, Math.min(7, tckn.length())), nextPatientId % 10000), 11);
                    }
                }
                String firstName = trunc(patient.get("first_name") != null ? String.valueOf(patient.get("first_name")) : "Ha***", 60);
                String lastName = trunc(patient.get("last_name") != null ? String.valueOf(patient.get("last_name")) : "Ka***", 60);
                String gender = trunc(patient.get("gender") != null ? String.valueOf(patient.get("gender")) : "E", 10);
                int age = patient.get("age") instanceof Number ? ((Number) patient.get("age")).intValue() : 45;
                LocalDate birthDate = LocalDate.now().minusYears(Math.max(1, Math.min(110, age)));
                String city = trunc(patient.get("city") != null ? String.valueOf(patient.get("city")) : "Mersin", 50);

                try (PreparedStatement ps = conn.prepareStatement(
                        "INSERT INTO patients (patient_id, tckn, first_name, last_name, gender, birth_date, phone, city, blood_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)")) {
                    ps.setInt(1, nextPatientId);
                    ps.setString(2, tckn);
                    ps.setString(3, firstName);
                    ps.setString(4, lastName);
                    ps.setString(5, gender);
                    ps.setDate(6, java.sql.Date.valueOf(birthDate));
                    ps.setString(7, "05** *** **00");
                    ps.setString(8, city);
                    ps.setString(9, "A+");
                    ps.executeUpdate();
                }

                String department = trunc(!diagnoses.isEmpty() && diagnoses.get(0).get("category") != null
                        ? String.valueOf(diagnoses.get(0).get("category"))
                        : "Dahiliye", 80);
                String dischargeStatus = trunc(admission.get("discharge_status") != null
                        ? String.valueOf(admission.get("discharge_status"))
                        : "TABURCU", 30);
                BigDecimal totalCost = admission.get("total_cost") instanceof Number
                        ? BigDecimal.valueOf(((Number) admission.get("total_cost")).doubleValue())
                        : BigDecimal.valueOf(1500.00);
                Timestamp nowTs = Timestamp.valueOf(LocalDateTime.now());

                try (PreparedStatement ps = conn.prepareStatement(
                        "INSERT INTO admissions (admission_id, patient_id, admit_time, discharge_time, admission_type, department, discharge_status, total_cost) VALUES (?, ?, ?, ?, ?, ?, ?, ?)")) {
                    ps.setInt(1, nextAdmissionId);
                    ps.setInt(2, nextPatientId);
                    ps.setTimestamp(3, nowTs);
                    ps.setTimestamp(4, nowTs);
                    ps.setString(5, "POLİKLİNİK");
                    ps.setString(6, department);
                    ps.setString(7, dischargeStatus);
                    ps.setBigDecimal(8, totalCost);
                    ps.executeUpdate();
                }

                int diagInserted = 0;
                for (int i = 0; i < diagnoses.size(); i++) {
                    Map<String, Object> d = diagnoses.get(i);
                    String code = trunc(String.valueOf(d.getOrDefault("icd10_code", "")).trim(), 10);
                    if (code.isEmpty()) continue;
                    String snomed = trunc(String.valueOf(d.getOrDefault("snomed_code", "0")).trim(), 20);
                    String term = trunc(String.valueOf(d.getOrDefault("term_tr", code)).trim(), 200);
                    String cat = trunc(String.valueOf(d.getOrDefault("category", department)).trim(), 80);

                    try (PreparedStatement dictPs = conn.prepareStatement(
                            "INSERT INTO d_icd_diagnoses (icd10_code, snomed_code, title_en, title_tr, category) VALUES (?, ?, ?, ?, ?) ON CONFLICT (icd10_code) DO NOTHING")) {
                        dictPs.setString(1, code);
                        dictPs.setString(2, snomed);
                        dictPs.setString(3, term);
                        dictPs.setString(4, term);
                        dictPs.setString(5, cat);
                        dictPs.executeUpdate();
                    }

                    try (PreparedStatement ps = conn.prepareStatement(
                            "INSERT INTO diagnoses_icd (diagnosis_id, admission_id, patient_id, icd10_code, seq_num, is_primary) VALUES (?, ?, ?, ?, ?, ?)")) {
                        ps.setInt(1, nextDiagId++);
                        ps.setInt(2, nextAdmissionId);
                        ps.setInt(3, nextPatientId);
                        ps.setString(4, code);
                        ps.setInt(5, i + 1);
                        ps.setBoolean(6, i == 0);
                        ps.executeUpdate();
                        diagInserted++;
                    }
                }

                int labInserted = 0;
                for (Map<String, Object> obs : observations) {
                    if (!(obs.get("value") instanceof Number)) continue;
                    try (PreparedStatement ps = conn.prepareStatement(
                            "INSERT INTO labevents (lab_id, admission_id, patient_id, test_name, loinc_code, value_num, unit, ref_low, ref_high, flag, chart_time) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")) {
                        ps.setInt(1, nextLabId++);
                        ps.setInt(2, nextAdmissionId);
                        ps.setInt(3, nextPatientId);
                        ps.setString(4, trunc(String.valueOf(obs.getOrDefault("test_name", "Lab")), 80));
                        ps.setString(5, trunc(String.valueOf(obs.getOrDefault("loinc_code", "")), 20));
                        ps.setBigDecimal(6, BigDecimal.valueOf(((Number) obs.get("value")).doubleValue()));
                        ps.setString(7, trunc(String.valueOf(obs.getOrDefault("unit", "")), 25));
                        ps.setBigDecimal(8, BigDecimal.ZERO);
                        ps.setBigDecimal(9, BigDecimal.ZERO);
                        ps.setString(10, "RECORDED");
                        ps.setTimestamp(11, nowTs);
                        ps.executeUpdate();
                        labInserted++;
                    }
                }

                int medInserted = 0;
                for (String med : medications) {
                    if (med == null || med.trim().isEmpty()) continue;
                    try (PreparedStatement ps = conn.prepareStatement(
                            "INSERT INTO prescriptions (prescription_id, admission_id, patient_id, drug_name, atc_code, dosage, route, start_date, end_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)")) {
                        ps.setInt(1, nextPrescId++);
                        ps.setInt(2, nextAdmissionId);
                        ps.setInt(3, nextPatientId);
                        ps.setString(4, trunc(med.trim(), 100));
                        ps.setString(5, "");
                        ps.setString(6, "1x1");
                        ps.setString(7, "Oral");
                        ps.setDate(8, java.sql.Date.valueOf(LocalDate.now()));
                        ps.setDate(9, java.sql.Date.valueOf(LocalDate.now().plusDays(14)));
                        ps.executeUpdate();
                        medInserted++;
                    }
                }

                int noteInserted = 0;
                if (!rawNoteText.trim().isEmpty()) {
                    try (PreparedStatement ps = conn.prepareStatement(
                            "INSERT INTO clinical_notes (note_id, admission_id, patient_id, note_type, author_role, note_text, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)")) {
                        ps.setInt(1, nextNoteId++);
                        ps.setInt(2, nextAdmissionId);
                        ps.setInt(3, nextPatientId);
                        ps.setString(4, "FHIR_INGEST");
                        ps.setString(5, "Klinik Personel");
                        ps.setString(6, rawNoteText.trim());
                        ps.setTimestamp(7, nowTs);
                        ps.executeUpdate();
                        noteInserted = 1;
                    }
                }

                // Mirror into AIDB-H multi-schema tables (hbys.*, lis.*, pharmacy.*, finance.*, cdw.*)
                // Use a JDBC Savepoint so PostgreSQL NEVER aborts the outer transaction if any optional table is absent
                Integer hbysPatientId = null;
                List<String> savedSchemas = new ArrayList<>();
                savedSchemas.add("public");
                Savepoint multiSp = conn.setSavepoint("aidb_multi_schema");
                try {
                    int hPatId = queryNextId(conn, "SELECT COALESCE(MAX(patient_id), 0) + 1 FROM hbys.patients");
                    int hAdmId = queryNextId(conn, "SELECT COALESCE(MAX(admission_id), 0) + 1 FROM hbys.admissions");
                    int hDiagId = queryNextId(conn, "SELECT COALESCE(MAX(diag_id), 0) + 1 FROM hbys.diagnoses_icd");
                    int hLabId = queryNextId(conn, "SELECT COALESCE(MAX(result_id), 0) + 1 FROM lis.lab_results");
                    int hRxId = queryNextId(conn, "SELECT COALESCE(MAX(rx_id), 0) + 1 FROM pharmacy.prescriptions");

                    String hTckn = tckn;
                    try (PreparedStatement chk = conn.prepareStatement("SELECT 1 FROM hbys.patients WHERE tckn = ?")) {
                        chk.setString(1, hTckn);
                        if (chk.executeQuery().next()) {
                            hTckn = trunc(String.format("%s%04d", hTckn.substring(0, Math.min(7, hTckn.length())), hPatId % 10000), 11);
                        }
                    }

                    try (PreparedStatement ps = conn.prepareStatement(
                            "INSERT INTO hbys.patients (patient_id, full_name, tckn, birth_date, gender, city, phone) VALUES (?, ?, ?, ?, ?, ?, ?)")) {
                        ps.setInt(1, hPatId);
                        ps.setString(2, trunc((firstName + " " + lastName).trim(), 120));
                        ps.setString(3, hTckn);
                        ps.setDate(4, java.sql.Date.valueOf(birthDate));
                        ps.setString(5, gender);
                        ps.setString(6, trunc(city, 60));
                        ps.setString(7, "05** *** **00");
                        ps.executeUpdate();
                    }

                    try (PreparedStatement ps = conn.prepareStatement(
                            "INSERT INTO hbys.admissions (admission_id, patient_id, department, admit_date, discharge_date, discharge_status) VALUES (?, ?, ?, ?, ?, ?)")) {
                        ps.setInt(1, hAdmId);
                        ps.setInt(2, hPatId);
                        ps.setString(3, department);
                        ps.setDate(4, java.sql.Date.valueOf(LocalDate.now()));
                        ps.setDate(5, java.sql.Date.valueOf(LocalDate.now()));
                        ps.setString(6, dischargeStatus);
                        ps.executeUpdate();
                    }

                    for (Map<String, Object> d : diagnoses) {
                        String code = trunc(String.valueOf(d.getOrDefault("icd10_code", "")).trim(), 10);
                        if (code.isEmpty()) continue;
                        try (PreparedStatement ps = conn.prepareStatement(
                                "INSERT INTO hbys.diagnoses_icd (diag_id, admission_id, icd10_code, snomed_code, diagnosis_name) VALUES (?, ?, ?, ?, ?)")) {
                            ps.setInt(1, hDiagId++);
                            ps.setInt(2, hAdmId);
                            ps.setString(3, code);
                            ps.setString(4, trunc(String.valueOf(d.getOrDefault("snomed_code", "0")), 20));
                            ps.setString(5, trunc(String.valueOf(d.getOrDefault("term_tr", code)), 200));
                            ps.executeUpdate();
                        }
                    }
                    hbysPatientId = hPatId;
                    savedSchemas.add("hbys");

                    // LIS: Always ensure test_code exists in lis.test_catalog BEFORE inserting into lis.lab_results (FK constraint!)
                    double hba1cVal = 6.2;
                    for (Map<String, Object> obs : observations) {
                        if (!(obs.get("value") instanceof Number)) continue;
                        String tName = trunc(String.valueOf(obs.getOrDefault("test_name", "Lab")), 100);
                        String loinc = trunc(String.valueOf(obs.getOrDefault("loinc_code", "")).trim(), 20);
                        String tCode = trunc(!loinc.isEmpty() ? loinc : (tName.toLowerCase(Locale.ROOT).contains("hba1c") ? "HBA1C" : "LAB"), 20);
                        double val = ((Number) obs.get("value")).doubleValue();
                        if (tName.toLowerCase(Locale.ROOT).contains("hba1c") || "4548-4".equals(loinc)) {
                            hba1cVal = val;
                        }
                        boolean panic = (tName.toLowerCase(Locale.ROOT).contains("hba1c") && val >= 9.0)
                                || (tName.toLowerCase(Locale.ROOT).contains("glucose") && val >= 250.0)
                                || (tName.toLowerCase(Locale.ROOT).contains("crp") && val >= 150.0);

                        try (PreparedStatement catPs = conn.prepareStatement(
                                "INSERT INTO lis.test_catalog (test_code, test_name, category) VALUES (?, ?, ?) ON CONFLICT (test_code) DO NOTHING")) {
                            catPs.setString(1, tCode);
                            catPs.setString(2, tName);
                            catPs.setString(3, "Klinik / FHIR");
                            catPs.executeUpdate();
                        }

                        try (PreparedStatement ps = conn.prepareStatement(
                                "INSERT INTO lis.lab_results (result_id, patient_id, test_code, test_name, result_value, unit, ref_min, ref_max, is_panic, test_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)")) {
                            ps.setInt(1, hLabId++);
                            ps.setInt(2, hPatId);
                            ps.setString(3, tCode);
                            ps.setString(4, tName);
                            ps.setBigDecimal(5, BigDecimal.valueOf(val));
                            ps.setString(6, trunc(String.valueOf(obs.getOrDefault("unit", "")), 25));
                            ps.setBigDecimal(7, BigDecimal.ZERO);
                            ps.setBigDecimal(8, BigDecimal.valueOf(100));
                            ps.setBoolean(9, panic);
                            ps.setDate(10, java.sql.Date.valueOf(LocalDate.now()));
                            ps.executeUpdate();
                        }
                    }
                    savedSchemas.add("lis");

                    for (String med : medications) {
                        if (med == null || med.trim().isEmpty()) continue;
                        String cleanMed = trunc(med.trim(), 140);
                        String activeIng = trunc(cleanMed.split(" ")[0], 100);
                        try (PreparedStatement ps = conn.prepareStatement(
                                "INSERT INTO pharmacy.prescriptions (rx_id, patient_id, admission_id, drug_name, active_ingredient, dosage, frequency, prescribed_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?)")) {
                            ps.setInt(1, hRxId++);
                            ps.setInt(2, hPatId);
                            ps.setInt(3, hAdmId);
                            ps.setString(4, cleanMed);
                            ps.setString(5, activeIng);
                            ps.setString(6, "Standart");
                            ps.setString(7, "1x1");
                            ps.setDate(8, java.sql.Date.valueOf(LocalDate.now()));
                            ps.executeUpdate();
                        }
                    }
                    savedSchemas.add("pharmacy");

                    // Mirror into finance.billing_records
                    int hBillId = queryNextId(conn, "SELECT COALESCE(MAX(bill_id), 0) + 1 FROM finance.billing_records");
                    BigDecimal sgkShare = totalCost.multiply(BigDecimal.valueOf(0.85));
                    BigDecimal patShare = totalCost.subtract(sgkShare);
                    try (PreparedStatement ps = conn.prepareStatement(
                            "INSERT INTO finance.billing_records (bill_id, admission_id, patient_id, department, total_cost, sgk_coverage, patient_share, payment_status, billing_date) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)")) {
                        ps.setInt(1, hBillId);
                        ps.setInt(2, hAdmId);
                        ps.setInt(3, hPatId);
                        ps.setString(4, department);
                        ps.setBigDecimal(5, totalCost);
                        ps.setBigDecimal(6, sgkShare);
                        ps.setBigDecimal(7, patShare);
                        ps.setString(8, "SGK_ONAYLI");
                        ps.setDate(9, java.sql.Date.valueOf(LocalDate.now()));
                        ps.executeUpdate();
                    }
                    savedSchemas.add("finance");

                    // Mirror into cdw.anonymized_cohort so Researcher queries immediately see imported Synthea cohorts
                    int hCohortId = queryNextId(conn, "SELECT COALESCE(MAX(cohort_id), 0) + 1 FROM cdw.anonymized_cohort");
                    String ageGroup = age < 30 ? "18-29" : (age < 45 ? "30-44" : (age < 60 ? "45-59" : (age < 75 ? "60-74" : "75+")));
                    String primaryIcd = !diagnoses.isEmpty() ? trunc(String.valueOf(diagnoses.get(0).getOrDefault("icd10_code", "R69")), 10) : "R69";
                    String primaryTerm = !diagnoses.isEmpty() ? trunc(String.valueOf(diagnoses.get(0).getOrDefault("term_tr", "FHIR Klinik Kayıt")), 200) : "FHIR Klinik Kayıt";
                    try (PreparedStatement ps = conn.prepareStatement(
                            "INSERT INTO cdw.anonymized_cohort (cohort_id, age_group, gender, city, icd10_code, diagnosis_name, avg_hba1c, length_of_stay_days, total_cost) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)")) {
                        ps.setInt(1, hCohortId);
                        ps.setString(2, ageGroup);
                        ps.setString(3, gender);
                        ps.setString(4, trunc(city, 60));
                        ps.setString(5, primaryIcd);
                        ps.setString(6, primaryTerm);
                        ps.setBigDecimal(7, BigDecimal.valueOf(hba1cVal));
                        ps.setInt(8, 2);
                        ps.setBigDecimal(9, totalCost);
                        ps.executeUpdate();
                    }
                    savedSchemas.add("cdw");
                } catch (Exception multiEx) {
                    System.err.println("[AIDB-H Ingest Save] Çoklu-şema yansıtma hatası, savepoint'e dönülüyor: " + multiEx.getMessage());
                    conn.rollback(multiSp);
                }

                conn.commit();

                Map<String, Object> counts = new LinkedHashMap<>();
                counts.put("patients", 1);
                counts.put("admissions", 1);
                counts.put("diagnoses_icd", diagInserted);
                counts.put("labevents", labInserted);
                counts.put("prescriptions", medInserted);
                counts.put("clinical_notes", noteInserted);

                Map<String, Object> res = new LinkedHashMap<>();
                res.put("status", "SAVED");
                res.put("patient_id", nextPatientId);
                res.put("hbys_patient_id", hbysPatientId);
                res.put("admission_id", nextAdmissionId);
                res.put("saved_schemas", savedSchemas);
                res.put("saved_counts", counts);
                res.put("message", String.format(
                        "Kayıt başarıyla PostgreSQL veritabanına işlendi (%s | HBYS Hasta #%s, %d tanı, %d tahlil, %d ilaç).",
                        String.join(", ", savedSchemas),
                        hbysPatientId != null ? hbysPatientId : nextPatientId,
                        diagInserted, labInserted, medInserted
                ));
                return ResponseEntity.ok(res);
            } catch (Exception txEx) {
                conn.rollback();
                throw txEx;
            }
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<>();
            err.put("status", "ERROR");
            err.put("error", "Veritabanına kayıt sırasında hata oluştu: " + e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    /**
     * Lists official MITRE Synthea FHIR R4 patient bundles cached locally.
     */
    @GetMapping("/synthea/status")
    public ResponseEntity<Map<String, Object>> getSyntheaStatus() {
        Path fhirDir = resolveSyntheaFhirDir();
        List<Path> files = listRealSyntheaPatientFiles(fhirDir);

        List<Map<String, Object>> fileList = new ArrayList<>();
        for (Path p : files) {
            String fname = p.getFileName().toString();
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("filename", fname);
            item.put("label", formatSyntheaFileLabel(fname));
            fileList.add(item);
        }

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("source_portal", SYNTHEA_DOWNLOADS_PAGE);
        out.put("source_repo", SYNTHEA_GITHUB_REPO);
        out.put("source_zip_url", SYNTHEA_ZIP_URLS[0]);
        out.put("cache_dir", fhirDir.toAbsolutePath().normalize().toString());
        out.put("downloaded_count", files.size());
        out.put("files", fileList);
        return ResponseEntity.ok(out);
    }

    /**
     * Official MITRE Synthea HL7 FHIR R4 Bundle Importer.
     * Pulls real patient bundles directly from https://synthea.mitre.org/downloads (synthetichealth/synthea-sample-data),
     * parses authentic Patient, Condition, Observation, MedicationRequest, Encounter & Claim FHIR R4 resources,
     * applies KVKK masking, and returns structured records ready for PostgreSQL persistence.
     */
    @PostMapping("/synthea")
    public ResponseEntity<Map<String, Object>> importSyntheaPatient(
            @RequestBody(required = false) Map<String, Object> reqBody
    ) {
        String requestedFile = reqBody != null && reqBody.get("filename") != null
                ? String.valueOf(reqBody.get("filename")).trim()
                : "";
        boolean forceRefresh = reqBody != null && Boolean.TRUE.equals(reqBody.get("refresh"));

        Path fhirDir = resolveSyntheaFhirDir();
        try {
            List<Path> files = listRealSyntheaPatientFiles(fhirDir);
            if (files.isEmpty() || forceRefresh) {
                downloadAndExtractOfficialSynthea(fhirDir);
                files = listRealSyntheaPatientFiles(fhirDir);
            }
            if (files.isEmpty()) {
                Map<String, Object> err = new LinkedHashMap<>();
                err.put("error", "Resmi MITRE Synthea FHIR R4 veri seti indirilemedi (" + SYNTHEA_DOWNLOADS_PAGE + "). İnternet bağlantısını kontrol edin.");
                return ResponseEntity.status(HttpStatus.BAD_GATEWAY).body(err);
            }

            Path selectedFile = null;
            if (!requestedFile.isEmpty()) {
                for (Path p : files) {
                    if (p.getFileName().toString().equals(requestedFile)) {
                        selectedFile = p;
                        break;
                    }
                }
            }
            if (selectedFile == null) {
                selectedFile = files.get((syntheaCursor++) % files.size());
            }

            Map<String, Object> result = parseRealSyntheaBundleFile(selectedFile, files.size());
            return ResponseEntity.ok(result);
        } catch (Exception e) {
            Map<String, Object> err = new LinkedHashMap<>();
            err.put("error", "MITRE Synthea FHIR R4 verisi okunamadı: " + e.getMessage());
            return ResponseEntity.status(HttpStatus.INTERNAL_SERVER_ERROR).body(err);
        }
    }

    private Path resolveSyntheaFhirDir() {
        String envDir = System.getenv("AIDB_SYNTHEA_DIR");
        if (envDir != null && !envDir.trim().isEmpty()) {
            return Paths.get(envDir.trim());
        }
        Path[] candidates = new Path[]{
                Paths.get("clinical-data", "synthea-cache", "fhir"),
                Paths.get("..", "clinical-data", "synthea-cache", "fhir"),
                Paths.get("..", "..", "clinical-data", "synthea-cache", "fhir"),
                Paths.get("C:", "KADIR", "AIDB-H-Project", "clinical-data", "synthea-cache", "fhir")
        };
        for (Path c : candidates) {
            if (Files.isDirectory(c)) {
                return c.toAbsolutePath().normalize();
            }
        }
        return Paths.get("..", "..", "clinical-data", "synthea-cache", "fhir").toAbsolutePath().normalize();
    }

    private List<Path> listRealSyntheaPatientFiles(Path fhirDir) {
        if (!Files.isDirectory(fhirDir)) return Collections.emptyList();
        List<Path> list = new ArrayList<>();
        try (DirectoryStream<Path> stream = Files.newDirectoryStream(fhirDir, "*.json")) {
            for (Path p : stream) {
                String n = p.getFileName().toString().toLowerCase(Locale.ROOT);
                if (n.startsWith("hospitalinformation") || n.startsWith("practitionerinformation")) continue;
                list.add(p);
            }
        } catch (IOException ignored) {}
        list.sort(Comparator.comparing(p -> p.getFileName().toString()));
        return list;
    }

    private synchronized void downloadAndExtractOfficialSynthea(Path fhirDir) throws IOException {
        Files.createDirectories(fhirDir);
        Path zipTarget = fhirDir.getParent().resolve("synthea_sample_data_fhir_latest.zip");
        IOException lastEx = null;
        boolean downloaded = false;

        for (String urlStr : SYNTHEA_ZIP_URLS) {
            try {
                HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
                conn.setInstanceFollowRedirects(true);
                conn.setConnectTimeout(15000);
                conn.setReadTimeout(60000);
                conn.setRequestProperty("User-Agent", "AIDB-H-Synthea-Client/1.0");
                int code = conn.getResponseCode();
                if (code >= 200 && code < 300) {
                    try (InputStream in = conn.getInputStream()) {
                        Files.copy(in, zipTarget, StandardCopyOption.REPLACE_EXISTING);
                    }
                    downloaded = true;
                    break;
                }
            } catch (IOException ex) {
                lastEx = ex;
            }
        }

        if (!downloaded && !Files.exists(zipTarget)) {
            throw new IOException("MITRE Synthea arşivi indirilemedi (" + SYNTHEA_DOWNLOADS_PAGE + "): "
                    + (lastEx != null ? lastEx.getMessage() : "HTTP hatası"));
        }

        try (ZipInputStream zis = new ZipInputStream(Files.newInputStream(zipTarget))) {
            ZipEntry entry;
            while ((entry = zis.getNextEntry()) != null) {
                if (!entry.isDirectory() && entry.getName().toLowerCase(Locale.ROOT).endsWith(".json")) {
                    String baseName = Paths.get(entry.getName()).getFileName().toString();
                    Path outPath = fhirDir.resolve(baseName);
                    Files.copy(zis, outPath, StandardCopyOption.REPLACE_EXISTING);
                }
                zis.closeEntry();
            }
        }
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> parseRealSyntheaBundleFile(Path filePath, int totalAvailableFiles) throws IOException {
        Map<String, Object> rawBundle = OBJECT_MAPPER.readValue(filePath.toFile(), new TypeReference<Map<String, Object>>() {});
        List<Map<String, Object>> rawEntries = (List<Map<String, Object>>) rawBundle.getOrDefault("entry", Collections.emptyList());

        // 1. Parse Real Patient
        String givenRaw = "Patient";
        String familyRaw = "Synthea";
        String gender = "E";
        int age = 45;
        String city = "Massachusetts";
        String idSeed = filePath.getFileName().toString();
        String syntheaVersion = "official";

        List<Map<String, Object>> clinicalConditions = new ArrayList<>();
        List<Map<String, Object>> fallbackConditions = new ArrayList<>();
        Set<String> seenSnomed = new HashSet<>();

        Map<String, Map<String, Object>> latestObsByLoinc = new LinkedHashMap<>();
        LinkedHashSet<String> uniqueMeds = new LinkedHashSet<>();
        double latestClaimTotal = 0.0;
        String dischargeStatus = "TABURCU";

        for (Map<String, Object> entry : rawEntries) {
            Object resObj = entry.get("resource");
            if (!(resObj instanceof Map)) continue;
            Map<String, Object> res = (Map<String, Object>) resObj;
            String rtype = String.valueOf(res.getOrDefault("resourceType", ""));

            if ("Patient".equals(rtype)) {
                Map<String, Object> textObj = (Map<String, Object>) res.get("text");
                if (textObj != null && textObj.get("div") != null) {
                    Matcher vm = Pattern.compile("Version identifier:\\s*([A-Za-z0-9._-]+)").matcher(String.valueOf(textObj.get("div")));
                    if (vm.find()) syntheaVersion = vm.group(1);
                }

                List<Map<String, Object>> names = (List<Map<String, Object>>) res.get("name");
                if (names != null && !names.isEmpty()) {
                    Map<String, Object> n0 = names.get(0);
                    if (n0.get("family") != null) familyRaw = cleanSyntheaNumberSuffix(String.valueOf(n0.get("family")));
                    List<String> givens = (List<String>) n0.get("given");
                    if (givens != null && !givens.isEmpty()) givenRaw = cleanSyntheaNumberSuffix(givens.get(0));
                }
                String g = String.valueOf(res.getOrDefault("gender", "")).toLowerCase(Locale.ROOT);
                gender = "female".equals(g) ? "K" : "E";

                if (res.get("birthDate") != null) {
                    try {
                        LocalDate bd = LocalDate.parse(String.valueOf(res.get("birthDate")));
                        LocalDate refDate = LocalDate.now();
                        if (res.get("deceasedDateTime") != null) {
                            refDate = LocalDate.parse(String.valueOf(res.get("deceasedDateTime")).substring(0, 10));
                            dischargeStatus = "EX";
                        }
                        age = Math.max(1, Period.between(bd, refDate).getYears());
                    } catch (Exception ignored) {}
                }

                List<Map<String, Object>> addrs = (List<Map<String, Object>>) res.get("address");
                if (addrs != null && !addrs.isEmpty() && addrs.get(0).get("city") != null) {
                    city = String.valueOf(addrs.get(0).get("city"));
                }

                List<Map<String, Object>> ids = (List<Map<String, Object>>) res.get("identifier");
                if (ids != null) {
                    for (Map<String, Object> idObj : ids) {
                        String val = String.valueOf(idObj.getOrDefault("value", ""));
                        String digits = val.replaceAll("\\D", "");
                        if (digits.length() >= 9) {
                            idSeed = digits;
                            break;
                        }
                    }
                }
            } else if ("Condition".equals(rtype)) {
                Map<String, Object> codeObj = (Map<String, Object>) res.get("code");
                if (codeObj == null) continue;
                List<Map<String, Object>> codings = (List<Map<String, Object>>) codeObj.get("coding");
                if (codings == null || codings.isEmpty()) continue;

                String snomedCode = String.valueOf(codings.get(0).getOrDefault("code", "")).trim();
                String display = String.valueOf(codings.get(0).getOrDefault("display", codeObj.getOrDefault("text", ""))).trim();
                if (snomedCode.isEmpty() || seenSnomed.contains(snomedCode)) continue;
                seenSnomed.add(snomedCode);

                String lowerDisp = display.toLowerCase(Locale.ROOT);
                boolean isNonClinicalSocial = lowerDisp.contains("(situation)")
                        || lowerDisp.contains("employment")
                        || lowerDisp.contains("education")
                        || lowerDisp.contains("transportation")
                        || lowerDisp.contains("housing")
                        || lowerDisp.contains("social isolation")
                        || lowerDisp.contains("limited social contact")
                        || lowerDisp.contains("stress (finding)")
                        || lowerDisp.contains("not in labor force")
                        || lowerDisp.contains("victim of intimate")
                        || lowerDisp.contains("criminal record")
                        || lowerDisp.contains("unemployed")
                        || lowerDisp.contains("served in armed forces");

                String[] mapped = SNOMED_TO_ICD10.get(snomedCode);
                String icd10 = mapped != null ? mapped[0] : deriveShortIcdFallback(snomedCode);
                String category = mapped != null ? mapped[1] : inferCategoryFromText(lowerDisp);

                Map<String, Object> diag = new LinkedHashMap<>();
                diag.put("icd10_code", icd10);
                diag.put("snomed_code", trunc(snomedCode, 20));
                diag.put("term_tr", display.replace(" (disorder)", "").replace(" (finding)", "").trim());
                diag.put("category", category);

                if (mapped != null || (!isNonClinicalSocial && lowerDisp.contains("(disorder)"))) {
                    clinicalConditions.add(diag);
                } else if (!isNonClinicalSocial) {
                    fallbackConditions.add(diag);
                }
            } else if ("Observation".equals(rtype)) {
                Map<String, Object> codeObj = (Map<String, Object>) res.get("code");
                if (codeObj == null) continue;
                List<Map<String, Object>> codings = (List<Map<String, Object>>) codeObj.get("coding");
                String loinc = (codings != null && !codings.isEmpty()) ? String.valueOf(codings.get(0).getOrDefault("code", "")) : "";
                String display = (codings != null && !codings.isEmpty())
                        ? String.valueOf(codings.get(0).getOrDefault("display", ""))
                        : String.valueOf(codeObj.getOrDefault("text", ""));

                Map<String, Object> vq = (Map<String, Object>) res.get("valueQuantity");
                if (vq != null && vq.get("value") instanceof Number && !loinc.isEmpty()) {
                    Map<String, Object> ob = new LinkedHashMap<>();
                    ob.put("test_name", display);
                    ob.put("loinc_code", loinc);
                    ob.put("value", Math.round(((Number) vq.get("value")).doubleValue() * 100.0) / 100.0);
                    ob.put("unit", String.valueOf(vq.getOrDefault("unit", "")));
                    latestObsByLoinc.put(loinc, ob);
                } else if (res.get("component") instanceof List) {
                    // Handle Synthea Blood Pressure panels (Systolic 8480-6 & Diastolic 8462-4)
                    for (Object compObj : (List<?>) res.get("component")) {
                        if (!(compObj instanceof Map)) continue;
                        Map<String, Object> comp = (Map<String, Object>) compObj;
                        Map<String, Object> cCode = (Map<String, Object>) comp.get("code");
                        Map<String, Object> cVq = (Map<String, Object>) comp.get("valueQuantity");
                        if (cCode == null || cVq == null || !(cVq.get("value") instanceof Number)) continue;
                        List<Map<String, Object>> cc = (List<Map<String, Object>>) cCode.get("coding");
                        if (cc == null || cc.isEmpty()) continue;
                        String cl = String.valueOf(cc.get(0).getOrDefault("code", ""));
                        String cd = String.valueOf(cc.get(0).getOrDefault("display", ""));
                        Map<String, Object> ob = new LinkedHashMap<>();
                        ob.put("test_name", cd);
                        ob.put("loinc_code", cl);
                        ob.put("value", Math.round(((Number) cVq.get("value")).doubleValue() * 100.0) / 100.0);
                        ob.put("unit", String.valueOf(cVq.getOrDefault("unit", "")));
                        latestObsByLoinc.put(cl, ob);
                    }
                }
            } else if ("MedicationRequest".equals(rtype)) {
                Map<String, Object> medConcept = (Map<String, Object>) res.get("medicationCodeableConcept");
                if (medConcept != null) {
                    String medName = medConcept.get("text") != null ? String.valueOf(medConcept.get("text")).trim() : "";
                    if (medName.isEmpty() && medConcept.get("coding") instanceof List) {
                        List<Map<String, Object>> mc = (List<Map<String, Object>>) medConcept.get("coding");
                        if (!mc.isEmpty()) medName = String.valueOf(mc.get(0).getOrDefault("display", "")).trim();
                    }
                    if (!medName.isEmpty()) uniqueMeds.add(trunc(medName, 100));
                }
            } else if ("Claim".equals(rtype)) {
                Map<String, Object> tot = (Map<String, Object>) res.get("total");
                if (tot != null && tot.get("value") instanceof Number) {
                    double v = ((Number) tot.get("value")).doubleValue();
                    if (v > 0) latestClaimTotal += v;
                }
            }
        }

        List<Map<String, Object>> diagnoses = new ArrayList<>(clinicalConditions);
        if (diagnoses.isEmpty()) diagnoses.addAll(fallbackConditions);
        if (diagnoses.size() > 8) diagnoses = new ArrayList<>(diagnoses.subList(0, 8));

        // Prioritize clinically meaningful LOINC observations first (up to 8)
        List<Map<String, Object>> observations = new ArrayList<>();
        for (String prioLoinc : PRIORITY_LOINC_CODES) {
            if (latestObsByLoinc.containsKey(prioLoinc)) {
                observations.add(latestObsByLoinc.get(prioLoinc));
                if (observations.size() >= 8) break;
            }
        }
        if (observations.size() < 6) {
            for (Map.Entry<String, Map<String, Object>> e : latestObsByLoinc.entrySet()) {
                if (!PRIORITY_LOINC_CODES.contains(e.getKey())) {
                    observations.add(e.getValue());
                    if (observations.size() >= 6) break;
                }
            }
        }

        List<String> meds = new ArrayList<>(uniqueMeds);
        if (meds.size() > 8) meds = new ArrayList<>(meds.subList(0, 8));

        // KVKK Masking on real MITRE Synthea Patient Identity
        String maskedFirst = maskName(givenRaw);
        String maskedLast = maskName(familyRaw);
        String digitsOnly = idSeed.replaceAll("\\D", "");
        if (digitsOnly.length() < 9) digitsOnly = String.format("%011d", Math.abs(filePath.getFileName().toString().hashCode()));
        String maskedTckn = digitsOnly.substring(0, 3) + "******" + digitsOnly.substring(digitsOnly.length() - 2);
        double roundedCost = Math.round(latestClaimTotal * 100.0) / 100.0;

        // Compute Proactive Clinical Alerts from real Synthea readings
        List<String> proactiveAlerts = new ArrayList<>();
        for (Map<String, Object> ob : observations) {
            String loinc = String.valueOf(ob.getOrDefault("loinc_code", ""));
            double val = ((Number) ob.get("value")).doubleValue();
            if ("4548-4".equals(loinc) && val >= 6.5) {
                proactiveAlerts.add(String.format("Yüksek HbA1c (%%%.2f): Diyabetik glisemik kontrol uyarısı.", val));
            } else if (("2339-0".equals(loinc) || "2345-7".equals(loinc)) && val >= 200.0) {
                proactiveAlerts.add(String.format("Hiperglisemi (%.1f mg/dL): Kan şekeri referans aralığı üzerinde.", val));
            } else if ("8480-6".equals(loinc) && val >= 140.0) {
                proactiveAlerts.add(String.format("Yüksek Sistolik Kan Basıncı (%.0f mmHg): Hipertansiyon takibi önerilir.", val));
            } else if ("39156-5".equals(loinc) && val >= 30.0) {
                proactiveAlerts.add(String.format("Yüksek VKİ / BMI (%.1f kg/m2): Metabolik risk faktörü.", val));
            } else if (("2160-0".equals(loinc) || "38483-4".equals(loinc)) && val >= 1.5) {
                proactiveAlerts.add(String.format("Yüksek Kreatinin (%.2f mg/dL): Renal fonksiyon değerlendirmesi önerilir.", val));
            }
        }

        Map<String, Object> patRec = new LinkedHashMap<>();
        patRec.put("tckn", maskedTckn);
        patRec.put("first_name", maskedFirst);
        patRec.put("last_name", maskedLast);
        patRec.put("gender", gender);
        patRec.put("age", age);
        patRec.put("city", city);

        Map<String, Object> admRec = new LinkedHashMap<>();
        admRec.put("discharge_status", dischargeStatus);
        admRec.put("total_cost", roundedCost);

        Map<String, Object> dbRecords = new LinkedHashMap<>();
        dbRecords.put("patients", patRec);
        dbRecords.put("admissions", admRec);
        dbRecords.put("diagnoses_icd", diagnoses);

        Map<String, Object> extracted = new LinkedHashMap<>();
        extracted.put("diagnoses", diagnoses);
        extracted.put("observations", observations);
        extracted.put("medications", meds);
        extracted.put("kvkk_masked_fields", Arrays.asList("tckn", "first_name", "last_name"));

        // Build KVKK-safe HL7 FHIR R4 Bundle from real Synthea resources
        List<Map<String, Object>> entries = new ArrayList<>();
        Map<String, Object> fPat = new LinkedHashMap<>();
        fPat.put("resourceType", "Patient");
        fPat.put("identifier", Collections.singletonList(Collections.singletonMap("value", maskedTckn)));
        Map<String, Object> fName = new LinkedHashMap<>();
        fName.put("family", maskedLast);
        fName.put("given", Collections.singletonList(maskedFirst));
        fPat.put("name", Collections.singletonList(fName));
        fPat.put("address", Collections.singletonList(Collections.singletonMap("city", city)));
        entries.add(Collections.singletonMap("resource", fPat));

        for (Map<String, Object> d : diagnoses) {
            Map<String, Object> fCond = new LinkedHashMap<>();
            fCond.put("resourceType", "Condition");
            List<Map<String, Object>> codings = new ArrayList<>();
            Map<String, Object> c1 = new LinkedHashMap<>();
            c1.put("system", "http://snomed.info/sct");
            c1.put("code", d.get("snomed_code"));
            c1.put("display", d.get("term_tr"));
            Map<String, Object> c2 = new LinkedHashMap<>();
            c2.put("system", "http://hl7.org/fhir/sid/icd-10");
            c2.put("code", d.get("icd10_code"));
            c2.put("display", d.get("term_tr"));
            codings.add(c1);
            codings.add(c2);
            fCond.put("code", Collections.singletonMap("coding", codings));
            entries.add(Collections.singletonMap("resource", fCond));
        }

        for (Map<String, Object> ob : observations) {
            Map<String, Object> fObs = new LinkedHashMap<>();
            fObs.put("resourceType", "Observation");
            fObs.put("status", "final");
            Map<String, Object> obsCode = new LinkedHashMap<>();
            obsCode.put("system", "http://loinc.org");
            obsCode.put("code", ob.get("loinc_code"));
            obsCode.put("display", ob.get("test_name"));
            fObs.put("code", Collections.singletonMap("coding", Collections.singletonList(obsCode)));
            Map<String, Object> vq = new LinkedHashMap<>();
            vq.put("value", ob.get("value"));
            vq.put("unit", ob.get("unit"));
            fObs.put("valueQuantity", vq);
            entries.add(Collections.singletonMap("resource", fObs));
        }

        for (String med : meds) {
            Map<String, Object> fMed = new LinkedHashMap<>();
            fMed.put("resourceType", "MedicationRequest");
            fMed.put("status", "active");
            fMed.put("medicationCodeableConcept", Collections.singletonMap("text", med));
            entries.add(Collections.singletonMap("resource", fMed));
        }

        Map<String, Object> bundle = new LinkedHashMap<>();
        bundle.put("resourceType", "Bundle");
        bundle.put("type", "transaction");
        bundle.put("entry", entries);

        Map<String, Object> syntheaMeta = new LinkedHashMap<>();
        syntheaMeta.put("source_portal", SYNTHEA_DOWNLOADS_PAGE);
        syntheaMeta.put("source_repo", SYNTHEA_GITHUB_REPO);
        syntheaMeta.put("source_zip_url", SYNTHEA_ZIP_URLS[0]);
        syntheaMeta.put("source_file", filePath.getFileName().toString());
        syntheaMeta.put("synthea_version", syntheaVersion);
        syntheaMeta.put("total_raw_resources", rawEntries.size());
        syntheaMeta.put("total_available_patients", totalAvailableFiles);

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("summary_tr", String.format(
                "Resmi MITRE Synthea FHIR R4 hasta dosyası ayrıştırıldı (%s): %d klinik tanı, %d LOINC ölçümü, %d RxNorm ilacı (Toplam %d ham FHIR kaynağı, KVKK maskeli).",
                formatSyntheaFileLabel(filePath.getFileName().toString()),
                diagnoses.size(), observations.size(), meds.size(), rawEntries.size()
        ));
        out.put("synthea_meta", syntheaMeta);
        out.put("proactive_alerts", proactiveAlerts);
        out.put("extracted_entities", extracted);
        out.put("db_records", dbRecords);
        out.put("fhir_bundle", bundle);
        return out;
    }

    private String cleanSyntheaNumberSuffix(String s) {
        return s == null ? "" : s.replaceAll("\\d+$", "").trim();
    }

    private String maskName(String s) {
        if (s == null || s.trim().isEmpty()) return "An***";
        String clean = s.trim();
        return clean.length() <= 2 ? clean + "***" : clean.substring(0, 2) + "***";
    }

    private String formatSyntheaFileLabel(String filename) {
        String base = filename.replace(".json", "");
        String[] parts = base.split("_");
        if (parts.length >= 2) {
            String fn = maskName(cleanSyntheaNumberSuffix(parts[0]));
            String ln = maskName(cleanSyntheaNumberSuffix(parts[parts.length - 2]));
            String shortId = parts[parts.length - 1];
            if (shortId.length() > 8) shortId = shortId.substring(0, 8);
            return fn + " " + ln + " (" + shortId + ")";
        }
        return base;
    }

    private String deriveShortIcdFallback(String snomedCode) {
        String digits = snomedCode.replaceAll("\\D", "");
        if (digits.length() > 7) digits = digits.substring(digits.length() - 7);
        return "S" + (digits.isEmpty() ? "000" : digits);
    }

    private String inferCategoryFromText(String lower) {
        if (lower.contains("diabet") || lower.contains("thyroid") || lower.contains("obes") || lower.contains("hyperglyc")) return "Endokrinoloji";
        if (lower.contains("heart") || lower.contains("hypertens") || lower.contains("coronary") || lower.contains("myocard") || lower.contains("atrial")) return "Kardiyoloji";
        if (lower.contains("pneumon") || lower.contains("asthma") || lower.contains("bronch") || lower.contains("pulmonary")) return "Göğüs Hastalıkları";
        if (lower.contains("renal") || lower.contains("kidney") || lower.contains("nephro")) return "Nefroloji";
        if (lower.contains("stroke") || lower.contains("migraine") || lower.contains("seizure") || lower.contains("neuro")) return "Nöroloji";
        if (lower.contains("arthrit") || lower.contains("fracture") || lower.contains("sprain") || lower.contains("osteo")) return "Ortopedi";
        if (lower.contains("depress") || lower.contains("anxiety")) return "Psikiyatri";
        if (lower.contains("sinus") || lower.contains("pharyng") || lower.contains("otitis") || lower.contains("tonsil")) return "Kulak Burun Boğaz";
        if (lower.contains("covid") || lower.contains("viral") || lower.contains("infect") || lower.contains("sepsis")) return "Enfeksiyon";
        return "Dahiliye";
    }

    private String trunc(String s, int maxLen) {
        if (s == null) return "";
        return s.length() <= maxLen ? s : s.substring(0, maxLen);
    }

    private int queryNextId(Connection conn, String sql) throws SQLException {
        try (Statement st = conn.createStatement(); ResultSet rs = st.executeQuery(sql)) {
            return rs.next() ? rs.getInt(1) : 1;
        }
    }
}
