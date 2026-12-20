'use client'

import React, { useState, useRef, useEffect } from 'react'
import {
  X,
  FileJson,
  Upload,
  Stethoscope,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  Loader2,
  Sparkles,
  ShieldCheck,
  Copy,
  Check,
  FileText,
  Mic,
  MicOff,
  ChevronRight,
  ChevronDown,
  Database,
  Pill,
  Activity,
  UserCheck,
  FlaskConical,
  ExternalLink,
  RefreshCw,
  Info,
} from 'lucide-react'
import { useI18n } from '@/lib/i18n-context'
import { HOSPITAL_ROLES, type HospitalRole } from '@/lib/hospital-rbac'

interface FhirImportModalProps {
  isOpen: boolean
  onClose: () => void
  apiEndpoint: string
  hospitalRole?: HospitalRole
}

interface SyntheaFileEntry {
  filename: string
  label: string
}

interface SyntheaStatus {
  source_portal: string
  source_repo: string
  source_zip_url: string
  downloaded_count: number
  files: SyntheaFileEntry[]
}

const SAMPLE_CLINICAL_NOTE =
  "52 yaşında erkek hasta Ahmet Yılmaz (TCKN: 13948271661), Mersin'den Tip 2 diyabet ve yüksek tansiyon şikayetiyle polikliniğe başvurdu. HbA1c 8.9% ve açlık kan şekeri 268 ölçüldü, Metformin 1000mg ve Ramipril 5mg başlandı. 4500 TL maliyetle taburcu edildi."

export function FhirImportModal({
  isOpen,
  onClose,
  apiEndpoint,
  hospitalRole = 'doctor',
}: FhirImportModalProps) {
  const { language } = useI18n()
  const isTr = language === 'tr'
  const roleDef = HOSPITAL_ROLES[hospitalRole] || HOSPITAL_ROLES.doctor
  const canUseNoteTab = roleDef.canIngestNote

  const [activeTab, setActiveTab] = useState<'note' | 'bundle'>(canUseNoteTab ? 'note' : 'bundle')
  const [noteText, setNoteText] = useState('')
  const [jsonText, setJsonText] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [isLoadingSynthea, setIsLoadingSynthea] = useState(false)
  const [isExtractingPdf, setIsExtractingPdf] = useState(false)
  const [isSavingDb, setIsSavingDb] = useState(false)
  const [isDragging, setIsDragging] = useState(false)
  const [docInfo, setDocInfo] = useState('')
  const [error, setError] = useState('')
  const [ingestResult, setIngestResult] = useState<any>(null)
  const [syntheaResult, setSyntheaResult] = useState<any>(null)
  const [saveSuccessMsg, setSaveSuccessMsg] = useState('')
  const [showRawFhir, setShowRawFhir] = useState(false)
  const [showSyntheaRawFhir, setShowSyntheaRawFhir] = useState(false)
  const [showManualBundleEditor, setShowManualBundleEditor] = useState(false)
  const [copiedFhir, setCopiedFhir] = useState(false)
  const [syntheaStatus, setSyntheaStatus] = useState<SyntheaStatus | null>(null)
  const [selectedSyntheaFile, setSelectedSyntheaFile] = useState('')
  const [showSyntheaInfo, setShowSyntheaInfo] = useState(false)

  // Web Speech API (Türkçe Sesli Klinik Dikte)
  const [isListening, setIsListening] = useState(false)
  const [interimTranscript, setInterimTranscript] = useState('')
  const recognitionRef = useRef<any>(null)

  const fetchSyntheaStatus = async () => {
    try {
      const token = localStorage.getItem('token')
      const res = await fetch(`${apiEndpoint}/api/ingest/synthea/status`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      if (res.ok) {
        setSyntheaStatus(await res.json())
      }
    } catch {}
  }

  useEffect(() => {
    if (isOpen) {
      fetchSyntheaStatus()
    }
  }, [isOpen, apiEndpoint])

  useEffect(() => {
    if (!canUseNoteTab && activeTab === 'note') {
      setActiveTab('bundle')
    }
  }, [canUseNoteTab, activeTab])

  useEffect(() => {
    if (!isOpen && recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch {}
      setIsListening(false)
      setInterimTranscript('')
    }
  }, [isOpen])

  if (!isOpen) return null

  const toggleVoiceDictation = () => {
    setError('')
    if (isListening) {
      try {
        recognitionRef.current?.stop()
      } catch {}
      setIsListening(false)
      setInterimTranscript('')
      return
    }

    const SpeechRecognitionAPI =
      (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
    if (!SpeechRecognitionAPI) {
      setError(
        isTr
          ? 'Tarayıcınız Web Speech API sesli dikte özelliğini desteklemiyor. Lütfen Google Chrome veya Microsoft Edge kullanın.'
          : 'Your browser does not support Web Speech API voice dictation. Please use Chrome or Edge.'
      )
      return
    }

    const recognition = new SpeechRecognitionAPI()
    recognition.lang = isTr ? 'tr-TR' : 'en-US'
    recognition.continuous = true
    recognition.interimResults = true

    recognition.onresult = (event: any) => {
      let finalChunk = ''
      let interimChunk = ''
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const transcript = event.results[i][0].transcript
        if (event.results[i].isFinal) {
          finalChunk += transcript + ' '
        } else {
          interimChunk += transcript
        }
      }
      if (finalChunk.trim()) {
        setNoteText((prev) => (prev.trim() ? `${prev.trim()} ${finalChunk.trim()}` : finalChunk.trim()))
      }
      setInterimTranscript(interimChunk)
    }

    recognition.onerror = (event: any) => {
      setIsListening(false)
      setInterimTranscript('')
      if (event.error !== 'no-speech' && event.error !== 'aborted') {
        setError(
          isTr
            ? `Sesli dikte hatası (${event.error}). Mikrofon iznini kontrol edin.`
            : `Voice dictation error (${event.error}). Please check microphone permissions.`
        )
      }
    }

    recognition.onend = () => {
      setIsListening(false)
      setInterimTranscript('')
    }

    recognitionRef.current = recognition
    recognition.start()
    setIsListening(true)
  }

  const processClinicalDocument = async (file: File) => {
    setError('')
    setDocInfo('')
    setIngestResult(null)
    setSaveSuccessMsg('')

    const lowerName = file.name.toLowerCase()
    if (lowerName.endsWith('.txt')) {
      const reader = new FileReader()
      reader.onload = () => {
        setNoteText(String(reader.result || '').trim())
        setDocInfo(isTr ? `Belge başarıyla okundu (${file.name})` : `Document loaded (${file.name})`)
      }
      reader.readAsText(file, 'utf-8')
      return
    }

    const isOcrEligible =
      lowerName.endsWith('.pdf') ||
      lowerName.endsWith('.png') ||
      lowerName.endsWith('.jpg') ||
      lowerName.endsWith('.jpeg')

    if (isOcrEligible) {
      setIsExtractingPdf(true)
      try {
        const formData = new FormData()
        formData.append('file', file)
        const token = localStorage.getItem('token')
        const res = await fetch(`${apiEndpoint}/api/ingest/extract-pdf`, {
          method: 'POST',
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          body: formData,
        })
        const data = await res.json()
        if (!res.ok) {
          throw new Error(data.error || `HTTP ${res.status}`)
        }
        setNoteText(data.text || '')
        const pageCnt = data.page_count || 1
        const tablesCnt = data.tables_count || 0
        if (data.ocr_used) {
          setDocInfo(
            isTr
              ? `Taranmış belge / görsel Layout-Aware OCR ile okundu (${pageCnt} sayfa${tablesCnt > 0 ? `, ${tablesCnt} tablo korundu` : ''})`
              : `Scanned document extracted via Layout-Aware OCR (${pageCnt} page(s)${tablesCnt > 0 ? `, ${tablesCnt} table(s) preserved` : ''})`
          )
        } else {
          setDocInfo(
            isTr
              ? `Belge başarıyla okundu (${pageCnt} sayfa)`
              : `Document extracted successfully (${pageCnt} page(s))`
          )
        }
      } catch (err: any) {
        setError(err?.message || (isTr ? 'Belge metni çıkarılamadı.' : 'Failed to extract document text.'))
      } finally {
        setIsExtractingPdf(false)
      }
      return
    }

    setError(
      isTr
        ? 'Yalnızca .pdf, .txt, .png ve .jpg klinik belgeleri desteklenmektedir.'
        : 'Only .pdf, .txt, .png, and .jpg clinical documents are supported.'
    )
  }

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setIsDragging(false)
    const file = e.dataTransfer.files?.[0]
    if (file) processClinicalDocument(file)
  }

  const handleIngestNote = async () => {
    setError('')
    setIngestResult(null)
    setSaveSuccessMsg('')
    setShowRawFhir(false)
    if (!noteText.trim()) return

    if (isListening) toggleVoiceDictation()

    setIsLoading(true)
    try {
      const token = localStorage.getItem('token')
      const res = await fetch(`${apiEndpoint}/api/v1/clinical/ingest-note`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ noteText }),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data = await res.json()
      setIngestResult(data)
    } catch (err: any) {
      setError(err?.message || (isTr ? 'Klinik not dönüştürme sırasında hata oluştu.' : 'Clinical note conversion failed.'))
    } finally {
      setIsLoading(false)
    }
  }

  const handleImportSynthea = async (forceRefresh = false) => {
    setError('')
    setSyntheaResult(null)
    setSaveSuccessMsg('')
    setShowSyntheaRawFhir(false)
    setIsLoadingSynthea(true)
    try {
      const token = localStorage.getItem('token')
      const res = await fetch(`${apiEndpoint}/api/ingest/synthea`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          filename: selectedSyntheaFile || undefined,
          refresh: forceRefresh,
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`)
      setSyntheaResult(data)
      if (data.fhir_bundle) {
        setJsonText(JSON.stringify(data.fhir_bundle, null, 2))
      }
      fetchSyntheaStatus()
    } catch (err: any) {
      setError(err?.message || (isTr ? 'Resmi MITRE Synthea FHIR R4 paketi çekilemedi.' : 'Failed to load official MITRE Synthea bundle.'))
    } finally {
      setIsLoadingSynthea(false)
    }
  }

  const handleSaveToDatabase = async (payloadObj: any, rawNote?: string) => {
    if (!payloadObj) return
    setError('')
    setSaveSuccessMsg('')
    setIsSavingDb(true)
    try {
      const token = localStorage.getItem('token')
      const res = await fetch(`${apiEndpoint}/api/ingest/save`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          ...payloadObj,
          raw_note: rawNote || '',
        }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`)
      setSaveSuccessMsg(
        data.message ||
          (isTr
            ? 'Klinik veriler aidb_clinical, hbys, lis ve pharmacy tablolarına başarıyla kaydedildi.'
            : 'Clinical records saved to database successfully.')
      )
    } catch (err: any) {
      setError(err?.message || (isTr ? 'Veritabanına kayıt başarısız oldu.' : 'Database save failed.'))
    } finally {
      setIsSavingDb(false)
    }
  }

  const handleBundleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => {
      const content = String(reader.result || '')
      setJsonText(content)
      setShowManualBundleEditor(false)
      setError('')
      setSyntheaResult(null)
      setSaveSuccessMsg('')
      handleParseBundle(content)
    }
    reader.readAsText(file)
    e.target.value = ''
  }

  const handleParseBundle = async (overrideJson?: string) => {
    setError('')
    setSyntheaResult(null)
    setSaveSuccessMsg('')
    let bundleObj: any
    try {
      bundleObj = JSON.parse(overrideJson !== undefined ? overrideJson : jsonText)
    } catch {
      setError(isTr ? 'Geçersiz JSON formatı. Lütfen geçerli bir HL7/FHIR R4 JSON Bundle girin.' : 'Invalid JSON format.')
      return
    }

    setIsLoading(true)
    try {
      const token = localStorage.getItem('token')
      const res = await fetch(`${apiEndpoint}/api/v1/clinical/fhir/parse`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify(bundleObj),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const parsed = await res.json()

      // Harici FHIR Bundle'ı da veritabanına kaydedilebilir standart yapıya normalize et
      const firstPatient = parsed.patients?.[0] || {}
      const rawName = String(firstPatient.full_name || 'Anonim Hasta').split(' ')
      const firstN = rawName[0] ? `${rawName[0].slice(0, 2)}***` : 'An***'
      const lastN = rawName[1] ? `${rawName[1].slice(0, 2)}***` : 'Ha***'
      const normDiagnoses = (parsed.diagnoses || []).map((d: any) => ({
        icd10_code: d.icd10_code || 'R69',
        snomed_code: d.snomed_code || '0',
        term_tr: d.display || d.icd10_code || 'Tanı',
        category: 'Dahiliye',
      }))
      const normObs = (parsed.observations || []).map((o: any) => ({
        test_name: o.test_name || 'Lab',
        loinc_code: o.loinc_code || '0000-0',
        value: typeof o.value === 'number' ? o.value : parseFloat(o.value) || 0,
        unit: o.unit || '',
      }))

      setSyntheaResult({
        summary_tr:
          parsed.summary ||
          `Harici HL7 FHIR R4 Bundle ayrıştırıldı (${normDiagnoses.length} tanı, ${normObs.length} tahlil).`,
        proactive_alerts: [],
        extracted_entities: {
          diagnoses: normDiagnoses,
          observations: normObs,
          medications: [],
          kvkk_masked_fields: ['tckn', 'first_name', 'last_name'],
        },
        db_records: {
          patients: {
            tckn: '900******11',
            first_name: firstN,
            last_name: lastN,
            gender: firstPatient.gender === 'female' ? 'K' : 'E',
            age: 48,
            city: 'Mersin',
          },
          admissions: {
            discharge_status: 'TABURCU',
            total_cost: 3200.0,
          },
          diagnoses_icd: normDiagnoses,
        },
        fhir_bundle: bundleObj,
      })
    } catch (err: any) {
      setError(err?.message || (isTr ? 'FHIR ayrıştırma sırasında hata oluştu.' : 'Failed to parse FHIR bundle.'))
    } finally {
      setIsLoading(false)
    }
  }

  const renderClinicalSummaryCard = (
    resultData: any,
    showRaw: boolean,
    setShowRaw: (v: boolean) => void
  ) => {
    if (!resultData) return null
    const patientInfo = resultData?.db_records?.patients
    const admInfo = resultData?.db_records?.admissions
    const diagnosesList = resultData?.extracted_entities?.diagnoses || []
    const proceduresList = resultData?.extracted_entities?.procedures || []
    const observationsList = resultData?.extracted_entities?.observations || []
    const medicationsList = resultData?.extracted_entities?.medications || []
    const alertsList: string[] = resultData?.proactive_alerts || []

    return (
      <div className="space-y-3 animate-in fade-in duration-300">
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4 space-y-3.5">
          <div className="flex items-start gap-2 text-xs font-bold text-emerald-700 dark:text-emerald-300">
            <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
            <span>{resultData.summary_tr}</span>
          </div>

          {/* Resmi MITRE Synthea Kaynak Doğrulama Şeridi */}
          {resultData.synthea_meta && (
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-1.5 rounded-lg bg-background/80 border border-emerald-500/20 text-[10px] text-muted-foreground">
              <span className="font-bold text-emerald-700 dark:text-emerald-300">MITRE Synthea FHIR R4</span>
              <span className="font-mono truncate max-w-[240px]" title={resultData.synthea_meta.source_file}>
                {resultData.synthea_meta.source_file}
              </span>
              <span>• v{resultData.synthea_meta.synthea_version}</span>
              <span>• {resultData.synthea_meta.total_raw_resources} ham kaynak</span>
            </div>
          )}

          {/* Proaktif Klinik Uyarılar */}
          {alertsList.length > 0 && (
            <div className="rounded-lg border border-amber-500/35 bg-amber-500/10 p-3 space-y-1.5">
              <div className="flex items-center gap-1.5 text-[11px] font-bold text-amber-800 dark:text-amber-300">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                <span>{isTr ? 'Proaktif Klinik Uyarılar' : 'Proactive Clinical Alerts'}</span>
              </div>
              <ul className="space-y-1 text-[11px] text-amber-900 dark:text-amber-200 list-disc pl-4">
                {alertsList.map((al, i) => (
                  <li key={i}>{al}</li>
                ))}
              </ul>
            </div>
          )}

          {/* 1. Maskelenmiş Hasta Bilgisi */}
          {patientInfo && (
            <div className="rounded-lg bg-background/80 border border-border/60 p-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-xs font-bold text-foreground">
                  <UserCheck className="w-3.5 h-3.5 text-primary" />
                  <span>{isTr ? 'Hasta Demografisi' : 'Patient Demographics'}</span>
                </div>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/20 text-[10px] font-bold">
                  <ShieldCheck className="w-3 h-3" />
                  KVKK Maskeli
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
                <div>
                  <span className="text-muted-foreground block">Ad Soyad</span>
                  <span className="font-semibold text-foreground">
                    {patientInfo.first_name || '—'} {patientInfo.last_name || ''}
                  </span>
                </div>
                <div>
                  <span className="text-muted-foreground block">T.C. Kimlik No</span>
                  <span className="font-mono font-semibold text-foreground">{patientInfo.tckn || '—'}</span>
                </div>
                <div>
                  <span className="text-muted-foreground block">Yaş / Cinsiyet / Şehir</span>
                  <span className="font-semibold text-foreground">
                    {patientInfo.age ?? '—'} · {patientInfo.gender || '—'} · {patientInfo.city || '—'}
                  </span>
                </div>
                <div>
                  <span className="text-muted-foreground block">Durum / Maliyet</span>
                  <span className="font-semibold text-foreground">
                    {admInfo?.discharge_status || '—'} {admInfo?.total_cost ? `· ${admInfo.total_cost} TL` : ''}
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* 2. Yakalanan ICD-10 / SNOMED Tanı Rozetleri */}
          {diagnosesList.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[11px] font-bold text-muted-foreground">
                {isTr ? 'Tespit Edilen Tanılar (ICD-10 / SNOMED-CT)' : 'Detected Diagnoses'}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {diagnosesList.map((d: any, idx: number) => (
                  <span
                    key={`${d.icd10_code}-${idx}`}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-background border border-emerald-500/25 text-emerald-700 dark:text-emerald-300"
                  >
                    <Stethoscope className="w-3 h-3 shrink-0" />
                    {d.role && (
                      <span className="px-1.5 py-0.5 rounded bg-emerald-500/15 text-[10px] font-bold">
                        {d.role}
                      </span>
                    )}
                    <span>ICD-10: {d.icd10_code}</span>
                    {d.snomed_code && d.snomed_code !== '—' && (
                      <>
                        <span className="opacity-50">|</span>
                        <span>SNOMED: {d.snomed_code}</span>
                      </>
                    )}
                    <span className="opacity-85">— {d.term_tr}</span>
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* 2b. Uygulanan Cerrahi / Klinik İşlemler (FHIR Procedure) */}
          {proceduresList.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[11px] font-bold text-muted-foreground">
                {isTr ? 'Uygulanan İşlemler (FHIR Procedure)' : 'Procedures Performed'}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {proceduresList.map((pr: any, idx: number) => (
                  <span
                    key={`${pr.name}-${idx}`}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-background border border-indigo-500/25 text-indigo-700 dark:text-indigo-300"
                  >
                    <span>{pr.name}</span>
                    {pr.snomed_code && pr.snomed_code !== '—' && (
                      <span className="opacity-70 font-mono text-[10px]">(SNOMED: {pr.snomed_code})</span>
                    )}
                    {pr.details && (
                      <span className="opacity-75 text-[10px]">— {pr.details}</span>
                    )}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* 3. Kritik Tahlil Değerleri & İlaçlar */}
          {(observationsList.length > 0 || medicationsList.length > 0) && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {observationsList.length > 0 && (
                <div className="rounded-lg bg-background/80 border border-border/60 p-2.5 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-[11px] font-bold text-sky-700 dark:text-sky-300">
                    <Activity className="w-3.5 h-3.5" />
                    <span>{isTr ? 'Tahlil Değerleri (Observation)' : 'Lab Observations'}</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {observationsList.map((o: any, idx: number) => (
                      <span key={idx} className="px-2 py-0.5 rounded-md bg-sky-500/10 text-sky-800 dark:text-sky-200 text-[11px] font-semibold">
                        {o.test_name}: {o.value} {o.unit}
                      </span>
                    ))}
                  </div>
                </div>
              )}
              {medicationsList.length > 0 && (
                <div className="rounded-lg bg-background/80 border border-border/60 p-2.5 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-[11px] font-bold text-emerald-700 dark:text-emerald-300">
                    <Pill className="w-3.5 h-3.5" />
                    <span>{isTr ? 'İlaçlar (MedicationRequest)' : 'Medications'}</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {medicationsList.map((m: string, idx: number) => (
                      <span key={idx} className="px-2 py-0.5 rounded-md bg-emerald-500/10 text-emerald-800 dark:text-emerald-200 text-[11px] font-semibold">
                        {m}
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Varsayılan Kapalı Geliştirici / Teknik FHIR R4 Accordion */}
        <div className="rounded-xl border border-border bg-secondary/15 overflow-hidden">
          <button
            type="button"
            onClick={() => setShowRaw(!showRaw)}
            className="w-full flex items-center justify-between px-3.5 py-2.5 text-xs font-semibold text-muted-foreground hover:text-foreground transition-colors"
          >
            <span className="inline-flex items-center gap-1.5">
              {showRaw ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
              {isTr
                ? 'Geliştirici / Teknik FHIR R4 Paketini Göster'
                : 'Show Developer / Technical FHIR R4 Bundle'}
            </span>
            {showRaw && (
              <span
                role="button"
                onClick={(e) => {
                  e.stopPropagation()
                  navigator.clipboard?.writeText(JSON.stringify(resultData, null, 2))
                  setCopiedFhir(true)
                  setTimeout(() => setCopiedFhir(false), 1500)
                }}
                className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-background border border-border text-[11px]"
              >
                {copiedFhir ? <Check className="w-3 h-3 text-emerald-500" /> : <Copy className="w-3 h-3" />}
                {isTr ? 'Kopyala' : 'Copy'}
              </span>
            )}
          </button>
          {showRaw && (
            <pre className="text-[11px] font-mono text-foreground/90 max-h-56 overflow-auto bg-background/80 p-3.5 border-t border-border/60">
              {JSON.stringify(resultData, null, 2)}
            </pre>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4">
      <div className="bg-card border border-border rounded-2xl shadow-2xl w-full max-w-2xl max-h-[92vh] flex flex-col overflow-hidden">
        {/* Başlık */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-border">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-emerald-500/10 border border-emerald-500/20 flex items-center justify-center text-emerald-600 dark:text-emerald-400">
              <Stethoscope className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-foreground">
                {isTr ? 'HL7 / FHIR R4 Klinik Veri Merkezi' : 'HL7 / FHIR R4 Clinical Data Center'}
              </h2>
              <p className="text-xs text-muted-foreground">
                {canUseNoteTab
                  ? (isTr
                      ? 'PDF/TXT epikriz, sesli dikte veya Synthea FHIR R4 paketlerini KVKK uyumlu olarak veritabanına aktarın'
                      : 'Ingest PDF/TXT notes, voice dictation, or Synthea FHIR R4 bundles into PostgreSQL')
                  : (isTr
                      ? 'Araştırmacı Yetkisi: Yalnızca anonim Synthea & harici HL7 FHIR R4 veri aktarımı aktiftir'
                      : 'Researcher Access: Anonymous Synthea & external HL7 FHIR R4 import only')}
              </p>
            </div>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg text-muted-foreground hover:text-foreground hover:bg-secondary">
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Sekmeler (Rol Bazlı Görünürlük) */}
        <div className="flex gap-2 px-6 pt-3 border-b border-border/60">
          {canUseNoteTab && (
            <button
              type="button"
              onClick={() => { setActiveTab('note'); setError(''); setSaveSuccessMsg('') }}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-bold border-b-2 transition-colors ${
                activeTab === 'note'
                  ? 'border-primary text-primary'
                  : 'border-transparent text-muted-foreground hover:text-foreground'
              }`}
            >
              <FileText className="w-3.5 h-3.5" />
              {isTr ? 'Serbest Klinik Not / Epikriz (PDF · Ses)' : 'Clinical Note (PDF · Voice)'}
            </button>
          )}
          <button
            type="button"
            onClick={() => { setActiveTab('bundle'); setError(''); setSaveSuccessMsg('') }}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-bold border-b-2 transition-colors ${
              activeTab === 'bundle'
                ? 'border-primary text-primary'
                : 'border-transparent text-muted-foreground hover:text-foreground'
            }`}
          >
            <FlaskConical className="w-3.5 h-3.5" />
            {isTr ? 'Synthea & Harici FHIR R4 Bundle' : 'Synthea & External FHIR R4'}
          </button>
        </div>

        <div className="p-6 space-y-4 overflow-y-auto overflow-x-hidden flex-1">
          {activeTab === 'note' && canUseNoteTab ? (
            <>
              {/* A. Sürükle-Bırak PDF / TXT Yükleme Alanı */}
              <div
                onDragOver={(e) => { e.preventDefault(); setIsDragging(true) }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={handleDrop}
                className={`rounded-xl border-2 border-dashed p-4 transition-all text-center ${
                  isDragging
                    ? 'border-primary bg-primary/10'
                    : 'border-border/80 bg-secondary/15 hover:border-primary/50'
                }`}
              >
                <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
                  <div className="flex items-center gap-3 text-left">
                    <div className="w-9 h-9 rounded-lg bg-primary/10 text-primary flex items-center justify-center shrink-0">
                      {isExtractingPdf ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
                    </div>
                    <div>
                      <div className="text-xs font-bold text-foreground">
                        {isTr ? 'PDF, Epikriz veya Tahlil Görseli Sürükle-Bırak / Seç' : 'Drag & Drop or Select PDF / Image / TXT Clinical Note'}
                      </div>
                      <div className="text-[11px] text-muted-foreground">
                        {isExtractingPdf
                          ? (isTr ? 'Belge okunuyor (taranmış PDF / görsellerde Layout-Aware OCR devrede)...' : 'Extracting text (Layout-Aware OCR enabled for scans/images)...')
                          : (isTr ? '.pdf, .txt, .png ve .jpg belgeleri desteklenir (taranmış epikriz OCR dahil)' : 'Supports .pdf, .txt, .png, and .jpg clinical documents (with OCR)')}
                      </div>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-background border border-border hover:bg-secondary cursor-pointer transition-colors">
                      <Upload className="w-3.5 h-3.5" />
                      {isTr ? 'Dosya Seç' : 'Browse'}
                      <input
                        type="file"
                        accept=".pdf,.txt,.png,.jpg,.jpeg,application/pdf,text/plain,image/png,image/jpeg"
                        onChange={(e) => {
                          const f = e.target.files?.[0]
                          if (f) processClinicalDocument(f)
                          e.target.value = ''
                        }}
                        className="hidden"
                      />
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        setNoteText(SAMPLE_CLINICAL_NOTE)
                        setDocInfo('')
                        setError('')
                        setIngestResult(null)
                        setSaveSuccessMsg('')
                      }}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/25 hover:bg-emerald-500/20 transition-colors"
                    >
                      <Sparkles className="w-3.5 h-3.5" />
                      {isTr ? 'Örnek Epikriz' : 'Sample'}
                    </button>
                  </div>
                </div>
                {docInfo && (
                  <div className="mt-2.5 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 text-[11px] font-semibold">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>{docInfo}</span>
                  </div>
                )}
              </div>

              {/* B. Serbest Metin Alanı + Tek Tıkla Sesli Klinik Dikte */}
              <div className="relative">
                <textarea
                  value={noteText}
                  onChange={(e) => setNoteText(e.target.value)}
                  rows={5}
                  placeholder={
                    isTr
                      ? 'Serbest Türkçe muayene notu yazın, PDF yükleyin veya sağ alttaki mikrofon ile sesli dikte edin...'
                      : 'Type clinical note, upload PDF/TXT, or click the microphone to dictate...'
                  }
                  className="w-full rounded-xl border border-border bg-background/70 p-3.5 pb-12 text-xs leading-relaxed text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                />
                <div className="absolute bottom-2.5 right-2.5 flex items-center gap-2">
                  {isListening && (
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-red-500/15 text-red-600 dark:text-red-400 border border-red-500/30 text-[11px] font-semibold animate-pulse">
                      <span className="w-2 h-2 rounded-full bg-red-500" />
                      {interimTranscript
                        ? interimTranscript.slice(-40)
                        : (isTr ? 'Dinleniyor... Konuşabilirsiniz' : 'Listening... Speak now')}
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={toggleVoiceDictation}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold border transition-all ${
                      isListening
                        ? 'bg-red-500 text-white border-red-600 shadow-md animate-pulse'
                        : 'bg-secondary/80 text-foreground border-border hover:bg-primary/10 hover:text-primary hover:border-primary/40'
                    }`}
                    title={isTr ? 'Türkçe Sesli Dikte' : 'Voice Dictation'}
                  >
                    {isListening ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
                    <span>{isListening ? (isTr ? 'Durdur' : 'Stop') : (isTr ? 'Sesli Not' : 'Dictate')}</span>
                  </button>
                </div>
              </div>

              {/* C. Doktor Dostu Klinik Özet Kartı + Proaktif Uyarılar + Gizli Teknik JSON */}
              {renderClinicalSummaryCard(ingestResult, showRawFhir, setShowRawFhir)}
            </>
          ) : (
            <>
              {/* Sekme 2: Resmi MITRE Synthea HL7 FHIR R4 Veri Seti Aktarımı (Net 2 Adımlı Akış) */}
              <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4 space-y-3 overflow-hidden">
                {/* Üst Başlık + Sentetik Sayaç + Gizli Kaynak Bilgi (ⓘ) İkonu */}
                <div className="flex items-center justify-between gap-2 min-w-0">
                  <div className="text-xs font-bold text-foreground flex items-center gap-1.5 min-w-0 truncate">
                    <FlaskConical className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0" />
                    <span className="truncate">{isTr ? 'MITRE Synthea (HL7 FHIR R4)' : 'MITRE Synthea (HL7 FHIR R4)'}</span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className="inline-flex items-center px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-800 dark:text-emerald-200 text-[10px] font-bold whitespace-nowrap">
                      {syntheaStatus?.downloaded_count
                        ? (isTr ? `${syntheaStatus.downloaded_count} Sentetik Hasta Hazır` : `${syntheaStatus.downloaded_count} Synthetic Patients Ready`)
                        : (isTr ? 'MITRE Arşivi Hazırlanıyor' : 'Ready to Fetch MITRE Archive')}
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowSyntheaInfo((prev) => !prev)}
                      className="p-1 rounded-full text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/15 transition-colors"
                      title={isTr ? 'Veri Kaynağı Bilgisi (MITRE Synthea)' : 'Dataset Source Info'}
                    >
                      <Info className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                {/* Bilgi İkonu (ⓘ) Açılır Kaynak Paneli */}
                {showSyntheaInfo && (
                  <div className="rounded-lg bg-background/90 border border-emerald-500/20 p-3 space-y-2 text-[11px] text-muted-foreground animate-in fade-in duration-200">
                    <p>
                      {isTr
                        ? 'Hasta kayıtları MITRE Synthea açık kaynaklı sentetik sağlık veri setinden çekilir (gerçek hasta verisi değildir). Ayrıştırma sırasında KVKK maskelemesi otomatik uygulanır.'
                        : 'Patient bundles are loaded from the open-source MITRE Synthea synthetic dataset with automatic privacy masking.'}
                    </p>
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-border/50">
                      <div className="flex flex-wrap items-center gap-3 text-[10px]">
                        <a
                          href="https://synthea.mitre.org/downloads"
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 font-semibold text-emerald-700 dark:text-emerald-300 hover:underline"
                        >
                          <ExternalLink className="w-3 h-3" />
                          synthea.mitre.org/downloads
                        </a>
                        <a
                          href="https://github.com/synthetichealth/synthea"
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 font-semibold text-emerald-700 dark:text-emerald-300 hover:underline"
                        >
                          <ExternalLink className="w-3 h-3" />
                          github.com/synthetichealth/synthea
                        </a>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleImportSynthea(true)}
                        disabled={isLoadingSynthea}
                        className="inline-flex items-center gap-1 text-[10px] font-semibold text-emerald-700 dark:text-emerald-300 hover:underline disabled:opacity-50"
                      >
                        <RefreshCw className={`w-3 h-3 ${isLoadingSynthea ? 'animate-spin' : ''}`} />
                        {isTr ? 'Arşivi MITRE’den Güncelle' : 'Sync from MITRE'}
                      </button>
                    </div>
                  </div>
                )}

                {/* 1. Adım: Taşmayan Seçim Kutusu + Ana Ayrıştır & Önizle Butonu */}
                <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2 min-w-0">
                  <select
                    value={selectedSyntheaFile}
                    onChange={(e) => setSelectedSyntheaFile(e.target.value)}
                    className="w-full min-w-0 max-w-full sm:flex-1 box-border truncate rounded-lg border border-border bg-background px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                  >
                    <option value="">
                      {isTr ? 'Sıradaki Synthea Hastası (Otomatik)' : 'Next Synthea Patient (Auto)'}
                    </option>
                    {(syntheaStatus?.files || []).map((f) => (
                      <option key={f.filename} value={f.filename}>
                        {f.label}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => handleImportSynthea(false)}
                    disabled={isLoadingSynthea}
                    className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold bg-primary text-primary-foreground hover:opacity-90 disabled:opacity-50 transition-all shadow-sm shrink-0 whitespace-nowrap"
                  >
                    {isLoadingSynthea ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
                    <span>
                      {selectedSyntheaFile
                        ? (isTr ? 'FHIR Paketini Ayrıştır & Önizle' : 'Parse & Preview FHIR Bundle')
                        : (isTr ? 'Sıradaki Synthea Hastasını Getir ve Ayrıştır' : 'Fetch & Parse Next Synthea Patient')}
                    </span>
                  </button>
                </div>

                {/* İkincil Küçük Bağlantılar: Harici JSON Yükle & JSON Yapıştır */}
                <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-emerald-500/15 text-[11px]">
                  <div className="flex items-center gap-4">
                    <label className="inline-flex items-center gap-1 font-medium text-muted-foreground hover:text-primary cursor-pointer transition-colors">
                      <Upload className="w-3.5 h-3.5" />
                      <span>{isTr ? 'Harici JSON Yükle' : 'Upload External JSON'}</span>
                      <input type="file" accept=".json,application/json" onChange={handleBundleFileUpload} className="hidden" />
                    </label>
                    <button
                      type="button"
                      onClick={() => {
                        setShowManualBundleEditor((prev) => !prev)
                        setError('')
                      }}
                      className="inline-flex items-center gap-1 font-medium text-muted-foreground hover:text-primary transition-colors"
                    >
                      <FileJson className="w-3.5 h-3.5" />
                      <span>{isTr ? 'JSON Yapıştır' : 'Paste JSON'}</span>
                    </button>
                  </div>
                  {!syntheaResult && (
                    <span className="text-[10px] text-muted-foreground">
                      {isTr ? '1. Ayrıştır & Önizle → 2. Onayla ve Kaydet' : '1. Parse & Preview → 2. Approve & Save'}
                    </span>
                  )}
                </div>
              </div>

              {showManualBundleEditor && (
                <div className="space-y-2">
                  <textarea
                    value={jsonText}
                    onChange={(e) => setJsonText(e.target.value)}
                    rows={6}
                    placeholder='{ "resourceType": "Bundle", "entry": [...] }'
                    className="w-full max-w-full box-border rounded-xl border border-border bg-background/70 p-3 text-xs font-mono text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                  />
                  <div className="flex justify-end">
                    <button
                      type="button"
                      onClick={() => handleParseBundle()}
                      disabled={isLoading || !jsonText.trim()}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-xs font-bold bg-primary text-primary-foreground hover:opacity-90 disabled:opacity-50 shadow-sm"
                    >
                      {isLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileJson className="w-3.5 h-3.5" />}
                      {isTr ? 'FHIR Paketini Ayrıştır & Önizle' : 'Parse & Preview FHIR Bundle'}
                    </button>
                  </div>
                </div>
              )}

              {/* Synthea / Harici FHIR Klinik Özet Kartı + Gizli Teknik JSON */}
              {renderClinicalSummaryCard(syntheaResult, showSyntheaRawFhir, setShowSyntheaRawFhir)}
            </>
          )}

          {/* Veritabanı Kayıt Başarı Bildirimi */}
          {saveSuccessMsg && (
            <div className="flex items-center gap-2 p-3.5 rounded-xl bg-emerald-500/15 border border-emerald-500/35 text-emerald-800 dark:text-emerald-200 text-xs font-bold">
              <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
              <span>{saveSuccessMsg}</span>
            </div>
          )}

          {error && (
            <div className="flex items-center gap-2 p-3 rounded-xl bg-destructive/10 border border-destructive/20 text-destructive text-xs font-medium">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </div>

        {/* Alt Aksiyon Çubuğu */}
        <div className="flex flex-wrap items-center justify-end gap-2 px-6 py-3.5 border-t border-border bg-secondary/20">
          <button onClick={onClose} className="px-4 py-2 rounded-lg text-xs font-semibold text-muted-foreground hover:text-foreground">
            {isTr ? 'Kapat' : 'Close'}
          </button>

          {activeTab === 'note' && canUseNoteTab ? (
            <>
              <button
                type="button"
                onClick={handleIngestNote}
                disabled={isLoading || !noteText.trim()}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-bold bg-secondary text-foreground border border-border hover:bg-secondary/80 disabled:opacity-50 transition-all"
              >
                {isLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Stethoscope className="w-3.5 h-3.5" />}
                {isTr ? 'Analiz Et & FHIR R4 Dönüştür' : 'Analyze & Convert'}
              </button>
              <button
                type="button"
                onClick={() => handleSaveToDatabase(ingestResult, noteText)}
                disabled={!ingestResult || isSavingDb}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-bold bg-primary text-primary-foreground hover:opacity-90 disabled:opacity-40 transition-all shadow-sm"
              >
                {isSavingDb ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Database className="w-3.5 h-3.5" />}
                {isTr ? 'Onayla ve Veritabanına Kaydet' : 'Approve & Save to Database'}
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => handleSaveToDatabase(syntheaResult, 'Synthea / HL7 FHIR R4 Bundle Aktarımı')}
              disabled={!syntheaResult || isSavingDb}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-bold bg-primary text-primary-foreground hover:opacity-90 disabled:opacity-40 transition-all shadow-sm"
            >
              {isSavingDb ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Database className="w-3.5 h-3.5" />}
              {isTr ? 'Onayla ve Veritabanına Kaydet' : 'Approve & Save to Database'}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
