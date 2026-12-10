# uts_penambangan_data_kostku

Pipeline Data Mining & Machine Learning untuk memprediksi risiko keterlambatan/gagal bayar penghuni kost (**KostKu AI**), lengkap dengan server API Flask dan generator laporan PDF.

## Arsitektur & Performa Model (1.000.000 Baris · Holdout 200.000)
- **Primary Model (Full-DB)**: Hierarchical Level Voting (`XGBoost Env Expert w=0.25` + `XGBoost Fin Expert w=0.75` -> Soft-Voting -> `Meta-RF`), dengan `ROC-AUC = 0.9220`, `PR-AUC = 0.8488`, `Precision = 90.10%`, `Recall = 54.54%`, `F1 = 0.6795`, `Brier = 0.0950` (`calibrated_threshold = 0.77`, `warning_threshold = 0.19`).
- **Cold-Start Fallback (0 Histori KostKu)**: Platt Monotonic XGBoost (`ROC-AUC = 0.6973`, `PR-AUC = 0.5130`).
- **Edge Distillation**: Distilasi ke Edge Tiny-GBDT (`85` Full-DB + `30` Cold-Start trees) dengan *borderline sample weighting* (`7/7` tier parity vs Python backend).

## Komponen Utama
- `generate_dataset.py`: Sintesis dataset 1.000.000 baris (`44` kolom, `42` input model: `36` kanonik + `6` extended).
- `ml_pipeline.py`: Feature engineering, training 3-Fold OOF, ablasi 4 tahap, distilasi Edge Tiny-GBDT, serta fetcher live Bapanas RI (termasuk Kedelai & seluruh tipe Tepung), World Bank CPI, Yahoo Finance/ECB FX/IHSG, dan Open-Meteo.
- `api_server.py`: REST API (`/api/health`, `/api/diagnostics`, `/api/predict`, `/api/macro`).
- `build_final_report_pdf.py`: Generator laporan `PROPOSAL_UTS_PENAMBANGAN_DATA_A11_KOSTKU.pdf` lengkap dengan daftar 42 input beserta sumber datanya.
- `test_maps_and_regions.py`: Unit test resolusi koordinat Google Maps, UMK 2026, dan preset Bapanas (`4/4 PASS`).

## Menjalankan Pengujian
```bash
python3 test_maps_and_regions.py
```
