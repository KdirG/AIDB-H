package com.example.controller;

import org.junit.Test;
import org.springframework.http.ResponseEntity;

import java.util.*;

import static org.junit.Assert.*;

public class ClinicalControllerEpicrisisTest {

    @Test
    @SuppressWarnings("unchecked")
    public void testAcuteAppendicitisEpicrisisFullExtractionAndDischargeAwareAlerts() {
        String appendicitisEpicrisis = String.join("\n",
                "ÖRNEK ÜNİVERSİTESİ ARAŞTIRMA VE UYGULAMA HASTANESİ",
                "Genel Cerrahi Kliniği – Epikriz (Taburcu Özeti) Raporu",
                "HASTA BİLGİLERİ",
                "Adı Soyadı Zeynep AKTAŞ T.C. Kimlik No 987*****321",
                "Doğum Tarihi 22.07.1999 (27 yaş) Cinsiyet Kadın",
                "Yatış Tarihi 11.12.2026 Taburcu Tarihi 13.12.2026",
                "TANILAR VE İŞLEM",
                "Ana Tanı: Akut apandisit (K35.8)",
                "Yan Tanı: Demir eksikliği anemisi (D50.9)",
                "Uygulanan İşlem: Laparoskopik apendektomi (12.12.2026, genel anestezi)",
                "LABORATUVAR VE GÖRÜNTÜLEME",
                "Tetkik Yatışta Taburculukta Referans",
                "Lökosit (WBC) 14.200 /µL 8.100 /µL 4.000–10.000",
                "Nötrofil oranı %84 %66 %40–75",
                "CRP 62 mg/L 18 mg/L 0–5",
                "Hemoglobin 10,8 g/dL 10,6 g/dL 12,0–15,5",
                "Ferritin 9 ng/mL – 15–150",
                "Tam idrar tetkiki Normal – –",
                "Batın BT (kontrastlı): Apendiks duvarında kalınlaşma ve çevresinde inflamasyon; apse veya perforasyon bulgusu yok.",
                "HASTANE SEYRİ VE TEDAVİ",
                "Hasta acil serviste değerlendirilip akut apandisit ön tanısıyla servise yatırılmış, oral alımı kesilerek intravenöz sıvı, analjezi ve antibiyotik (sefazolin 1 g 3x1 IV + metronidazol 500 mg 3x1 IV) başlanmıştır.",
                "12.12.2026 tarihinde genel anestezi altında laparoskopik apendektomi uygulanmıştır.",
                "Genel durumu iyi olan hasta 13.12.2026 tarihinde taburcu edilmiştir.",
                "TABURCULUKTA ÖNERİLEN İLAÇLAR",
                "İlaç Doz Kullanım Süre",
                "Parasetamol 500 mg 1 tb, gerekirse Ağrıda, günde en fazla 4 kez 5 gün",
                "Ibuprofen 400 mg 1 tb 2x1 Tok karnına, ağrı sürerse 3 gün",
                "Demir (ferröz sülfat) 80 mg 1 tb 1x1 Aç karnına, C vitamini ile 3 ay",
                "TAKİP VE ÖNERİLER",
                "• 6–8 hafta sonra Dahiliye/Hematoloji polikliniğinde hemoglobin ve ferritin kontrolü önerilir."
        );

        ClinicalController controller = new ClinicalController();
        ResponseEntity<Map<String, Object>> res = controller.ingestClinicalNote(
                Collections.singletonMap("noteText", appendicitisEpicrisis)
        );
        assertEquals(200, res.getStatusCodeValue());
        Map<String, Object> body = res.getBody();
        assertNotNull(body);

        Map<String, Object> extracted = (Map<String, Object>) body.get("extracted_entities");
        List<Map<String, Object>> diagnoses = (List<Map<String, Object>>) extracted.get("diagnoses");
        List<Map<String, Object>> procedures = (List<Map<String, Object>>) extracted.get("procedures");
        List<Map<String, Object>> observations = (List<Map<String, Object>>) extracted.get("observations");
        List<String> meds = (List<String>) extracted.get("medications");
        List<String> alerts = (List<String>) body.get("proactive_alerts");

        // 1. Diagnoses: Primary K35.8 + Secondary D50.9 (exact, ordered, no hallucinations)
        assertEquals("Expected exactly 2 diagnoses (K35.8 & D50.9), got: " + diagnoses, 2, diagnoses.size());
        assertEquals("K35.8", diagnoses.get(0).get("icd10_code"));
        assertEquals("74400008", diagnoses.get(0).get("snomed_code"));
        assertEquals("Ana Tanı", diagnoses.get(0).get("role"));
        assertEquals("D50.9", diagnoses.get(1).get("icd10_code"));
        assertEquals("87522002", diagnoses.get(1).get("snomed_code"));

        // 2. Procedure: Laparoskopik apendektomi
        assertEquals(1, procedures.size());
        assertEquals("Laparoskopik apendektomi", procedures.get(0).get("name"));
        assertEquals("6025007", procedures.get(0).get("snomed_code"));

        // 3. Labs: WBC (14200 & 8100), Nötrofil (84 & 66), CRP (62 & 18), Hgb (10.8 & 10.6), Ferritin (9 only!)
        Map<String, Double> obsMap = new LinkedHashMap<>();
        for (Map<String, Object> o : observations) {
            obsMap.put(String.valueOf(o.get("test_name")), ((Number) o.get("value")).doubleValue());
        }
        assertEquals(14200.0, obsMap.get("Lökosit (WBC)"), 0.01);
        assertEquals(8100.0, obsMap.get("Lökosit (WBC) (Taburculuk)"), 0.01);
        assertEquals(84.0, obsMap.get("Nötrofil oranı"), 0.01);
        assertEquals(66.0, obsMap.get("Nötrofil oranı (Taburculuk)"), 0.01);
        assertEquals(62.0, obsMap.get("CRP"), 0.01);
        assertEquals(18.0, obsMap.get("CRP (Taburculuk)"), 0.01);
        assertEquals(10.8, obsMap.get("Hemoglobin"), 0.01);
        assertEquals(10.6, obsMap.get("Hemoglobin (Taburculuk)"), 0.01);
        assertEquals(9.0, obsMap.get("Ferritin"), 0.01);
        assertFalse("Ferritin has no discharge value; must NOT grab ref range 15", obsMap.containsKey("Ferritin (Taburculuk)"));

        // 4. Medications: all 3 discharge meds + inpatient IV antibiotics
        String allMeds = String.join(" | ", meds).toLowerCase(Locale.ROOT);
        assertTrue("Missing Parasetamol: " + allMeds, allMeds.contains("parasetamol 500 mg"));
        assertTrue("Missing Ibuprofen: " + allMeds, allMeds.contains("ibuprofen 400 mg"));
        assertTrue("Missing Ferröz sülfat: " + allMeds, allMeds.contains("ferröz sülfat") && allMeds.contains("80 mg"));
        assertTrue("Missing inpatient Sefazolin: " + allMeds, allMeds.contains("sefazolin"));
        assertTrue("Missing inpatient Metronidazol: " + allMeds, allMeds.contains("metronidazol"));

        // 5. Discharge-Aware Proactive Alerts: NO stale WBC leukocytosis, NO hallucinated antibiogram!
        String allAlerts = String.join(" || ", alerts).toLowerCase(Locale.forLanguageTag("tr-TR"));
        assertFalse("Must NOT alert leukocytosis when discharge WBC normalized to 8100: " + allAlerts, allAlerts.contains("lökositoz"));
        assertFalse("Must NOT hallucinate antibiogram: " + allAlerts, allAlerts.contains("antibiyogram"));
        assertTrue("Should note CRP downward trend (62 -> 18): " + allAlerts, allAlerts.contains("gerileme") && allAlerts.contains("18"));
        assertTrue("Should alert persistent low Hemoglobin (10.6): " + allAlerts,
                allAlerts.contains("hemoglobin") && (allAlerts.contains("10.6") || allAlerts.contains("10,6")));
        assertTrue("Should alert low Ferritin (9.0): " + allAlerts, allAlerts.contains("ferritin") && allAlerts.contains("9"));
    }
}
