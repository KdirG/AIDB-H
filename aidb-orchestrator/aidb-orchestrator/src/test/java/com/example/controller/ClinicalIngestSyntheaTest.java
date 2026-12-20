package com.example.controller;

import org.junit.Test;
import org.springframework.http.ResponseEntity;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.util.List;
import java.util.Map;

import static org.junit.Assert.*;

public class ClinicalIngestSyntheaTest {

    @Test
    @SuppressWarnings("unchecked")
    public void testOfficialMitreSyntheaStatusParseAndPostgresSave() throws Exception {
        ClinicalIngestController controller = new ClinicalIngestController();

        ResponseEntity<Map<String, Object>> statusRes = controller.getSyntheaStatus();
        assertEquals(200, statusRes.getStatusCodeValue());
        Map<String, Object> statusBody = statusRes.getBody();
        assertNotNull(statusBody);
        assertEquals("https://synthea.mitre.org/downloads", statusBody.get("source_portal"));
        assertEquals("https://github.com/synthetichealth/synthea", statusBody.get("source_repo"));
        int count = ((Number) statusBody.get("downloaded_count")).intValue();
        assertTrue("Expected >100 real MITRE Synthea bundles, got " + count, count > 100);

        ResponseEntity<Map<String, Object>> importRes = controller.importSyntheaPatient(null);
        assertEquals(200, importRes.getStatusCodeValue());
        Map<String, Object> body = importRes.getBody();
        assertNotNull(body);

        Map<String, Object> meta = (Map<String, Object>) body.get("synthea_meta");
        assertNotNull(meta);
        assertTrue(((Number) meta.get("total_raw_resources")).intValue() > 10);
        assertTrue(String.valueOf(meta.get("source_file")).endsWith(".json"));

        Map<String, Object> extracted = (Map<String, Object>) body.get("extracted_entities");
        assertNotNull(extracted);
        List<?> obs = (List<?>) extracted.get("observations");
        assertNotNull(obs);
        assertTrue("Expected real LOINC observations", obs.size() > 0);

        Map<String, Object> dbRec = (Map<String, Object>) body.get("db_records");
        Map<String, Object> pat = (Map<String, Object>) dbRec.get("patients");
        assertTrue(String.valueOf(pat.get("tckn")).contains("******"));
        assertTrue(String.valueOf(pat.get("first_name")).endsWith("***"));

        // End-to-end save into live PostgreSQL (public + hbys + lis + pharmacy + finance + cdw)
        ResponseEntity<Map<String, Object>> saveRes = controller.saveIngestedClinicalData(body);
        assertEquals(200, saveRes.getStatusCodeValue());
        Map<String, Object> saveBody = saveRes.getBody();
        assertNotNull(saveBody);
        assertEquals("SAVED", saveBody.get("status"));
        List<String> schemas = (List<String>) saveBody.get("saved_schemas");
        assertTrue("Expected hbys, lis, pharmacy, finance, cdw saved, got: " + schemas,
                schemas.containsAll(java.util.Arrays.asList("public", "hbys", "lis", "pharmacy", "finance", "cdw")));

        int pubPatId = ((Number) saveBody.get("patient_id")).intValue();
        int pubAdmId = ((Number) saveBody.get("admission_id")).intValue();
        int hbysPatId = ((Number) saveBody.get("hbys_patient_id")).intValue();

        String dbUrl = System.getenv().getOrDefault("AIDB_CLINICAL_DB_URL", "jdbc:postgresql://localhost:5433/aidb_clinical");
        String dbUser = System.getenv().getOrDefault("AIDB_CLINICAL_DB_USER", "postgres");
        String dbPass = System.getenv().getOrDefault("AIDB_CLINICAL_DB_PASSWORD", "aidb1234");
        try (Connection conn = DriverManager.getConnection(dbUrl, dbUser, dbPass)) {
            // Verify row ACTUALLY committed in hbys.patients & lis.lab_results
            try (PreparedStatement ps = conn.prepareStatement("SELECT full_name, city FROM hbys.patients WHERE patient_id = ?")) {
                ps.setInt(1, hbysPatId);
                try (ResultSet rs = ps.executeQuery()) {
                    assertTrue("Saved Synthea patient must exist in hbys.patients!", rs.next());
                    assertTrue(rs.getString("full_name").contains("***"));
                }
            }
            try (PreparedStatement ps = conn.prepareStatement("SELECT COUNT(*) FROM lis.lab_results WHERE patient_id = ?")) {
                ps.setInt(1, hbysPatId);
                try (ResultSet rs = ps.executeQuery()) {
                    assertTrue(rs.next() && rs.getInt(1) > 0);
                }
            }

            // Clean up test rows so DB remains spotless
            conn.setAutoCommit(true);
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM lis.lab_results WHERE patient_id = ?")) { ps.setInt(1, hbysPatId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM pharmacy.prescriptions WHERE patient_id = ?")) { ps.setInt(1, hbysPatId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM finance.billing_records WHERE patient_id = ?")) { ps.setInt(1, hbysPatId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM hbys.diagnoses_icd WHERE admission_id IN (SELECT admission_id FROM hbys.admissions WHERE patient_id = ?)")) { ps.setInt(1, hbysPatId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM hbys.admissions WHERE patient_id = ?")) { ps.setInt(1, hbysPatId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM hbys.patients WHERE patient_id = ?")) { ps.setInt(1, hbysPatId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM cdw.anonymized_cohort WHERE cohort_id = (SELECT MAX(cohort_id) FROM cdw.anonymized_cohort)")) { ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM public.clinical_notes WHERE admission_id = ?")) { ps.setInt(1, pubAdmId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM public.prescriptions WHERE admission_id = ?")) { ps.setInt(1, pubAdmId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM public.labevents WHERE admission_id = ?")) { ps.setInt(1, pubAdmId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM public.diagnoses_icd WHERE admission_id = ?")) { ps.setInt(1, pubAdmId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM public.admissions WHERE admission_id = ?")) { ps.setInt(1, pubAdmId); ps.executeUpdate(); }
            try (PreparedStatement ps = conn.prepareStatement("DELETE FROM public.patients WHERE patient_id = ?")) { ps.setInt(1, pubPatId); ps.executeUpdate(); }
        }
    }
}
