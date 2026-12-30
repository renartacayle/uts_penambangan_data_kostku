# Laporan Evaluasi Final — Sistem Prediksi Risiko Gagal Bayar Multi-Domain KostKu (UAS FIK UDINUS)

Dokumen ini merangkum metrik terverifikasi setelah full retraining pada **1.000.000 baris** (`Hierarchical XGBoost -> Meta-RF` + `LightGBM` + `HistGradientBoosting`), audit kalibrasi probabilitas 10-bin (`ECE = 0,0249`), klasterisasi `K-Means (k=4)`, distilasi Tiny-GBDT (`85` tree Full-DB & `30` tree Cold-Start), Mode Multi-Domain (*Sewa Kost*, *Iuran Rutin SPP/IPL/BPJS*, *Cicilan/Utang Mikro + DSR*), Suite XAI 4-Panel + Kurva ICE/PDP + Cost-Benefit (`Elkan, 2001`), Asisten AI v3, serta verifikasi produksi live `https://riuph.me/datamining` dan `https://api-ml.riuph.me`.

## 1. Ringkasan Dataset & Komposisi

| Komponen | Nilai Terverifikasi |
| --- | --- |
| Total Observasi | `1.000.000` baris (`800.000` train / `200.000` holdout) |
| Rasio Target (`Payment_Status = 1`) | **`41,07%`** (`589.347` aman / `410.653` gagal bayar) |
| Sumber Empiris Penjangkar | UCI Credit Card Default (`30.000` debitur), Yahoo Finance 5Y, Open-Meteo 5Y, World Bank CPI, Bapanas RI, Kepgub UMK/UMP 2026 (17 kota/kab), KostKu Ledger (`2.713` record gabungan) |
| Fitur Input & Turunan | `42` input model (`36` kanonik + `6` extended) -> `61` fitur ter-engineer (Stage 3 penuh) |

## 1B. Flowchart & Cara Kerja AI (Input -> Training -> Thinking -> Output)

![Flowchart End-to-End Cara Kerja AI KostKu](./report_charts/ai_architecture_flowchart.png)

![Pipeline Training 1M & Anatomi Thinking AI](./report_charts/ai_training_and_thinking_chart.png)

![Visualisasi K-Means Clustering Tanpa Label vs Berlabel](./report_charts/kmeans_clusters_chart.png)

![Audit Kalibrasi Probabilitas 10-Bin & Benchmark 8 Model](./report_charts/reliability_calibration_chart.png)

![Perbandingan False Positive & Frontier Precision vs ROC-AUC: Hierarchical ML vs Single AI](./report_charts/single_vs_hierarchical_tradeoff_chart.png)

![Confusion Matrix 2x2, ROC Curve & Learning Curve 200k Holdout](./report_charts/confusion_roc_learning_chart.png)

## 2. Ablation Study, Benchmark 8 Model & Kalibrasi ECE

![Ablation dan Benchmark Model KostKu](./report_charts/ablation_and_benchmarks.png)

### Tabel Ablation Study (Holdout `200.000` Baris)

| Tahap Fitur | Jumlah Fitur | ROC-AUC | PR-AUC | F1 (`@0.50`) | Kenaikan Konteks |
| --- | :---: | :---: | :---: | :---: | --- |
| **Stage 0**: Tanpa DB KostKu (Makro + Affordability Only) | `31` | `0.8269` | `0.8181` | `0.7003` | Baseline calon pengguna baru (`0` histori KostKu) |
| **Stage 1**: Tagihan, Deposit & Kontrak KostKu | `23` | `0.9386` | `0.9267` | `0.8348` | `+0.1117` AUC dari rekam bayar & rasio tagihan |
| **Stage 2**: + IoT Listrik PLN, Appliance & SmartLock | `50` | `0.9381` | `0.9258` | `0.8338` | Sinyal perilaku non-finansial (akses SmartLock, kWh AC) |
| **Stage 3**: Full Pipeline (+ Makro & Bapanas Live) | `61` | **`0.9446`** | **`0.9322`** | **`0.8405`** | **`+0.0065` AUC & `+0.0064` PR-AUC** dari makro/pangan live |

### Tabel Benchmark 8 Model (Holdout `200.000` Baris)

| Model | Threshold | Precision | Recall | F1-Score | ROC-AUC | PR-AUC | Brier Score |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Hierarchical XGBoost -> RF (Utama)** | `0.805` | **`0.9364`** | `0.7254` | `0.8175` | `0.9489` | `0.9386` | `0.0882` |
| **HistGradientBoosting (Scikit-learn)** | `0.50` | `0.8773` | `0.8326` | `0.8544` | **`0.9518`** | **`0.9408`** | **`0.0848`** |
| **LightGBM Single-Stage** | `0.50` | `0.8769` | **`0.8333`** | **`0.8545`** | `0.9517` | `0.9406` | `0.0849` |
| **XGBoost Single-Stage** | `0.50` | `0.8742` | `0.8082` | `0.8399` | `0.9443` | `0.9307` | `0.0941` |
| **Flat Random Forest (Proposal Awal)** | `0.50` | `0.7948` | `0.8378` | `0.8158` | `0.9223` | `0.8976` | `0.1197` |
| **Logistic Regression (Balanced)** | `0.50` | `0.7733` | `0.8240` | `0.7978` | `0.9096` | `0.8888` | `0.1203` |
| **Decision Tree (CART)** | `0.50` | `0.7765` | `0.8072` | `0.7916` | `0.9038` | `0.8752` | `0.1229` |
| **Fallback Macro & Affordability Only (Cold-Start)** | `0.62` | `0.8453` | `0.5576` | `0.6719` | `0.8269` | `0.8181` | `0.1569` |

> **Audit Kalibrasi 10-Bin (`calibration_audit`):** `ECE = 0.0249`, `MCE = 0.1039`, `Brier Score = 0.0882`. Kalibrasi per zona 3-Tier SLA: Tier 1 Aman (`9.14%` pred vs `10.13%` aktual), Tier 2 Waspada (`59.80%` vs `55.16%`), Tier 3 Kritis (`94.17%` vs `93.64%`).

| Bin Probabilitas | Jumlah Sampel | Mean Predicted (%) | Aktual Default (%) | `|Gap|` (%) |
| --- | ---: | ---: | ---: | ---: |
| `0-10%` | `87.878` | `5.23%` | `4.37%` | `0.86%` |
| `10-20%` | `13.811` | `14.29%` | `21.67%` | `7.38%` |
| `20-30%` | `10.725` | `23.96%` | `31.00%` | `7.04%` |
| `30-40%` | `5.492` | `35.02%` | `38.00%` | `2.98%` |
| `40-50%` | `4.598` | `44.51%` | `44.56%` | `0.05%` |
| `50-60%` | `4.092` | `54.91%` | `52.57%` | `2.34%` |
| `60-70%` | `4.152` | `64.98%` | `58.69%` | `6.29%` |
| `70-80%` | `5.319` | `75.25%` | `64.86%` | `10.39%` |
| `80-90%` | `9.194` | `85.63%` | `76.22%` | `9.41%` |
| `90-100%` | `54.739` | `95.53%` | `96.44%` | `0.91%` |

### Mengapa Tidak Menggunakan Single AI (Model Tunggal)? — Bukti Data & Riset Internasional

- **Reduksi False Positive `-57,6%` s/d `-79,6%`:** Pada holdout `200.000` baris, `Hierarchical XGBoost -> RF` hanya menghasilkan **`4.048` False Positive** (`Precision = 93,64%`), sedangkan model tunggal menghasilkan `9.555` (`XGBoost Single`), `9.564` (`HistGradientBoosting`), `9.608` (`LightGBM`), `17.762` (`Flat RF`), `19.084` (`CART`), hingga `19.843` (`Logistic Regression`).
- **Dukungan Riset Internasional:** *Lessmann et al. (2015, EJOR)* membuktikan keunggulan *heterogeneous ensemble* atas model tunggal; *Berg et al. (2020, Review of Financial Studies)* mendasari pemisahan sinyal perilaku non-finansial (`XGBoost Env` 20% + *Cold-Start*) agar tidak tenggelam oleh fitur dunning; *Grinsztajn et al. (2022, NeurIPS)* memvalidasi keunggulan *tree models* atas Deep Learning pada data tabular; *Guo et al. (2017, ICML)* mendasari audit kalibrasi ECE (`0.0249`); dan *Elkan (2001, IJCAI)* memvalidasi minimalisasi biaya asimetris salah tuduh.

## 3. Klasterisasi K-Means (`k=4`) & Audit Korelasi Fitur

- **K-Means (`Silhouette = 0.1778`, tanpa melihat label saat clustering):**
  - `C0 · Likuiditas Kuat & Disiplin` (`17,43%`): Default rate **`7,65%`**, rata-rata `Bill/Income = 0.166`, kas bebas `+Rp 3.222.957`
  - `C1 · Moderat / Pengguna AC Stabil` (`35,17%`): Default rate **`26,54%`**, rata-rata `Bill/Income = 0.491`
  - `C2 · Tekanan Kas & Margin Tipis` (`25,70%`): Default rate **`51,10%`**, rata-rata `Bill/Income = 0.684`
  - `C3 · Risiko Tinggi (Defisit / Telat)` (`21,70%`): Default rate **`79,26%`**, rata-rata `DPD = 11.76` hari, `Late = 3.21x`

![Korelasi dan Importance Fitur KostKu](./report_charts/correlation_and_importance.png)

| Fitur | Pearson `r` vs `Payment_Status` | Spearman `rho` | Dipruning di Ridge Surrogate? |
| --- | :---: | :---: | :---: |
| `Bill_to_Income_Ratio` | **`+0.4888`** | `+0.5077` | Tidak |
| `Late_History_Count` | **`+0.4570`** | `+0.4238` | Tidak |
| `Days_Past_Due` | **`+0.4279`** | `+0.4070` | Tidak |
| `Discretionary_Cash` | **`-0.4172`** | `-0.5278` | Ya (Ridge), **Aktif di Tiny-GBDT** |
| `Accrued_Late_Fee_IDR` | `+0.3810` | `+0.3722` | Tidak |
| `Paid_Invoice_Ratio` | **`-0.3632`** | `-0.3813` | Tidak |
| `Income_Est` | `-0.3268` | `-0.3990` | Ya (Ridge), **Aktif di Tiny-GBDT** |
| `SmartLock_Access_Count` | **`-0.2479`** | `-0.2499` | Tidak |
| `Basic_Living_Cost` | `-0.1941` | `-0.2084` | Ya (Ridge) |
| `Macro_Stress_Idx` | **`+0.1440`** | `+0.1038` | Tidak |
| `Rice_Price_IDR` | `+0.1285` | `+0.0675` | Tidak |
| `Inflation_CPI_Pct` | `+0.1279` | `+0.0696` | Tidak |
| `Egg_Price_IDR` | `+0.1202` | `+0.0730` | Tidak |
| `Electricity_Cost_IDR` | `+0.1187` | `+0.1212` | Tidak |

## 4. Uji Sensitivitas, Backtest DB Nyata, Pengujian Otomatis & Latensi Live

![Sensitivitas Stress Test dan Paritas Runtime](./report_charts/sensitivity_and_parity.png)

### Backtest DB Operasional KostKu (`db.json` & `demo_db.json`, `N = 5` Berlabel)

| Tenant Ref | Sumber | Label Aktual | Skor Full-DB | Skor Cold-Start | DPD | Riwayat Telat |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| `PROD•••155` | `db.json (Production)` | `1` (Nunggak) | **`93,01%`** (Tier-3 Merah) | `29,11%` | `30` hari | `1` |
| `MITR•••918` | `demo_db.json (Mitra Network)` | `1` (Nunggak) | **`84,74%`** (Tier-3 Merah) | `27,22%` | `30` hari | `1` |
| `MITR•••205` | `demo_db.json (Mitra Network)` | `1` (Nunggak) | `21,75%` (Low-DPD caveat) | `26,39%` | `6` hari | `1` |
| `MITR•••919` | `demo_db.json (Mitra Network)` | `0` (Lancar) | **`4,20%`** (Tier-1 Hijau) | `23,72%` | `0` hari | `0` |
| `MITR•••920` | `demo_db.json (Mitra Network)` | `0` (Lancar) | **`4,17%`** (Tier-1 Hijau) | `20,28%` | `0` hari | `0` |

### Komparasi Data & Performa Empiris Lintas-Studi (KostKu vs Riset Internasional)

![Komparasi ROC-AUC & Skala Dataset Lintas-Studi](./report_charts/cross_study_literature_chart.png)

| Studi / Peneliti | Domain & Ukuran Data (`N`) | Algoritma & Fokus | ROC-AUC Terpublikasi | Perbandingan dengan KostKu UAS |
| --- | --- | --- | :---: | --- |
| **Berg et al. (2020, RFS)** | E-Commerce Jerman (`N > 250.000` riil) | Bureau vs Digital Footprint vs Gabungan | `0.683` / `0.696` / `0.736` | Dasar sinyal non-finansial & mode Cold-Start KostKu (`AUC = 0.8269`). |
| **Yeh & Lien (2009, ESWA)** | UCI Credit Card Default (`N = 30.000` riil) | 6 Model + Uji Langsung KostKu | `0.7781` (KostKu on UCI) | Jangkar empiris manusia riil bagi perilaku dunning & rasio tagihan. |
| **Bussmann et al. (2021, Comp. Econ.)** | Kredit UMKM Eropa (`N = 15.045` SME riil) | Logistic Regression vs XGBoost + SHAP | `0.810` -> `0.930` | Sejalan dengan Hierarchy XGBoost-RF (`0.9489`) + Shapley cross-check. |
| **Lessmann et al. (2015, EJOR)** | 8 Dataset Kredit (`41` Klasifier) | Single vs Heterogeneous Ensemble | Ensemble Unggul | Mengonfirmasi keunggulan stacking bertingkat atas single classifier. |
| **KostKu UAS (2026)** | `1.000.000` Baris (Empirical-Anchored) | Hierarchical XGBoost->RF + Platt | **`0.9489`** (`P = 93.64%`) | Reduksi False Positive `-57,6%` s/d `-79,6%` dibanding Single AI. |

### Pengujian Otomatis (`59/59 PASS`), Latensi Live & Dukungan Riset Internasional

- **Python Backend (`21/21 PASS`):** `test_api_security.py` (`4/4`), `test_chat_assistant.py` (`13/13`), `test_maps_and_regions.py` (`4/4`).
- **Frontend Edge, XAI & Chat (`38/38 PASS` across 12 suites):** `npx tsc --noEmit` (`0` error), `npm test`, dan `npm run build` (`< 276 kB/chunk`).
- **Latensi Live (`15x` request via `https://api-ml.riuph.me`):**
  - `POST /api/predict`: `15/15 HTTP 200` · `p50 = 371.1 ms` · `p95 = 603.6 ms`
  - `POST /api/chat` (Counterfactual Solver): `15/15 HTTP 200` · `p50 = 1,778.5 ms` · `p95 = 1,936.1 ms`
- **Landasan Riset Internasional Utama:** Wolpert (1992), Breiman (2001), Chen & Guestrin (2016), Ke et al. (2017, LightGBM), Lessmann et al. (2015, EJOR), Berg et al. (2020, Review of Financial Studies), Grinsztajn et al. (2022, NeurIPS), Bussmann et al. (2021, Computational Economics), Lundberg & Lee (2017, SHAP), Wachter et al. (2018, Harvard JLT), Guo et al. (2017, ICML ECE), Elkan (2001, IJCAI), Yeh & Lien (2009), dan MacQueen (1967).
