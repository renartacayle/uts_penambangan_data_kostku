# KostKu Risk Intelligence — Multi-Domain Default & Arrears Prediction Pipeline (UAS Penambangan Data)

**Program Studi S1 Teknik Informatika · Fakultas Ilmu Komputer · Universitas Dian Nuswantoro (UDINUS) Semarang**  
**Penyusun:** Oscar Herdian Wijaya (`A11.2025.16309` · Kelompok `A11.4514`)  
**Dosen Pengampu:** Junta Zeniarja, M.Kom  

- **Live Web Dashboard:** [https://riuph.me/datamining](https://riuph.me/datamining) *(tersedia tombol **Mode Sidang UAS** di header)*
- **Live ML API (Python):** [https://api-ml.riuph.me/api/health](https://api-ml.riuph.me/api/health)
- **Frontend Repository:** [https://github.com/renartacayle/riuph-web](https://github.com/renartacayle/riuph-web)
- **Laporan Resmi UAS (FIK UDINUS):** `LAPORAN_UAS_PENAMBANGAN_DATA_A11_KOSTKU.pdf`

---

## Arsitektur & Keunggulan Utama

1. **42 Fitur Multi-Sumber (Internal + Perilaku/IoT + Makro-Pangan Live):**
   - **Internal & Profil Kewajiban:** Sewa/Iuran/Cicilan bulanan, Deposit/Buffer/Agunan, durasi & status kontrak, pendapatan, `Paid_Invoices_Count`, `Late_History_Count`, `Days_Past_Due`, jarak komuter, & tanggungan.
   - **Perilaku & IoT Kamar:** `SmartLock_Access_Count`, `Monthly_Kwh_Estimate` (tarif resmi PLN Permen ESDM 7/2024), katalog elektronik custom, komplain, & skor review.
   - **Telemetri Eksternal Real-Time:** Bapanas RI (beras, telur, ayam, minyak, gula, kedelai, tepung, bawang, cabai), Yahoo Finance & Frankfurter ECB (`USD/IDR`, `IHSG`, `DXY`, `JPY`), World Bank CPI, Open-Meteo (`Suhu` & `RH`), dan Kepgub UMK/UMP 2026 (17 kota + Google Maps resolver).
2. **Hierarchical ML 3-Level + Distilasi Tiny-GBDT Edge:**
   - **Level 1 (3-Fold Out-of-Fold):** `XGBoost Env` (`w = 0.20`) + `XGBoost Fin` (`w = 0.80`) dengan *monotonic constraints*.
   - **Level 2–3:** Soft-voting + 6 meta-fitur menuju `Random Forest Meta-Arbitrator` + kalibrasi `Platt Sigmoid`.
   - **Cold-Start Fallback (0 Histori):** `Platt Monotonic XGBoost` (`ROC-AUC = 0.8269`, `Precision = 84.53%`).
   - **Browser Edge Surrogate:** 85 tree depth-5 (Full-DB) + 30 tree depth-4 (Cold-Start) dengan **7/7 (100%) Tier Parity** vs Python API.
3. **Mode Multi-Domain & Explainable AI (XAI):**
   - **Profil Kewajiban:** `Sewa Kost (KostKu)`, `Iuran Rutin (SPP/IPL/BPJS)`, dan `Cicilan / Utang Mikro` (dengan indikator *Debt Service Ratio* `DSR <= 35%`).
   - **Suite XAI 4-Panel:** `Seandainya...` (counterfactual), `25 Kasus Serupa (K-NN)`, `Aturan Pohon Paling Sering Dilewati`, `Periksa Silang Nilai Shapley`, `Macro Shock Stress-Test`, `Kurva Sensitivitas Risiko (ICE/PDP 10%–80%)`, serta ekspor **Unduh HTML** & **Salin Ringkasan WA**.
   - **Audit Kalibrasi & Cost-Sensitive Learning:** 10-Bin Reliability Diagram (`ECE = 0.0249`, `MCE = 0.1039`, `Brier = 0.0882`) + Simulator Cost-Benefit Threshold Rupiah (`Elkan, 2001`).
   - **Asisten AI Proyek v3:** 30-Intent Grounded RAG + Counterfactual Solver (`max_rent`, `min_income`, `min_deposit`) + tombol `Terapkan ke Form Kalkulasi`.

---

## Benchmark 8 Algoritma (Holdout 200.000 Baris dari 1.000.000 Baris)

| Model | ROC-AUC | PR-AUC | Precision | Recall | F1-Score |
|---|---:|---:|---:|---:|---:|
| **Hierarchical XGBoost -> RF (Utama)** | **0.9489** | **0.9386** | **93.64%** | 72.54% | 0.8175 |
| HistGradientBoosting (Scikit-learn) | 0.9518 | 0.9408 | 87.73% | 83.26% | 0.8544 |
| LightGBM Single-Stage | 0.9517 | 0.9406 | 87.69% | 83.33% | 0.8545 |
| XGBoost Single-Stage | 0.9443 | 0.9327 | 87.42% | 80.82% | 0.8399 |
| Flat Random Forest | 0.9223 | 0.9035 | 79.48% | 83.78% | 0.8158 |
| Logistic Regression (Balanced) | 0.9096 | 0.8927 | 77.33% | 82.40% | 0.7978 |
| Decision Tree (CART) | 0.9038 | 0.8755 | 77.65% | 80.72% | 0.7916 |
| Fallback Cold-Start (0 Histori DB) | 0.8269 | — | 84.53% | 55.76% | 0.6719 |

---

## Verifikasi Otomatis & Latensi Produksi

- **Python Backend (`21/21 PASS`):**
  ```bash
  python3 test_api_security.py      # 4/4 PASS
  python3 test_chat_assistant.py    # 13/13 PASS
  python3 test_maps_and_regions.py  # 4/4 PASS
  ```
- **Frontend Edge & XAI (`riuph-web`, `38/38 PASS` across 12 suites):**
  ```bash
  npx tsc --noEmit && npm test && npm run build
  ```
- **Latensi Live (`15x` request via `https://api-ml.riuph.me`):**
  - `POST /api/predict`: `15/15 HTTP 200` · `p50 = 371.1 ms` · `p95 = 603.6 ms`
  - `POST /api/chat` (Counterfactual Solver): `15/15 HTTP 200` · `p50 = 1,778.5 ms` · `p95 = 1,936.1 ms`

---

## Landasan Sitasi Riset Internasional Utama

- **Wolpert (1992)** — *Stacked Generalization* (*Neural Networks*, 5(2), 241–259)
- **Breiman (2001)** — *Random Forests* (*Machine Learning*, 45(1), 5–32)
- **Chen & Guestrin (2016)** — *XGBoost: A Scalable Tree Boosting System* (*ACM KDD*, 785–794)
- **Ke et al. (2017)** — *LightGBM: A Highly Efficient GBDT* (*NIPS*, 30, 3146–3154)
- **Lessmann et al. (2015)** — *Benchmarking Credit Scoring Algorithms* (*EJOR*, 247(1), 124–136)
- **Berg et al. (2020)** — *Credit Scoring Using Digital Footprints* (*Review of Financial Studies*, 33(7), 2845–2897)
- **Grinsztajn et al. (2022)** — *Tree-Based Models vs Deep Learning on Tabular Data* (*NeurIPS*, 35, 507–520)
- **Bussmann et al. (2021)** & **Lundberg & Lee (2017)** — *Explainable ML & SHAP* (*Computational Economics* & *NIPS*)
- **Wachter et al. (2018)** — *Counterfactual Explanations* (*Harvard J. Law & Tech*, 31(2), 841–887)
- **Guo et al. (2017)** & **Platt (1999)** — *Probability Calibration & ECE* (*ICML*, 1321–1330)
- **Elkan (2001)** — *Cost-Sensitive Learning* (*IJCAI*, 973–978)
- **Yeh & Lien (2009)** — *UCI Default of Credit Card Clients* (*Expert Systems with Applications*, 36(2), 2473–2480)
- **MacQueen (1967)** — *K-Means Clustering* (*Berkeley Symposium*, 1, 281–297)
