'use client'

import React, { useState, useEffect, useCallback } from "react"
import Image from 'next/image'
import { useRouter } from 'next/navigation'
import { 
  History, ChevronLeft, ChevronRight, 
  BarChart3, Trash2, Terminal, LogOut, Database,
  ShieldCheck, HardDrive, Stethoscope, Globe, Check,
  Table2, Layers, RefreshCw, ChevronDown, UserCog, Loader2
} from 'lucide-react'
import type { QueryHistoryItem } from '@/lib/types'
import { cn } from '@/lib/utils'
import { DatabaseModal, type DatabaseMetadata } from './database-modal'
import { FhirImportModal } from './fhir-import-modal'
import { useI18n } from "@/lib/i18n-context"
import {
  HOSPITAL_ROLES,
  type HospitalRole,
  type DepartmentDbId,
} from '@/lib/hospital-rbac'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"

interface SchemaTableInfo {
  tableName: string
  fullName: string
  columns: string[]
}

interface SchemaGroupInfo {
  schema: string
  tables: SchemaTableInfo[]
}

interface SchemaExplorerResponse {
  role: string
  targetDb: string
  connected: boolean
  engine: string
  allowedSchemas: string[]
  schemas: SchemaGroupInfo[]
  error?: string
}

interface SidebarProps {
  queryHistory: QueryHistoryItem[]
  onSelectQuery: (item: QueryHistoryItem) => void 
  apiEndpoint: string
  onDatabaseConnect: (metadata: DatabaseMetadata | null) => void
  isDbConnected: boolean
  onOpenAnalytics: () => void
  onOpenAdmin: () => void 
  onOpenDev: () => void
  onOpenStorage: () => void
  onLogoClick?: () => void
  hospitalRole: HospitalRole
  onHospitalRoleChange: (role: HospitalRole) => void
  targetDb: DepartmentDbId
}

type TabType = 'schema' | 'history' | 'system'

const SCHEMA_LABELS: Record<string, { tr: string; en: string }> = {
  hbys: { tr: 'HBYS (Klinik & Tanı)', en: 'HBYS (Clinical)' },
  lis: { tr: 'Laboratuvar (LIS)', en: 'Laboratory (LIS)' },
  pharmacy: { tr: 'Eczane & Stok', en: 'Pharmacy & Stock' },
  radiology: { tr: 'Radyoloji (PACS)', en: 'Radiology (PACS)' },
  finance: { tr: 'Finans & SGK', en: 'Finance & SGK' },
  cdw: { tr: 'Klinik Veri Ambarı (CDW)', en: 'Clinical Warehouse (CDW)' },
}

export function Sidebar({ 
  queryHistory, 
  onSelectQuery, 
  apiEndpoint, 
  onDatabaseConnect, 
  isDbConnected,
  onOpenAnalytics,
  onOpenAdmin,
  onOpenDev,
  onOpenStorage,
  onLogoClick,
  hospitalRole,
  onHospitalRoleChange,
  targetDb,
}: SidebarProps) {
  const router = useRouter()
  const { t, language, setLanguage } = useI18n()
  const isTr = language === 'tr'
  const [isCollapsed, setIsCollapsed] = useState(false)
  const [activeTab, setActiveTab] = useState<TabType>('schema')
  const [isDbModalOpen, setIsDbModalOpen] = useState(false)
  const [isFhirModalOpen, setIsFhirModalOpen] = useState(false)
  const [userInfo, setUserInfo] = useState({ username: '', role: '' })

  // Canlı Şema Gezgini (Live Schema Explorer) State
  const [schemaData, setSchemaData] = useState<SchemaExplorerResponse | null>(null)
  const [isLoadingSchema, setIsLoadingSchema] = useState(false)
  const [expandedTables, setExpandedTables] = useState<Record<string, boolean>>({})

  const roleDef = HOSPITAL_ROLES[hospitalRole]
  const canOpenIngestion = roleDef.canIngestNote || roleDef.canIngestSynthea
  const canManageDba = roleDef.canManageDba

  useEffect(() => {
    const storedUsername = localStorage.getItem('username') || 'Kullanıcı'
    const storedRole = localStorage.getItem('role') || 'USER'
    setUserInfo({ username: storedUsername, role: storedRole })
  }, [])

  const fetchSchemaExplorer = useCallback(async () => {
    setIsLoadingSchema(true)
    try {
      const token = localStorage.getItem('token')
      const res = await fetch(
        `${apiEndpoint}/api/v1/clinical/schema-explorer?role=${encodeURIComponent(hospitalRole)}&targetDb=${encodeURIComponent(targetDb)}`,
        {
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        }
      )
      if (res.ok) {
        const data: SchemaExplorerResponse = await res.json()
        setSchemaData(data)
      }
    } catch (err) {
      console.warn('[AIDB-H] Şema gezgini yüklenemedi:', err)
    } finally {
      setIsLoadingSchema(false)
    }
  }, [apiEndpoint, hospitalRole, targetDb])

  useEffect(() => {
    fetchSchemaExplorer()
  }, [fetchSchemaExplorer, isDbConnected])

  const toggleTableExpand = (fullName: string) => {
    setExpandedTables((prev) => ({ ...prev, [fullName]: !prev[fullName] }))
  }

  const handleLogout = () => {
    localStorage.clear()
    sessionStorage.clear()
    router.push('/login')
  }

  const handleClearHistory = async () => {
    const token = localStorage.getItem('token')
    if (window.confirm(isTr ? "Tüm sorgu geçmişini silmek istediğinize emin misiniz?" : "Clear all query history?")) {
      try {
        const response = await fetch(`${apiEndpoint}/api/v1/history`, { 
          method: 'DELETE',
          headers: { 'Authorization': `Bearer ${token}` }
        });
        if (response.ok) { window.location.reload(); }
      } catch (error) { console.error("[AIDB] Geçmiş silme hatası:", error); }
    }
  }

  return (
    <aside className={cn(
      'flex flex-col h-full bg-background border-r border-border transition-all duration-300 relative z-40',
      isCollapsed ? 'w-16' : 'w-80'
    )}>
      {/* Üst Logo & Dil */}
      <div className="flex items-center justify-between p-4 h-16 shrink-0 border-b border-border/50">
        <button onClick={() => onLogoClick?.() || window.location.reload()} className={cn("flex items-center gap-2.5 outline-none group", isCollapsed && "mx-auto")}>
          <div className="relative w-9 h-9 flex-shrink-0 opacity-95 group-hover:opacity-100 transition-opacity">
            <Image src="/logo.png" alt="AIDB-H Logo" fill className="object-contain" priority />
          </div>
          {!isCollapsed && (
            <div className="flex flex-col items-start">
              <span className="font-bold text-lg tracking-tight text-foreground leading-none">AIDB-H</span>
              <span className="text-[10px] font-medium text-emerald-600 dark:text-emerald-400 mt-0.5">
                {isTr ? 'Klinik Karar Destek' : 'Clinical Decision AI'}
              </span>
            </div>
          )}
        </button>
        {!isCollapsed ? (
          <div className="flex items-center gap-1 shrink-0">
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button 
                  className="flex items-center gap-1 px-2 py-1 rounded-md text-muted-foreground hover:bg-secondary hover:text-foreground transition-all group/lang border border-transparent hover:border-border/40 outline-none"
                >
                  <Globe className="w-3.5 h-3.5" />
                  <span className="text-[10px] font-black uppercase tracking-tighter opacity-70 group-hover/lang:opacity-100">{language}</span>
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="bg-background/95 backdrop-blur-xl border-border/50 min-w-[120px]">
                <DropdownMenuItem onClick={() => setLanguage('tr')} className="flex items-center justify-between cursor-pointer">
                  <span className="text-xs font-bold uppercase tracking-tight">Türkçe</span>
                  {language === 'tr' && <Check className="w-3.5 h-3.5 text-primary" />}
                </DropdownMenuItem>
                <DropdownMenuItem onClick={() => setLanguage('en')} className="flex items-center justify-between cursor-pointer">
                  <span className="text-xs font-bold uppercase tracking-tight">English</span>
                  {language === 'en' && <Check className="w-3.5 h-3.5 text-primary" />}
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
            <button onClick={() => setIsCollapsed(true)} className="p-1 rounded-md text-muted-foreground hover:bg-secondary transition-colors">
              <ChevronLeft className="w-4 h-4" />
            </button>
          </div>
        ) : (
          <button 
            onClick={() => setIsCollapsed(false)} 
            className="absolute -right-3 top-20 w-6 h-6 bg-primary text-primary-foreground rounded-full flex items-center justify-center shadow-lg hover:scale-110 transition-all z-50 border border-background"
          >
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {/* Tek Tıkla 6 Hastane Rolü Seçici (Aktif Rol Seçici) */}
      <div className={cn("px-3 pt-3 pb-2", isCollapsed && "px-2")}>
        {!isCollapsed && (
          <div className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground px-1 mb-1.5">
            {isTr ? 'Aktif Hastane Rolü (RBAC)' : 'Active Hospital Role (RBAC)'}
          </div>
        )}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              type="button"
              className={cn(
                'w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl border border-emerald-500/25 bg-emerald-500/5 hover:bg-emerald-500/10 transition-all outline-none text-left',
                isCollapsed && 'justify-center px-2'
              )}
              title={isTr ? roleDef.labelTr : roleDef.labelEn}
            >
              <div className="w-7 h-7 rounded-lg bg-primary/15 text-primary flex items-center justify-center shrink-0">
                <UserCog className="w-4 h-4" />
              </div>
              {!isCollapsed && (
                <>
                  <div className="flex-1 min-w-0">
                    <div className="text-xs font-bold text-foreground truncate">
                      {isTr ? roleDef.labelTr : roleDef.labelEn}
                    </div>
                    <div className="text-[10px] text-emerald-700 dark:text-emerald-300 truncate">
                      {isTr ? roleDef.kvkkPolicyTr : roleDef.kvkkPolicyEn}
                    </div>
                  </div>
                  <ChevronDown className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
                </>
              )}
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align={isCollapsed ? 'start' : 'center'}
            side={isCollapsed ? 'right' : 'bottom'}
            className="w-72 bg-background/98 backdrop-blur-xl border-border shadow-xl p-1.5"
          >
            {(Object.keys(HOSPITAL_ROLES) as HospitalRole[]).map((roleKey) => {
              const def = HOSPITAL_ROLES[roleKey]
              const isCurrent = hospitalRole === roleKey
              return (
                <DropdownMenuItem
                  key={roleKey}
                  onClick={() => onHospitalRoleChange(roleKey)}
                  className={cn(
                    'flex items-start justify-between gap-2 p-2 rounded-lg cursor-pointer',
                    isCurrent && 'bg-emerald-500/10'
                  )}
                >
                  <div className="flex flex-col min-w-0">
                    <span className="text-xs font-bold text-foreground">
                      {isTr ? def.labelTr : def.labelEn}
                    </span>
                    <span className="text-[10px] text-muted-foreground leading-snug">
                      {isTr ? def.kvkkPolicyTr : def.kvkkPolicyEn}
                    </span>
                    <span className="text-[10px] text-emerald-600 dark:text-emerald-400 font-medium mt-0.5">
                      {def.allowedDbs.map((s) => s.toUpperCase()).join(' · ')}
                    </span>
                  </div>
                  {isCurrent && <Check className="w-4 h-4 text-primary shrink-0 mt-0.5" />}
                </DropdownMenuItem>
              )
            })}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>

      {/* Rol Bazlı Ana Aksiyon Butonları */}
      {(canManageDba || canOpenIngestion) && (
        <div className="px-3 pb-3 space-y-2">
          {canManageDba && (
            <button
              onClick={() => setIsDbModalOpen(true)}
              className={cn(
                'w-full flex items-center gap-2.5 px-3 py-2 rounded-lg font-semibold transition-all text-xs',
                isDbConnected
                  ? 'bg-secondary/50 text-foreground border border-border hover:bg-secondary'
                  : 'bg-primary text-primary-foreground',
                isCollapsed && 'justify-center'
              )}
              title={isTr ? 'Yeni Veritabanı Bağla (PostgreSQL / MySQL)' : 'Connect New Database'}
            >
              <Database className={cn('w-4 h-4 shrink-0', isDbConnected ? 'text-primary' : 'text-primary-foreground')} />
              {!isCollapsed && (
                <span>{isTr ? 'Yeni Veritabanı Bağla' : 'Connect Database'}</span>
              )}
            </button>
          )}
          {canOpenIngestion && (
            <button
              onClick={() => setIsFhirModalOpen(true)}
              className={cn(
                'w-full flex items-center gap-2.5 px-3 py-2 rounded-lg font-semibold transition-all text-xs bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/25 hover:bg-emerald-500/20',
                isCollapsed && 'justify-center'
              )}
              title={isTr ? 'HL7 / FHIR R4 Klinik Veri Merkezi' : 'HL7 / FHIR R4 Ingestion'}
            >
              <Stethoscope className="w-4 h-4 shrink-0" />
              {!isCollapsed && (
                <span>
                  {roleDef.canIngestNote
                    ? (isTr ? 'HL7 / FHIR Veri Merkezi' : 'HL7 / FHIR Center')
                    : (isTr ? 'Synthea / FHIR Aktarımı' : 'Synthea / FHIR Import')}
                </span>
              )}
            </button>
          )}
        </div>
      )}

      {/* Sekme Gezinmesi */}
      <nav className="flex flex-col gap-1 px-3">
        <NavItem
          semanticColor="emerald"
          icon={Layers}
          label={isTr ? 'Canlı Şema Gezgini' : 'Live Schema Explorer'}
          isActive={activeTab === 'schema'}
          isCollapsed={isCollapsed}
          onClick={() => setActiveTab('schema')}
        />
        <NavItem
          semanticColor="primary"
          icon={History}
          label={t.sidebar.history}
          isActive={activeTab === 'history'}
          isCollapsed={isCollapsed}
          onClick={() => setActiveTab('history')}
        />
        {(canManageDba || hospitalRole === 'executive') && (
          <NavItem
            semanticColor="cyan"
            icon={ShieldCheck}
            label={t.sidebar.system}
            isActive={activeTab === 'system'}
            isCollapsed={isCollapsed}
            onClick={() => setActiveTab('system')}
          />
        )}
      </nav>

      {/* Panel İçeriği */}
      {!isCollapsed && (
        <div className="flex-1 overflow-y-auto px-3.5 py-3.5 mt-2 border-t border-border/50 custom-scrollbar">
          {/* 1. CANLI ŞEMA GEZGİNİ */}
          {activeTab === 'schema' && (
            <div className="space-y-3 animate-in fade-in duration-300">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <span
                    className={cn(
                      'w-2 h-2 rounded-full',
                      schemaData?.connected ? 'bg-emerald-500' : 'bg-amber-500'
                    )}
                  />
                  <span className="text-[11px] font-bold text-foreground">
                    {schemaData?.connected
                      ? (isTr ? `Bağlı • ${schemaData.engine || 'PostgreSQL'}` : `Connected • ${schemaData.engine || 'PostgreSQL'}`)
                      : (isTr ? 'Bağlantı Kontrol Ediliyor' : 'Checking Connection')}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={fetchSchemaExplorer}
                  disabled={isLoadingSchema}
                  className="p-1 rounded-md text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
                  title={isTr ? 'Şemayı Yenile' : 'Refresh Schema'}
                >
                  <RefreshCw className={cn('w-3.5 h-3.5', isLoadingSchema && 'animate-spin')} />
                </button>
              </div>

              {isLoadingSchema && !schemaData ? (
                <div className="flex items-center justify-center py-8 text-muted-foreground text-xs gap-2">
                  <Loader2 className="w-4 h-4 animate-spin" />
                  <span>{isTr ? 'Şemalar yükleniyor...' : 'Loading schemas...'}</span>
                </div>
              ) : schemaData?.schemas && schemaData.schemas.length > 0 ? (
                <div className="space-y-3">
                  {schemaData.schemas.map((schGroup) => (
                    <div key={schGroup.schema} className="rounded-xl border border-border/70 bg-secondary/15 overflow-hidden">
                      <div className="px-2.5 py-1.5 bg-emerald-500/10 border-b border-border/60 flex items-center justify-between">
                        <span className="text-[11px] font-bold text-emerald-800 dark:text-emerald-300">
                          {SCHEMA_LABELS[schGroup.schema]?.[isTr ? 'tr' : 'en'] || schGroup.schema.toUpperCase()}
                        </span>
                        <span className="text-[10px] font-mono text-muted-foreground">
                          {schGroup.schema}.*
                        </span>
                      </div>
                      <div className="p-2 space-y-1.5">
                        {schGroup.tables.map((tbl) => {
                          const isOpen = expandedTables[tbl.fullName] ?? true
                          return (
                            <div key={tbl.fullName} className="rounded-lg bg-background/80 border border-border/50 p-2">
                              <button
                                type="button"
                                onClick={() => toggleTableExpand(tbl.fullName)}
                                className="w-full flex items-center justify-between gap-1.5 text-left"
                              >
                                <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-foreground truncate">
                                  <Table2 className="w-3 h-3 text-primary shrink-0" />
                                  <span className="truncate">{tbl.tableName}</span>
                                </span>
                                <span className="text-[10px] text-muted-foreground shrink-0">
                                  {tbl.columns.length} {isTr ? 'sütun' : 'cols'}
                                </span>
                              </button>
                              {isOpen && (
                                <div className="flex flex-wrap gap-1 mt-1.5 pt-1.5 border-t border-border/40">
                                  {tbl.columns.map((col) => (
                                    <span
                                      key={col}
                                      className="px-1.5 py-0.5 rounded bg-secondary/70 text-[10px] font-mono text-muted-foreground"
                                    >
                                      {col}
                                    </span>
                                  ))}
                                </div>
                              )}
                            </div>
                          )
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-xs text-muted-foreground text-center py-6 px-2 rounded-xl border border-dashed border-border">
                  {schemaData?.error
                    ? (isTr ? 'PostgreSQL şemasına bağlanılamadı. Docker clinical-db servisinin çalıştığından emin olun.' : 'Could not load PostgreSQL schemas.')
                    : (isTr ? 'Seçili rol ve bağlam için tablo bulunamadı.' : 'No authorized tables for the active context.')}
                </div>
              )}
            </div>
          )}

          {/* 2. SORGU GEÇMİŞİ */}
          {activeTab === 'history' && (
            <div className="space-y-4 animate-in fade-in duration-300">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-semibold text-muted-foreground tracking-wide uppercase">{t.sidebar.history}</h3>
                <button onClick={handleClearHistory} className="text-muted-foreground hover:text-foreground p-1 transition-colors"><Trash2 className="w-3.5 h-3.5" /></button>
              </div>
              <div className="space-y-3">
                {queryHistory.length === 0 ? (
                  <p className="text-xs text-muted-foreground py-6 text-center">{t.sidebar.noHistory}</p>
                ) : (
                  queryHistory.map(item => (
                    <div key={item.id} className="group cursor-pointer p-2 rounded-lg hover:bg-secondary/40 transition-colors" onClick={() => onSelectQuery(item)}>
                      <p className="text-xs font-semibold text-foreground leading-snug group-hover:text-primary transition-colors line-clamp-2">{item.userPrompt}</p>
                      <p className="text-[11px] text-muted-foreground mt-0.5 truncate">{item.answer}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* 3. YÖNETİM & DBA ARAÇLARI */}
          {activeTab === 'system' && (
            <div className="space-y-3 animate-in fade-in duration-300">
              <h3 className="text-xs font-semibold text-muted-foreground tracking-wide uppercase">
                {isTr ? 'Yönetim & DBA Araçları' : 'Management & DBA Tools'}
              </h3>
              <div className="space-y-2">
                <button 
                  onClick={onOpenAnalytics}
                  className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg bg-cyan-500/10 border border-cyan-500/20 text-cyan-600 dark:text-cyan-400 hover:bg-cyan-500/20 transition-all"
                >
                  <BarChart3 className="w-4 h-4 shrink-0" />
                  <div className="flex flex-col items-start">
                    <span className="text-xs font-semibold">{t.sidebar.analytics}</span>
                    <span className="text-[10px] opacity-75">{t.sidebar.usage}</span>
                  </div>
                </button>

                {canManageDba && (
                  <>
                    <button 
                      onClick={onOpenAdmin}
                      className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/25 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/20 transition-all"
                    >
                      <ShieldCheck className="w-4 h-4 shrink-0" />
                      <div className="flex flex-col items-start">
                        <span className="text-xs font-semibold">{isTr ? 'DBA & Optimization Agent' : 'DBA & Optimization Agent'}</span>
                        <span className="text-[10px] opacity-75">{isTr ? 'İndeks Önerileri & Yetki Yönetimi' : 'Index Advisors & Permissions'}</span>
                      </div>
                    </button>

                    <button 
                      onClick={onOpenDev}
                      className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-600 dark:text-amber-400 hover:bg-amber-500/20 transition-all"
                    >
                      <Terminal className="w-4 h-4 shrink-0" />
                      <div className="flex flex-col items-start">
                        <span className="text-xs font-semibold">{t.sidebar.profiler}</span>
                        <span className="text-[10px] opacity-75">{t.sidebar.sqlMonitor}</span>
                      </div>
                    </button>

                    <button 
                      onClick={onOpenStorage}
                      className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg bg-blue-500/10 border border-blue-500/20 text-blue-600 dark:text-blue-400 hover:bg-blue-500/20 transition-all"
                    >
                      <HardDrive className="w-4 h-4 shrink-0" />
                      <div className="flex flex-col items-start">
                        <span className="text-xs font-semibold">{isTr ? 'Depolama & Özellikler' : 'Storage & Properties'}</span>
                        <span className="text-[10px] opacity-75">{isTr ? 'Fiziksel Dosyaları Yönet' : 'Manage Physical Files'}</span>
                      </div>
                    </button>
                  </>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Alt Aktif Rol Profili & Çıkış */}
      <div className={cn("mt-auto p-3.5 border-t border-border", isCollapsed && "p-2")}>
        <div className={cn("flex items-center gap-2.5 mb-2.5", isCollapsed && "justify-center")}>
          <div className="w-8 h-8 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center text-primary text-xs font-bold shrink-0">
            {(isTr ? roleDef.labelTr : roleDef.labelEn).charAt(0).toLocaleUpperCase('tr-TR')}
          </div>
          {!isCollapsed && (
            <div className="flex flex-col min-w-0">
              <span className="text-xs font-semibold truncate text-foreground leading-tight">
                {isTr ? roleDef.labelTr : roleDef.labelEn}
              </span>
              <span className="text-[10px] text-emerald-700 dark:text-emerald-400 truncate">
                {isTr ? roleDef.kvkkPolicyTr : roleDef.kvkkPolicyEn}
              </span>
            </div>
          )}
        </div>
        
        <button onClick={handleLogout} className={cn("w-full flex items-center gap-2 px-2.5 py-1.5 text-xs font-medium text-muted-foreground hover:text-destructive rounded-lg transition-all", isCollapsed && "justify-center")}>
          <LogOut className="w-4 h-4" />
          {!isCollapsed && <span>{t.sidebar.logout}</span>}
        </button>
      </div>

      <DatabaseModal isOpen={isDbModalOpen} onClose={() => setIsDbModalOpen(false)} apiEndpoint={apiEndpoint} onMetaFetch={onDatabaseConnect} />
      <FhirImportModal
        isOpen={isFhirModalOpen}
        onClose={() => setIsFhirModalOpen(false)}
        apiEndpoint={apiEndpoint}
        hospitalRole={hospitalRole}
      />
    </aside>
  )
}

function NavItem({ icon: Icon, label, isActive, isCollapsed, onClick, badge, semanticColor = "primary" }: any) {
  const colorMap: Record<string, { bg: string, text: string, hoverText: string }> = {
    primary: { bg: 'bg-primary/10', text: 'text-primary', hoverText: 'group-hover:text-primary' },
    indigo: { bg: 'bg-indigo-500/10', text: 'text-indigo-400', hoverText: 'group-hover:text-indigo-400' },
    purple: { bg: 'bg-purple-500/10', text: 'text-purple-400', hoverText: 'group-hover:text-purple-400' },
    amber: { bg: 'bg-amber-500/10', text: 'text-amber-500', hoverText: 'group-hover:text-amber-500' },
    cyan: { bg: 'bg-cyan-500/10', text: 'text-cyan-600 dark:text-cyan-400', hoverText: 'group-hover:text-cyan-500' },
    emerald: { bg: 'bg-emerald-500/10', text: 'text-emerald-600 dark:text-emerald-400', hoverText: 'group-hover:text-emerald-500' },
  }
  const c = colorMap[semanticColor] || colorMap.primary
  return (
    <button onClick={onClick} className={cn('flex items-center gap-2.5 px-3 py-2 rounded-lg transition-all group w-full', isActive ? cn('font-semibold', c.bg, c.text) : 'text-muted-foreground hover:text-foreground hover:bg-secondary/30', isCollapsed && 'justify-center')}>
      <Icon className={cn("w-4 h-4 shrink-0 transition-colors", isActive ? c.text : cn("text-muted-foreground", c.hoverText))} />
      {!isCollapsed && <span className="text-xs">{label}</span>}
      {badge !== undefined && !isCollapsed && <span className={cn("ml-auto px-1.5 py-0.5 text-[10px] font-bold rounded-full", c.bg, c.text)}>{badge}</span>}
    </button>
  )
}
