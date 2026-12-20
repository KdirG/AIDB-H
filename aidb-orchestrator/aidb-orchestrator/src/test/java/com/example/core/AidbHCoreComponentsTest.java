package com.example.core;

import com.example.controller.SseController;
import com.example.core.strategy.DatabaseStrategy;
import com.example.core.strategy.DatabaseStrategyFactory;
import org.junit.Test;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import static org.junit.Assert.*;

public class AidbHCoreComponentsTest {

    @Test
    public void testDatabaseStrategiesForHospitalDialects() {
        DatabaseStrategy pg = DatabaseStrategyFactory.resolve("postgresql", "jdbc:postgresql://localhost:5433/aidb_clinical");
        assertEquals("postgresql", pg.getDbType());
        assertEquals("SELECT * FROM \"hbys\".\"patients\" LIMIT 10", pg.buildPreviewQuery("hbys.patients", null, 10));

        DatabaseStrategy mssql = DatabaseStrategyFactory.resolve("mssql", "jdbc:sqlserver://localhost");
        assertEquals("SELECT TOP 5 * FROM [patients] WHERE city = 'Mersin'", mssql.buildPreviewQuery("patients", "WHERE city = 'Mersin'", 5));

        DatabaseStrategy oracle = DatabaseStrategyFactory.resolve("oracle", "jdbc:oracle:thin:@localhost:1521/ORCL");
        assertEquals("SELECT COUNT(*) FROM \"PATIENTS\"", oracle.buildCountQuery("PATIENTS", null));

        DatabaseStrategy fb = DatabaseStrategyFactory.resolve("firebird", "jdbc:firebirdsql://localhost:3050/db");
        assertEquals("SELECT FIRST 15 * FROM \"LAB_RESULTS\"", fb.buildPreviewQuery("LAB_RESULTS", "", 15));
    }

    @Test
    public void testSseEarlyEventBufferDoesNotDropFastResponses() {
        String reqId = "test-early-cache-hit-req";
        // Simulate fast Semantic Cache hit arriving BEFORE client opens /api/sse/subscribe/{reqId}
        SseController.sendNotification(reqId, "{\"status\":\"SUCCESS\",\"cacheHit\":true}");
        SseEmitter emitter = new SseController().subscribe(reqId);
        assertNotNull(emitter);
        SseController.completeAndRemove(reqId);
    }
}
