/**
 * Chat üzerindeki her bir mesajın yapısı
 */
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: Date
  isLoading?: boolean
  sql?: string
  data?: Record<string, unknown>[]
  // --- KRİTİK EKLENTİLER ---
  chart?: any           // Python'dan gelen Plotly JSON objesi/stringi
  chartCode?: string    // Yedek grafik kodu alanı
  isFailover?: boolean  // Smart -> Quick geçiş bilgisini taşır
  executionTime?: number // Veritabani SQL calisma suresi (ms)
  totalTime?: number     // Toplam yanit suresi (AI + Veritabani, ms)
  cacheHit?: boolean     // RBAC + ICD-10 Kilitli Semantic Cache isabeti
  rowCount?: number      // Taranan/Dönen satır sayısı
  showChart?: boolean    // Grafik gösterim durumu
  isAwaitingApproval?: boolean // DML/DDL onay bekleme durumu
  // --- AIDB-H KLİNİK EKLENTİLERİ ---
  medicalTerms?: { icd10_code: string; snomed_code: string; title_tr: string; title_en: string; category: string }[]
  kvkkMaskedColumns?: string[]
  optimizationReport?: {
    has_full_scan: boolean
    execution_ms: number
    summary: string
    recommendations: { table: string; column: string; index_name: string; suggested_sql: string; reason: string }[]
  }
}

/**
 * Java Orchestrator'dan (SSE/API) gelen ham yanıt yapısı
 * Python Worker'daki final_response ile birebir eşleşir.
 */
export interface ApiResponse {
  requestId: string
  status: string
  type: string
  answer: string
  generatedSql: string
  resultData: Record<string, unknown>[]
  chart?: any  
  showChart?: boolean;
  isFailover: boolean
  errorMessage?: string
  executionTime?: number
  totalTime?: number
  cacheHit?: boolean
  medicalTerms?: { icd10_code: string; snomed_code: string; title_tr: string; title_en: string; category: string }[]
  kvkkMaskedColumns?: string[]
  optimizationReport?: {
    has_full_scan: boolean
    execution_ms: number
    summary: string
    recommendations: { table: string; column: string; index_name: string; suggested_sql: string; reason: string }[]
  }
}

/**
 * Sidebar üzerindeki geçmiş sorgu öğeleri
 */
export interface QueryHistoryItem {
  id: string
  requestId: string
  userPrompt: string
  answer: string
  generatedSql: string
  chartData?: any
  createdAt: string | Date
  executionTime?: number
  rowCount?: number
}

/**
 * Üst bardaki (MetricsBar) performans verileri
 */
export interface MetricsData {
  dbConnected: boolean
  queryTime: number | null
  rowsScanned: number
}