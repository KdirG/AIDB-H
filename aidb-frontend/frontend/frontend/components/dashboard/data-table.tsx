'use client'

import { useState, useMemo } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useI18n } from '@/lib/i18n-context'

interface DataTableProps {
  data: Record<string, unknown>[]
  onHistoryClick?: (row: any) => void
}

const PAGE_SIZE = 15

const COLUMN_LABELS_TR: Record<string, string> = {
  patient_id: 'Hasta No',
  tckn: 'T.C. Kimlik No',
  first_name: 'Ad',
  last_name: 'Soyad',
  full_name: 'Ad Soyad',
  gender: 'Cinsiyet',
  birth_date: 'Doğum Tarihi',
  phone: 'Telefon',
  city: 'Şehir',
  blood_type: 'Kan Grubu',
  admission_id: 'Yatış No',
  admit_time: 'Yatış Tarihi',
  discharge_time: 'Taburcu Tarihi',
  admission_type: 'Yatış Tipi',
  department: 'Bölüm',
  discharge_status: 'Taburcu Durumu',
  total_cost: 'Toplam Maliyet',
  diagnosis_id: 'Tanı No',
  icd10_code: 'ICD-10 Kodu',
  snomed_code: 'SNOMED-CT',
  title_tr: 'Tanı Adı',
  title_en: 'Tanı (EN)',
  category: 'Klinik Bölüm',
  seq_num: 'Sıra',
  is_primary: 'Ana Tanı',
  prescription_id: 'Reçete No',
  drug_name: 'İlaç Adı',
  atc_code: 'ATC Kodu',
  dosage: 'Dozaj',
  route: 'Uygulama Yolu',
  start_date: 'Başlangıç',
  end_date: 'Bitiş',
  lab_id: 'Lab No',
  test_name: 'Test Adı',
  loinc_code: 'LOINC Kodu',
  value_num: 'Değer',
  unit: 'Birim',
  ref_low: 'Ref. Alt',
  ref_high: 'Ref. Üst',
  flag: 'Durum',
  chart_time: 'Ölçüm Zamanı',
  note_id: 'Not No',
  note_type: 'Not Tipi',
  author_role: 'Hekim Rolü',
  note_text: 'Epikriz Notu',
  created_at: 'Oluşturulma',
  count: 'Sayı',
  cnt: 'Adet',
}

const COLUMN_LABELS_EN: Record<string, string> = {
  patient_id: 'Patient ID',
  tckn: 'National ID',
  first_name: 'First Name',
  last_name: 'Last Name',
  full_name: 'Full Name',
  gender: 'Gender',
  birth_date: 'Birth Date',
  phone: 'Phone',
  city: 'City',
  blood_type: 'Blood Type',
  admission_id: 'Admission ID',
  admit_time: 'Admit Time',
  discharge_time: 'Discharge Time',
  admission_type: 'Admission Type',
  department: 'Department',
  discharge_status: 'Discharge Status',
  total_cost: 'Total Cost',
  icd10_code: 'ICD-10 Code',
  snomed_code: 'SNOMED-CT',
  title_tr: 'Diagnosis (TR)',
  title_en: 'Diagnosis',
  category: 'Category',
  drug_name: 'Drug Name',
  dosage: 'Dosage',
  test_name: 'Test Name',
  value_num: 'Value',
  unit: 'Unit',
  flag: 'Flag',
  note_text: 'Clinical Note',
}

function formatColumnHeader(col: string, isTr: boolean): string {
  const key = col.toLowerCase()
  const map = isTr ? COLUMN_LABELS_TR : COLUMN_LABELS_EN
  if (map[key]) return map[key]
  // Clean Title Case without locale-corrupted uppercase ('i' -> 'İ')
  return col
    .replace(/_/g, ' ')
    .replace(/\b[a-z]/g, (ch) => ch.toUpperCase())
}

export function DataTable({ data, onHistoryClick }: DataTableProps) {
  const { language } = useI18n()
  const isTr = language === 'tr'
  const [currentPage, setCurrentPage] = useState(0)

  const isTemporalData = useMemo(() => {
    if (!data || data.length === 0) return false;
    return Object.keys(data[0]).some(k => k.toLowerCase() === 'sysendtime');
  }, [data]);

  const columns = useMemo(() => {
    const source = data
    if (!source || source.length === 0) return []
    return Object.keys(source[0])
  }, [data])

  const totalPages = Math.ceil(data.length / PAGE_SIZE)
  const paginatedData = data.slice(currentPage * PAGE_SIZE, (currentPage + 1) * PAGE_SIZE)

  if (data.length === 0) {
    return (
      <div className="p-8 text-center text-muted-foreground italic text-xs font-medium">
        {isTr ? 'Gösterilecek veri yok' : 'No data to display'}
      </div>
    )
  }

  return (
    <div className="rounded-xl border border-border/50 bg-card/10 backdrop-blur-md overflow-hidden border-separate">
      <div className="overflow-x-auto scrollbar-thin scrollbar-thumb-border/50">
        <table className="w-full border-collapse">
          <thead>
            <tr className="bg-secondary/20 border-b border-border/50">
              {columns.map((column) => (
                <th
                  key={column}
                  className="px-4 py-3 text-left text-xs font-semibold text-foreground/80 tracking-normal whitespace-nowrap border-r border-border/10 last:border-0"
                >
                  {formatColumnHeader(column, isTr)}
                </th>
              ))}
              {onHistoryClick && (
                <th className="px-4 py-3 text-right text-xs font-semibold text-foreground/80 tracking-normal w-[88px]">
                  {isTemporalData
                    ? (isTr ? 'Geri Yükle' : 'Restore')
                    : (isTr ? 'Geçmiş' : 'History')}
                </th>
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-border/20">
            {paginatedData.map((row, rowIndex) => {
              return (
                <tr
                  key={rowIndex}
                  className="hover:bg-primary/5 transition-all group/row"
                >
                  {columns.map((column) => {
                    const newValue = row[column]

                    return (
                      <td
                        key={column}
                        className="px-4 py-2.5 text-[12px] font-medium tabular-nums tracking-tight whitespace-nowrap border-r border-border/5 last:border-0 transition-colors text-foreground/80"
                      >
                        <div className="flex flex-col gap-0.5">
                          <span>{formatCellValue(newValue, isTr)}</span>
                        </div>
                      </td>
                    )
                  })}
                  {onHistoryClick && (
                    <td className="px-4 py-2.5 text-right whitespace-nowrap">
                      <button
                        onClick={() => onHistoryClick(row)}
                        className={cn(
                          "p-1.5 rounded-md transition-colors inline-flex",
                          isTemporalData 
                            ? "hover:bg-amber-500/20 text-amber-500/70 hover:text-amber-500" 
                            : "hover:bg-primary/20 text-muted-foreground hover:text-primary"
                        )}
                        title={
                          isTemporalData
                            ? (isTr ? 'Bu sürüme geri dön' : 'Restore to this version')
                            : (isTr ? 'Kayıt geçmişini gör' : 'View History')
                        }
                      >
                        {isTemporalData ? (
                          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/></svg>
                        ) : (
                          <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/></svg>
                        )}
                      </button>
                    </td>
                  )}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      
      {totalPages > 1 && (
        <div className="flex items-center justify-between px-4 py-3 border-t border-border/40 bg-secondary/5">
          <div className="flex items-center gap-1.5">
             <div className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse" />
             <span className="text-[11px] font-semibold text-muted-foreground">
               {isTr ? `${data.length} kayıt bulundu` : `${data.length} records found`}
             </span>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => setCurrentPage((p) => Math.max(0, p - 1))}
              disabled={currentPage === 0}
              className="p-1.5 rounded-lg bg-secondary/50 hover:bg-primary/20 disabled:opacity-30 transition-all border border-border/50"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="text-[11px] font-semibold text-foreground/70">
              {isTr ? `Sayfa ${currentPage + 1} / ${totalPages}` : `Page ${currentPage + 1} / ${totalPages}`}
            </span>
            <button
              onClick={() => setCurrentPage((p) => Math.min(totalPages - 1, p + 1))}
              disabled={currentPage >= totalPages - 1}
              className="p-1.5 rounded-lg bg-secondary/50 hover:bg-primary/20 disabled:opacity-30 transition-all border border-border/50"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

function formatCellValue(value: unknown, isTr: boolean): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'boolean') return value ? (isTr ? 'Evet' : 'Yes') : (isTr ? 'Hayır' : 'No')
  if (typeof value === 'number') {
    return value.toLocaleString(isTr ? 'tr-TR' : 'en-US', { maximumFractionDigits: 2 })
  }
  const str = String(value)
  // Format long PostgreSQL NUMERIC decimal strings (e.g., 7832.4600000000000000 -> 7.832,46)
  if (/^-?\d+\.\d{3,}$/.test(str)) {
    const num = Number(str)
    if (!Number.isNaN(num)) {
      return num.toLocaleString(isTr ? 'tr-TR' : 'en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    }
  }
  return str
}

function cn(...classes: any[]) {
  return classes.filter(Boolean).join(' ')
}
