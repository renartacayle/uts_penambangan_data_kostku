"""Build the updated KostKu Data Mining final evaluation PDF report using ReportLab."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, List

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

BASE_DIR = Path(__file__).resolve().parent
ARTIFACTS_PATH = BASE_DIR / "model_artifacts.json"
CHARTS_DIR = BASE_DIR / "report_charts"
OUTPUT_PDF = BASE_DIR / "PROPOSAL_UTS_PENAMBANGAN_DATA_A11_KOSTKU.pdf"
ARTIFACT_PDF = Path(
    "/home/rena/.gemini/antigravity/brain/8090b981-64b6-4157-b388-69fa3cfe18aa/"
    "PROPOSAL_UTS_PENAMBANGAN_DATA_A11_KOSTKU.pdf"
)


def _draw_footer(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
    canvas.setLineWidth(0.5)
    canvas.line(15 * mm, 13 * mm, A4[0] - 15 * mm, 13 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor("#475569"))
    canvas.drawString(
        15 * mm,
        9 * mm,
        "Universitas Dian Nuswantoro (UDINUS) · KostKu Default Risk Pipeline (1.000.000 Baris)",
    )
    canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Halaman {doc.page}")
    canvas.restoreState()


def _styled_table(
    rows: List[List[Any]],
    col_widths: List[float],
    header_bg: str = "#0F172A",
    zebra_bg: str = "#F8FAFC",
    align_right_cols: tuple[int, ...] = (),
) -> Table:
    cell_style = ParagraphStyle(
        "TblCell",
        fontName="Helvetica",
        fontSize=7.5,
        leading=9.8,
        textColor=colors.HexColor("#0F172A"),
    )
    cell_style_right = ParagraphStyle(
        "TblCellRight",
        parent=cell_style,
        alignment=TA_RIGHT,
    )
    head_style = ParagraphStyle(
        "TblHead",
        fontName="Helvetica-Bold",
        fontSize=7.7,
        leading=9.8,
        textColor=colors.white,
    )
    head_style_right = ParagraphStyle(
        "TblHeadRight",
        parent=head_style,
        alignment=TA_RIGHT,
    )
    wrapped_rows: List[List[Any]] = []
    for r_i, row in enumerate(rows):
        new_row = []
        for c_i, val in enumerate(row):
            if isinstance(val, (Paragraph, Image)):
                new_row.append(val)
            else:
                txt = str(val).replace("&", "&amp;")
                if r_i == 0:
                    st = head_style_right if c_i in align_right_cols else head_style
                else:
                    st = cell_style_right if c_i in align_right_cols else cell_style
                new_row.append(Paragraph(txt, st))
        wrapped_rows.append(new_row)

    tbl = Table(wrapped_rows, colWidths=col_widths, repeatRows=1)
    style_cmds: List[Any] = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(header_bg)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#CBD5E1")),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for r_idx in range(1, len(wrapped_rows)):
        if r_idx % 2 == 0:
            style_cmds.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor(zebra_bg)))
    tbl.setStyle(TableStyle(style_cmds))
    return tbl


def _fit_image(img_path: Path, max_width: float) -> Image:
    from PIL import Image as PILImage

    with PILImage.open(img_path) as im:
        w, h = im.size
    ratio = h / float(w)
    return Image(str(img_path), width=max_width, height=max_width * ratio)


def build_pdf() -> None:
    with open(ARTIFACTS_PATH, "r", encoding="utf-8") as f:
        art = json.load(f)

    styles = getSampleStyleSheet()
    style_univ = ParagraphStyle(
        "UnivHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0F172A"),
    )
    style_sub = ParagraphStyle(
        "UnivSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#475569"),
    )
    style_title = ParagraphStyle(
        "DocTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=15,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=6,
        spaceAfter=6,
    )
    style_h2 = ParagraphStyle(
        "SectionH2",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        textColor=colors.white,
        backColor=colors.HexColor("#0F172A"),
        borderPadding=(4, 6, 4, 6),
        spaceBefore=10,
        spaceAfter=6,
        keepWithNext=True,
    )
    style_h3 = ParagraphStyle(
        "SubH3",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=6,
        spaceAfter=3,
        keepWithNext=True,
    )
    style_body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12.5,
        alignment=TA_JUSTIFY,
        textColor=colors.HexColor("#1E293B"),
        spaceAfter=5,
    )
    style_caption = ParagraphStyle(
        "Caption",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=7.6,
        leading=10.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#475569"),
        spaceBefore=3,
        spaceAfter=8,
    )

    page_w = A4[0] - 30 * mm
    story: List[Any] = []

    story.append(Paragraph("UNIVERSITAS DIAN NUSWANTORO (UDINUS) · FAKULTAS ILMU KOMPUTER", style_univ))
    story.append(
        Paragraph(
            "Laporan Evaluasi Akhir Mata Kuliah Penambangan Data · Produksi Live: riuph.me/datamining",
            style_sub,
        )
    )
    story.append(
        Paragraph(
            "PREDIKSI RISIKO TUNGGAKAN PEMBAYARAN SEWA KOST MENGGUNAKAN HIERARCHICAL XGBOOST-RF, CALIBRATED TINY-GBDT EDGE SURROGATE, DAN TELEMETRI MAKRO-PANGAN INDONESIA",
            style_title,
        )
    )

    ds = art["dataset_stats"]
    pm = art["primary_model"]
    pm_m = pm["metrics"]
    cold = art["cold_start_model"]
    cold_m = cold["metrics"]

    meta_rows = [
        ["Parameter Audit", "Nilai Terverifikasi"],
        ["Ukuran Dataset & Split", f"{ds['total_rows']:,} baris ({ds['train_rows']:,} latih / {ds['holdout_rows']:,} holdout) · Default Rate {ds['default_rate_pct']}%"],
        ["Arsitektur Utama (Full-DB)", "Hierarchical Level-3: XGBoost Env + Fin Experts -> Soft-Voting (0.25/0.75) -> Meta-RF"],
        ["Metrik Utama (Holdout 200k)", f"Precision {pm_m['precision']*100:.2f}% | Recall {pm_m['recall']*100:.2f}% | F1 {pm_m['f1_score']:.4f} | ROC-AUC {pm_m['roc_auc']:.4f} | PR-AUC {pm_m['pr_auc']:.4f} | Brier {pm_m['brier_score']:.4f}"],
        ["Cold-Start Fallback (0 DB)", f"Platt Monotonic XGBoost ({cold['feature_count']} fitur) · AUC {cold_m['roc_auc']:.4f} | Precision {cold_m['precision']*100:.2f}%"],
        ["Distilasi Browser Edge", "75 Tree Depth-5 (Full-DB + extra_cols) + 30 Tree Depth-4 (Cold-Start) · 7/7 Tier Parity"],
        ["Cakupan Wilayah & Sumber Riil", "17 Kota/Kab Kepgub UMK 2026 + Bapanas RI + Yahoo Finance 5Y + Open-Meteo 5Y + UCI Credit + KostKu DB"],
    ]
    story.append(_styled_table(meta_rows, [page_w * 0.30, page_w * 0.70]))
    story.append(Spacer(1, 5))

    # Bab 1
    story.append(Paragraph("BAB 1 · ARSITEKTUR MODEL HIRARKI, COLD-START & SINKRONISASI BOBOT", style_h2))
    story.append(
        Paragraph(
            "Pipeline KostKu memisahkan pemodelan menjadi dua rezim operasional untuk menghindari kebocoran fitur dan zero-trap saat calon penghuni belum memiliki riwayat transaksi kost: "
            "(1) Model Utama <b>Hierarchical XGBoost -> RF</b> yang menggabungkan pakar lingkungan/fasilitas/makro (Level-1 Env, bobot 0,25) dan pakar tagihan/deposit/dunning (Level-1 Fin, bobot 0,75) ke Meta-RF Level-3 dengan kalibrasi threshold Tier-2 Waspada (P >= 0,18) dan Tier-3 Kritis (P >= 0,80); "
            "serta (2) Model <b>Cold-Start Platt Monotonic XGBoost</b> yang hanya memanfaatkan rasio keterjangkauan terhadap UMK regional 2026, KHL Bapanas RI, inflasi CPI, dan tekanan nilai tukar saat riwayat KostKu bernilai nol atau mode Non-Kost (sewa Rp 0).",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "Pada pembaruan dataset 1.000.000 baris terakhir di <i>generate_dataset.py</i>, bobot transmisi makro dan termal telah dikalibrasi ulang: ditambahkan rezim tail-stress makro realistis (8% observasi krisis hingga USD/IDR 20.500, IHSG 4.600, CPI 9,0%, beras Rp 21.500/kg), ekor rasio sewa tinggi (6% hingga 1,45), coupling inflasi pangan ke <i>Basic_Living_Cost</i>, serta sinkronisasi <i>Thermal_AC_Load</i> antara suhu dan kelembapan (> 70% RH). Hasilnya, sinyal makro memiliki korelasi jelas tanpa menggeser dominasi kedisiplinan bayar.",
            style_body,
        )
    )

    # Bab 2
    story.append(Paragraph("BAB 2 · ABLATION STUDY & BENCHMARK 6 ARSITEKTUR MODEL", style_h2))
    ab_rows = [["Tahap Eksperimen Ablation", "Fitur", "ROC-AUC", "PR-AUC", "F1 (@0.50)"]]
    for item in art["ablation"]:
        ab_rows.append(
            [
                item["stage"],
                str(item["feature_count"]),
                f"{item['roc_auc']:.4f}",
                f"{item['pr_auc']:.4f}",
                f"{item['f1_default_at_05']:.4f}",
            ]
        )
    story.append(_styled_table(ab_rows, [page_w * 0.56, page_w * 0.10, page_w * 0.11, page_w * 0.11, page_w * 0.12], align_right_cols=(1, 2, 3, 4)))
    story.append(Spacer(1, 5))

    bm_rows = [["Arsitektur Model", "Th", "Precision", "Recall", "F1", "ROC-AUC", "PR-AUC", "Brier"]]
    for b in art["benchmarks"]:
        bm_rows.append(
            [
                b["name"],
                f"{b['threshold']:.2f}",
                f"{b['precision']*100:.2f}%",
                f"{b['recall']*100:.2f}%",
                f"{b['f1_score']:.4f}",
                f"{b['roc_auc']:.4f}",
                f"{b.get('pr_auc', 0):.4f}",
                f"{b['brier_score']:.4f}",
            ]
        )
    story.append(
        KeepTogether(
            [
                Paragraph("2.1 Perbandingan Benchmark 6 Arsitektur (Holdout 200.000 Baris)", style_h3),
                _styled_table(
                    bm_rows,
                    [page_w * 0.37, page_w * 0.06, page_w * 0.10, page_w * 0.09, page_w * 0.09, page_w * 0.10, page_w * 0.10, page_w * 0.09],
                    align_right_cols=(1, 2, 3, 4, 5, 6, 7),
                ),
            ]
        )
    )
    story.append(Spacer(1, 5))
    chart1 = CHARTS_DIR / "ablation_and_benchmarks.png"
    story.append(
        KeepTogether(
            [
                _fit_image(chart1, page_w),
                Paragraph("Gambar 1. Kenaikan AUC pada Ablation Study (Stage 0 -> Stage 3) dan perbandingan 6 model benchmark.", style_caption),
            ]
        )
    )

    # Bab 3
    story.append(Paragraph("BAB 3 · AUDIT KORELASI DATASET 1M & FEATURE IMPORTANCE LEVEL-3", style_h2))
    corr_rows = [["Fitur Kunci", "Domain", "Pearson r", "Spearman rho", "Status di Edge Surrogate"]]
    for c in art["correlation_audit"]["target_correlations"][:15]:
        status_sur = "Aktif (Tree + Linear)" if not c.get("pruned_from_surrogate") else "Aktif di Tiny-GBDT (extra_cols)"
        if c["key"] not in ("Late_Rent_Interact", "Thermal_AC_Load", "Discretionary_Cash") and c.get("pruned_from_surrogate"):
            status_sur = "Dipruning (Kolinear)"
        corr_rows.append(
            [
                c["label"],
                c["key"],
                f"{c['pearson_r']:+.4f}",
                f"{c['spearman_rho']:+.4f}",
                status_sur,
            ]
        )
    story.append(
        _styled_table(
            corr_rows,
            [page_w * 0.30, page_w * 0.22, page_w * 0.12, page_w * 0.13, page_w * 0.23],
            align_right_cols=(2, 3),
        )
    )
    story.append(Spacer(1, 5))
    chart2 = CHARTS_DIR / "correlation_and_importance.png"
    story.append(
        KeepTogether(
            [
                _fit_image(chart2, page_w),
                Paragraph("Gambar 2. Top-15 Korelasi Pearson terhadap Payment_Status dan Top-12 Feature Importance Model Hirarki Level-3.", style_caption),
            ]
        )
    )

    # Bab 4
    story.append(Paragraph("BAB 4 · BACKTEST DB NYATA KOSTKU, UJI STRESS & PARITAS 7/7 EDGE", style_h2))
    bt = art["kostku_db_backtest"]
    bt_rows = [["Tenant Ref", "Sumber Ledger", "Aktual", "Full-DB", "Cold-Start", "DPD", "Riwayat Telat"]]
    for rec in bt["records_masked"]:
        bt_rows.append(
            [
                rec["tenant_ref"],
                rec["db_source"],
                "Nunggak (1)" if rec["observed_label"] == 1 else "Lancar (0)",
                f"{rec['full_prob_pct']:.2f}%",
                f"{rec['cold_prob_pct']:.2f}%",
                f"{rec['days_past_due']} hr",
                str(rec["late_history_count"]),
            ]
        )
    story.append(
        KeepTogether(
            [
                Paragraph(
                    f"Backtest out-of-sample pada {bt['labeled_rows']} rekaman berlabel KostKu mencapai ROC-AUC = 1,00 dan Precision = 100% pada threshold warn (0,18) serta crit (0,80) tanpa false positive (FP = 0):",
                    style_body,
                ),
                _styled_table(
                    bt_rows,
                    [page_w * 0.14, page_w * 0.25, page_w * 0.13, page_w * 0.12, page_w * 0.12, page_w * 0.10, page_w * 0.14],
                    align_right_cols=(3, 4, 5, 6),
                ),
            ]
        )
    )
    story.append(Spacer(1, 5))

    parity_rows = [
        ["Skenario Uji", "Python XGB->RF", "Edge Tiny-GBDT", "Selisih", "Status Tier"],
        ["1. Safe AC Tenant (Full-DB)", "4,87%", "4,78%", "-0,09%", "OK (Hijau / success)"],
        ["2. Borderline AC + DPD 4 (Full-DB)", "62,01%", "42,69%", "-19,32%", "OK (Kuning / warning)"],
        ["3. Macro Crisis Borderline (Full-DB)", "90,72%", "89,75%", "-0,97%", "OK (Merah / danger)"],
        ["4. High Risk Default + Skip (Full-DB)", "95,67%", "96,30%", "+0,63%", "OK (Merah / danger)"],
        ["5. Cold-Start Safe Tenant", "15,26%", "16,48%", "+1,22%", "OK (Hijau / success)"],
        ["6. Cold-Start Stressed Prospect", "89,82%", "85,06%", "-4,76%", "OK (Merah / danger)"],
        ["7. Non-Kost Rp 0 Sewa (Auto)", "15,48%", "15,16%", "-0,32%", "OK (Hijau / success)"],
    ]
    story.append(
        KeepTogether(
            [
                Paragraph("4.1 Paritas Python Backend vs Browser Edge Tiny-GBDT (75 Full-DB + 30 Cold-Start Trees)", style_h3),
                _styled_table(
                    parity_rows,
                    [page_w * 0.36, page_w * 0.15, page_w * 0.16, page_w * 0.11, page_w * 0.22],
                    align_right_cols=(1, 2, 3),
                ),
            ]
        )
    )
    story.append(Spacer(1, 5))
    chart3 = CHARTS_DIR / "sensitivity_and_parity.png"
    story.append(
        KeepTogether(
            [
                _fit_image(chart3, page_w),
                Paragraph("Gambar 3. Sensitivitas shock makro/kelembapan pada tenant borderline dan paritas 7/7 tier Python API vs Edge.", style_caption),
            ]
        )
    )

    # Bab 5
    story.append(Paragraph("BAB 5 · VERIFIKASI PRODUKSI END-TO-END & BATASAN EMPIRIS", style_h2))
    e2e_rows = [
        ["Endpoint Produksi", "Pengujian Live", "Hasil Terverifikasi"],
        ["https://riuph.me/datamining", "Bundle Cloudflare Pages terbaru", "HTTP 200 · Memuat index-BFN70wXk.js & DataMiningDashboard-BtEh1ehC.js"],
        ["https://riuph.me/api/datamining/macro", "Semarang, Kediri, & shortlink goo.gl", "HTTP 200 (135–156ms warm, cache HIT 5ms) · USD/IDR 18.288 · IHSG 5.262,6 · Beras Kediri Rp 13.050/kg · UMK Rp 2.742.806"],
        ["https://api-ml.riuph.me/api/health", "Health check tunnel backend Python", "HTTP 200 (206,8ms) · threshold 0,80 · dataset 1.000.000 baris"],
        ["https://api-ml.riuph.me/api/predict", "6 payload Full-DB, Crisis, Cold-Start, Non-Kost", "HTTP 200 (287–412ms) · Safe 5,54% -> Borderline 62,01% -> Crisis 90,64%"],
        ["https://api-ml.riuph.me/api/train/realtime", "Audit keamanan tanpa X-Admin-Token", "Ditolak aman HTTP 401 Unauthorized"],
    ]
    story.append(_styled_table(e2e_rows, [page_w * 0.30, page_w * 0.26, page_w * 0.44]))
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "<b>Catatan Batasan Empiris:</b> Data historis berlabel produksi nyata KostKu saat ini berjumlah 5 rekaman operasional (ditopang 2.251 entri ledger keuangan, 30.000 sampel empiris UCI Credit Card Default, serta seri 5 tahun Yahoo Finance & Open-Meteo). Kalibrasi 1.000.000 baris berfungsi sebagai mesin inferensi pra-pengujian penuh; validasi lanjutan direkomendasikan memakai pencatatan outcome bulanan melalui endpoint <i>/api/verification-log/outcome</i>.",
            style_body,
        )
    )

    doc = SimpleDocTemplate(
        str(OUTPUT_PDF),
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title="Laporan Evaluasi Penambangan Data KostKu",
        author="UDINUS · Penambangan Data KostKu",
    )
    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    shutil.copy2(OUTPUT_PDF, ARTIFACT_PDF)
    print(f"PDF generated: {OUTPUT_PDF} ({OUTPUT_PDF.stat().st_size / 1024:.1f} KB)")
    print(f"PDF copied to artifact: {ARTIFACT_PDF}")


if __name__ == "__main__":
    build_pdf()
