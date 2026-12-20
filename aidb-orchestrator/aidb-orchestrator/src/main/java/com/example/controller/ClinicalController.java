package com.example.controller;

import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.sql.*;
import java.util.*;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * AIDB-H HL7/FHIR R4 Clinical Bundle Ingestion & Preview Controller
 * Parses incoming FHIR R4 JSON Bundles (Patient, Condition, Observation, MedicationRequest)
 * and produces normalized relational records + KVKK-safe SQL preview.
 */
@RestController
@RequestMapping("/api/v1/clinical")
@CrossOrigin(origins = "*")
public class ClinicalController {

    @SuppressWarnings("unchecked")
    @PostMapping("/fhir/parse")
    public ResponseEntity<Map<String, Object>> parseFhirBundle(@RequestBody Map<String, Object> bundle) {
        List<Map<String, Object>> patients = new ArrayList<>();
        List<Map<String, Object>> diagnoses = new ArrayList<>();
        List<Map<String, Object>> observations = new ArrayList<>();
        List<Map<String, Object>> medications = new ArrayList<>();

        Object entriesObj = bundle.get("entry");
        if (entriesObj instanceof List) {
            for (Object item : (List<?>) entriesObj) {
                if (!(item instanceof Map)) continue;
                Map<String, Object> entry = (Map<String, Object>) item;
                Object resObj = entry.get("resource");
                if (!(resObj instanceof Map)) continue;
                Map<String, Object> res = (Map<String, Object>) resObj;
                String rtype = String.valueOf(res.getOrDefault("resourceType", ""));

                if ("Patient".equals(rtype)) {
                    String given = "";
                    String family = "";
                    Object namesObj = res.get("name");
                    if (namesObj instanceof List && !((List<?>) namesObj).isEmpty()) {
                        Map<String, Object> nameMap = (Map<String, Object>) ((List<?>) namesObj).get(0);
                        Object givenObj = nameMap.get("given");
                        if (givenObj instanceof List && !((List<?>) givenObj).isEmpty()) {
                            given = String.valueOf(((List<?>) givenObj).get(0));
                        }
                        family = String.valueOf(nameMap.getOrDefault("family", ""));
                    }
                    Map<String, Object> p = new LinkedHashMap<>();
                    p.put("fhir_id", String.valueOf(res.getOrDefault("id", "")));
                    p.put("first_name", given);
                    p.put("last_name", family);
                    p.put("gender", String.valueOf(res.getOrDefault("gender", "unknown")));
                    p.put("birth_date", String.valueOf(res.getOrDefault("birthDate", "")));
                    patients.add(p);
                } else if ("Condition".equals(rtype)) {
                    String icd10 = "";
                    String snomed = "";
                    String display = "";
                    Map<String, Object> codeObj = (Map<String, Object>) res.get("code");
                    if (codeObj != null && codeObj.get("coding") instanceof List) {
                        for (Object cObj : (List<?>) codeObj.get("coding")) {
                            Map<String, Object> c = (Map<String, Object>) cObj;
                            String sys = String.valueOf(c.getOrDefault("system", "")).toLowerCase();
                            if (sys.contains("icd-10") || sys.contains("icd10")) {
                                icd10 = String.valueOf(c.getOrDefault("code", ""));
                            } else if (sys.contains("snomed")) {
                                snomed = String.valueOf(c.getOrDefault("code", ""));
                            }
                            if (display.isEmpty() && c.get("display") != null) {
                                display = String.valueOf(c.get("display"));
                            }
                        }
                    }
                    Map<String, Object> d = new LinkedHashMap<>();
                    d.put("icd10_code", icd10);
                    d.put("snomed_code", snomed);
                    d.put("display", display);
                    diagnoses.add(d);
                } else if ("Observation".equals(rtype)) {
                    String loinc = "";
                    String name = "";
                    Map<String, Object> codeObj = (Map<String, Object>) res.get("code");
                    if (codeObj != null && codeObj.get("coding") instanceof List && !((List<?>) codeObj.get("coding")).isEmpty()) {
                        Map<String, Object> c = (Map<String, Object>) ((List<?>) codeObj.get("coding")).get(0);
                        loinc = String.valueOf(c.getOrDefault("code", ""));
                        name = String.valueOf(c.getOrDefault("display", ""));
                    }
                    Map<String, Object> valQty = (Map<String, Object>) res.get("valueQuantity");
                    Map<String, Object> o = new LinkedHashMap<>();
                    o.put("loinc_code", loinc);
                    o.put("test_name", name);
                    o.put("value", valQty != null ? valQty.get("value") : null);
                    o.put("unit", valQty != null ? valQty.getOrDefault("unit", "") : "");
                    observations.add(o);
                } else if ("MedicationRequest".equals(rtype)) {
                    String drug = "";
                    String code = "";
                    Map<String, Object> medObj = (Map<String, Object>) res.get("medicationCodeableConcept");
                    if (medObj != null && medObj.get("coding") instanceof List && !((List<?>) medObj.get("coding")).isEmpty()) {
                        Map<String, Object> c = (Map<String, Object>) ((List<?>) medObj.get("coding")).get(0);
                        drug = String.valueOf(c.getOrDefault("display", ""));
                        code = String.valueOf(c.getOrDefault("code", ""));
                    }
                    Map<String, Object> m = new LinkedHashMap<>();
                    m.put("drug_name", drug);
                    m.put("code", code);
                    medications.add(m);
                }
            }
        }

        Map<String, Object> response = new LinkedHashMap<>();
        response.put("status", "SUCCESS");
        response.put("patients", patients);
        response.put("diagnoses", diagnoses);
        response.put("observations", observations);
        response.put("medications", medications);
        response.put("summary", String.format(
                "%d Patient, %d Condition (ICD-10/SNOMED), %d Observation (LOINC), %d MedicationRequest",
                patients.size(), diagnoses.size(), observations.size(), medications.size()
        ));
        return ResponseEntity.ok(response);
    }

    /**
     * AIDB-H Clinical Ingestion & FHIR R4 Conversion Endpoint
     * Converts unstructured Turkish clinical notes / epikriz texts into ICD-10/SNOMED entities,
     * KVKK-masked db_records, and a valid HL7 FHIR R4 transaction Bundle.
     */
    @PostMapping("/ingest-note")
    public ResponseEntity<Map<String, Object>> ingestClinicalNote(@RequestBody Map<String, String> payload) {
        String note = payload.getOrDefault("noteText", "").trim();
        if (note.isEmpty()) {
            Map<String, Object> err = new LinkedHashMap<>();
            err.put("status", "ERROR");
            err.put("message", "Klinik not metni boş olamaz.");
            return ResponseEntity.badRequest().body(err);
        }

        Locale trLocale = Locale.forLanguageTag("tr-TR");
        String lowerNote = note.toLowerCase(trLocale);

        // 1. Expanded ICD-10 <-> SNOMED-CT & Specialty Clinical Knowledge Dictionary
        String[][] catalog = {
            {"K35", "74400008",  "Akut apandisit", "Acute appendicitis", "Genel Cerrahi", "\\b(akut\\s+apandisit|flegmonöz\\s+apandisit|perfore\\s+apandisit|apandisit|k35(?:\\.\\d+)?)\\b"},
            {"K80", "235919008", "Kolelitiazis (Safra kesesi taşı)", "Cholelithiasis", "Genel Cerrahi", "\\b(kolelitiazis|kolesistit|safra\\s+kesesi\\s+taşı|k80(?:\\.\\d+)?)\\b"},
            {"K40", "396232000", "İnguinal herni (Kasık fıtığı)", "Inguinal hernia", "Genel Cerrahi", "\\b(inguinal\\s+herni|kasık\\s+fıtığı|k40(?:\\.\\d+)?)\\b"},
            {"E11", "44054006",  "Tip 2 diabetes mellitus (Şeker hastalığı)", "Type 2 diabetes mellitus", "Endokrinoloji", "\\b(tip\\s*2\\s*d(?:iyabet|m|iabetes)|şeker hastalığı|seker hastaligi|t2dm|e11(?:\\.\\d+)?)\\b"},
            {"E10", "46635009",  "Tip 1 diabetes mellitus", "Type 1 diabetes mellitus", "Endokrinoloji", "\\b(tip\\s*1\\s*d(?:iyabet|m|iabetes)|t1dm|e10(?:\\.\\d+)?)\\b"},
            {"I10", "59621000",  "Esansiyel (primer) hipertansiyon", "Essential hypertension", "Kardiyoloji", "\\b(hipertansiyon|yüksek tansiyon|yuksek tansiyon|i10)\\b"},
            {"I21", "57054005",  "Akut miyokard enfarktüsü (Kalp krizi)", "Acute myocardial infarction", "Kardiyoloji", "\\b(kalp krizi|miyokard enfarkt\\w*|stemi|nstemi|i21(?:\\.\\d+)?)\\b"},
            {"I50", "84114007",  "Kalp yetmezliği", "Heart failure", "Kardiyoloji", "\\b(kalp yetmezliği|kalp yetmezligi|i50(?:\\.\\d+)?)\\b"},
            {"I48", "49436004",  "Atriyal fibrilasyon", "Atrial fibrillation", "Kardiyoloji", "\\b(atriyal fibrilasyon|ritim bozukluğu|aritmi|i48(?:\\.\\d+)?)\\b"},
            {"J18", "233604007", "Pnömoni (Zatürre)", "Pneumonia", "Göğüs Hastalıkları", "\\b(pnömoni|pnomoni|zatürre|zaturre|j18(?:\\.\\d+)?)\\b"},
            {"J44", "13645005",  "Kronik obstrüktif akciğer hastalığı (KOAH)", "COPD", "Göğüs Hastalıkları", "\\b(koah|copd|amfizem|j44(?:\\.\\d+)?)\\b"},
            {"J45", "195967001", "Astım", "Asthma", "Göğüs Hastalıkları", "\\b(astım|astim|j45(?:\\.\\d+)?)\\b"},
            {"N18", "709044004", "Kronik böbrek yetmezliği (KBY)", "Chronic kidney disease", "Nefroloji", "\\b(böbrek yetmezliği|bobrek yetmezligi|kby|ckd|n18(?:\\.\\d+)?)\\b"},
            {"N20", "95570007",  "Ürolitiazis (Böbrek taşı)", "Nephrolithiasis", "Üroloji", "\\b(böbrek taşı|ürolitiazis|nefrolitiazis|n20(?:\\.\\d+)?)\\b"},
            {"N39", "68566005",  "İdrar yolu enfeksiyonu (İYE)", "Urinary tract infection", "Üroloji", "\\b(idrar yolu enfeksiyonu|sistit|piyelonefrit|n39(?:\\.\\d+)?)\\b"},
            {"A41", "91302008",  "Sepsis", "Sepsis", "Yoğun Bakım", "\\b(sepsis|septik şok|a41(?:\\.\\d+)?)\\b"},
            {"D50", "87522002",  "Demir eksikliği anemisi", "Iron deficiency anemia", "Hematoloji", "\\b(demir eksikliği anemisi|kansızlık|anemi|d50(?:\\.\\d+)?)\\b"},
            {"I63", "422504002", "İskemik inme (Serebral enfarktüs)", "Cerebral infarction", "Nöroloji", "\\b(iskemik inme|serebral enfarkt\\w*|felç|i63(?:\\.\\d+)?)\\b"},
            {"E78", "55822004",  "Hiperlipidemi (Yüksek kolesterol)", "Hyperlipidemia", "Endokrinoloji", "\\b(hiperlipidemi|dislipidemi|yüksek kolesterol|e78(?:\\.\\d+)?)\\b"},
            {"K21", "235595009", "Gastroözofageal reflü hastalığı (GÖRH)", "GERD", "Gastroenteroloji", "\\b(reflü|görh|gastroözofageal reflü|k21(?:\\.\\d+)?)\\b"},
            {"K29", "4556007",   "Gastrit ve duodenit", "Gastritis", "Gastroenteroloji", "\\b(gastrit|duodenit|k29(?:\\.\\d+)?)\\b"},
            {"S72", "71620000",  "Femur kırığı", "Fracture of femur", "Ortopedi", "\\b(femur kırığı|kalça kırığı|s72(?:\\.\\d+)?)\\b"},
        };

        Map<String, String[]> prefixLookup = new HashMap<>();
        for (String[] row : catalog) {
            prefixLookup.put(row[0].toUpperCase(Locale.ROOT), row);
        }

        List<Map<String, Object>> diagnoses = new ArrayList<>();
        List<Map<String, Object>> dbDiagnoses = new ArrayList<>();
        List<Map<String, Object>> fhirEntries = new ArrayList<>();
        List<String> matchedCodes = new ArrayList<>();
        Set<String> seenPrefixes = new HashSet<>();

        // Pass 1A: Structured Diagnosis Lines (Ana Tanı / Yan Tanı / Ek Tanı / Kesin Tanı with explicit ICD-10 code)
        Pattern diagLinePat = Pattern.compile(
                "(?im)^\\s*(Ana\\s+Tanı|Birincil\\s+Tanı|Kesin\\s+Tanı|Yan\\s+Tanı|Ek\\s+Tanı(?:lar)?|Tanı(?:lar)?)\\s*:\\s*([^\\r\\n]+)$"
        );
        Pattern explicitTermCodePat = Pattern.compile("([^,;\\n()]+?)\\s*\\(([A-Z]\\d{2}(?:\\.\\d{1,2})?)\\)");
        Matcher dlm = diagLinePat.matcher(note);
        boolean foundStructuredDiagSection = false;

        while (dlm.find()) {
            String header = dlm.group(1).toLowerCase(trLocale);
            boolean isPrimary = header.contains("ana") || header.contains("birincil") || header.contains("kesin");
            String lineVal = dlm.group(2).trim();
            Matcher tcm = explicitTermCodePat.matcher(lineVal);
            while (tcm.find()) {
                foundStructuredDiagSection = true;
                String termRaw = tcm.group(1).replaceAll("^[-•:\\s]+", "").trim();
                String exactIcd = tcm.group(2).toUpperCase(Locale.ROOT).trim();
                String prefix3 = exactIcd.length() >= 3 ? exactIcd.substring(0, 3) : exactIcd;
                if (seenPrefixes.contains(prefix3)) continue;
                seenPrefixes.add(prefix3);

                String[] meta = prefixLookup.get(prefix3);
                String snomed = meta != null ? meta[1] : "—";
                String category = meta != null ? meta[4] : inferSpecialtyFromIcdChapter(exactIcd);

                Map<String, Object> d = new LinkedHashMap<>();
                d.put("term_tr", termRaw.isEmpty() && meta != null ? meta[2] : termRaw);
                d.put("icd10_code", exactIcd);
                d.put("snomed_code", snomed);
                d.put("category", category);
                d.put("role", isPrimary ? "Ana Tanı" : "Yan Tanı");
                if (isPrimary) {
                    diagnoses.add(0, d);
                    matchedCodes.add(0, exactIcd);
                } else {
                    diagnoses.add(d);
                    matchedCodes.add(exactIcd);
                }

                Map<String, Object> dbd = new LinkedHashMap<>();
                dbd.put("icd10_code", exactIcd);
                dbd.put("category", category);
                dbDiagnoses.add(dbd);
            }
        }

        // Pass 1B: Inline explicit ICD-10 mentions anywhere outside negation sentences
        String[] sentences = note.split("(?<=[.!?\\n])\\s+");
        StringBuilder positiveNarrative = new StringBuilder();
        for (String sent : sentences) {
            String ls = sent.toLowerCase(trLocale);
            boolean isNegated = ls.contains("yoktur") || ls.contains("bulgusu yok") || ls.contains("saptanmadı")
                    || ls.contains("izlenmedi") || ls.contains("ekarte") || ls.contains("negatif");
            if (!isNegated) {
                positiveNarrative.append(sent).append("\n");
            }
        }
        String positiveLower = positiveNarrative.toString().toLowerCase(trLocale);

        // Pass 2: Free-text terminology dictionary fallback (skips negated sentences & already-captured prefixes)
        for (String[] row : catalog) {
            String prefix3 = row[0].toUpperCase(Locale.ROOT);
            if (seenPrefixes.contains(prefix3)) continue;
            // If structured Ana Tanı / Yan Tanı section already exists, require strong non-generic match
            if (foundStructuredDiagSection && ("D50".equals(prefix3) || "I10".equals(prefix3))) {
                continue;
            }
            if (Pattern.compile(row[5], Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE).matcher(positiveLower).find()) {
                seenPrefixes.add(prefix3);
                matchedCodes.add(row[0]);
                Map<String, Object> d = new LinkedHashMap<>();
                d.put("term_tr", row[2]);
                d.put("icd10_code", row[0]);
                d.put("snomed_code", row[1]);
                d.put("category", row[4]);
                d.put("role", diagnoses.isEmpty() ? "Ana Tanı" : "Yan Tanı");
                diagnoses.add(d);

                Map<String, Object> dbd = new LinkedHashMap<>();
                dbd.put("icd10_code", row[0]);
                dbd.put("category", row[4]);
                dbDiagnoses.add(dbd);
            }
        }

        // 1b. Procedure Extraction (HL7 FHIR R4 Procedure — surgeries & clinical interventions)
        List<Map<String, Object>> extractedProcedures = new ArrayList<>();
        Set<String> seenProcs = new HashSet<>();
        Pattern procLinePat = Pattern.compile(
                "(?im)^\\s*(?:Uygulanan\\s+İşlem(?:ler)?|Yapılan\\s+İşlem(?:ler)?|Cerrahi\\s+İşlem|Operasyon|Ameliyat|Girişim)\\s*:\\s*([^\\r\\n]+)$"
        );
        Matcher pm = procLinePat.matcher(note);
        while (pm.find()) {
            String rawProc = pm.group(1).trim();
            if (rawProc.isEmpty()) continue;
            String procName = rawProc;
            String procDetails = "";
            Matcher parenM = Pattern.compile("^([^()]+?)\\s*\\(([^)]+)\\)\\s*$").matcher(rawProc);
            if (parenM.find()) {
                procName = parenM.group(1).trim();
                procDetails = parenM.group(2).trim();
            }
            String key = procName.toLowerCase(trLocale);
            if (seenProcs.contains(key)) continue;
            seenProcs.add(key);

            Map<String, Object> pr = new LinkedHashMap<>();
            pr.put("name", procName);
            pr.put("details", procDetails);
            pr.put("snomed_code", lookupProcedureSnomed(key));
            extractedProcedures.add(pr);
        }

        // 2. KVKK PII Extraction & Masking (supports both raw 11-digit & pre-masked TCKN, and Turkish hospital epikriz headers)
        List<String> maskedFields = new ArrayList<>();
        String maskedTckn = null;
        Matcher tcknRaw = Pattern.compile("\\b(\\d{11})\\b").matcher(note);
        Matcher tcknPreMasked = Pattern.compile("\\b(\\d{3}\\*{4,6}\\d{2,3})\\b").matcher(note);
        if (tcknRaw.find()) {
            String raw = tcknRaw.group(1);
            maskedTckn = raw.substring(0, 3) + "******" + raw.substring(9);
            maskedFields.add("tckn");
        } else if (tcknPreMasked.find()) {
            maskedTckn = tcknPreMasked.group(1);
            maskedFields.add("tckn");
        }

        String maskedFirst = null;
        String maskedLast = null;
        Matcher nameM = Pattern.compile("(?:Adı\\s+Soyadı|Ad\\s+Soyad|Ad[\\s\\-]*Soyad|hasta)\\s*:?\\s+([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ]+)\\s+([A-ZÇĞİÖŞÜ][a-zçğıöşüA-ZÇĞİÖŞÜ]+)").matcher(note);
        if (nameM.find()) {
            String f = nameM.group(1);
            String l = nameM.group(2);
            maskedFirst = f.length() > 2 ? f.substring(0, 2) + "***" : f.charAt(0) + "*";
            maskedLast = l.length() > 2 ? l.substring(0, 2) + "***" : l.charAt(0) + "*";
            maskedFields.add("first_name");
            maskedFields.add("last_name");
        }

        String gender = lowerNote.contains("erkek") ? "E" : (lowerNote.contains("kadın") || lowerNote.contains("kadin") ? "K" : null);
        Integer age = null;
        Matcher ageM = Pattern.compile("\\b(\\d{1,3})\\s*(?:yaşında|yasinda|yaş)\\b", Pattern.CASE_INSENSITIVE).matcher(note);
        if (ageM.find()) age = Integer.parseInt(ageM.group(1));

        String city = null;
        for (String c : new String[]{"Mersin", "Ankara", "İstanbul", "İzmir", "Adana", "Antalya", "Bursa", "Konya"}) {
            if (lowerNote.contains(c.toLowerCase(trLocale))) {
                city = c;
                break;
            }
        }

        String dischargeStatus = lowerNote.contains("taburcu") ? "TABURCU" : (lowerNote.contains("sevk") ? "SEVK" : (lowerNote.contains("ex") ? "EX" : null));
        Double totalCost = null;
        Matcher costM = Pattern.compile("(\\d[\\d.,]*)\\s*(?:TL|₺|TRY)\\b", Pattern.CASE_INSENSITIVE).matcher(note);
        if (costM.find()) {
            try {
                totalCost = Double.parseDouble(costM.group(1).replace(".", "").replace(",", "."));
            } catch (Exception ignored) {}
        }

        // 2b. Comprehensive Observations Extraction (Admission + Optional Discharge Trend; guards against grabbing Reference Ranges)
        List<Map<String, Object>> extractedObs = new ArrayList<>();
        Map<String, double[]> labTrendMap = new LinkedHashMap<>(); // key -> [admissionVal, dischargeVal (NaN if absent)]
        String[][] labPatterns = {
            {"HbA1c", "4548-4", "HbA1c\\s*[:=]?\\s*%?\\s*(\\d+(?:[.,]\\d+)?)%?(?:\\s+%?(\\d+(?:[.,]\\d+)?)%?(?!\\s*[–\\-]\\s*\\d))?", "%"},
            {"Açlık Kan Şekeri", "1558-6", "(?:açlık\\s*(?:kan\\s*)?şekeri|glukoz|glikoz)\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*mg/dL)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*mg/dL(?!\\s*[–\\-]))?", "mg/dL"},
            {"Lökosit (WBC)", "6690-2", "(?:Lökosit\\s*\\(WBC\\)|Lökosit|WBC)\\s*[:=]?\\s*(\\d+(?:\\.\\d{3}|[.,]\\d+)?)(?:\\s*/µL|\\s*/uL)?(?:\\s+(\\d+(?:\\.\\d{3}|[.,]\\d+)?)\\s*(?:/µL|/uL)(?!\\s*[–\\-]))?", "/µL"},
            {"Nötrofil oranı", "770-8", "(?:Nötrofil\\s*oranı|Nötrofil|NEU%?)\\s*[:=]?\\s*%?\\s*(\\d+(?:[.,]\\d+)?)%?(?:\\s+%?(\\d+(?:[.,]\\d+)?)%?(?!\\s*[–\\-]\\s*\\d))?", "%"},
            {"CRP", "1988-5", "\\bCRP\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*mg/L)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*mg/L(?!\\s*[–\\-]))?", "mg/L"},
            {"Hemoglobin", "718-7", "(?:Hemoglobin|HGB)\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*g/dL)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*g/dL(?!\\s*[–\\-]))?", "g/dL"},
            {"Ferritin", "2276-4", "Ferritin\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*ng/mL)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*ng/mL(?!\\s*[–\\-]))?", "ng/mL"},
            {"Trombosit (PLT)", "777-3", "(?:Trombosit\\s*\\(PLT\\)|Trombosit|PLT)\\s*[:=]?\\s*(\\d+(?:\\.\\d{3}|[.,]\\d+)?)(?:\\s*(?:/µL|10\\^3/µL))?(?:\\s+(\\d+(?:\\.\\d{3}|[.,]\\d+)?)\\s*(?:/µL|10\\^3/µL)(?!\\s*[–\\-]))?", "/µL"},
            {"Kreatinin", "2160-0", "Kreatinin\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*mg/dL)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*mg/dL(?!\\s*[–\\-]))?", "mg/dL"},
            {"Troponin I", "10839-9", "Troponin(?:\\s*I)?\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*ng/mL)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*ng/mL(?!\\s*[–\\-]))?", "ng/mL"},
            {"ALT", "1742-6", "\\bALT\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*U/L)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*U/L(?!\\s*[–\\-]))?", "U/L"},
            {"AST", "1920-8", "\\bAST\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*U/L)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*U/L(?!\\s*[–\\-]))?", "U/L"},
            {"Potasyum", "2823-3", "Potasyum\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*mEq/L|\\s*mmol/L)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*(?:mEq/L|mmol/L)(?!\\s*[–\\-]))?", "mEq/L"},
            {"Sodyum", "2951-2", "Sodyum\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*mEq/L|\\s*mmol/L)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*(?:mEq/L|mmol/L)(?!\\s*[–\\-]))?", "mEq/L"},
            {"Vitamin B12", "2132-9", "(?:Vitamin\\s*B12|B12)\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*pg/mL)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*pg/mL(?!\\s*[–\\-]))?", "pg/mL"},
            {"TSH", "3016-3", "\\bTSH\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s*mIU/L|\\s*uIU/mL)?(?:\\s+(\\d+(?:[.,]\\d+)?)\\s*(?:mIU/L|uIU/mL)(?!\\s*[–\\-]))?", "mIU/L"},
            {"INR", "6301-6", "\\bINR\\s*[:=]?\\s*(\\d+(?:[.,]\\d+)?)(?:\\s+(\\d+(?:[.,]\\d+)?)(?!\\s*[–\\-]\\s*\\d))?", ""},
        };
        for (String[] lp : labPatterns) {
            Matcher lm = Pattern.compile(lp[2], Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE).matcher(note);
            if (lm.find()) {
                try {
                    String numRaw = lm.group(1);
                    if (numRaw.matches("\\d+\\.\\d{3}")) numRaw = numRaw.replace(".", "");
                    double admVal = Double.parseDouble(numRaw.replace(",", "."));
                    Map<String, Object> ob = new LinkedHashMap<>();
                    ob.put("test_name", lp[0]);
                    ob.put("loinc_code", lp[1]);
                    ob.put("value", admVal);
                    ob.put("unit", lp[3]);
                    extractedObs.add(ob);

                    double dischVal = Double.NaN;
                    if (lm.groupCount() >= 2 && lm.group(2) != null) {
                        String dischRaw = lm.group(2);
                        if (dischRaw.matches("\\d+\\.\\d{3}")) dischRaw = dischRaw.replace(".", "");
                        dischVal = Double.parseDouble(dischRaw.replace(",", "."));
                        Map<String, Object> ob2 = new LinkedHashMap<>();
                        ob2.put("test_name", lp[0] + " (Taburculuk)");
                        ob2.put("loinc_code", lp[1]);
                        ob2.put("value", dischVal);
                        ob2.put("unit", lp[3]);
                        extractedObs.add(ob2);
                    }
                    labTrendMap.put(lp[0].toLowerCase(trLocale), new double[]{admVal, dischVal});
                } catch (Exception ignored) {}
            }
        }

        // 2c. Structure-Aware Medication Extraction (Pass 1: Discharge Medication Table + Pass 2: Inpatient & Free-Text Meds)
        List<String> extractedMeds = new ArrayList<>();
        Set<String> seenMedRoots = new HashSet<>();

        // Pass 1: Extract every row from structured "TABURCULUKTA ÖNERİLEN İLAÇLAR" / "ÖNERİLEN İLAÇLAR" section
        Pattern medSectionPat = Pattern.compile(
                "(?is)(?:TABURCULUKTA\\s+ÖNERİLEN\\s+İLAÇLAR|TABURCULUK\\s+REÇETESİ|ÖNERİLEN\\s+İLAÇLAR|TABURCU\\s+İLAÇLARI)\\s*\\R(.*?)(?:\\R\\s*(?:TAKİP\\s+VE\\s+ÖNERİLER|KONTROL|HAZIRLAYAN|SORUMLU|RAPOR\\s+TARİHİ|ÖRNEK\\s+BELGE)|$)"
        );
        Matcher msm = medSectionPat.matcher(note);
        if (msm.find()) {
            String block = msm.group(1);
            String[] lines = block.split("\\r?\\n");
            for (String rawLine : lines) {
                String line = rawLine.trim();
                if (line.isEmpty()) continue;
                String ll = line.toLowerCase(trLocale);
                if (ll.startsWith("ilaç") || ll.startsWith("ilac") || ll.startsWith("örnek belge")) continue;

                // Extract drug name + optional parenthetical active ingredient + numeric strength unit (mg, g, mcg, IU, mL)
                Matcher rowM = Pattern.compile(
                        "^([A-Za-zÇĞİÖŞÜçğıöşü][A-Za-zÇĞİÖŞÜçğıöşü0-9\\s/\\-()]{1,60}?\\s+\\d+(?:[.,]\\d+)?\\s*(?:mg|g|mcg|µg|IU|mL|ml|Ü))\\b",
                        Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE
                ).matcher(line);
                if (rowM.find()) {
                    String medStr = rowM.group(1).replaceAll("\\s{2,}", " ").trim();
                    String root = normalizeDrugRoot(medStr, trLocale);
                    if (!seenMedRoots.contains(root)) {
                        seenMedRoots.add(root);
                        extractedMeds.add(medStr);
                    }
                }
            }
        }

        // Pass 2: Comprehensive Free-Text & Inpatient Medication Matcher (captures IV hospital meds & unstructured voice/text notes)
        String[][] knownDrugs = {
            {"Metformin",   "(Metformin(?:\\s+\\d+\\s*mg)?)"},
            {"Ramipril",    "(Ramipril(?:\\s+\\d+\\s*mg)?)"},
            {"Amlodipin",   "(Amlodipin(?:\\s+\\d+\\s*mg)?)"},
            {"Atorvastatin","(Atorvastatin(?:\\s+\\d+\\s*mg)?)"},
            {"Amoksisilin", "(Amoksisilin(?:[/\\-][A-Za-zçğıöşü\\s]+)?(?:\\s+\\d+\\s*mg)?)"},
            {"Seftriakson", "(Seftriakson(?:\\s+\\d+\\s*g)?)"},
            {"Sefazolin",   "(Sefazolin(?:\\s+\\d+\\s*(?:g|mg))?(?:\\s+\\d+x\\d+)?(?:\\s+IV)?)"},
            {"Metronidazol","(Metronidazol(?:\\s+\\d+\\s*(?:mg|g))?(?:\\s+\\d+x\\d+)?(?:\\s+IV)?)"},
            {"Klaritromisin","(Klaritromisin(?:\\s+\\d+\\s*mg)?)"},
            {"Parasetamol", "(Parasetamol(?:\\s+\\d+\\s*mg)?)"},
            {"Ibuprofen",   "(Ibuprofen(?:\\s+\\d+\\s*mg)?|İbuprofen(?:\\s+\\d+\\s*mg)?)"},
            {"Ferröz sülfat","((?:Demir\\s*\\(\\s*ferröz\\s+sülfat\\s*\\)|Ferröz\\s+sülfat)(?:\\s+\\d+\\s*mg)?)"},
            {"Pantoprazol", "(Pantoprazol(?:\\s+\\d+\\s*mg)?)"},
            {"Omeprazol",   "(Omeprazol(?:\\s+\\d+\\s*mg)?)"},
            {"Deksketoprofen","(Deksketoprofen(?:\\s+\\d+\\s*mg)?)"},
            {"Salbutamol",  "(Salbutamol(?:\\s+\\d+\\s*mcg)?)"},
            {"Furosemid",   "(Furosemid(?:\\s+\\d+\\s*mg)?)"},
            {"Meropenem",   "(Meropenem(?:\\s+\\d+\\s*g)?)"},
            {"Siprofloksasin","(Siprofloksasin(?:\\s+\\d+\\s*mg)?)"},
            {"Enoksaparin", "(Enoksaparin(?:\\s+\\d+\\s*(?:mg|IU))?)"},
            {"Varfarin",    "(Varfarin(?:\\s+\\d+\\s*mg)?)"},
            {"İnsülin",     "(İnsülin|Insulin)"},
            {"Aspirin",     "(Aspirin(?:\\s+\\d+\\s*mg)?)"},
        };
        for (String[] kd : knownDrugs) {
            Matcher dm = Pattern.compile("\\b" + kd[1] + "\\b", Pattern.CASE_INSENSITIVE | Pattern.UNICODE_CASE).matcher(note);
            if (dm.find()) {
                String matched = dm.group(1).replaceAll("\\s{2,}", " ").trim();
                String root = normalizeDrugRoot(matched, trLocale);
                if (!seenMedRoots.contains(root)) {
                    seenMedRoots.add(root);
                    String displayMed = Character.toUpperCase(matched.charAt(0)) + matched.substring(1);
                    if (displayMed.toUpperCase(Locale.ROOT).contains(" IV")) {
                        displayMed = displayMed + " (Yatış içi)";
                    }
                    extractedMeds.add(displayMed);
                }
            }
        }

        // 3. Build HL7 FHIR R4 Bundle (Patient + Conditions + Procedures + Observations + Medications)
        Map<String, Object> patRes = new LinkedHashMap<>();
        patRes.put("resourceType", "Patient");
        if (maskedTckn != null) {
            patRes.put("identifier", Collections.singletonList(Collections.singletonMap("value", maskedTckn)));
        }
        if (maskedFirst != null || maskedLast != null) {
            Map<String, Object> nameObj = new LinkedHashMap<>();
            nameObj.put("family", maskedLast);
            nameObj.put("given", maskedFirst != null ? Collections.singletonList(maskedFirst) : Collections.emptyList());
            patRes.put("name", Collections.singletonList(nameObj));
        }
        if (city != null) {
            patRes.put("address", Collections.singletonList(Collections.singletonMap("city", city)));
        }
        fhirEntries.add(Collections.singletonMap("resource", patRes));

        for (Map<String, Object> d : diagnoses) {
            Map<String, Object> cond = new LinkedHashMap<>();
            cond.put("resourceType", "Condition");
            List<Map<String, Object>> codings = new ArrayList<>();
            Map<String, Object> c1 = new LinkedHashMap<>();
            c1.put("system", "http://hl7.org/fhir/sid/icd-10");
            c1.put("code", d.get("icd10_code"));
            c1.put("display", d.get("term_tr"));
            codings.add(c1);
            if (d.get("snomed_code") != null && !"—".equals(d.get("snomed_code"))) {
                Map<String, Object> c2 = new LinkedHashMap<>();
                c2.put("system", "http://snomed.info/sct");
                c2.put("code", d.get("snomed_code"));
                c2.put("display", d.get("term_tr"));
                codings.add(c2);
            }
            cond.put("code", Collections.singletonMap("coding", codings));
            fhirEntries.add(Collections.singletonMap("resource", cond));
        }

        for (Map<String, Object> pr : extractedProcedures) {
            Map<String, Object> procRes = new LinkedHashMap<>();
            procRes.put("resourceType", "Procedure");
            procRes.put("status", "completed");
            Map<String, Object> codeObj = new LinkedHashMap<>();
            codeObj.put("text", pr.get("name"));
            if (pr.get("snomed_code") != null && !"—".equals(pr.get("snomed_code"))) {
                Map<String, Object> sc = new LinkedHashMap<>();
                sc.put("system", "http://snomed.info/sct");
                sc.put("code", pr.get("snomed_code"));
                sc.put("display", pr.get("name"));
                codeObj.put("coding", Collections.singletonList(sc));
            }
            procRes.put("code", codeObj);
            if (pr.get("details") != null && !String.valueOf(pr.get("details")).isEmpty()) {
                procRes.put("note", Collections.singletonList(Collections.singletonMap("text", pr.get("details"))));
            }
            fhirEntries.add(Collections.singletonMap("resource", procRes));
        }

        for (Map<String, Object> ob : extractedObs) {
            Map<String, Object> obsRes = new LinkedHashMap<>();
            obsRes.put("resourceType", "Observation");
            obsRes.put("status", "final");
            Map<String, Object> coding = new LinkedHashMap<>();
            coding.put("system", "http://loinc.org");
            coding.put("code", ob.get("loinc_code"));
            coding.put("display", ob.get("test_name"));
            obsRes.put("code", Collections.singletonMap("coding", Collections.singletonList(coding)));
            Map<String, Object> vq = new LinkedHashMap<>();
            vq.put("value", ob.get("value"));
            vq.put("unit", ob.get("unit"));
            obsRes.put("valueQuantity", vq);
            fhirEntries.add(Collections.singletonMap("resource", obsRes));
        }

        for (String med : extractedMeds) {
            Map<String, Object> medRes = new LinkedHashMap<>();
            medRes.put("resourceType", "MedicationRequest");
            medRes.put("status", "active");
            medRes.put("intent", "order");
            medRes.put("medicationCodeableConcept", Collections.singletonMap("text", med));
            fhirEntries.add(Collections.singletonMap("resource", medRes));
        }

        Map<String, Object> fhirBundle = new LinkedHashMap<>();
        fhirBundle.put("resourceType", "Bundle");
        fhirBundle.put("type", "transaction");
        fhirBundle.put("entry", fhirEntries);

        Map<String, Object> patientRecord = new LinkedHashMap<>();
        patientRecord.put("tckn", maskedTckn);
        patientRecord.put("first_name", maskedFirst);
        patientRecord.put("last_name", maskedLast);
        patientRecord.put("gender", gender);
        patientRecord.put("age", age);
        patientRecord.put("city", city);

        Map<String, Object> admRecord = new LinkedHashMap<>();
        admRecord.put("discharge_status", dischargeStatus);
        admRecord.put("total_cost", totalCost);

        Map<String, Object> dbRecords = new LinkedHashMap<>();
        dbRecords.put("patients", patientRecord);
        dbRecords.put("diagnoses_icd", dbDiagnoses);
        dbRecords.put("admissions", admRecord);

        Map<String, Object> extracted = new LinkedHashMap<>();
        extracted.put("diagnoses", diagnoses);
        extracted.put("procedures", extractedProcedures);
        extracted.put("observations", extractedObs);
        extracted.put("medications", extractedMeds);
        extracted.put("kvkk_masked_fields", maskedFields);

        // 4. Discharge-First & Trend-Aware Proactive Clinical Alerts (evaluates LATEST value; no stale admission alarms)
        List<String> proactiveAlerts = new ArrayList<>();

        double[] wbc = labTrendMap.get("lökosit (wbc)");
        if (wbc != null) {
            double latestWbc = Double.isNaN(wbc[1]) ? wbc[0] : wbc[1];
            if (latestWbc >= 12000.0) {
                proactiveAlerts.add(String.format("Güncel Lökositoz (%.0f /µL): Devam eden lökosit yüksekliği nedeniyle enfeksiyon/inflamasyon açısından klinik değerlendirme önerilir.", latestWbc));
            }
        }

        double[] crp = labTrendMap.get("crp");
        if (crp != null) {
            boolean hasDischCrp = !Double.isNaN(crp[1]);
            double latestCrp = hasDischCrp ? crp[1] : crp[0];
            if (latestCrp >= 50.0) {
                proactiveAlerts.add(String.format("Belirgin CRP Yüksekliği (%.0f mg/L): Güncel inflamasyon/enfeksiyon değeri yüksek, yakın izlem önerilir.", latestCrp));
            } else if (hasDischCrp && crp[0] >= 50.0 && latestCrp > 5.0) {
                proactiveAlerts.add(String.format("CRP Gerileme Trendi (%.0f → %.0f mg/L): Tedaviye yanıtla belirgin düşüş göstermiş ancak referans üstünde (0–5 mg/L); poliklinik kontrolü önerilir.", crp[0], latestCrp));
            }
        }

        double[] hgb = labTrendMap.get("hemoglobin");
        if (hgb != null) {
            double latestHgb = Double.isNaN(hgb[1]) ? hgb[0] : hgb[1];
            double minRef = "K".equals(gender) ? 12.0 : 13.0;
            if (latestHgb < minRef) {
                proactiveAlerts.add(String.format("Düşük Hemoglobin / Anemi (%.1f g/dL): Taburculukta anemi devam ediyor; tedavi yanıtı için kontrol hemogram önerilir.", latestHgb));
            }
        }

        double[] ferritin = labTrendMap.get("ferritin");
        if (ferritin != null) {
            double latestFer = Double.isNaN(ferritin[1]) ? ferritin[0] : ferritin[1];
            if (latestFer < 15.0) {
                proactiveAlerts.add(String.format("Düşük Ferritin (%.1f ng/mL): Demir depoları düşük (Demir eksikliği anemisi ile uyumlu); demir replasmanı sonrası kontrol ferritin önerilir.", latestFer));
            }
        }

        double[] hba1c = labTrendMap.get("hba1c");
        if (hba1c != null) {
            double latestA1c = Double.isNaN(hba1c[1]) ? hba1c[0] : hba1c[1];
            if (latestA1c >= 8.0) {
                proactiveAlerts.add(String.format("Yüksek HbA1c (%%%.1f): Diyabet regülasyonu bozuk, Endokrinoloji kontrolü önerilir.", latestA1c));
            }
        }

        double[] glu = labTrendMap.get("açlık kan şekeri");
        if (glu != null) {
            double latestGlu = Double.isNaN(glu[1]) ? glu[0] : glu[1];
            if (latestGlu >= 200.0) {
                proactiveAlerts.add(String.format("Güncel Hiperglisemi (%.0f mg/dL): Yakın kan şekeri takibi gereklidir.", latestGlu));
            }
        }

        double[] crea = labTrendMap.get("kreatinin");
        if (crea != null) {
            double latestCrea = Double.isNaN(crea[1]) ? crea[0] : crea[1];
            if (latestCrea >= 1.5) {
                proactiveAlerts.add(String.format("Yüksek Kreatinin (%.2f mg/dL): Renal fonksiyon değerlendirmesi ve ilaç doz ayarı önerilir.", latestCrea));
            }
        }

        String medsJoined = String.join(" ", extractedMeds).toLowerCase(Locale.ROOT).replace('ı', 'i');
        if (medsJoined.contains("klaritromisin") && medsJoined.contains("atorvastatin")) {
            proactiveAlerts.add("İlaç Etkileşim Uyarısı (YÜKSEK): Klaritromisin + Atorvastatin birlikte kullanımı rabdomiyoliz riskini artırır.");
        }
        if (medsJoined.contains("varfarin") && (medsJoined.contains("aspirin") || medsJoined.contains("ibuprofen") || medsJoined.contains("deksketoprofen"))) {
            proactiveAlerts.add("İlaç Etkileşim Uyarısı (YÜKSEK): Varfarin ile Aspirin/NSAID birlikte kullanımı kanama riskini belirgin artırır.");
        }
        if (crea != null && (Double.isNaN(crea[1]) ? crea[0] : crea[1]) >= 1.5 && (medsJoined.contains("ibuprofen") || medsJoined.contains("deksketoprofen"))) {
            proactiveAlerts.add("Renal İlaç Uyarısı: Yüksek kreatinin değerinde NSAID (Ibuprofen/Deksketoprofen) kullanımı böbrek fonksiyonunu bozabilir.");
        }

        Map<String, Object> result = new LinkedHashMap<>();
        result.put("summary_tr", String.format(
                "1 hasta kaydı, %d tanı (%s)%s, %d tahlil ve %d ilaç KVKK kurallarına göre maskelenerek HL7 FHIR R4 standardında ayrıştırıldı.",
                diagnoses.size(),
                matchedCodes.isEmpty() ? "—" : String.join(", ", matchedCodes),
                extractedProcedures.isEmpty() ? "" : String.format(", %d cerrahi/klinik işlem", extractedProcedures.size()),
                extractedObs.size(),
                extractedMeds.size()
        ));
        result.put("proactive_alerts", proactiveAlerts);
        result.put("extracted_entities", extracted);
        result.put("db_records", dbRecords);
        result.put("fhir_bundle", fhirBundle);

        return ResponseEntity.ok(result);
    }

    private String normalizeDrugRoot(String medText, Locale trLocale) {
        String low = medText.toLowerCase(trLocale).replace('ı', 'i').replace('İ', 'i');
        if (low.contains("ferröz") || low.contains("ferroz") || low.contains("demir")) return "ferroz_sulfat";
        if (low.contains("amoksisilin")) return "amoksisilin";
        String firstWord = low.split("[\\s(/]+")[0].trim();
        return firstWord.isEmpty() ? low : firstWord;
    }

    private String lookupProcedureSnomed(String lowerProc) {
        if (lowerProc.contains("laparoskopik") && lowerProc.contains("apendektomi")) return "6025007";
        if (lowerProc.contains("apendektomi")) return "80146002";
        if (lowerProc.contains("laparoskopik") && lowerProc.contains("kolesistektomi")) return "45595009";
        if (lowerProc.contains("kolesistektomi")) return "38102005";
        if (lowerProc.contains("anjiyografi")) return "33367005";
        if (lowerProc.contains("endoskopi")) return "423827005";
        if (lowerProc.contains("kolonoskopi")) return "73761001";
        if (lowerProc.contains("sezaryen")) return "11466000";
        return "—";
    }

    private String inferSpecialtyFromIcdChapter(String icd) {
        if (icd == null || icd.isEmpty()) return "Dahiliye";
        char ch = Character.toUpperCase(icd.charAt(0));
        switch (ch) {
            case 'A': case 'B': return "Enfeksiyon";
            case 'C': return "Onkoloji";
            case 'D': return "Hematoloji";
            case 'E': return "Endokrinoloji";
            case 'F': return "Psikiyatri";
            case 'G': return "Nöroloji";
            case 'H': return "Göz / KBB";
            case 'I': return "Kardiyoloji";
            case 'J': return "Göğüs Hastalıkları";
            case 'K': return "Genel Cerrahi / Gastroenteroloji";
            case 'L': return "Dermatoloji";
            case 'M': return "Ortopedi / Romatoloji";
            case 'N': return "Üroloji / Nefroloji";
            case 'O': return "Kadın Doğum";
            case 'S': case 'T': return "Acil / Ortopedi";
            default: return "Dahiliye";
        }
    }

    /**
     * AIDB-H Live Schema Explorer Endpoint
     * Returns live PostgreSQL connection status and authorized hospital schemas/tables/columns
     * filtered by active hospitalRole & targetDb.
     */
    @GetMapping("/schema-explorer")
    public ResponseEntity<Map<String, Object>> getSchemaExplorer(
            @RequestParam(defaultValue = "doctor") String role,
            @RequestParam(defaultValue = "auto") String targetDb
    ) {
        Map<String, List<String>> roleSchemas = new HashMap<>();
        roleSchemas.put("doctor", Arrays.asList("hbys", "lis", "radiology"));
        roleSchemas.put("researcher", Arrays.asList("cdw", "lis", "hbys"));
        roleSchemas.put("lab_specialist", Arrays.asList("lis", "hbys"));
        roleSchemas.put("pharmacist", Arrays.asList("pharmacy", "lis"));
        roleSchemas.put("executive", Arrays.asList("finance", "cdw"));
        roleSchemas.put("admin", Arrays.asList("hbys", "lis", "pharmacy", "radiology", "finance", "cdw"));

        String normRole = role == null ? "doctor" : role.trim().toLowerCase();
        List<String> allowed = roleSchemas.getOrDefault(normRole, roleSchemas.get("doctor"));
        List<String> targetSchemas;
        String normTarget = targetDb == null ? "auto" : targetDb.trim().toLowerCase();
        if ("auto".equals(normTarget) || normTarget.isEmpty()) {
            targetSchemas = allowed;
        } else if (allowed.contains(normTarget)) {
            targetSchemas = Collections.singletonList(normTarget);
        } else {
            targetSchemas = Collections.emptyList();
        }

        String dbUrl = System.getenv().getOrDefault("AIDB_CLINICAL_DB_URL", "jdbc:postgresql://localhost:5433/aidb_clinical");
        String dbUser = System.getenv().getOrDefault("AIDB_CLINICAL_DB_USER", "postgres");
        String dbPass = System.getenv().getOrDefault("AIDB_CLINICAL_DB_PASSWORD", "aidb1234");

        Map<String, Object> out = new LinkedHashMap<>();
        out.put("role", normRole);
        out.put("targetDb", normTarget);
        out.put("allowedSchemas", allowed);

        List<Map<String, Object>> schemasList = new ArrayList<>();
        try (Connection conn = DriverManager.getConnection(dbUrl, dbUser, dbPass)) {
            out.put("connected", true);
            out.put("engine", "PostgreSQL");

            for (String sch : targetSchemas) {
                Map<String, List<String>> tableCols = new LinkedHashMap<>();
                String sql = "SELECT table_name, column_name FROM information_schema.columns " +
                             "WHERE table_schema = ? ORDER BY table_name, ordinal_position";
                try (PreparedStatement ps = conn.prepareStatement(sql)) {
                    ps.setString(1, sch);
                    try (ResultSet rs = ps.executeQuery()) {
                        while (rs.next()) {
                            String tbl = rs.getString("table_name");
                            String col = rs.getString("column_name");
                            tableCols.computeIfAbsent(tbl, k -> new ArrayList<>()).add(col);
                        }
                    }
                }
                if (!tableCols.isEmpty()) {
                    List<Map<String, Object>> tablesArr = new ArrayList<>();
                    for (Map.Entry<String, List<String>> e : tableCols.entrySet()) {
                        Map<String, Object> tObj = new LinkedHashMap<>();
                        tObj.put("tableName", e.getKey());
                        tObj.put("fullName", sch + "." + e.getKey());
                        tObj.put("columns", e.getValue());
                        tablesArr.add(tObj);
                    }
                    Map<String, Object> schObj = new LinkedHashMap<>();
                    schObj.put("schema", sch);
                    schObj.put("tables", tablesArr);
                    schemasList.add(schObj);
                }
            }
        } catch (Exception e) {
            out.put("connected", false);
            out.put("engine", "PostgreSQL");
            out.put("error", e.getMessage());
        }

        out.put("schemas", schemasList);
        return ResponseEntity.ok(out);
    }
}
