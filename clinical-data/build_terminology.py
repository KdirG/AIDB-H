"""
Generates an expanded 100-entry bilingual (TR/EN) ICD-10 & SNOMED-CT medical terminology
dictionary at clinical-data/medical_terminology.json for AIDB-H Medical RAG.
"""

import json
import os

TERMS = [
    # Endokrinoloji (10)
    ("E11", "44054006", "Type 2 diabetes mellitus", "Tip 2 diabetes mellitus (Şeker hastalığı)", "Endokrinoloji", ["diyabet", "tip 2 diyabet", "şeker hastalığı", "seker hastaligi", "diabetes", "type 2 diabetes", "t2dm", "hiperglisemi"]),
    ("E10", "46635009", "Type 1 diabetes mellitus", "Tip 1 diabetes mellitus", "Endokrinoloji", ["tip 1 diyabet", "insüline bağımlı diyabet", "type 1 diabetes", "t1dm"]),
    ("E03", "40930008", "Other hypothyroidism", "Hipotiroidizm", "Endokrinoloji", ["hipotiroidi", "hipotiroidizm", "tiroid yetmezliği", "hypothyroidism", "haşimato", "hashimoto"]),
    ("E05", "34486009", "Thyrotoxicosis (Hyperthyroidism)", "Hipertiroidizm (Zehirli guatr)", "Endokrinoloji", ["hipertiroidi", "hipertiroidizm", "zehirli guatr", "graves", "hyperthyroidism"]),
    ("E04", "3716002", "Other nontoxic goiter", "Nontoksik guatr", "Endokrinoloji", ["guatr", "tiroid nodülü", "goiter", "thyroid nodule"]),
    ("E66", "414916001", "Overweight and obesity", "Obezite", "Endokrinoloji", ["obezite", "aşırı kilo", "morbid obezite", "obesity"]),
    ("E78", "55822004", "Disorders of lipoprotein metabolism (Hyperlipidemia)", "Hiperlipidemi (Yüksek kolesterol)", "Endokrinoloji", ["kolesterol", "yüksek kolesterol", "hiperlipidemi", "dislipidemi", "hyperlipidemia", "high cholesterol"]),
    ("E55", "34713006", "Vitamin D deficiency", "D vitamini eksikliği", "Endokrinoloji", ["d vitamini eksikliği", "vitamin d deficiency", "d vit eksikliği"]),
    ("E28", "69878008", "Polycystic ovarian syndrome", "Polikistik over sendromu (PKOS)", "Endokrinoloji", ["pkos", "pcos", "polikistik over", "polycystic ovary"]),
    ("E27", "363732003", "Adrenal insufficiency (Addison disease)", "Adrenal yetmezlik (Addison)", "Endokrinoloji", ["addison", "adrenal yetmezlik", "böbrek üstü bezi yetmezliği", "adrenal insufficiency"]),

    # Kardiyoloji (12)
    ("I10", "59621000", "Essential (primary) hypertension", "Esansiyel (primer) hipertansiyon", "Kardiyoloji", ["hipertansiyon", "yüksek tansiyon", "yuksek tansiyon", "hypertension", "ht", "high blood pressure"]),
    ("I21", "57054005", "Acute myocardial infarction", "Akut miyokard enfarktüsü (Kalp krizi)", "Kardiyoloji", ["kalp krizi", "miyokard enfarktüsü", "ami", "myocardial infarction", "heart attack", "stemi", "nstemi"]),
    ("I20", "194828000", "Angina pectoris", "Angina pektoris (Göğüs ağrısı)", "Kardiyoloji", ["angina", "anjina", "göğüs ağrısı", "koroner ağrı", "angina pectoris"]),
    ("I25", "53741008", "Chronic ischemic heart disease", "Kronik iskemik kalp hastalığı (Koroner arter)", "Kardiyoloji", ["koroner arter hastalığı", "kah", "iskemik kalp", "coronary artery disease", "cad"]),
    ("I50", "84114007", "Heart failure", "Kalp yetmezliği", "Kardiyoloji", ["kalp yetmezliği", "kalp yetmezligi", "konjestif kalp yetmezliği", "heart failure", "chf"]),
    ("I48", "49436004", "Atrial fibrillation and flutter", "Atriyal fibrilasyon ve flutter", "Kardiyoloji", ["atriyal fibrilasyon", "ritim bozukluğu", "afib", "atrial fibrillation", "aritmi"]),
    ("I26", "59282003", "Pulmonary embolism", "Pulmoner emboli (Akciğer pıhtısı)", "Kardiyoloji", ["pulmoner emboli", "akciğer embolisi", "pıhtı atması", "pulmonary embolism"]),
    ("I80", "128053003", "Deep vein thrombosis (DVT)", "Derin ven trombozu (DVT)", "Kardiyoloji", ["derin ven trombozu", "dvt", "bacak pıhtısı", "deep vein thrombosis"]),
    ("I35", "60573004", "Nonrheumatic aortic valve stenosis", "Aort darlığı (Aort stenozu)", "Kardiyoloji", ["aort darlığı", "aort stenozu", "aortic stenosis"]),
    ("I34", "48724000", "Mitral valve insufficiency", "Mitral kapak yetmezliği", "Kardiyoloji", ["mitral yetmezlik", "mitral kapak", "mitral regurgitation"]),
    ("I40", "50920009", "Acute myocarditis", "Akut miyokardit (Kalp kası iltihabı)", "Kardiyoloji", ["miyokardit", "kalp kası iltihabı", "myocarditis"]),
    ("I30", "3238004", "Acute pericarditis", "Akut perikardit (Kalp zarı iltihabı)", "Kardiyoloji", ["perikardit", "kalp zarı iltihabı", "pericarditis"]),

    # Göğüs Hastalıkları (10)
    ("J18", "233604007", "Pneumonia, unspecified organism", "Pnömoni (Zatürre)", "Göğüs Hastalıkları", ["pnömoni", "pnomoni", "zatürre", "zaturre", "akciğer enfeksiyonu", "pneumonia"]),
    ("J44", "13645005", "Chronic obstructive pulmonary disease (COPD)", "Kronik obstrüktif akciğer hastalığı (KOAH)", "Göğüs Hastalıkları", ["koah", "copd", "kronik obstrüktif akciğer", "amfizem", "kronik bronşit"]),
    ("J45", "195967001", "Asthma", "Astım", "Göğüs Hastalıkları", ["astım", "astim", "bronşiyal astım", "asthma"]),
    ("J20", "10509002", "Acute bronchitis", "Akut bronşit", "Göğüs Hastalıkları", ["bronşit", "akut bronşit", "bronchitis"]),
    ("J06", "54150009", "Acute upper respiratory infection", "Üst solunum yolu enfeksiyonu (ÜSYE)", "Göğüs Hastalıkları", ["üsye", "soğuk algınlığı", "üst solunum yolu enfeksiyonu", "upper respiratory infection", "uri"]),
    ("J10", "6142004", "Influenza (Seasonal flu)", "İnfluenza (Grip)", "Göğüs Hastalıkları", ["grip", "influenza", "flu"]),
    ("U07", "840539006", "COVID-19", "COVID-19 (Koronavirüs)", "Göğüs Hastalıkları", ["covid", "covid-19", "koronavirüs", "coronavirus", "sars-cov-2"]),
    ("J90", "60046008", "Pleural effusion", "Plevral efüzyon (Akciğerde sıvı toplanması)", "Göğüs Hastalıkları", ["plevral efüzyon", "akciğerde sıvı", "pleural effusion"]),
    ("J93", "36118008", "Pneumothorax", "Pnömotoraks (Akciğer sönmesi)", "Göğüs Hastalıkları", ["pnömotoraks", "akciğer sönmesi", "pneumothorax"]),
    ("G47", "73430006", "Sleep apnea", "Uyku apnesi", "Göğüs Hastalıkları", ["uyku apnesi", "horlama", "sleep apnea", "osas"]),

    # Nöroloji (10)
    ("I63", "422504002", "Cerebral infarction (Ischemic stroke)", "Serebral enfarktüs (İskemik inme / Felç)", "Nöroloji", ["inme", "felç", "felc", "iskemik inme", "serebral enfarktüs", "stroke", "svo"]),
    ("I61", "274100004", "Intracerebral hemorrhage", "Beyin kanaması (İntraserebral hemoraji)", "Nöroloji", ["beyin kanaması", "hemorajik inme", "intracerebral hemorrhage"]),
    ("G40", "84757009", "Epilepsy and recurrent seizures", "Epilepsi (Sara)", "Nöroloji", ["epilepsi", "sara", "nöbet", "epilepsy", "seizure"]),
    ("G43", "37796009", "Migraine", "Migren", "Nöroloji", ["migren", "şiddetli baş ağrısı", "migraine"]),
    ("G20", "49049000", "Parkinson disease", "Parkinson hastalığı", "Nöroloji", ["parkinson", "titreme hastalığı", "parkinson disease"]),
    ("G30", "26929004", "Alzheimer disease", "Alzheimer hastalığı (Demans)", "Nöroloji", ["alzheimer", "demans", "bunama", "dementia"]),
    ("G35", "24700007", "Multiple sclerosis (MS)", "Multipl skleroz (MS)", "Nöroloji", ["multipl skleroz", "ms hastalığı", "multiple sclerosis"]),
    ("G62", "42658009", "Polyneuropathy", "Polinöropati (Sinir hasarı)", "Nöroloji", ["nöropati", "polinöropati", "diyabetik nöropati", "polyneuropathy"]),
    ("G56", "57406009", "Carpal tunnel syndrome", "Karpal tünel sendromu", "Nöroloji", ["karpal tünel", "el bileği sinir sıkışması", "carpal tunnel"]),
    ("G03", "7180009", "Meningitis", "Menenjit (Beyin zarı iltihabı)", "Nöroloji", ["menenjit", "beyin zarı iltihabı", "meningitis"]),

    # Nefroloji & Üroloji (8)
    ("N18", "709044004", "Chronic kidney disease (CKD)", "Kronik böbrek yetmezliği (KBY)", "Nefroloji", ["böbrek yetmezliği", "bobrek yetmezligi", "kronik böbrek hastalığı", "kby", "ckd", "chronic kidney disease"]),
    ("N17", "14669001", "Acute kidney failure (AKI)", "Akut böbrek hasarı (ABH)", "Nefroloji", ["akut böbrek yetmezliği", "akut böbrek hasarı", "aki", "acute kidney injury"]),
    ("N20", "95570007", "Calculus of kidney (Nephrolithiasis)", "Böbrek taşı (Nefrolitiazis)", "Üroloji", ["böbrek taşı", "bobrek tasi", "nefrolitiazis", "kidney stone"]),
    ("N39", "68566005", "Urinary tract infection (UTI)", "İdrar yolu enfeksiyonu (İYE)", "Üroloji", ["idrar yolu enfeksiyonu", "iye", "uti", "sistit", "urinary tract infection"]),
    ("N40", "266569009", "Benign prostatic hyperplasia (BPH)", "Benign prostat hiperplazisi (Prostat büyümesi)", "Üroloji", ["prostat büyümesi", "bph", "benign prostat", "prostatic hyperplasia"]),
    ("N10", "36689008", "Acute pyelonephritis", "Akut piyelonefrit (Böbrek enfeksiyonu)", "Nefroloji", ["piyelonefrit", "böbrek enfeksiyonu", "pyelonephritis"]),
    ("N04", "52254009", "Nephrotic syndrome", "Nefrotik sendrom", "Nefroloji", ["nefrotik sendrom", "proteinüri", "nephrotic syndrome"]),
    ("N13", "7163005", "Hydronephrosis", "Hidronefroz (Böbrek genişlemesi)", "Üroloji", ["hidronefroz", "hydronephrosis"]),

    # Gastroenteroloji & Genel Cerrahi (10)
    ("K21", "235595009", "Gastro-esophageal reflux disease (GERD)", "Gastroözofageal reflü hastalığı (GÖRH)", "Gastroenteroloji", ["reflü", "reflu", "görh", "gerd", "mide yanması"]),
    ("K29", "4556007", "Gastritis and duodenitis", "Gastrit ve duodenit", "Gastroenteroloji", ["gastrit", "mide iltihabı", "gastritis"]),
    ("K25", "397825006", "Gastric ulcer", "Mide ülseri (Peptik ülser)", "Gastroenteroloji", ["ülser", "mide ülseri", "peptik ülser", "gastric ulcer", "peptic ulcer"]),
    ("K80", "266474003", "Cholelithiasis (Gallstones)", "Kolelitiazis (Safra kesesi taşı)", "Genel Cerrahi", ["safra taşı", "safra kesesi taşı", "kolelitiazis", "gallstones"]),
    ("K81", "76581006", "Cholecystitis", "Kolesistit (Safra kesesi iltihabı)", "Genel Cerrahi", ["kolesistit", "safra kesesi iltihabı", "cholecystitis"]),
    ("K35", "74400008", "Acute appendicitis", "Akut apandisit", "Genel Cerrahi", ["apandisit", "akut apandisit", "appendicitis"]),
    ("K85", "197456007", "Acute pancreatitis", "Akut pankreatit", "Gastroenteroloji", ["pankreatit", "pankreas iltihabı", "pancreatitis"]),
    ("K74", "19943007", "Fibrosis and cirrhosis of liver", "Karaciğer sirozu", "Gastroenteroloji", ["siroz", "karaciğer sirozu", "cirrhosis"]),
    ("K76", "197321007", "Non-alcoholic fatty liver disease (NAFLD)", "Karaciğer yağlanması (Hepatosteatoz)", "Gastroenteroloji", ["karaciğer yağlanması", "hepatosteatoz", "fatty liver", "nafld"]),
    ("K50", "34000006", "Crohn disease", "Crohn hastalığı", "Gastroenteroloji", ["crohn", "inflamatuar bağırsak", "crohn disease"]),

    # Hematoloji & Onkoloji (10)
    ("D50", "87522002", "Iron deficiency anemia", "Demir eksikliği anemisi", "Hematoloji", ["anemi", "kansızlık", "demir eksikliği", "iron deficiency anemia", "anemia"]),
    ("D51", "234347009", "Vitamin B12 deficiency anemia", "B12 vitamini eksikliği anemisi", "Hematoloji", ["b12 eksikliği", "megaloblastik anemi", "b12 deficiency"]),
    ("D56", "40108008", "Thalassemia", "Talasemi (Akdeniz anemisi)", "Hematoloji", ["talasemi", "akdeniz anemisi", "thalassemia"]),
    ("C34", "254637007", "Malignant neoplasm of bronchus and lung", "Akciğer kanseri", "Onkoloji", ["akciğer kanseri", "lung cancer", "akciğer tümörü"]),
    ("C50", "254837009", "Malignant neoplasm of breast", "Meme kanseri", "Onkoloji", ["meme kanseri", "breast cancer", "meme tümörü"]),
    ("C18", "363406005", "Malignant neoplasm of colon", "Kolon kanseri (Kalın bağırsak kanseri)", "Onkoloji", ["kolon kanseri", "bağırsak kanseri", "colon cancer", "kolorektal kanser"]),
    ("C61", "399068003", "Malignant neoplasm of prostate", "Prostat kanseri", "Onkoloji", ["prostat kanseri", "prostate cancer"]),
    ("C91", "91857003", "Lymphoid leukemia", "Lösemi (Kan kanseri)", "Hematoloji", ["lösemi", "kan kanseri", "leukemia"]),
    ("C85", "118600007", "Non-Hodgkin lymphoma", "Lenfoma (Lenf kanseri)", "Hematoloji", ["lenfoma", "lenf kanseri", "lymphoma"]),
    ("D69", "302215000", "Thrombocytopenia", "Trombositopeni (Düşük trombosit)", "Hematoloji", ["trombositopeni", "düşük trombosit", "thrombocytopenia"]),

    # Ortopedi & Romatoloji (8)
    ("M17", "239873007", "Osteoarthritis of knee", "Diz osteoartriti (Diz kireçlenmesi)", "Ortopedi", ["kireçlenme", "diz kireçlenmesi", "osteoartrit", "gonartroz", "osteoarthritis"]),
    ("M51", "73589001", "Lumbar intervertebral disc disorder", "Bel fıtığı (Lomber disk hernisi)", "Ortopedi", ["bel fıtığı", "lomber disk hernisi", "disc herniation", "herniated disc"]),
    ("M81", "64859006", "Osteoporosis without fracture", "Osteoporoz (Kemik erimesi)", "Ortopedi", ["osteoporoz", "kemik erimesi", "osteoporosis"]),
    ("M05", "69896004", "Rheumatoid arthritis", "Romatoid artrit (İltihaplı eklem romatizması)", "Romatoloji", ["romatoid artrit", "eklem romatizması", "rheumatoid arthritis"]),
    ("M45", "9631008", "Ankylosing spondylitis", "Ankilozan spondilit", "Romatoloji", ["ankilozan spondilit", "ankylosing spondylitis"]),
    ("M10", "90560007", "Gout", "Gut hastalığı", "Romatoloji", ["gut", "gut hastalığı", "ürik asit yüksekliği", "gout"]),
    ("M32", "55464009", "Systemic lupus erythematosus (SLE)", "Sistemik lupus eritematozus (SLE)", "Romatoloji", ["lupus", "sle", "systemic lupus"]),
    ("S72", "71620000", "Fracture of femur", "Femur kırığı (Kalça kırığı)", "Ortopedi", ["kalça kırığı", "femur kırığı", "hip fracture", "femur fracture"]),

    # Enfeksiyon Hastalıkları & Yoğun Bakım (8)
    ("A41", "91302008", "Other sepsis", "Sepsis (Kan zehirlenmesi)", "Yoğun Bakım", ["sepsis", "septik şok", "kan zehirlenmesi", "septic shock"]),
    ("A15", "56717001", "Respiratory tuberculosis", "Tüberküloz (Verem)", "Enfeksiyon", ["tüberküloz", "verem", "tuberculosis", "tbc"]),
    ("B18", "61977001", "Chronic viral hepatitis B", "Kronik Hepatit B", "Enfeksiyon", ["hepatit b", "hbv", "hepatitis b"]),
    ("B17", "50711007", "Acute hepatitis C", "Hepatit C", "Enfeksiyon", ["hepatit c", "hcv", "hepatitis c"]),
    ("A09", "25374005", "Infectious gastroenteritis", "Akut gastroenterit (İshal)", "Enfeksiyon", ["gastroenterit", "ishal", "mide üşütmesi", "gastroenteritis"]),
    ("L03", "128045006", "Cellulitis", "Selülit (Yumuşak doku enfeksiyonu)", "Enfeksiyon", ["selülit enfeksiyonu", "yumuşak doku enfeksiyonu", "cellulitis"]),
    ("B02", "4740000", "Herpes zoster (Shingles)", "Zona (Herpes zoster)", "Enfeksiyon", ["zona", "herpes zoster", "shingles"]),
    ("T78", "39579001", "Anaphylactic shock", "Anafilaksi (Alerjik şok)", "Acil Tıp", ["anafilaksi", "alerjik şok", "anaphylaxis"]),

    # Psikiyatri, Dermatoloji, KBB, Göz, Kadın Doğum (14)
    ("F32", "35489007", "Depressive episode", "Depresif nöbet (Depresyon)", "Psikiyatri", ["depresyon", "depresif nöbet", "major depresyon", "depression"]),
    ("F41", "197480006", "Other anxiety disorders", "Anksiyete bozukluğu (Panik atak)", "Psikiyatri", ["anksiyete", "kaygı bozukluğu", "panik atak", "anxiety", "panic disorder"]),
    ("F31", "13746004", "Bipolar affective disorder", "Bipolar bozukluk", "Psikiyatri", ["bipolar", "manik depresif", "bipolar disorder"]),
    ("F20", "58214004", "Schizophrenia", "Şizofreni", "Psikiyatri", ["şizofreni", "sizofreni", "schizophrenia"]),
    ("L20", "24079001", "Atopic dermatitis (Eczema)", "Atopik dermatit (Egzama)", "Dermatoloji", ["egzama", "atopik dermatit", "eczema", "atopic dermatitis"]),
    ("L40", "9014002", "Psoriasis", "Psoriazis (Sedef hastalığı)", "Dermatoloji", ["sedef", "sedef hastalığı", "psoriazis", "psoriasis"]),
    ("L50", "126485001", "Urticaria (Hives)", "Ürtiker (Kurdeşen)", "Dermatoloji", ["ürtiker", "kurdeşen", "urticaria", "hives"]),
    ("H25", "193570009", "Age-related cataract", "Katarakt", "Göz Hastalıkları", ["katarakt", "cataract"]),
    ("H40", "23986001", "Glaucoma", "Glokom (Göz tansiyonu)", "Göz Hastalıkları", ["glokom", "göz tansiyonu", "glaucoma"]),
    ("H66", "194281003", "Otitis media", "Orta kulak iltihabı (Otit)", "KBB", ["orta kulak iltihabı", "kulak enfeksiyonu", "otit", "otitis media"]),
    ("J32", "40055000", "Chronic sinusitis", "Kronik sinüzit", "KBB", ["sinüzit", "kronik sinüzit", "sinusitis"]),
    ("J03", "90176007", "Acute tonsillitis", "Akut tonsillit (Bademcik iltihabı)", "KBB", ["tonsillit", "bademcik iltihabı", "tonsillitis"]),
    ("O14", "398254007", "Pre-eclampsia", "Preeklampsi (Gebelik zehirlenmesi)", "Kadın Doğum", ["preeklampsi", "gebelik zehirlenmesi", "preeclampsia"]),
    ("O24", "11687002", "Gestational diabetes mellitus", "Gestasyonel diyabet (Gebelik şekeri)", "Kadın Doğum", ["gebelik şekeri", "gestasyonel diyabet", "gestational diabetes"]),
]

out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "medical_terminology.json")
records = [
    {
        "icd10_code": code,
        "snomed_code": snomed,
        "title_en": en,
        "title_tr": tr,
        "category": cat,
        "synonyms": syns,
    }
    for code, snomed, en, tr, cat, syns in TERMS
]

with open(out_path, "w", encoding="utf-8") as f:
    json.dump(records, f, ensure_ascii=False, indent=2)

print(f"[AIDB-H Terminology] Wrote {len(records)} ICD-10/SNOMED-CT clinical terms to {out_path}")
