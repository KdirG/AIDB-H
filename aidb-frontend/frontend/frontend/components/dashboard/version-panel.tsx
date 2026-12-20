'use client'

import React from 'react'
import { History, X, ArrowRight, ShieldCheck } from 'lucide-react'
import { useI18n } from '@/lib/i18n-context'

interface VersionRecord {
  [key: string]: any
}

interface VersionPanelProps {
  isOpen: boolean
  onClose: () => void
  historyData: VersionRecord[]
}

/**
 * AIDB-H Salt-Okunur Klinik Denetim Izi (Audit Trail) Zaman Cizelgesi.
 * Klinik kayitlarin degistirilemezligi (append-only) geregi geri yukleme (Restore)
 * butonu icermez; yalnizca kayit degisimlerinin yasal denetim izini gosterir.
 */
export function VersionPanel({ isOpen, onClose, historyData }: VersionPanelProps) {
  const { language } = useI18n()
  const isTr = language === 'tr'

  if (!isOpen) return null

  const formatDate = (dateStr: string) => {
    if (!dateStr) return isTr ? 'Geçmiş Sürüm' : 'Historical Version'
    if (dateStr.includes('9999')) return isTr ? 'Güncel Kayıt' : 'Current Record'
    return new Date(dateStr).toLocaleString(isTr ? 'tr-TR' : 'en-US')
  }

  return (
    <div className="fixed inset-0 z-[200] flex justify-end bg-black/40 backdrop-blur-sm animate-in fade-in duration-300">
      <div className="w-full max-w-md h-full bg-background border-l border-border shadow-2xl flex flex-col slide-in-from-right-full">
        {/* Baslik Alani */}
        <div className="flex items-center justify-between p-5 border-b border-border/50 bg-secondary/20">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
              <History className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-sm font-bold uppercase tracking-widest text-foreground">
                {isTr ? 'Klinik Denetim İzi' : 'Clinical Audit Trail'}
              </h2>
              <p className="text-[10px] text-muted-foreground uppercase mt-0.5">
                {isTr ? 'Salt-Okunur Sürüm Zaman Çizelgesi' : 'Read-Only Version Timeline'}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 rounded-lg hover:bg-secondary/80 text-muted-foreground transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Klinik Degistirilemezlik Bildirimi */}
        <div className="px-5 py-3 bg-emerald-500/5 border-b border-border/50 flex items-center gap-2 text-[11px] text-emerald-700 dark:text-emerald-300">
          <ShieldCheck className="w-4 h-4 shrink-0" />
          <span>
            {isTr
              ? 'Sağlık kayıtları salt-eklemeli (append-only) ilkesine tabidir; bu panel yalnızca denetim amaçlı salt-okunur görüntüleme sağlar.'
              : 'Clinical records are append-only; this panel provides a read-only audit view.'}
          </span>
        </div>

        {/* Zaman Cizelgesi */}
        <div className="flex-1 overflow-y-auto p-6 space-y-8 custom-scrollbar">
          {historyData.length === 0 && (
            <div className="text-center text-muted-foreground text-xs font-bold uppercase py-10 opacity-50">
              {isTr ? 'Denetim kaydı bulunamadı' : 'No audit records found'}
            </div>
          )}
          {historyData.map((record, index) => {
            const endTimeVal = String(record.SysEndTime || record.SYSENDTIME || '')
            const isCurrent = endTimeVal.includes('9999')
            const previousRecord = historyData[index + 1]

            const keysToCompare = Object.keys(record).filter(
              (k) => !['SysStartTime', 'SysEndTime', 'SYSSTARTTIME', 'SYSENDTIME', 'AuditOp', 'AUDITOP'].includes(k)
            )

            return (
              <div key={index} className="relative flex gap-4">
                <div className="flex flex-col items-center">
                  <div
                    className={`w-3 h-3 rounded-full z-10 ${
                      isCurrent ? 'bg-emerald-500 ring-4 ring-emerald-500/20' : 'bg-secondary border-2 border-border'
                    }`}
                  />
                  {index !== historyData.length - 1 && <div className="w-px h-full bg-border/50 -mt-1 -mb-1" />}
                </div>

                <div className="flex-1 pb-6">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-bold text-muted-foreground uppercase tracking-widest">
                      {formatDate(endTimeVal)}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-secondary text-[10px] font-bold uppercase text-muted-foreground">
                      {isCurrent
                        ? isTr
                          ? 'Aktif'
                          : 'Active'
                        : record.AuditOp || (isTr ? 'Arşiv' : 'Archive')}
                    </span>
                  </div>

                  <div
                    className={`p-4 rounded-xl border ${
                      isCurrent ? 'bg-emerald-500/5 border-emerald-500/20' : 'bg-secondary/20 border-border/50'
                    } shadow-sm space-y-3`}
                  >
                    <div className="flex flex-col gap-3">
                      {keysToCompare.map((key) => {
                        const currentVal = String(record[key] ?? 'NULL')
                        const oldVal = previousRecord ? String(previousRecord[key] ?? 'NULL') : null
                        const hasChanged = previousRecord && currentVal !== oldVal

                        return (
                          <div key={key} className="flex flex-col">
                            <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-wider mb-1">
                              {key}
                            </span>
                            {hasChanged ? (
                              <div className="flex items-center gap-2 text-xs">
                                <span className="text-rose-500 line-through opacity-75 bg-rose-500/10 px-1.5 py-0.5 rounded font-bold tracking-tight">
                                  {oldVal}
                                </span>
                                <ArrowRight className="w-3 h-3 text-muted-foreground" />
                                <span className="text-emerald-600 dark:text-emerald-400 font-bold bg-emerald-500/10 px-1.5 py-0.5 rounded tracking-tight">
                                  {currentVal}
                                </span>
                              </div>
                            ) : (
                              <span className="text-xs text-foreground font-bold tracking-tight">{currentVal}</span>
                            )}
                          </div>
                        )
                      })}
                    </div>
                  </div>
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
