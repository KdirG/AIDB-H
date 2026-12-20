export type HospitalRole =
  | 'doctor'
  | 'researcher'
  | 'lab_specialist'
  | 'pharmacist'
  | 'executive'
  | 'admin'

export type DepartmentDbId =
  | 'auto'
  | 'hbys'
  | 'lis'
  | 'pharmacy'
  | 'radiology'
  | 'finance'
  | 'cdw'

export interface RoleDefinition {
  id: HospitalRole
  labelTr: string
  labelEn: string
  shortTr: string
  kvkkPolicyTr: string
  kvkkPolicyEn: string
  allowedDbs: Exclude<DepartmentDbId, 'auto'>[]
  canIngestNote: boolean
  canIngestSynthea: boolean
  canManageDba: boolean
}

export const HOSPITAL_ROLES: Record<HospitalRole, RoleDefinition> = {
  doctor: {
    id: 'doctor',
    labelTr: 'Hekim / Klinisyen',
    labelEn: 'Physician / Clinician',
    shortTr: 'Hekim',
    kvkkPolicyTr: 'Yetkili Klinik Görünüm',
    kvkkPolicyEn: 'Authorized Clinical Access',
    allowedDbs: ['hbys', 'lis', 'radiology'],
    canIngestNote: true,
    canIngestSynthea: true,
    canManageDba: false,
  },
  researcher: {
    id: 'researcher',
    labelTr: 'Klinik Araştırmacı',
    labelEn: 'Clinical Researcher',
    shortTr: 'Araştırmacı',
    kvkkPolicyTr: 'Tam Anonimleştirme (KVKK)',
    kvkkPolicyEn: 'Full Anonymization',
    allowedDbs: ['cdw', 'lis', 'hbys'],
    canIngestNote: false,
    canIngestSynthea: true,
    canManageDba: false,
  },
  lab_specialist: {
    id: 'lab_specialist',
    labelTr: 'Laboratuvar Uzmanı',
    labelEn: 'Lab Specialist',
    shortTr: 'Laborant',
    kvkkPolicyTr: 'Hasta Kimliği Maskeli',
    kvkkPolicyEn: 'Patient Identity Masked',
    allowedDbs: ['lis', 'hbys'],
    canIngestNote: false,
    canIngestSynthea: false,
    canManageDba: false,
  },
  pharmacist: {
    id: 'pharmacist',
    labelTr: 'Eczacı / İlaç Yönetimi',
    labelEn: 'Pharmacist',
    shortTr: 'Eczacı',
    kvkkPolicyTr: 'TCKN & İletişim Maskeli',
    kvkkPolicyEn: 'ID & Contact Masked',
    allowedDbs: ['pharmacy', 'lis'],
    canIngestNote: false,
    canIngestSynthea: false,
    canManageDba: false,
  },
  executive: {
    id: 'executive',
    labelTr: 'Başhekimlik / Yönetici',
    labelEn: 'Hospital Executive',
    shortTr: 'Yönetici',
    kvkkPolicyTr: 'Tam Anonimleştirme (Salt Okunur)',
    kvkkPolicyEn: 'Full Anonymization (Read-Only)',
    allowedDbs: ['finance', 'cdw'],
    canIngestNote: false,
    canIngestSynthea: false,
    canManageDba: false,
  },
  admin: {
    id: 'admin',
    labelTr: 'Sistem Yöneticisi (DBA)',
    labelEn: 'System Admin (DBA)',
    shortTr: 'Admin DBA',
    kvkkPolicyTr: 'Kör DBA İlkesi (Klinik Veri Gizli)',
    kvkkPolicyEn: 'Blind DBA Principle',
    allowedDbs: ['hbys', 'lis', 'pharmacy', 'radiology', 'finance', 'cdw'],
    canIngestNote: false,
    canIngestSynthea: false,
    canManageDba: true,
  },
}

export interface DepartmentDbDef {
  id: DepartmentDbId
  labelTr: string
  labelEn: string
  schemaName?: string
}

export const DEPARTMENT_DBS: DepartmentDbDef[] = [
  { id: 'auto', labelTr: 'Otomatik (Tüm Yetkili Sistemler)', labelEn: 'Auto (All Authorized)' },
  { id: 'hbys', labelTr: 'HBYS (Klinik & Tanı)', labelEn: 'HBYS (Clinical)', schemaName: 'hbys' },
  { id: 'lis', labelTr: 'Laboratuvar (LIS)', labelEn: 'Laboratory (LIS)', schemaName: 'lis' },
  { id: 'pharmacy', labelTr: 'Eczane & Stok', labelEn: 'Pharmacy & Stock', schemaName: 'pharmacy' },
  { id: 'radiology', labelTr: 'Radyoloji (PACS)', labelEn: 'Radiology (PACS)', schemaName: 'radiology' },
  { id: 'finance', labelTr: 'Finans & SGK', labelEn: 'Finance & Billing', schemaName: 'finance' },
  { id: 'cdw', labelTr: 'Klinik Veri Ambarı (CDW)', labelEn: 'Clinical Warehouse (CDW)', schemaName: 'cdw' },
]

export interface QuickPromptItem {
  labelTr: string
  labelEn: string
  promptTr: string
  promptEn: string
}

export const QUICK_PROMPTS_BY_DB: Record<DepartmentDbId, QuickPromptItem[]> = {
  auto: [
    {
      labelTr: 'Tip 2 Diyabet Hastaları',
      labelEn: 'Type 2 Diabetes Patients',
      promptTr: 'Tip 2 diyabet tanısı alan hastaları, bölümlerini ve taburcu durumlarını listele',
      promptEn: 'List patients diagnosed with Type 2 diabetes along with department and discharge status',
    },
    {
      labelTr: 'Panik Lab Sonuçları',
      labelEn: 'Panic Lab Results',
      promptTr: 'Panik değer veren laboratuvar sonuçlarını en yüksekten sırala',
      promptEn: 'List panic laboratory results ordered by highest value',
    },
    {
      labelTr: 'Bölüm Maliyet Analizi',
      labelEn: 'Department Cost Analysis',
      promptTr: 'Bölümlere göre ortalama yatış maliyeti ve vaka sayısını getir',
      promptEn: 'Show average cost and case count by department',
    },
  ],
  hbys: [
    {
      labelTr: 'Diyabet + Hipertansiyon',
      labelEn: 'Diabetes + Hypertension',
      promptTr: 'hbys şemasında Tip 2 diyabet ve hipertansiyon tanılı hastaları ve yatış bölümlerini getir',
      promptEn: 'List patients with Type 2 diabetes and hypertension in hbys schema',
    },
    {
      labelTr: 'En Sık ICD-10 Tanıları',
      labelEn: 'Top ICD-10 Diagnoses',
      promptTr: 'hbys.diagnoses_icd tablosunda en sık görülen ICD-10 tanılarını sayılarıyla sırala',
      promptEn: 'Rank the most frequent ICD-10 diagnoses in hbys.diagnoses_icd',
    },
    {
      labelTr: 'Bölüm Yatış Dağılımı',
      labelEn: 'Admissions by Department',
      promptTr: 'hbys.admissions tablosunda bölümlere göre yatış sayılarını ve taburcu durumlarını grupla',
      promptEn: 'Group admissions by department and discharge status in hbys.admissions',
    },
  ],
  lis: [
    {
      labelTr: 'Panik Biyokimya Değerleri',
      labelEn: 'Panic Lab Values',
      promptTr: 'lis.lab_results tablosunda panik değer (is_panic = true) veren laboratuvar sonuçlarını listele',
      promptEn: 'List all panic lab results (is_panic = true) in lis.lab_results',
    },
    {
      labelTr: 'Kritik Lab Kit Stokları',
      labelEn: 'Low Lab Kit Inventory',
      promptTr: 'lis.lab_kit_inventory tablosunda stok miktarı minimum eşiğin altına düşen kitleri ve son kullanma tarihlerini göster',
      promptEn: 'Show lab kits in lis.lab_kit_inventory where stock_count is below min_threshold',
    },
    {
      labelTr: 'Ortalama HbA1c & CRP',
      labelEn: 'Average HbA1c & CRP',
      promptTr: 'lis.lab_results tablosunda test adına göre ortalama, en düşük ve en yüksek değerleri hesapla',
      promptEn: 'Calculate average, min, and max values by test_name in lis.lab_results',
    },
  ],
  pharmacy: [
    {
      labelTr: 'Kritik İlaç Stokları',
      labelEn: 'Critical Drug Stock',
      promptTr: 'pharmacy.pharmacy_stock tablosunda kritik stok seviyesinin altına düşen ilaçları göster',
      promptEn: 'Show drugs in pharmacy.pharmacy_stock below critical_level',
    },
    {
      labelTr: 'Yüksek Riskli Etkileşimler',
      labelEn: 'High-Severity Interactions',
      promptTr: 'pharmacy.drug_interactions tablosunda YÜKSEK şiddetli ilaç etkileşimlerini ve uyarı metinlerini listele',
      promptEn: 'List high-severity drug interactions and warnings in pharmacy.drug_interactions',
    },
    {
      labelTr: 'En Çok Reçetelenen İlaçlar',
      labelEn: 'Most Prescribed Drugs',
      promptTr: 'pharmacy.prescriptions tablosunda en sık reçete edilen ilaçları sayılarıyla sırala',
      promptEn: 'Rank the most prescribed drugs in pharmacy.prescriptions',
    },
  ],
  radiology: [
    {
      labelTr: 'Modalite Dağılımı (BT/MR)',
      labelEn: 'Modality Distribution',
      promptTr: 'radiology.radiology_reports tablosunda görüntüleme türüne (modality) göre rapor sayılarını getir',
      promptEn: 'Count radiology reports by modality in radiology.radiology_reports',
    },
    {
      labelTr: 'Toraks BT Bulguları',
      labelEn: 'Thorax CT Findings',
      promptTr: 'radiology.radiology_reports tablosunda BT modalitesindeki tüm raporların bölge ve sonuç (impression) özetlerini listele',
      promptEn: 'List body_part and impression for all BT reports in radiology.radiology_reports',
    },
    {
      labelTr: 'Kraniyal MR / İnme Raporları',
      labelEn: 'Brain MRI Reports',
      promptTr: 'radiology.radiology_reports tablosunda MR çekimlerini ve radyoloji sonuçlarını getir',
      promptEn: 'List all MRI reports and impressions in radiology.radiology_reports',
    },
  ],
  finance: [
    {
      labelTr: 'Bölüm Maliyet & SGK Payı',
      labelEn: 'Department Cost & SGK Share',
      promptTr: 'finance.billing_records tablosunda bölümlere göre toplam maliyet, SGK karşılama tutarı ve hasta payını hesapla',
      promptEn: 'Calculate total_cost, sgk_coverage, and patient_share by department in finance.billing_records',
    },
    {
      labelTr: 'Ödeme Durumu Dağılımı',
      labelEn: 'Payment Status Breakdown',
      promptTr: 'finance.billing_records tablosunda ödeme durumuna (payment_status) göre fatura sayısı ve toplam tutarı getir',
      promptEn: 'Group billing records by payment_status with count and total_cost',
    },
    {
      labelTr: 'En Yüksek 10 Fatura',
      labelEn: 'Top 10 Highest Bills',
      promptTr: 'finance.billing_records tablosunda en yüksek maliyetli ilk 10 faturayı listele',
      promptEn: 'List the top 10 highest billing records in finance.billing_records',
    },
  ],
  cdw: [
    {
      labelTr: 'Yaş Grubuna Göre HbA1c',
      labelEn: 'Avg HbA1c by Age Group',
      promptTr: 'cdw.anonymized_cohort tablosunda yaş gruplarına göre ortalama HbA1c, ortalama yatış süresi ve ortalama maliyeti getir',
      promptEn: 'Show average HbA1c, length of stay, and cost by age_group in cdw.anonymized_cohort',
    },
    {
      labelTr: 'Şehir Bazlı Epidemiyoloji',
      labelEn: 'City Epidemiology',
      promptTr: 'cdw.anonymized_cohort tablosunda şehirlere göre vaka sayısı ve toplam maliyeti sırala',
      promptEn: 'Rank cities by case count and total_cost in cdw.anonymized_cohort',
    },
    {
      labelTr: 'Tanı Bazlı Yatış Süresi',
      labelEn: 'Length of Stay by Diagnosis',
      promptTr: 'cdw.anonymized_cohort tablosunda ICD-10 tanısına göre ortalama yatış gün sayısını en uzundan kısaya sırala',
      promptEn: 'Rank ICD-10 diagnoses by average length_of_stay_days descending in cdw.anonymized_cohort',
    },
  ],
}
