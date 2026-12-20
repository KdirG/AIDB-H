package com.example.controller;

import org.springframework.http.ResponseEntity;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.*;
import java.util.concurrent.ConcurrentHashMap;

/**
 * AIDB-H Autonomous AI DBA Optimization Queue Controller
 * Silently collects index recommendations detected by the background Optimization Agent
 * and surfaces them exclusively in the Admin / DBA Management Panel.
 */
@RestController
@RequestMapping("/api/admin/optimizations")
@CrossOrigin(origins = "*")
public class OptimizationController {

    private static final Map<String, Map<String, Object>> RECOMMENDATIONS = new ConcurrentHashMap<>();
    private static final DateTimeFormatter FMT = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss");

    public static void recordRecommendation(
            String indexName,
            String table,
            String column,
            String suggestedSql,
            String reason,
            boolean hasFullScan,
            long executionMs,
            String sourceSql
    ) {
        if (indexName == null || indexName.trim().isEmpty()) return;
        RECOMMENDATIONS.compute(indexName, (key, existing) -> {
            Map<String, Object> item = existing != null ? new LinkedHashMap<>(existing) : new LinkedHashMap<>();
            int hits = existing != null ? ((Number) existing.getOrDefault("hitCount", 0)).intValue() + 1 : 1;
            item.put("indexName", indexName);
            item.put("table", table);
            item.put("column", column);
            item.put("suggestedSql", suggestedSql);
            item.put("reason", reason);
            item.put("hasFullScan", hasFullScan);
            item.put("executionMs", executionMs);
            item.put("hitCount", hits);
            item.put("lastSeen", LocalDateTime.now().format(FMT));
            item.put("sampleSql", sourceSql != null && sourceSql.length() > 180 ? sourceSql.substring(0, 180) + "..." : sourceSql);
            return item;
        });
    }

    @GetMapping
    @PreAuthorize("hasRole('ADMIN')")
    public ResponseEntity<List<Map<String, Object>>> listRecommendations() {
        List<Map<String, Object>> list = new ArrayList<>(RECOMMENDATIONS.values());
        list.sort((a, b) -> Integer.compare(
                ((Number) b.getOrDefault("hitCount", 0)).intValue(),
                ((Number) a.getOrDefault("hitCount", 0)).intValue()
        ));
        return ResponseEntity.ok(list);
    }

    @DeleteMapping("/{indexName}")
    @PreAuthorize("hasRole('ADMIN')")
    public ResponseEntity<Map<String, Object>> dismissRecommendation(@PathVariable String indexName) {
        RECOMMENDATIONS.remove(indexName);
        Map<String, Object> res = new HashMap<>();
        res.put("status", "DISMISSED");
        res.put("indexName", indexName);
        return ResponseEntity.ok(res);
    }
}
