# Laporan Evaluasi Final — Sistem Prediksi Risiko Tunggakan Sewa KostKu

Dokumen ini merangkum metrik terverifikasi setelah sinkronisasi bobot makroekonomi, harga pangan Bapanas, dan termal suhu–kelembapan pada dataset 1.000.000 baris, retrain model hirarki penuh (`Hierarchical XGBoost -> RF`), distilasi Tiny-GBDT (`75` tree Full-DB & `30` tree Cold-Start), serta verifikasi endpoint produksi `riuph.me` dan `api-ml.riuph.me`.

## 1. Ringkasan Dataset & Komposisi

| Komponen | Nilai Terverifikasi |
| --- | --- |
| Total Observasi | `1.000.000` baris (`800.000` train / `200.000` holdout) |
| Rasio Target (`Payment_Status = 1`) | **`25,52%`** (`744.768` aman / `255.232` gagal bayar) |
| Sumber Empiris Penjangkar | UCI Credit Card Default (`30.000` baris), Yahoo Finance 5Y, Open-Meteo 5Y, World Bank CPI, Bapanas RI, Kepgub UMK/UMP 2026 (17 kota/kab), KostKu Production Ledger |
| Fitur Input & Turunan | `36` kolom kanonik -> `58` fitur ter-engineer (Stage 3 penuh) |

## 1B. Flowchart & Cara Kerja AI (Input -> Training -> Thinking -> Output)

![Flowchart End-to-End Cara Kerja AI KostKu](./report_charts/ai_architecture_flowchart.png)

![Pipeline Training 1M & Anatomi Thinking AI](./report_charts/ai_training_and_thinking_chart.png)

## 2. Ablation Study & Benchmark 6 Arsitektur

![Ablation dan Benchmark Model KostKu](./report_charts/ablation_and_benchmarks.png)

### Tabel Ablation Study (Holdout `200.000` Baris)

| Tahap Fitur | Jumlah Fitur | ROC-AUC | PR-AUC | F1 (@0.50) | Kenaikan Konteks |
| --- | :---: | :---: | :---: | :---: | --- |
| **Stage 0**: Tanpa DB KostKu (Makro + Affordability Only) | `25` | `0.6846` | `0.4820` | `0.3231` | Baseline calon penghuni baru (`0` histori KostKu) |
| **Stage 1**: Tagihan, Deposit & Kontrak KostKu | `23` | `0.8913` | `0.7906` | `0.6757` | `+0.2067` AUC dari rekam bayar & rasio tagihan |
| **Stage 2**: + IoT Listrik PLN, Appliance & SmartLock | `47` | `0.8922` | `0.7909` | `0.6748` | Sinyal non-finansial (akses SmartLock, kWh AC) |
| **Stage 3**: Full Pipeline (+ Makro & Bapanas Live) | `58` | **`0.9090`** | **`0.8170`** | **`0.7074`** | **`+0.0168` AUC & `+0.0261` PR-AUC** dari makro/pangan live |

### Tabel Benchmark 6 Model (Holdout `200.000` Baris)

| Model | Threshold | Precision | Recall | F1-Score | ROC-AUC | PR-AUC | Brier Score |
| --- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Hierarchical XGBoost -> RF (Utama)** | `0.80` | **`0.9007`** | `0.4778` | `0.6243` | `0.9085` | `0.8169` | `0.0983` |
| **Fallback Macro & Affordability Only (Cold-Start)** | `0.38` | `0.5670` | `0.2944` | `0.3876` | `0.6846` | `0.4820` | `0.1691` |
| **Flat Random Forest (Proposal Awal)** | `0.50` | `0.6426` | `0.7896` | `0.7086` | `0.9032` | `0.7984` | `0.1236` |
| **XGBoost Single-Stage** | `0.50` | `0.8229` | `0.6319` | **`0.7149`** | **`0.9145`** | **`0.8247`** | **`0.0945`** |
| **Decision Tree (CART)** | `0.50` | `0.6265` | `0.7855` | `0.6971` | `0.8923` | `0.7742` | `0.1277` |
| **Logistic Regression (Balanced)** | `0.50` | `0.6273` | **`0.8032`** | `0.7044` | `0.9033` | `0.8093` | `0.1216` |

## 3. Audit Korelasi Fitur & Feature Importance Level-3

![Korelasi dan Importance Fitur KostKu](./report_charts/correlation_and_importance.png)

| Fitur | Domain | Pearson r vs `Payment_Status` | Spearman rho | Dipruning di Ridge Surrogate? |
| --- | --- | :---: | :---: | :---: |
| `Late_History_Count` | Kontrak & Tagihan | **`+0.5861`** | `+0.5204` | Tidak |
| `Days_Past_Due` | Kontrak & Tagihan | **`+0.5404`** | `+0.5031` | Tidak |
| `Paid_Invoice_Ratio` | Kontrak & Tagihan | **`-0.4663`** | `-0.4668` | Tidak |
| `Accrued_Late_Fee_IDR` | Kontrak & Tagihan | `+0.4586` | `+0.4155` | Tidak |
| `SmartLock_Access_Count` | Kamar & IoT | **`-0.3110`** | `-0.3116` | Tidak |
| `Bill_to_Income_Ratio` | Kontrak & Tagihan | `+0.2661` | `+0.2269` | Tidak |
| `Macro_Stress_Idx` | Makro & Pangan | **`+0.1973`** | `+0.1403` | Tidak |
| `Rice_Price_IDR` | Makro & Pangan | `+0.1783` | `+0.0958` | Tidak |
| `Inflation_CPI_Pct` | Makro & Pangan | `+0.1776` | `+0.0925` | Tidak |
| `Discretionary_Cash` | Kontrak & Tagihan | `-0.1729` | `-0.2147` | Ya (Ridge), **Aktif di Tiny-GBDT** |
| `Egg_Price_IDR` | Makro & Pangan | `+0.1651` | `+0.0962` | Tidak |
| `DXY_Index` | Makro & Pangan | `+0.1531` | `+0.1171` | Tidak |
| `JPY_Vol_Idx` | Makro & Pangan | `+0.1520` | `+0.0914` | Tidak |
| `USD_IDR_Rate` | Makro & Pangan | `+0.1503` | `+0.1158` | Tidak |
| `IHSG_Composite` | Makro & Pangan | **`-0.1474`** | `-0.1162` | Tidak |

## 4. Uji Sensitivitas Makro/Cuaca, Backtest DB Nyata & Paritas Runtime `7/7`

![Sensitivitas Stress Test dan Paritas Runtime](./report_charts/sensitivity_and_parity.png)

### Backtest DB Operasional KostKu (`db.json` & `demo_db.json`)

| Tenant Ref | Sumber | Label Aktual | Skor Full-DB | Skor Cold-Start | DPD | Riwayat Telat |
| --- | --- | :---: | :---: | :---: | :---: | :---: |
| `PROD•••155` | `db.json (Production · Real)` | `1` (Nunggak) | **`94,54%`** (Tier-3 Merah) | `28,30%` | `30` hari | `1` |
| `MITR•••918` | `demo_db.json (Mitra)` | `1` (Nunggak) | **`87,43%`** (Tier-3 Merah) | `24,67%` | `30` hari | `1` |
| `MITR•••205` | `demo_db.json (Mitra)` | `1` (Nunggak) | `44,95%` (Tier-2 Kuning) | `27,18%` | `6` hari | `1` |
| `MITR•••919` | `demo_db.json (Mitra)` | `0` (Lancar) | **`4,97%`** (Tier-1 Hijau) | `21,67%` | `0` hari | `0` |
| `MITR•••920` | `demo_db.json (Mitra)` | `0` (Lancar) | **`4,91%`** (Tier-1 Hijau) | `20,33%` | `0` hari | `0` |

### Paritas 7-Skenario: Python API vs Edge Tiny-GBDT (`75` Tree Full-DB + `30` Tree Cold-Start)

| Skenario Uji | Python API | Edge Tiny-GBDT | Selisih | Tier Parity |
| --- | :---: | :---: | :---: | :---: |
| 1. Safe AC Tenant (`full_db`) | `4,87%` | `4,78%` | `-0,09%` | **Match (`success`)** |
| 2. Borderline AC + DPD 4 (`full_db`) | `62,01%` | `42,69%` | `-19,32%` | **Match (`warning`)** |
| 3. Macro Crisis Borderline (`full_db`) | `90,72%` | `89,75%` | `-0,97%` | **Match (`danger`)** |
| 4. High Risk Default + Skip (`full_db`) | `95,67%` | `96,30%` | `+0,63%` | **Match (`danger`)** |
| 5. Cold-Start Safe Tenant | `15,26%` | `16,48%` | `+1,22%` | **Match (`success`)** |
| 6. Cold-Start Stressed Prospect | `89,82%` | `85,06%` | `-4,76%` | **Match (`danger`)** |
| 7. Non-Kost Rp 0 Sewa (`auto`) | `15,48%` | `15,16%` | `-0,32%` | **Match (`success`)** |

## 5. Audit Verifikasi Produksi End-to-End

| Endpoint Produksi | Pengujian | Status & Hasil |
| --- | --- | --- |
| `https://riuph.me/datamining` | Live bundle deploy `3d472cd5.riuph-web.pages.dev` | HTTP `200`, memuat `index-BFN70wXk.js` & `DataMiningDashboard-BtEh1ehC.js` |
| `https://riuph.me/api/datamining/macro` | Semarang (`nocache` vs cache HIT), Pin Kediri, Shortlink `maps.app.goo.gl/3Hi72uS1ogAdJSXU6` | HTTP `200` (`156.5ms` warm / `135.8ms` Kediri, Worker cache latency `5ms`), UMK Kediri `Rp 2.742.806`, Bapanas `city_id=255` (`Beras Rp 13.050/Kg`, `Telur Rp 25.667/Kg`), `USD_IDR 18.288`, `IHSG 5.262,6` |
| `https://api-ml.riuph.me/api/health` | Status model live Cloudflare Tunnel | HTTP `200`, `calibrated_threshold: 0.8`, `total_rows: 1000000` |
| `https://api-ml.riuph.me/api/predict` | 6 payload (`Full-DB Safe`, `Borderline`, `High Humidity 95%`, `Macro Crisis`, `Cold-Start`, `Non-Kost`) | HTTP `200` seluruhnya (`287–412ms`), `5,54% -> 62,01% -> 90,64%` (`danger`), `Cold-Start 84,89%`, `Non-Kost 18,19%` |
| `https://api-ml.riuph.me/api/train/realtime` | Permintaan POST tanpa header `X-Admin-Token` | Ditolak aman dengan **HTTP `401 Unauthorized`** |
