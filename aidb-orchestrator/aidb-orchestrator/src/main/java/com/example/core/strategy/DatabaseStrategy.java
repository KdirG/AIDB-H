package com.example.core.strategy;

/**
 * Coklu veritabani diyalekt stratejisi arayuzu.
 * Farkli HBYS veritabanlarinda (PostgreSQL, MSSQL, MySQL, Oracle, Firebird)
 * salt-okunur onizleme/sayim sorgularini ve sema.tablo tirnaklamalarini soyutlar.
 */
public interface DatabaseStrategy {

    String getDbType();

    String quoteIdentifier(String identifier);

    String buildPreviewQuery(String table, String whereClause, int limit);

    default String buildCountQuery(String table, String whereClause) {
        String normalizedWhere = normalizeWhereClause(whereClause);
        String base = "SELECT COUNT(*) FROM " + formatTableName(table);
        return normalizedWhere.isEmpty() ? base : base + " WHERE " + normalizedWhere;
    }

    default String formatTableName(String table) {
        if (table == null) {
            return "";
        }
        String trimmed = table.trim();
        if (trimmed.isEmpty()) {
            return "";
        }
        if (trimmed.contains(".")) {
            String[] parts = trimmed.split("\\.");
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < parts.length; i++) {
                if (i > 0) sb.append(".");
                sb.append(formatSingleIdentifier(parts[i]));
            }
            return sb.toString();
        }
        return formatSingleIdentifier(trimmed);
    }

    default String formatSingleIdentifier(String part) {
        String p = part.trim();
        if ((p.startsWith("[") && p.endsWith("]"))
                || (p.startsWith("\"") && p.endsWith("\""))
                || (p.startsWith("`") && p.endsWith("`"))) {
            return p;
        }
        return quoteIdentifier(p);
    }

    default String normalizeWhereClause(String whereClause) {
        if (whereClause == null) {
            return "";
        }
        String trimmed = whereClause.trim();
        if (trimmed.toUpperCase().startsWith("WHERE ")) {
            trimmed = trimmed.substring(6).trim();
        }
        return trimmed;
    }
}
