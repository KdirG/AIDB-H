# AIDB-H Akademik Performans ve İstatistiksel Değerlendirme Raporu (İP 6)

**Test Veri Seti:** Sentetik MIMIC-IV / HL7-FHIR Klinik Veritabanı (100 ICD-10/SNOMED-CT Tanı, 20 Klinik Sorgu)

## 1. Karşılaştırmalı Doğruluk ve Gecikme Tablosu

| Yaklaşım | Klinik ICD-10 Eşleşme / Doğruluk (%) | Ortalama Gecikme (ms) |
| :--- | :---: | :---: |
| **1. Baseline (RAG'sız Text-to-SQL)** | %0.0 | 1.22 ms |
| **2. Tek Ajanlı Şema RAG** | %20.0 | 4.03 ms |
| **3. AIDB-H (Çoklu Ajan + Tıbbi RAG)** | **%100.0** | **6.86 ms** |

## 2. İstatistiksel Hipotez Testleri

* **Eşleştirilmiş t-testi (AIDB-H vs. Tek Ajan Şema RAG):** `t = 8.7178`, `p = 0.000000` (İstatistiksel olarak anlamlı, p < 0.05)
* **Tek Yönlü ANOVA (3 Yaklaşım Arası Fark):** `F = 99.7500`, `p = 0.000000` (İstatistiksel olarak anlamlı, p < 0.05)

## 3. Üretilen Çıktılar
* Ham Sonuçlar: `benchmark/benchmark_results.csv`
* Doğruluk Grafiği: `benchmark/accuracy_comparison.png`
* Gecikme Grafiği: `benchmark/latency_comparison.png`
