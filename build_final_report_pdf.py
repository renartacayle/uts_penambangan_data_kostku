"""Build the complete Academic + Engineering KostKu Data Mining Final Report PDF."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, List

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

BASE_DIR = Path(__file__).resolve().parent
ARTIFACTS_PATH = BASE_DIR / "model_artifacts.json"
CHARTS_DIR = BASE_DIR / "report_charts"
LOGO_UDINUS = CHARTS_DIR / "logo_udinus_hd.png"
OUTPUT_PDF = BASE_DIR / "LAPORAN_UAS_PENAMBANGAN_DATA_A11_KOSTKU.pdf"
ARTIFACT_PDF = Path(
    "/home/rena/.gemini/antigravity/brain/8090b981-64b6-4157-b388-69fa3cfe18aa/"
    "LAPORAN_UAS_PENAMBANGAN_DATA_A11_KOSTKU.pdf"
)


def _draw_cover_only(canvas: Any, doc: Any) -> None:
    """Cover page intentionally has no running header, footer, or page number."""
    return


def _draw_footer(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#94A3B8"))
    canvas.setLineWidth(0.5)
    canvas.line(40 * mm, 18 * mm, A4[0] - 30 * mm, 18 * mm)
    canvas.setFont("Times-Roman", 8.5)
    canvas.setFillColor(colors.HexColor("#334155"))
    canvas.drawString(
        40 * mm,
        13 * mm,
        "Laporan UAS Penambangan Data · Oscar Herdian Wijaya (A11.2025.16309) · FIK UDINUS",
    )
    canvas.setFont("Times-Roman", 9.0)
    roman_front = {2: "i", 3: "ii", 4: "iii", 5: "iv"}
    page_label = roman_front[doc.page] if doc.page in roman_front else f"Halaman {max(1, doc.page - 5)}"
    canvas.drawRightString(A4[0] - 30 * mm, 13 * mm, page_label)
    canvas.restoreState()


def _styled_table(
    rows: List[List[Any]],
    col_widths: List[float],
    header_bg: str = "#0B2545",
    zebra_bg: str = "#F8FAFC",
    align_right_cols: tuple[int, ...] = (),
    font_size: float = 7.0,
) -> Table:
    leading = font_size + 2.2
    cell_style = ParagraphStyle(
        f"TblCell_{font_size}",
        fontName="Times-Roman",
        fontSize=font_size,
        leading=leading,
        textColor=colors.HexColor("#0F172A"),
    )
    cell_style_right = ParagraphStyle(
        f"TblCellRight_{font_size}",
        parent=cell_style,
        alignment=TA_RIGHT,
    )
    head_style = ParagraphStyle(
        f"TblHead_{font_size}",
        fontName="Times-Bold",
        fontSize=font_size + 0.2,
        leading=leading,
        textColor=colors.white,
    )
    head_style_right = ParagraphStyle(
        f"TblHeadRight_{font_size}",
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
        ("LEFTPADDING", (0, 0), (-1, -1), 4.2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4.2),
        ("TOPPADDING", (0, 0), (-1, -1), 3.0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.0),
    ]
    for r_idx in range(1, len(wrapped_rows)):
        if r_idx % 2 == 0:
            style_cmds.append(("BACKGROUND", (0, r_idx), (-1, r_idx), colors.HexColor(zebra_bg)))
    tbl.setStyle(TableStyle(style_cmds))
    return tbl


def _fit_image(img_path: Path, max_width: float, max_height: float = 165 * mm) -> Image:
    from PIL import Image as PILImage

    with PILImage.open(img_path) as im:
        w, h = im.size
    ratio = h / float(w)
    target_w = max_width
    target_h = target_w * ratio
    if target_h > max_height:
        target_h = max_height
        target_w = target_h / ratio
    return Image(str(img_path), width=target_w, height=target_h)


def build_pdf() -> None:
    with open(ARTIFACTS_PATH, "r", encoding="utf-8") as f:
        art = json.load(f)

    styles = getSampleStyleSheet()
    style_cover_top = ParagraphStyle(
        "CoverTop",
        parent=styles["Normal"],
        fontName="Times-Bold",
        fontSize=13.0,
        leading=17.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0B2545"),
    )
    style_cover_title = ParagraphStyle(
        "CoverTitle",
        parent=styles["Normal"],
        fontName="Times-Bold",
        fontSize=13.5,
        leading=18.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0F172A"),
    )
    style_cover_sub = ParagraphStyle(
        "CoverSub",
        parent=styles["Normal"],
        fontName="Times-Roman",
        fontSize=11.0,
        leading=15.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#1E293B"),
    )
    style_cover_author = ParagraphStyle(
        "CoverAuthor",
        parent=styles["Normal"],
        fontName="Times-Roman",
        fontSize=11.5,
        leading=16.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0F172A"),
    )
    style_cover_inst = ParagraphStyle(
        "CoverInst",
        parent=styles["Normal"],
        fontName="Times-Bold",
        fontSize=12.0,
        leading=16.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0B2545"),
    )
    style_h2 = ParagraphStyle(
        "SectionH2",
        parent=styles["Normal"],
        fontName="Times-Bold",
        fontSize=12.5,
        leading=16.5,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0B2545"),
        spaceBefore=4,
        spaceAfter=10,
        keepWithNext=True,
    )
    style_h3 = ParagraphStyle(
        "SubH3",
        parent=styles["Normal"],
        fontName="Times-Bold",
        fontSize=11.0,
        leading=14.5,
        textColor=colors.HexColor("#0B2545"),
        spaceBefore=8,
        spaceAfter=3.5,
        keepWithNext=True,
    )
    style_body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Times-Roman",
        fontSize=10.5,
        leading=14.8,
        alignment=TA_JUSTIFY,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=6.0,
    )
    style_ref = ParagraphStyle(
        "RefItem",
        parent=styles["Normal"],
        fontName="Times-Roman",
        fontSize=9.0,
        leading=12.2,
        alignment=TA_JUSTIFY,
        textColor=colors.HexColor("#0F172A"),
        leftIndent=14,
        firstLineIndent=-14,
        spaceAfter=3.0,
    )
    style_caption = ParagraphStyle(
        "Caption",
        parent=styles["Normal"],
        fontName="Times-Italic",
        fontSize=8.5,
        leading=11.2,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#334155"),
        spaceBefore=3.0,
        spaceAfter=7.0,
    )

    page_w = A4[0] - 70 * mm  # Margin kiri 4 cm + kanan 3 cm = 140 mm printable width
    story: List[Any] = []

    # HALAMAN 1: SAMPUL RESMI FIK UDINUS (COVER DEPAN)
    story.append(Paragraph("LAPORAN PROYEK AKHIR<br/>UJIAN AKHIR SEMESTER (UAS)", style_cover_top))
    story.append(Spacer(1, 9 * mm))
    story.append(
        Paragraph(
            "PREDIKSI RISIKO TUNGGAKAN PEMBAYARAN SEWA KOST MENGGUNAKAN HIERARCHICAL XGBOOST-RF, CALIBRATED TINY-GBDT EDGE SURROGATE, DAN TELEMETRI MAKRO-PANGAN INDONESIA",
            style_cover_title,
        )
    )
    story.append(Spacer(1, 7 * mm))
    story.append(
        Paragraph(
            "Laporan ini disusun guna memenuhi salah satu syarat evaluasi Ujian Akhir Semester (UAS)<br/>Mata Kuliah Penambangan Data (<i>Data Mining</i>)",
            style_cover_sub,
        )
    )
    story.append(Spacer(1, 9 * mm))
    if LOGO_UDINUS.exists():
        logo_img = _fit_image(LOGO_UDINUS, 36 * mm, 36 * mm)
        logo_img.hAlign = "CENTER"
        story.append(logo_img)
    story.append(Spacer(1, 9 * mm))
    story.append(
        Paragraph(
            "Disusun Oleh:<br/><br/>"
            "<b>Oscar Herdian Wijaya</b><br/>"
            "<b>NIM: A11.2025.16309</b><br/>"
            "Kelompok / Kelas: A11.4514<br/><br/>"
            "Dosen Pengampu:<br/>"
            "<b>Junta Zeniarja, M.Kom</b>",
            style_cover_author,
        )
    )
    story.append(Spacer(1, 11 * mm))
    story.append(
        Paragraph(
            "PROGRAM STUDI S1 TEKNIK INFORMATIKA<br/>"
            "FAKULTAS ILMU KOMPUTER<br/>"
            "UNIVERSITAS DIAN NUSWANTORO<br/>"
            "SEMARANG<br/>"
            "2026",
            style_cover_inst,
        )
    )
    story.append(PageBreak())

    ds = art["dataset_stats"]
    pm = art["primary_model"]
    pm_m = pm["metrics"]
    cold = art["cold_start_model"]
    cold_m = cold["metrics"]
    t2 = art["tier2_evaluation"]
    ep = art["empirical_provenance"]
    uci = ep["uci_benchmark"]
    uci_cmp = ep["uci_vs_bootstrap_comparison"]
    ledger = ep["kostku_ledger_stats"]
    hist = ep["historical_series_stats"]
    reg = art["regulatory_benchmarks"]

    # HALAMAN 2 (i): LEMBAR PENGESAHAN
    story.append(Paragraph("LEMBAR PENGESAHAN", style_h2))
    story.append(Spacer(1, 6 * mm))
    story.append(
        Paragraph(
            "Laporan Proyek Akhir Ujian Akhir Semester (UAS) Mata Kuliah Penambangan Data (<i>Data Mining</i>) ini telah disusun dan disahkan untuk diajukan sebagai salah satu syarat evaluasi akademik pada Program Studi S1 Teknik Informatika, Fakultas Ilmu Komputer, Universitas Dian Nuswantoro Semarang.",
            style_body,
        )
    )
    story.append(Spacer(1, 4 * mm))
    pengesahan_rows = [
        ["Atribut Proyek", "Keterangan"],
        ["Judul Proyek UAS", "Prediksi Risiko Tunggakan Pembayaran Sewa Kost Menggunakan Hierarchical XGBoost-RF, Calibrated Tiny-GBDT Edge Surrogate, dan Telemetri Makro-Pangan Indonesia (Multi-Domain: Kost, Iuran, Cicilan/Utang)"],
        ["Nama Penyusun", "Oscar Herdian Wijaya"],
        ["NIM", "A11.2025.16309"],
        ["Kelompok / Kelas", "A11.4514"],
        ["Program Studi / Fakultas", "S1 Teknik Informatika · Fakultas Ilmu Komputer (FIK)"],
        ["Institusi", "Universitas Dian Nuswantoro (UDINUS) Semarang"],
        ["Dosen Pengampu", "Junta Zeniarja, M.Kom"],
        ["Tautan Produksi Live", "https://riuph.me/datamining · API: https://api-ml.riuph.me"],
    ]
    story.append(_styled_table(pengesahan_rows, [page_w * 0.30, page_w * 0.70], font_size=8.2))
    story.append(Spacer(1, 14 * mm))
    sig_style = ParagraphStyle(
        "SigCenter",
        fontName="Times-Roman",
        fontSize=10.0,
        leading=14.0,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#0F172A"),
    )
    sig_tbl = Table(
        [
            [
                Paragraph("Menyetujui,<br/>Dosen Pengampu<br/><br/><br/><br/><b><u>Junta Zeniarja, M.Kom</u></b><br/>FIK Universitas Dian Nuswantoro", sig_style),
                Paragraph("Semarang, Desember 2026<br/>Penyusun,<br/><br/><br/><br/><b><u>Oscar Herdian Wijaya</u></b><br/>NIM. A11.2025.16309", sig_style),
            ]
        ],
        colWidths=[page_w * 0.50, page_w * 0.50],
    )
    sig_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(sig_tbl)
    story.append(PageBreak())

    # HALAMAN 3 (ii): KATA PENGANTAR
    story.append(Paragraph("KATA PENGANTAR", style_h2))
    story.append(Spacer(1, 4 * mm))
    story.append(
        Paragraph(
            "Puji syukur kehadirat Tuhan Yang Maha Esa atas rahmat dan karunia-Nya sehingga penulis dapat menyelesaikan <b>Laporan Proyek Akhir Ujian Akhir Semester (UAS) Penambangan Data</b> dengan judul <i>\"Prediksi Risiko Tunggakan Pembayaran Sewa Kost Menggunakan Hierarchical XGBoost-RF, Calibrated Tiny-GBDT Edge Surrogate, dan Telemetri Makro-Pangan Indonesia\"</i> beserta implementasi dashboard web interaktif yang telah berjalan secara daring pada <i>https://riuph.me/datamining</i>.",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "Proyek ini dirancang untuk menjawab tantangan nyata dalam deteksi dini risiko gagal bayar sewa kost (<i>skip risk</i>), iuran rutin (SPP/IPL/BPJS), maupun cicilan/utang mikro tanpa terjebak <i>zero-history trap</i> bagi calon pengguna baru. Dengan memadukan arsitektur <i>Hierarchical Machine Learning 3-Level</i>, distilasi <i>Tiny-GBDT Edge Surrogate</i>, klasterisasi <i>K-Means</i>, <i>Explainable AI (XAI) 4-Panel</i>, serta Asisten AI v3 berbasis <i>Counterfactual Solver</i>, seluruh proses data mining mulai dari pemahaman data hingga deployment produksi dapat diaudit secara transparan.",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "Penulis mengucapkan terima kasih yang sebesar-besarnya kepada <b>Bapak Junta Zeniarja, M.Kom</b> selaku dosen pengampu mata kuliah Penambangan Data di Fakultas Ilmu Komputer Universitas Dian Nuswantoro atas arahan akademik, masukan terkait interpretabilitas XAI, serta standar evaluasi yang mendorong terwujudnya sistem ini.",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "Penulis menyadari bahwa penelitian dan perangkat lunak ini masih dapat terus dikembangkan seiring bertambahnya data transaksi lapangan yang tervalidasi. Oleh karena itu, kritik dan saran yang membangun sangat diharapkan demi penyempurnaan di masa mendatang.",
            style_body,
        )
    )
    story.append(Spacer(1, 10 * mm))
    story.append(
        Paragraph(
            "Semarang, Desember 2026<br/><b>Oscar Herdian Wijaya</b>",
            ParagraphStyle("KataSign", parent=style_body, alignment=TA_RIGHT),
        )
    )
    story.append(PageBreak())

    # HALAMAN 4 (iii): DAFTAR ISI, DAFTAR GAMBAR & DAFTAR TABEL
    story.append(Paragraph("DAFTAR ISI, DAFTAR GAMBAR &amp; DAFTAR TABEL", style_h2))
    toc_rows = [
        ["Bagian / Bab", "Judul Bagian", "Halaman"],
        ["Halaman Awal", "Sampul Resmi, Lembar Pengesahan, Kata Pengantar, Daftar Isi, Abstrak", "i – iv"],
        ["BAB I", "Identifikasi Masalah, Rumusan, Tujuan & Kerangka 3-Tier SLA", "Bagian 1"],
        ["BAB II", "Cara Kerja AI, Argumen Hierarchy ML, K-Means Clustering & Audit Kalibrasi ECE", "Bagian 2"],
        ["BAB III", "Kamus Fitur (42 Input Model), Regulasi PLN/Dunning & 17 Wilayah UMK", "Bagian 3"],
        ["BAB IV", "Ablation, Benchmark 8 Model, Confusion Matrix, Learning Curve & UCI Riil", "Bagian 4"],
        ["BAB V", "Audit Korelasi Dataset 1M & Feature Importance Level-3", "Bagian 5"],
        ["BAB VI", "Audit Ledger KostKu, Backtest Nyata, Uji Stress & Paritas 7/7 Edge", "Bagian 6"],
        ["BAB VII", "Verifikasi Produksi End-to-End Live & Keamanan", "Bagian 7"],
        ["BAB VIII", "Hasil Lengkap Pengujian Otomatis (64/64 Test PASS · Zero Error)", "Bagian 8"],
        ["BAB IX", "Keterbatasan Empiris, Asisten AI v3, Multi-Domain, Kesimpulan & Saran", "Bagian 9"],
        ["Daftar Pustaka", "Referensi Ilmiah, Sumber Data Resmi & Tautan Repositori", "Pustaka"],
        ["Lampiran A", "Panduan Reproduksibilitas Kode, API & Verifikasi Otomatis", "Lampiran"],
    ]
    story.append(_styled_table(toc_rows, [page_w * 0.22, page_w * 0.62, page_w * 0.16], align_right_cols=(2,), font_size=7.6))
    story.append(Spacer(1, 5 * mm))
    fig_tbl_rows = [
        ["Daftar Gambar & Audit Utama", "Keterangan Visual / Evaluasi Terlampir"],
        ["Gambar 1", "Flowchart End-to-End Cara Kerja AI KostKu (4 Sumber Input -> Router -> 3-Tier SLA)"],
        ["Gambar 2", "Alur Pelatihan 1 Juta Baris + Distilasi Tiny-GBDT & Anatomi Thinking Level-1/2/3"],
        ["Gambar 2b", "Visualisasi K-Means (k=4) Tanpa Label vs Overlay Label Payment_Status (PCA 2D)"],
        ["Gambar 2c", "Reliability Diagram 10-Bin (ECE = 0,0249) & Benchmark 8 Model (LightGBM/HGB vs Hierarchy ML)"],
        ["Gambar 2d", "Bukti Empiris 200k Holdout: Hierarchical ML vs Single AI (Reduksi FP -57,6% s/d -79,6%)"],
        ["Gambar 3 & 3b", "Ablation 4 Tahap, Benchmark Model, Confusion Matrix 2x2, ROC Curve & Learning Curve (2.4k->800k)"],
        ["Gambar 3c", "Komparasi Data & ROC-AUC Lintas-Studi (KostKu UAS vs Riset Internasional Berg/Bussmann/UCI)"],
        ["Gambar 3d", "Uji Signifikansi 95% CI, Mitigasi Error Conformal Band 90% & Efisiensi Latensi Edge vs Server"],
        ["Gambar 4 & 5", "Top-15 Korelasi Pearson, Feature Importance Level-3, Sensitivity & Parity 7/7"],
        ["Tabel Audit", "Ringkasan UAS, 3-Tier SLA, K-Means, 42 Fitur, 17 Wilayah UMK, 8 Benchmark, 59 Test PASS"],
    ]
    story.append(_styled_table(fig_tbl_rows, [page_w * 0.26, page_w * 0.74], font_size=7.6))
    story.append(PageBreak())

    # HALAMAN 5 (iv): ABSTRAK & RINGKASAN EKSEKUTIF
    story.append(Paragraph("ABSTRAK", style_h2))
    story.append(
        Paragraph(
            "Pengelolaan arus kas rumah kost skala menengah menghadapi risiko keterlambatan pembayaran dan penghuni keluar mendadak (<i>skip risk</i>), sementara penagihan yang tidak tepat sasaran dapat menurunkan retensi penghuni. Penelitian ini membangun sistem peringatan dini risiko gagal bayar sewa kost (<i>KostKu Default Risk Pipeline</i>) berbasis <b>42 fitur</b> yang memadukan data kontrak/dunning internal, perilaku IoT kamar (SmartLock dan konsumsi kWh listrik), serta telemetri makroekonomi-pangan Indonesia secara langsung (kurs USD/IDR, IHSG, inflasi CPI, harga pangan Bapanas RI, cuaca Open-Meteo, tarif listrik Permen ESDM 7/2024, dan UMK/UMP 2026 pada 17 kota). Arsitektur utama menggunakan <b>Hierarchical ML 3-Level</b> (<i>XGBoost Env</i> 0,20 dan <i>XGBoost Fin</i> 0,80 via 3-Fold Out-of-Fold menuju <i>Random Forest Meta-Arbitrator</i> serta kalibrasi <i>Platt Sigmoid</i>) yang didistilasi menjadi <i>Tiny-GBDT Edge Surrogate</i> agar berjalan di browser dengan paritas 7/7 tier terhadap API Python. Pada uji <i>holdout</i> 200.000 baris dari total 1.000.000 baris (terjangkar 30.000 data kredit riil UCI dan 2.251 catatan ledger KostKu), model mencapai <b>ROC-AUC 0,9489</b>, <b>PR-AUC 0,9386</b>, <b>Precision 93,64%</b>, <b>Brier Score 0,0882</b>, dan <b>ECE 0,0249</b>, mengungguli <i>CART</i>, <i>Logistic Regression</i>, dan <i>Flat Random Forest</i> dalam benchmark 8 algoritma (termasuk <i>LightGBM</i> dan <i>HistGradientBoosting</i>). Sistem dilengkapi klasterisasi <b>K-Means (k=4)</b>, <b>Mode Multi-Domain</b> (Sewa Kost, Iuran Rutin SPP/IPL/BPJS, serta Cicilan/Utang Mikro berbasis <i>Debt Service Ratio</i>), <b>Suite XAI 4-Panel</b> (<i>Seandainya...</i>, 25 kasus serupa K-NN, aturan pohon, dan periksa silang Shapley), <b>Asisten AI v3 Counterfactual Solver</b>, serta telah lolos <b>64/64 pengujian otomatis</b> dan ter-deploy aktif di <i>https://riuph.me/datamining</i>.",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "<b>Kata Kunci:</b> <i>Penambangan Data, Prediksi Tunggakan Sewa, Hierarchical XGBoost-RF, Kalibrasi Probabilitas ECE, Explainable AI (XAI), K-Means Clustering.</i>",
            style_body,
        )
    )
    story.append(Spacer(1, 6))
    story.append(Paragraph("Ringkasan Parameter Audit Proyek UAS", style_h3))

    meta_rows = [
        ["Parameter Audit", "Hasil Terverifikasi Terbaru"],
        ["Ukuran Dataset & Split", f"{ds['total_rows']:,} baris ({ds['train_rows']:,} latih / {ds['holdout_rows']:,} holdout) · Default Rate {ds['default_rate_pct']}% ({ds['default_count']:,} nunggak / {ds['safe_count']:,} aman)"],
        ["Arsitektur Utama (Full-DB)", f"Hierarchical Level-3: XGBoost Env (w={pm.get('w_env', 0.2):.2f}) + Fin (w={pm.get('w_fin', 0.8):.2f}) -> Soft-Voting -> Meta-RF (6 fitur meta) + Platt Sigmoid"],
        ["Metrik Utama (Holdout 200k)", f"Precision {pm_m['precision']*100:.2f}% | Recall {pm_m['recall']*100:.2f}% | F1 {pm_m['f1_score']:.4f} | ROC-AUC {pm_m['roc_auc']:.4f} | PR-AUC {pm_m['pr_auc']:.4f} | Brier {pm_m['brier_score']:.4f} | ECE 0,0249"],
        ["Cold-Start Fallback (0 DB)", f"Platt Monotonic XGBoost ({cold['feature_count']} fitur) · AUC {cold_m['roc_auc']:.4f} | Precision {cold_m['precision']*100:.2f}% | Recall {cold_m['recall']*100:.2f}%"],
        ["Distilasi Browser Edge", "85 Tree Depth-5 (Full-DB) + 30 Tree Depth-4 (Cold-Start) · 7/7 (100%) Tier Parity vs Python API"],
        ["Deploy Online & Full Code", "Web Live: https://riuph.me/datamining | API: https://api-ml.riuph.me | GitHub: renartacayle/riuph-web & uts_penambangan_data_kostku"],
        ["Suites Pengujian Otomatis", "64/64 Automated Tests PASS (22 Python API/Security/Chat/Maps + 42 TypeScript/React UI across 13 suites, 0 TS errors) · Live E2E HTTP 200"],
        ["Sumber Empiris & Ledger", f"30.000 UCI Credit Riil (AUC {uci['hierarchical_metrics']['roc_auc']:.4f}) + {ledger['combined_ledger_records']:,} Ledger KostKu (Rp {ledger['combined_volume_idr']:,}) + {hist['combined_daily_points']:,} Hari Seri 5Y"],
    ]
    story.append(_styled_table(meta_rows, [page_w * 0.28, page_w * 0.72]))
    story.append(PageBreak())

    # BAB I: IDENTIFIKASI MASALAH, TUJUAN & TARGET PRESKRIPTIF
    story.append(Paragraph("BAB I<br/>IDENTIFIKASI MASALAH, RUMUSAN, TUJUAN &amp; KERANGKA 3-TIER SLA", style_h2))
    story.append(
        Paragraph(
            "<b>1.1 Latar Belakang & Urgensi Operasional:</b> Pengelola rumah kost skala menengah (seperti ekosistem KostKu dengan puluhan hingga ratusan kamar) menghadapi tantangan arus kas ketika keterlambatan pembayaran baru disadari setelah jatuh tempo (<i>Days Past Due</i> membesar) atau penghuni pergi mendadak (<i>skip risk</i>). Di sisi lain, penagihan agresif terhadap penghuni yang sebenarnya hanya mengalami tekanan biaya hidup musiman berisiko merusak retensi pelanggan. Oleh karena itu diperlukan sistem peringatan dini berbasis titik waktu H-10 hingga pre-screening calon penghuni baru.",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "<b>1.2 Rumusan Masalah & Tujuan Penelitian:</b> (1) Bagaimana memodelkan risiko tunggakan dengan menggabungkan sinyal finansial internal kost (tagihan, deposit, dunning) bersama sinyal perilaku non-finansial (akses SmartLock, beban kWh AC/elektronik, komplain) serta tekanan makroekonomi regional (kurs USD/IDR, IHSG, inflasi CPI, harga pangan Bapanas, cuaca lokal)?; (2) Bagaimana menjaga presisi tinggi (&gt;= 90%) pada peringatan kritis tanpa menimbulkan <i>zero-history trap</i> bagi calon penghuni baru (<i>Cold-Start</i>)?; dan (3) Bagaimana men-deploy model dari backend Python ke runtime Cloudflare Edge/Browser secara ringan dan konsisten?",
            style_body,
        )
    )
    sla_rows = [
        ["Kategori 3-Tier SLA", "Ambang Probabilitas", "Strategi Bisnis & Tindakan Preskriptif KostKu"],
        ["Tier 1 · Aman (Hijau)", "P < 0,38 (< 38%)", "Arus kas & kedisiplinan bayar sehat; pertahankan relasi reguler & program loyalitas perpanjangan sewa."],
        ["Tier 2 · Waspada (Kuning)", "0,38 <= P < 0,805", "Intervensi preventif ramah: tindak lanjuti keluhan kamar, audit konsumsi kWh AC/elektronik, kirim pengingat H-3 sebelum dunning, dan tawarkan skema split-payment."],
        ["Tier 3 · Kritis (Merah)", "P >= 0,805 (>= 80,5%)", "Presisi terkalibrasi 93,64% (minim salah tuduh): aktifkan penagihan prioritas, kunci kontrak/deposit penuh sebelum perpanjangan, dan eskalasi manajemen risiko skip."],
    ]
    story.append(_styled_table(sla_rows, [page_w * 0.22, page_w * 0.17, page_w * 0.61]))
    story.append(Spacer(1, 5))

    story.append(Paragraph("1.4 Matriks Pemetaan Rubrik CRISP-DM (6 Fase -&gt; Kode -&gt; Bukti Terverifikasi)", style_h3))
    crispdm_rows = [
        ["Fase CRISP-DM", "Implementasi Berkas / Modul", "Bukti & Luaran Terverifikasi"],
        ["1. Business Understanding", "3-Tier SLA, Multi-Domain (Kost/Iuran/Utang DSR) & Cost-Benefit Elkan (2001)", "Presisi Tier 3 93,64%, saving optimal tau* pada ThresholdCostBenefitCard.tsx."],
        ["2. Data Understanding", "fetch_real_sources.py, generate_dataset.py, K-Means (k=4) + PCA 2D", "1M baris (41,07% default), 30k UCI Credit, 2.713 ledger, K-Means Silhouette 0,1778."],
        ["3. Data Preparation", "ml_pipeline.py (SimpleImputer, StandardScaler, OHE, anti-leakage fit_scope=X_train)", "42 input -> 61 engineered features, zero leakage (scaler fit pada 800k train)."],
        ["4. Modeling", "ml_pipeline.py (3-Fold OOF XGBoost Env/Fin -> Meta-RF + Platt + LightGBM/HGB)", "8 benchmark model, monotonic constraints, distilasi 85+30 Tiny-GBDT trees."],
        ["5. Evaluation", "test_api_security.py, test_chat_assistant.py, test_maps_and_regions.py, npm test", "ROC-AUC 0,9489, ECE 0,0249, 64/64 automated tests PASS (22 Python + 42 TS/UI), 7/7 Edge parity."],
        ["6. Deployment", "api_server.py (api-ml.riuph.me), DataMiningDashboard.tsx (riuph.me/datamining)", "Cloudflare Pages + systemd tunnel (HTTP 200, p50 371,1 ms / p95 603,6 ms)."],
    ]
    story.append(_styled_table(crispdm_rows, [page_w * 0.21, page_w * 0.40, page_w * 0.39], font_size=6.8))
    story.append(Spacer(1, 5))

    story.append(Paragraph("1.3 Kajian Penelitian Terdahulu (Dukungan Riset Internasional &amp; Nasional)", style_h3))
    story.append(
        Paragraph(
            "Untuk memperkuat landasan ilmiah setiap komponen arsitektur—mulai dari penggunaan sinyal perilaku non-finansial (<i>digital footprint</i> &amp; IoT), keunggulan model berbasis pohon pada data tabular, kalibrasi probabilitas (<i>ECE</i>), hingga penjelasan counterfactual &amp; Shapley—penelitian ini merujuk pada studi <i>peer-reviewed</i> internasional berikut:",
            style_body,
        )
    )
    lit_rows = [
        ["Peneliti & Tahun", "Jurnal / Konferensi Internasional", "Temuan Utama & Kontribusi Ilmiah", "Implementasi pada KostKu UAS"],
        ["Lessmann et al. (2015)", "European Journal of Operational Research, 247(1), 124–136", "Benchmark 41 klasifier credit scoring membuktikan ensemble heterogen unggul signifikan atas model tunggal.", "Dasar arsitektur Hierarchical XGBoost -> Meta-RF (AUC 0,9489) dibanding CART/LR/RF."],
        ["Berg et al. (2020)", "The Review of Financial Studies, 33(7), 2845–2897", "Jejak digital non-finansial (digital footprints) sangat informatif memprediksi gagal bayar saat histori kredit minim.", "Dasar fitur SmartLock, kWh, komplain, & mode Cold-Start (tanpa histori DB KostKu)."],
        ["Grinsztajn et al. (2022)", "NeurIPS 2022, Vol. 35, 507–520", "Model berbasis pohon (XGBoost/RF/GBDT) konsisten mengungguli Deep Learning pada data tabular heterogen.", "Justifikasi pemilihan XGBoost + RF + LightGBM/HGB dibanding Neural Network/LSTM."],
        ["Bussmann et al. (2021)", "Computational Economics, 57(1), 203–216", "Integrasi Explainable AI (XAI) berbasis Shapley pada credit risk meningkatkan akuntabilitas keputusan risiko.", "Dasar Panel XAI Periksa Silang Shapley & peringkat fitur penggerak risiko."],
        ["Lundberg & Lee (2017)", "NIPS 2017, Vol. 30, 4765–4774", "Memperkenalkan kerangka SHAP untuk mengukur kontribusi marginal tiap fitur secara adil dan konsisten.", "Validasi arah risiko (risk_up / risk_down) pada kartu Periksa Silang Shapley."],
        ["Wachter et al. (2018)", "Harvard Journal of Law & Technology, 31(2), 841–887", "Counterfactual explanations memberi panduan perubahan minimal yang dapat ditindaklanjuti pengguna.", "Dasar Panel 'Seandainya...' & Counterfactual Solver Chat AI v3 (sewa/gaji/deposit)."],
        ["Guo et al. (2017)", "ICML 2017, PMLR 70, 1321–1330", "Menunjukkan pentingnya audit Reliability Diagram & Expected Calibration Error (ECE) untuk mencegah overconfidence.", "Audit 10-Bin Reliability Diagram dengan ECE = 0,0249 & kalibrasi Platt Sigmoid."],
        ["Ke et al. (2017)", "NIPS 2017, Vol. 30, 3146–3154", "LightGBM (GOSS & EFB) mempercepat pelatihan GBDT skala besar pada data tabular berdimensi tinggi.", "Benchmark LightGBM Single-Stage (AUC 0,9517) pada 800 ribu baris latih."],
    ]
    story.append(
        _styled_table(
            lit_rows,
            [page_w * 0.17, page_w * 0.23, page_w * 0.31, page_w * 0.29],
            font_size=6.8,
        )
    )
    story.append(Spacer(1, 4))

    # BAB II: CARA KERJA AI + FLOWCHART + TRAINING/THINKING CHARTS
    story.append(PageBreak())
    story.append(Paragraph("BAB II<br/>CARA KERJA AI: INPUT, PREPROCESSING, TRAINING, THINKING &amp; OUTPUT", style_h2))
    ai_flow_rows = [
        ["Tahap Siklus AI", "Mekanisme & Spesifikasi Teknis Terverifikasi"],
        ["1. Input Multi-Sumber (42 Input)", "Menggabungkan DB operasional KostKu (sewa, deposit, DPD, riwayat telat, SmartLock 30h, komplain, kantin, delta tren 30h), profil & koordinat Maps (17 kota Kepgub UMK 2026 + jarak komuter & tanggungan), telemetri live (Yahoo/ECB USD-IDR/IHSG/DXY, Bapanas RI 9+ pangan termasuk Kedelai & seluruh tipe Tepung, Open-Meteo Suhu & RH, World Bank CPI), dan regulasi PLN Permen ESDM 7/2024."],
        ["2. Preprocessing & Feature Engineering", "Sanitasi outlier, Non-Kost auto-zero, clamping rasio (Bill/Income [0..3], Rent/Income [0..2,5]), Z-Score + OHE pada 800k data latih, serta derivasi interaksi (Late_Rent_Interact, Commute_Cost_IDR, Discretionary_Cash, Thermal_AC_Load T+RH, Macro_Stress_Idx) tanpa target leakage."],
        ["3. Training & Distilasi (1.000.000 Baris)", "Penjangkaran empiris (30k UCI Credit + 2.251 ledger + seri 5Y) -> sintesis 1M baris -> 3-Fold OOF training (XGBoost Env 0,20 + Fin 0,80 -> Meta-RF) -> kalibrasi F0.5/Youden J -> distilasi ke Edge Tiny-GBDT (85 Full-DB + 30 Cold-Start trees, borderline weighted)."],
        ["4. Thinking Internal & Self-Learning", "Router memilih Full-DB jika Sewa > 0 & ada histori atau Cold-Start/Non-Kost jika 0 histori. Output: Probabilitas P (0–100%), Top Risk & Protective Drivers, Tier 1/2/3 SLA, serta loop Self-Learning dari outcome nyata (actual_outcome = 0/1) via /api/train/realtime."],
        ["5. UX Dashboard Live (riuph.me)", "Split Kiri = AUTO FILL API (Read-Only: FX/IHSG/Bapanas/Cuaca/UMK) & Kanan = FILL MANUAL (Utama + 11 Opsional + Katalog Elektronik Custom), tombol Calculate, K-Means Cluster (Berlabel vs Tanpa Label), serta Asisten AI 30-Intent Grounded RAG + Live What-If & Komparasi A vs B."],
    ]
    story.append(_styled_table(ai_flow_rows, [page_w * 0.27, page_w * 0.73]))
    story.append(Spacer(1, 5))
    story.append(
        KeepTogether(
            [
                _fit_image(CHARTS_DIR / "ai_architecture_flowchart.png", page_w),
                Paragraph("Gambar 1. Flowchart end-to-end cara kerja AI KostKu mulai dari 4 sumber input, feature engineering & router, dual-mode thinking, hingga output SLA & audit loop.", style_caption),
            ]
        )
    )
    story.append(Spacer(1, 4))
    story.append(
        KeepTogether(
            [
                _fit_image(CHARTS_DIR / "ai_training_and_thinking_chart.png", page_w),
                Paragraph("Gambar 2. Alur pelatihan 1 juta baris + distilasi Tiny-GBDT (kiri), anatomi thinking internal Level-1/2/3 pada 3 kasus nyata (kanan atas), dan distribusi bobot domain Meta-RF (kanan bawah).", style_caption),
            ]
        )
    )

    story.append(
        Paragraph(
            "<b>2.1 Argumen Ilmiah Mengapa Menggunakan Hierarchical ML (Bukan Model Tunggal):</b> "
            "(1) <i>Dekomposisi Domain Bebas Dominasi (Wolpert, 1992 · Stacked Generalization)</i>: mencampur 42 fitur sekaligus dalam satu pohon datar menyebabkan fitur dunning mendominasi split awal sehingga sinyal IoT kamar dan tekanan makro terpinggirkan. Pemisahan Level-1 menjadi Pakar Lingkungan/IoT/Makro (<i>XGBoost Env</i>, w=0,20) dan Pakar Keuangan/Tagihan (<i>XGBoost Fin</i>, w=0,80) menjaga kedua sinyal tetap terukur; "
            "(2) <i>Pencegahan Overfitting Meta-Fitur via 3-Fold OOF + Monotonic Constraints (Chen &amp; Guestrin, 2016)</i>: prediksi probabilitas Level-1 dihasilkan secara Out-of-Fold sebelum masuk ke <i>Random Forest Meta-Arbitrator (Breiman, 2001)</i>; "
            "(3) <i>Separasi Ketidaksepakatan Pakar &amp; Kalibrasi Probabilitas (Platt, 1999)</i>: 6 meta-fitur menangkap interaksi (<i>meta_env_x_fin</i>) serta konflik antar-pakar (<i>meta_expert_gap</i>), sehingga menaikkan ROC-AUC menjadi <b>0,9489</b> dan Precision <b>93,64%</b> — mengungguli CART (0,9038), Logistic Regression (0,9096), dan Flat Random Forest (0,9223).",
            style_body,
        )
    )
    story.append(Spacer(1, 4))

    story.append(Paragraph("2.1b Analisis Mendalam: Mengapa Tidak Menggunakan Single AI (Model Tunggal)? — Bukti Data &amp; Riset Internasional", style_h3))
    story.append(
        Paragraph(
            "Pada uji <i>holdout</i> 200.000 baris, model tunggal (<i>Single AI</i>) seperti <b>LightGBM</b> (AUC 0,9517) dan <b>HistGradientBoosting</b> (AUC 0,9518) memang mencatat ROC-AUC sedikit lebih tinggi (+0,0028), tetapi menghasilkan <b>9.555 hingga 19.843 False Positive (salah tuduh nunggak)</b> — lebih dari <b>2,36x hingga 4,90x lipat</b> dibanding <b>Hierarchical XGBoost -&gt; Meta-RF (4.048 FP · Precision 93,64%)</b>. Lima alasan berbasis data dan riset <i>peer-reviewed</i> internasional melandasi penolakan arsitektur <i>Single AI</i>:",
            style_body,
        )
    )
    why_not_single_rows = [
        ["Model Evaluasi (200k Holdout)", "Precision", "False Positive (FP)", "Kenaikan FP vs Hierarchy", "ROC-AUC", "Kelemahan Utama Jika Dipakai Single AI"],
        ["Hierarchical XGBoost -> RF (Utama)", "93,64%", "4.048", "Baseline (Terbaik)", "0,9489", "Dekomposisi Env 20% + Fin 80% + Platt menjaga FP minimum"],
        ["XGBoost Single-Stage", "87,42%", "9.555", "+136,0% (2,36x)", "0,9443", "Fitur dunning mendominasi split awal; sinyal IoT/makro tenggelam"],
        ["HistGradientBoosting (Scikit-learn)", "87,73%", "9.564", "+136,3% (2,36x)", "0,9518", "Menghasilkan +5.516 alarm palsu ekstra tanpa arbitrer Level-3"],
        ["LightGBM Single-Stage (Ke et al., 2017)", "87,69%", "9.608", "+137,4% (2,37x)", "0,9517", "Leaf-wise split agresif pada threshold 0,50 menaikkan false alarm"],
        ["Flat Random Forest (Breiman, 2001)", "79,48%", "17.762", "+338,8% (4,39x)", "0,9223", "Probabilitas mentah kurang terkalibrasi & varian tinggi di batas"],
        ["Decision Tree (CART)", "77,65%", "19.084", "+371,4% (4,71x)", "0,9038", "Underfit interaksi non-linear makro-keuangan & batas kaku"],
        ["Logistic Regression (Balanced)", "77,33%", "19.843", "+390,2% (4,90x)", "0,9096", "Linearitas gagal menangkap efek ambang defisit kas & dunning"],
    ]
    story.append(_styled_table(why_not_single_rows, [page_w * 0.25, page_w * 0.09, page_w * 0.11, page_w * 0.14, page_w * 0.09, page_w * 0.32], align_right_cols=(1, 2, 3, 4), font_size=6.6))
    story.append(Spacer(1, 3))
    story.append(
        Paragraph(
            "<b>Dukungan Literatur Internasional:</b> "
            "(1) <i>Lessmann et al. (2015, European Journal of Operational Research, 247(1), 124–136)</i> dalam benchmark 41 klasifier credit scoring membuktikan bahwa arsitektur <i>heterogeneous ensemble</i> mengungguli klasifier tunggal secara konsisten; "
            "(2) <i>Berg et al. (2020, The Review of Financial Studies, 33(7), 2845–2897)</i> menunjukkan sinyal non-finansial (<i>digital footprints</i>) sangat bernilai saat histori kredit minim — jika digabung dalam <i>Single AI</i> datar, sinyal ini tertimbun oleh fitur keterlambatan (DPD), sehingga harus dipisahkan ke pakar Level-1 tersendiri (<i>XGBoost Env</i> 20% + <i>Cold-Start Router</i>); "
            "(3) <i>Grinsztajn et al. (2022, NeurIPS 35, 507–520)</i> membuktikan model pohon mengungguli <i>Single Deep Learning / Neural Network</i> pada data tabular heterogen; "
            "(4) <i>Guo et al. (2017, ICML, 1321–1330)</i> menegaskan model tunggal modern cenderung <i>overconfident</i> sehingga wajib dikalibrasi (Platt Sigmoid + audit 10-bin ECE = 0,0249); dan "
            "(5) <i>Elkan (2001, IJCAI, 973–978)</i> menunjukkan biaya kesalahan asimetris: menuduh penghuni baik sebagai penunggak (FP) merusak retensi bisnis kost, sehingga presisi tinggi (93,64%) jauh lebih krusial dibanding mengejar +0,28% AUC.",
            style_body,
        )
    )
    single_chart_path = CHARTS_DIR / "single_vs_hierarchical_tradeoff_chart.png"
    if single_chart_path.exists():
        story.append(
            KeepTogether(
                [
                    _fit_image(single_chart_path, page_w),
                    Paragraph("Gambar 2d. Bukti empiris 200k holdout: reduksi False Positive (-57,6% s/d -79,6%) dan frontier Precision vs ROC-AUC antara Hierarchical ML dan Single AI.", style_caption),
                ]
            )
        )
    story.append(Spacer(1, 4))
    story.append(Paragraph("2.1c Wajib Filter &amp; Pembatasan Fitur Tunggakan untuk Mencegah Overfitting", style_h3))
    story.append(
        Paragraph(
            "Dalam pemodelan risiko kredit maupun sewa, fitur histori tunggakan (<i>Days_Past_Due</i>, <i>Late_History_Count</i>, dan <i>Paid_Invoice_Ratio</i>) memiliki korelasi langsung yang sangat tinggi terhadap label <i>Payment_Status</i>. Jika fitur tunggakan tersebut dimasukkan mentah-mentah tanpa filter dan pembatasan, model akan mengalami <b>overfitting terhadap memori keterlambatan</b> (sekadar menghafal bahwa <i>DPD &gt; 0 = nunggak</i> dan <i>DPD = 0 = aman</i>), sehingga buta terhadap calon penghuni defisit yang belum pernah telat serta mengabaikan tekanan biaya hidup/makro. Oleh karena itu, sistem menerapkan empat lapis filter tunggakan: "
            "(1) <b>Filter Zero-History &amp; Non-Kost (Cold-Start Guard)</b>: apabila penghuni memiliki 0 riwayat invoice atau berstatus Non-Kost/prospek baru, router secara otomatis memblokir fitur dunning dan mengalihkan inferensi ke model <i>Cold-Start</i> (31 fitur makro-affordability) agar tidak terjadi <i>zero-history trap</i> maupun bias historis; "
            "(2) <b>Karantina Fitur di Pakar Keuangan + 3-Fold Out-of-Fold</b>: fitur tunggakan diisolasi pada <i>XGBoost Fin</i> dengan regularisasi L1/L2, pembatasan kedalaman pohon, serta validasi 3-Fold OOF sementara <i>XGBoost Env</i> (w = 20%) dipaksa belajar murni dari sinyal IoT, cuaca, dan makroekonomi tanpa menyentuh kolom tunggakan; "
            "(3) <b>Pruning Fitur Kolinear Kembar &amp; Clamping Rasio</b>: fitur turunan yang berkorelasi sangat tinggi dengan tunggakan/tagihan dipangkas pada surrogate Ridge dan rasio tagihan di-clamp (<i>Bill/Income</i> [0..3], <i>Rent/Income</i> [0..2,5]) agar bobot penalti tidak berlipat ganda akibat multikolinearitas; serta "
            "(4) <b>Monotonic Constraints &amp; Peringatan DSR &gt; 35%</b>: arah efek fitur dikunci monoton dan dilengkapi indikator pendamping <i>Debt Service Ratio</i> (standar OJK 35%) agar risiko gagal bayar tetap terdeteksi sejak dini sebelum keterlambatan fisik terjadi.",
            style_body,
        )
    )
    story.append(Spacer(1, 4))
    km = art.get("kmeans_clusters") or {}
    if km and km.get("clusters"):
        story.append(Paragraph("2.2 Data Understanding: Visualisasi K-Means Clustering (Tanpa Label vs Berlabel)", style_h3))
        story.append(
            Paragraph(
                f"Untuk memahami struktur alami populasi sebelum klasifikasi tersupervisi, dilakukan klasterisasi <b>K-Means (k=4, MacQueen 1967)</b> + proyeksi <b>PCA 2D</b> (variansi terjelaskan {km.get('pca_explained_variance_pct', [0, 0])[0]}% + {km.get('pca_explained_variance_pct', [0, 0])[1]}%, Silhouette Score = {km.get('silhouette_score', 0):.4f}) pada 8 fitur likuiditas &amp; perilaku <i>tanpa melihat label Payment_Status</i>, lalu divalidasi dengan menimpa label asli:",
                style_body,
            )
        )
        km_rows = [["Klaster K-Means (Unsupervised)", "Porsi", "Default Rate (Label)", "Rata-rata Bill/Inc", "Rata-rata Kas Bebas", "Rata-rata DPD"]]
        for c in km["clusters"]:
            km_rows.append([
                c["label"],
                f"{c['share_pct']:.1f}%",
                f"{c['default_rate_pct']:.2f}%",
                f"{c['avg_bill_to_income']:.2f}x",
                f"Rp {c['avg_discretionary_cash_idr']:,}",
                f"{c['avg_dpd']:.2f} hr",
            ])
        story.append(_styled_table(km_rows, [page_w * 0.32, page_w * 0.09, page_w * 0.16, page_w * 0.14, page_w * 0.17, page_w * 0.12], align_right_cols=(1, 2, 3, 4, 5), font_size=7.0))
        story.append(Spacer(1, 4))
        km_chart_path = CHARTS_DIR / "kmeans_clusters_chart.png"
        if km_chart_path.exists():
            story.append(
                KeepTogether(
                    [
                        _fit_image(km_chart_path, page_w),
                        Paragraph("Gambar 2b. K-Means (k=4) Tanpa Label (kiri), Overlay Label Payment_Status (tengah), dan gradien risiko antar klaster (kanan).", style_caption),
                    ]
                )
            )
            story.append(Spacer(1, 4))

    cal = art.get("calibration_audit") or {}
    if cal and cal.get("bins"):
        story.append(Paragraph("2.3 Audit Kalibrasi Probabilitas (ECE) &amp; Benchmark 8 Algoritma", style_h3))
        story.append(
            Paragraph(
                f"Selain pemisahan kelas (ROC-AUC <b>0,9489</b>), keandalan probabilitas model utama diaudit menggunakan 10-bin <i>Reliability Diagram</i>: diperoleh <b>Expected Calibration Error (ECE) = {cal.get('ece', 0.0249):.4f}</b>, <b>MCE = {cal.get('mce', 0.1039):.4f}</b>, dan <b>Brier Score = {cal.get('brier_score', 0.0882):.4f}</b>. Perbandingan diperluas ke <b>8 algoritma</b> termasuk <i>LightGBM Single-Stage</i> (ROC-AUC 0,9517 · Precision 87,69%) dan <i>HistGradientBoosting</i> (ROC-AUC 0,9518 · Precision 87,73%), di mana Hierarchy ML tetap mempertahankan presisi tertinggi (<b>93,64%</b>) untuk meminimalkan alarm palsu pemilik kost. Di dashboard, pengguna juga mendapatkan <b>Suite XAI 4-Panel</b> (<i>Seandainya...</i>, <i>25 Kasus Serupa K-NN</i>, <i>Aturan Pohon Paling Sering Dilewati</i>, <i>Periksa Silang Nilai Shapley</i>) beserta tombol <b>Unduh HTML</b>.",
                style_body,
            )
        )
        cal_chart_path = CHARTS_DIR / "reliability_calibration_chart.png"
        if cal_chart_path.exists():
            story.append(
                KeepTogether(
                    [
                        _fit_image(cal_chart_path, page_w),
                        Paragraph("Gambar 2c. Reliability Diagram 10-bin (ECE = 0,0249) dan perbandingan ROC-AUC vs Precision pada 8 algoritma.", style_caption),
                    ]
                )
            )
            story.append(Spacer(1, 4))
        cal_bin_rows = [["Bin Probabilitas", "Jumlah Sampel", "Mean Predicted (%)", "Aktual Default (%)", "|Gap| (%)"]]
        for b in cal["bins"]:
            mp_pct = b["mean_predicted_prob"] * 100.0
            er_pct = b["empirical_default_rate"] * 100.0
            cal_bin_rows.append([
                b["bin_label"],
                f"{b['count']:,}",
                f"{mp_pct:.2f}%",
                f"{er_pct:.2f}%",
                f"{abs(mp_pct - er_pct):.2f}%",
            ])
        story.append(
            KeepTogether(
                [
                    Paragraph("Tabel 2.3b Rincian 10-Bin Reliability Calibration Audit (Holdout N = 200.000)", style_h3),
                    _styled_table(cal_bin_rows, [page_w * 0.22, page_w * 0.20, page_w * 0.20, page_w * 0.20, page_w * 0.18], align_right_cols=(1, 2, 3, 4), font_size=7.0),
                ]
            )
        )
        story.append(Spacer(1, 4))

    story.append(Paragraph("2.4 Spesifikasi Hyperparameter &amp; Reproduksibilitas (Seed = 42)", style_h3))
    hp_rows = [
        ["Algoritma / Komponen", "Konfigurasi Hyperparameter Terverifikasi"],
        ["Level-1 XGBoost Env & Fin", "3-Fold Out-of-Fold, random_state=42, monotonic_constraints aktif pada fitur risiko finansial/makro, bobot gabungan w_env=0,20 & w_fin=0,80."],
        ["Level-3 Meta-RF & Platt", "RandomForestClassifier (6 meta-fitur OOF + interaksi & gap pakar) -> CalibratedClassifierCV / Platt Sigmoid, tau_warn=0,38 & tau_crit=0,805."],
        ["Cold-Start Fallback", "Platt Monotonic XGBoost (31 fitur non-DB KostKu), threshold=0,62 (ROC-AUC 0,8269, Precision 84,53%)."],
        ["LightGBM & HistGradientBoosting", "LGBMClassifier (n_estimators=140, max_depth=6, lr=0,06, seed=42) & HistGradientBoostingClassifier (max_iter=140, max_depth=6, lr=0,06, seed=42)."],
        ["Baseline (RF, CART, LR)", "Flat RF (n_estimators=100, max_depth=10, balanced), CART (max_depth=6, balanced), LogisticRegression (max_iter=1000, balanced)."],
        ["K-Means & Edge Tiny-GBDT", "KMeans (k=4, random_state=42) + PCA 2D pada 8 fitur likuiditas; Edge Tiny-GBDT 85 tree depth-5 (Full-DB) + 30 tree depth-4 (Cold-Start)."],
    ]
    story.append(_styled_table(hp_rows, [page_w * 0.28, page_w * 0.72], font_size=6.9))
    story.append(Spacer(1, 4))

    story.append(Paragraph("2.5 Formulasi Matematis Arsitektur, Kalibrasi &amp; Cost-Sensitive Learning", style_h3))
    math_rows = [
        ["Komponen Matematis", "Persamaan & Definisi Operasional"],
        ["Normalisasi Z-Score (Anti-Leakage)", "z_i = (x_i - mu_train,i) / sigma_train,i, dihitung murni pada X_train (N = 800.000)."],
        ["Rasio Tagihan & Kas Bebas", "BTI = Total_Room_Bill / Income_Est; DSR = Cicilan / Income_Est; Cash = Income - Total_Bill - KHL - Commute."],
        ["Meta-Fitur Level-2 (Stacked OOF)", "p_soft = 0,20*p_env + 0,80*p_fin; p_inter = p_env * p_fin; p_max = max(p_env, p_fin); p_gap = |p_env - p_fin|."],
        ["Kalibrasi Platt Sigmoid", "P(y=1 | f) = 1 / (1 + exp(A*f + B)), dengan (A, B) diestimasi via Maximum Likelihood Out-of-Fold."],
        ["Expected Calibration Error (ECE)", "ECE = Sum_{m=1..10} (|B_m| / N) * |acc(B_m) - conf(B_m)| = 0,0249 (Brier = Sum (p_i - y_i)^2 / N = 0,0882)."],
        ["Cost-Sensitive Loss (Elkan, 2001)", "Cost(tau) = (TP + FP)*C_int + TP*(1 - 0,65)*L_def + FN*L_def; tau* meminimalkan Cost(tau) per 100 kasus."],
        ["Conformal Prediction (90% Band)", "I_90(p) = [max(0, p - m_b * f_cs), min(100, p + m_b * f_cs)], m_b margin empiris 10-bin (f_cs = 1,35 pada Cold-Start)."],
    ]
    story.append(_styled_table(math_rows, [page_w * 0.30, page_w * 0.70], font_size=6.8))
    story.append(Spacer(1, 4))

    # BAB III: KAMUS FITUR (42 INPUT: 36 KANONIK + 6 EXTENDED), REGULASI, ELEKTRONIK & 17 WILAYAH
    story.append(PageBreak())
    story.append(Paragraph("BAB III<br/>KAMUS FITUR (42 INPUT MODEL), REGULASI PLN/DUNNING &amp; 17 WILAYAH UMK", style_h2))
    ns_feats = (art.get("normalization_stats") or {}).get("features") or []
    if ns_feats:
        story.append(Paragraph("3.0 Statistik Deskriptif Fitur Numerik Utama (Fit pada X_train 800.000 Baris) &amp; Penanganan Data", style_h3))
        story.append(
            Paragraph(
                f"Seluruh statistik dihitung ketat pada <i>X_train</i> (800.000 baris, nol kebocoran holdout). Nilai kosong ditangani via <i>SimpleImputer</i> (median numerik / modus kategorikal), keseimbangan kelas terjaga pada rasio <b>{ds['default_rate_pct']}% nunggak ({ds['default_count']:,}) vs {round(100 - ds['default_rate_pct'], 2)}% aman ({ds['safe_count']:,})</b>, dan skala dinormalisasi menggunakan <i>StandardScaler (Z-Score)</i>:",
                style_body,
            )
        )
        key_order = [
            "Income_Est", "Monthly_Rent", "Deposit_IDR", "Bill_to_Income_Ratio",
            "Discretionary_Cash", "Late_History_Count", "Days_Past_Due",
            "SmartLock_Access_Count", "Monthly_Kwh_Estimate", "USD_IDR_Rate",
            "Rice_Price_IDR", "Inflation_CPI_Pct",
        ]
        feat_map = {f["key"]: f for f in ns_feats}
        desc_rows = [["Fitur Numerik Kunci", "Mean", "Std Dev", "Min", "Median", "Max"]]
        for fk in key_order:
            f = feat_map.get(fk)
            if f:
                desc_rows.append([
                    fk,
                    f"{f['mean']:,.2f}",
                    f"{f['std']:,.2f}",
                    f"{f['min']:,.2f}",
                    f"{f['median']:,.2f}",
                    f"{f['max']:,.2f}",
                ])
        story.append(_styled_table(desc_rows, [page_w * 0.28, page_w * 0.15, page_w * 0.15, page_w * 0.14, page_w * 0.14, page_w * 0.14], align_right_cols=(1, 2, 3, 4, 5), font_size=6.8))
        story.append(Spacer(1, 4))
    story.append(Paragraph("3.1 Kamus Atribut Input (42 Kolom: 36 Kanonik + 6 Extended) & Fitur Engineered", style_h3))
    dict_rows = [
        ["Domain Fitur", "Atribut Input Model (42 Kolom)", "Fitur Turunan / Engineering Kunci & Peran Domain"],
        ["Kontrak, Tagihan, Dunning & Profil Beban (15 Kolom)", "Monthly_Rent, Deposit_IDR, Contract_Duration_Months, Contract_Signed, Income_Est, Paid_Invoices_Count, Late_History_Count, Days_Past_Due, Daily_Late_Fee_IDR, Tenure_Months, Basic_Living_Cost, Dependents_Count, Commute_Distance_Km, Funding_Source, Payment_Day_Drift", "Paid_Invoice_Ratio, Net_Deposit_IDR, Deposit_Coverage_Ratio, Accrued_Late_Fee_IDR (grace 2 hari), Total_Room_Bill_IDR, Commute_Cost_IDR, Bill_to_Income_Ratio [0..3], Rent_to_Income_Ratio [0..2,5], Discretionary_Cash, Late_Rent_Interact."],
        ["Kamar, IoT & Perilaku KostKu (15 Kolom)", "Occupation_Status, Room_Type, Room_Size_Sqm, Electricity_Model, PLN_Tariff_Group, Monthly_Kwh_Estimate, Declared_Appliances_Count, Appliance_Extra_Fee_IDR, Open_Complaints_Count, Facility_Review_Score, SmartLock_Access_Count, Overnight_Guest_Nights, Inspection_Damage_Est_IDR, Delta_SmartLock_30d, Delta_Kwh_MoM", "Electricity_Cost_IDR (tarif Permen ESDM 7/2024), AC_Token_Flag (Kamar AC + Token Mandiri), Thermal_AC_Load = kWh*(1 + 0,05*max(0,T-28) + 0,008*max(0,RH-70)), Guest_Extra_Fee_IDR (Rp 25rb/mlm)."],
        ["Transaksi & Kantin (3 Kolom)", "Payment_Channel (QRIS/VA/Kasir), Kantin_Tx_Count, Kantin_Spend_IDR", "Proksi aktivitas pembayaran digital vs tunai serta beban konsumsi harian di kantin/partner internal KostKu."],
        ["Makro, Pangan & Cuaca (9 Kolom)", "DXY_Index, USD_IDR_Rate, JPY_Vol_Idx, IHSG_Composite, Local_Temp_C, Local_Humidity_Pct, Rice_Price_IDR, Egg_Price_IDR, Inflation_CPI_Pct", "Food_Inflation_Pressure (deviasi beras/telur Bapanas + CPI) & Macro_Stress_Idx (komposit DXY, USD/IDR, JPY Vol, IHSG, pangan) untuk menangkap tekanan daya beli makro."],
    ]
    story.append(_styled_table(dict_rows, [page_w * 0.19, page_w * 0.40, page_w * 0.41], font_size=7.0))
    story.append(Spacer(1, 4))

    story.append(
        Paragraph(
            f"<b>3.2 Referensi Regulasi & Kebijakan Operasional:</b> Tarif listrik menggunakan <i>{reg['pln_legal_basis']}</i> (900VA Subsidi Rp 605/kWh, 900VA RTM Rp 1.352/kWh, 1300VA/2200VA R1 Rp 1.444,70/kWh, 3500VA R2 Rp 1.699,53/kWh); dunning mengikuti kebijakan KostKu (grace period {reg['dunning_grace_period_days']} hari, denda Rp {reg['dunning_daily_late_fee_idr']:,}/hari, tamu menginap Rp {reg['guest_night_fee_idr']:,}/malam); sedangkan upah minimum mengacu pada Kepgub UMK/UMP 2026 pada 17 kota/kabupaten sinkron Bapanas RI.",
            style_body,
        )
    )

    app_rows = [["Perangkat Elektronik Tambahan", "Daya (Watt)", "Est. Konsumsi / Bln", "Biaya Ekstra Default"]]
    for a in art.get("appliance_catalog", []):
        app_rows.append([a["name"], f"{a['watt']} W", f"{a['est_kwh_per_month']} kWh", f"Rp {a['default_fee_monthly']:,}"])
    story.append(
        KeepTogether(
            [
                Paragraph("3.3 Katalog Beban Listrik Elektronik Tambahan KostKu", style_h3),
                _styled_table(app_rows, [page_w * 0.43, page_w * 0.16, page_w * 0.21, page_w * 0.20], align_right_cols=(1, 2, 3)),
            ]
        )
    )
    story.append(Spacer(1, 4))

    reg_rows = [["Wilayah / Kota", "Provinsi", "Bapanas ID", "UMK 2026 (Rp)", "UMP 2026 (Rp)", "YoY"]]
    for r in art.get("regional_benchmarks", []):
        reg_rows.append([r["city_name"], r["province"], str(r.get("city_id", "-")), f"Rp {r['umk_2026']:,}", f"Rp {r['ump_2026']:,}", f"{r['yoy_pct']}%"])
    story.append(
        KeepTogether(
            [
                Paragraph("3.4 Tabel 17 Wilayah Indonesia Tersinkronisasi (Kepgub UMK/UMP 2026 + Bapanas RI Live)", style_h3),
                _styled_table(reg_rows, [page_w * 0.22, page_w * 0.23, page_w * 0.11, page_w * 0.17, page_w * 0.17, page_w * 0.10], align_right_cols=(2, 3, 4, 5), font_size=6.9),
            ]
        )
    )
    story.append(Spacer(1, 4))

    # 3.5 Bobot Agregat Berdasarkan Tipe Kelompok
    from collections import defaultdict
    dom_totals = defaultdict(float)
    fi_by_key = {}
    for fi in art.get("feature_importance", []):
        dom_totals[fi.get("domain", "Lainnya")] += float(fi.get("importance_pct", 0.0))
        fi_by_key[fi.get("key", "")] = fi

    es = art["edge_surrogate"]
    es_weights = dict(zip(es.get("feature_names", []), es.get("weights", [])))

    grp_rows = [
        ["Tipe Kelompok Fitur", "Jumlah Input", "Bobot Level-3 (Full-DB)", "Peran di Soft-Vote / Cold-Start & Fitur Dominan"],
        ["Composite Meta Ensemble", "6 fitur meta", f"{dom_totals['Composite']:.2f}%", "Soft-Vote (Env w=0,25 + Fin w=0,75) + interaksi meta_max_expert (10,00%) & meta_env_x_fin (6,47%)"],
        ["Kontrak, Tagihan, Dunning & Transaksi", "14 input kanonik", f"{dom_totals['Kontrak & Tagihan']:.2f}%", "Pendorong utama Fin Expert: Late_Rent_Interact (17,64%), Late_History_Count (11,54%, beta +1,1509), Discretionary_Cash (2,74%), DPD (2,33%)"],
        ["Kamar, IoT Listrik PLN & Perilaku", "13 input kanonik", f"{dom_totals['Kamar, IoT & Fasilitas']:.2f}%", "Pendorong Env Expert: SmartLock_Access_Count (3,78%, beta -0,2660), Electricity_Cost_IDR (0,61%), Room_Size_Sqm (0,38%)"],
        ["Makroekonomi, Pangan & Cuaca Live", "9 input kanonik", f"{dom_totals['Makro & Pangan']:.2f}%", "Full-DB: Rice_Price (2,15%), Macro_Stress (1,24%), IHSG (0,94%) | Cold-Start: Macro_Stress beta +0,2689 & Food_Inflation beta +0,1511"],
    ]
    story.append(
        KeepTogether(
            [
                Paragraph("3.5 Distribusi Bobot Keputusan Berdasarkan Tipe Kelompok (Total = 100,00%)", style_h3),
                _styled_table(grp_rows, [page_w * 0.25, page_w * 0.13, page_w * 0.15, page_w * 0.47], align_right_cols=(2,), font_size=7.0),
            ]
        )
    )
    story.append(Spacer(1, 4))

    # 3.6 Daftar Lengkap 42 Input Satu per Satu: Nama Input, Asal/Sumber Data, Kategori UI, & Bobot
    input_catalog_specs = [
        ("Monthly_Rent", "Tarif Sewa Kamar Bulanan (Rp)", "Kontrak & Tagihan", "[Utama] Input User / DB KostKu (rooms.price_monthly)"),
        ("Income_Est", "Estimasi Pendapatan / Uang Saku Bulanan (Rp)", "Kontrak & Tagihan", "[Utama] Input User / Fallback Auto Kepgub UMK 2026"),
        ("Deposit_IDR", "Uang Jaminan / Deposit Kamar (Rp)", "Kontrak & Tagihan", "[Utama] Input User / DB KostKu (applications.deposit)"),
        ("Occupation_Status", "Status Pekerjaan (Tetap/Mhs/Freelance/Wirausaha)", "Kamar, IoT & Fasilitas", "[Utama] Input User / DB KostKu (tenants.occupation)"),
        ("Funding_Source", "Sumber Dana Utama (Gaji/Ortu/Beasiswa/Campuran)", "Kontrak & Tagihan", "[Utama] Input User / Profil Pra-Kost (Cold-Start)"),
        ("Room_Type", "Tipe Kamar (Kamar AC / Non-AC)", "Kamar, IoT & Fasilitas", "[Utama] Input User / DB KostKu (rooms.type)"),
        ("Contract_Signed", "Status Tanda Tangan Kontrak Digital (0/1)", "Kontrak & Tagihan", "[Utama] Input User / DB KostKu (contracts.signed)"),
        ("Electricity_Model", "Skema Listrik (Token Mandiri / All-in Pemilik)", "Kamar, IoT & Fasilitas", "[Utama] Input User / DB KostKu (rooms.electricity_model)"),
        ("PLN_Tariff_Group", "Golongan Tarif PLN (900VA–3500VA)", "Kamar, IoT & Fasilitas", "[Utama] Input User · Tarif Regulasi PLN Permen ESDM 7/2024"),
        ("Late_History_Count", "Jumlah Riwayat Tagihan Belum Lunas / Telat (x)", "Kontrak & Tagihan", "[Utama] Input User / DB KostKu (invoices overdue history)"),
        ("Days_Past_Due", "Hari Keterlambatan Lewat Jatuh Tempo (Hari)", "Kontrak & Tagihan", "[Utama] Input User / DB KostKu (invoices due_date vs snapshot)"),
        ("Basic_Living_Cost", "Biaya Pokok Hidup KHL Regional (Rp/Bln)", "Kontrak & Tagihan", "[Auto API] Bapanas RI (Beras, Telur, Ayam, Minyak, Gula, Bawang, Cabai, Kedelai, Tepung All-Type)"),
        ("DXY_Index", "Indeks Dolar AS Global (DXY)", "Makro & Pangan", "[Auto API] Live Fetch: Yahoo Finance (DX-Y.NYB)"),
        ("USD_IDR_Rate", "Kurs Nilai Tukar USD/IDR (Rp)", "Makro & Pangan", "[Auto API] Live Fetch: Yahoo Finance (USDIDR=X) & ECB"),
        ("JPY_Vol_Idx", "Indeks Volatilitas USD/JPY 20-Hari (%)", "Makro & Pangan", "[Auto API] Live Fetch: Yahoo Finance (JPY=X 20D Vol)"),
        ("IHSG_Composite", "Indeks Harga Saham Gabungan (^JKSE)", "Makro & Pangan", "[Auto API] Live Fetch: Yahoo Finance (^JKSE)"),
        ("Local_Temp_C", "Suhu Udara Lokal Lokasi Kost (°C)", "Makro & Pangan", "[Auto API] Live Fetch: Open-Meteo API (Lat/Lng Maps)"),
        ("Local_Humidity_Pct", "Kelembapan Udara Lokal (% RH)", "Makro & Pangan", "[Auto API] Live Fetch: Open-Meteo API (Lat/Lng Maps)"),
        ("Rice_Price_IDR", "Harga Beras Medium Regional (Rp/Kg)", "Makro & Pangan", "[Auto API] Live Fetch: Bapanas RI Panel Harga (city_id)"),
        ("Egg_Price_IDR", "Harga Telur Ayam Ras Regional (Rp/Kg)", "Makro & Pangan", "[Auto API] Live Fetch: Bapanas RI Panel Harga (city_id)"),
        ("Inflation_CPI_Pct", "Tingkat Inflasi Tahunan CPI Indonesia (%)", "Makro & Pangan", "[Auto API] Live Fetch: World Bank CPI Indonesia"),
        ("Dependents_Count", "Jumlah Tanggungan Keluarga (Org)", "Kontrak & Tagihan", "[Opsional] Input Manual / Profil Keluarga Penghuni"),
        ("Commute_Distance_Km", "Jarak Komuter Kerja / Kampus (Km)", "Kontrak & Tagihan", "[Opsional] Input Manual / Estimasi Jarak Maps"),
        ("Declared_Appliances_Count", "Jumlah Elektronik Tambahan Kamar", "Kamar, IoT & Fasilitas", "[Opsional] Input Checkbox Katalog Elektronik KostKu"),
        ("Appliance_Extra_Fee_IDR", "Biaya Tambahan Elektronik Kamar (Rp)", "Kamar, IoT & Fasilitas", "[Opsional/Auto] Hitung Otomatis dari Checkbox Elektronik"),
        ("Contract_Duration_Months", "Durasi Kontrak Sewa (Bulan)", "Kontrak & Tagihan", "[Opsional] Input Manual / DB KostKu (contracts.duration)"),
        ("Tenure_Months", "Lama Menetap Penghuni (Bulan)", "Kontrak & Tagihan", "[Opsional] Input Manual / DB KostKu (tenants.check_in_date)"),
        ("Paid_Invoices_Count", "Jumlah Invoice Sudah Lunas (x)", "Kontrak & Tagihan", "[Opsional] Input Manual / DB KostKu (invoices status=paid)"),
        ("Payment_Channel", "Kanal Pembayaran (QRIS / VA / Tunai)", "Kontrak & Tagihan", "[Opsional] Input Manual / DB KostKu (transactions.channel)"),
        ("Daily_Late_Fee_IDR", "Tarif Denda Harian Dunning (Rp/Hari)", "Kontrak & Tagihan", "[Opsional] Input Manual / Kebijakan Dunning KostKu"),
        ("Inspection_Damage_Est_IDR", "Taksiran Kerusakan Inspeksi Kamar (Rp)", "Kamar, IoT & Fasilitas", "[Opsional] Input Manual / DB KostKu (inspections.damage_est)"),
        ("Open_Complaints_Count", "Jumlah Keluhan Fasilitas Aktif DB (x)", "Kamar, IoT & Fasilitas", "[Opsional] Input Manual / DB KostKu (complaints status=open)"),
        ("Facility_Review_Score", "Rating Fasilitas & Kebersihan (1,0–5,0)", "Kamar, IoT & Fasilitas", "[Opsional] Input Manual / DB KostKu (reviews.rating)"),
        ("Monthly_Kwh_Estimate", "Beban Listrik Kamar Bulanan (kWh)", "Kamar, IoT & Fasilitas", "[Opsional] Input Manual / IoT Smart Meter PLN / Auto Tipe Kamar"),
        ("Room_Size_Sqm", "Luas Kamar Kost (m2)", "Kamar, IoT & Fasilitas", "[Auto Kamar] Otomatis dari Tipe Kamar (14 m2 AC / 10,5 m2 Non-AC)"),
        ("SmartLock_Access_Count", "Akses Pintu SmartLock 30 Hari (x)", "Kamar, IoT & Fasilitas", "[Opsional] Input Manual / IoT SmartLock Log DB (30d)"),
        ("Overnight_Guest_Nights", "Jumlah Malam Tamu Menginap", "Kamar, IoT & Fasilitas", "[Opsional] Input Manual / DB KostKu (guestLogs · Rp 25rb/mlm)"),
        ("Kantin_Spend_IDR", "Belanja Kantin & Layanan Bulanan (Rp)", "Kontrak & Tagihan", "[Opsional] Input Manual / DB KostKu (pos_orders.total_idr)"),
        ("Kantin_Tx_Count", "Frekuensi Transaksi Kantin / Partner", "Kontrak & Tagihan", "[Opsional/Auto] Auto Estimasi dari Kantin_Spend / DB pos_orders"),
        ("Delta_SmartLock_30d", "Tren Perubahan Akses SmartLock 30 Hari (x)", "Kamar, IoT & Fasilitas", "[Opsional] Input Manual / Selisih Log SmartLock Bulan Ini vs Lalu"),
        ("Payment_Day_Drift", "Pergeseran Tgl Bayar vs Jatuh Tempo (Hari)", "Kontrak & Tagihan", "[Opsional] Input Manual / DB Histori Tanggal Bayar Invoice"),
        ("Delta_Kwh_MoM", "Lonjakan Konsumsi Listrik Bulan-ke-Bulan (kWh)", "Kamar, IoT & Fasilitas", "[Opsional] Input Manual / Selisih kWh Meter Bulan Ini vs Lalu"),
    ]

    all_inp_rows = [["No", "Nama Input (Kolom & Label)", "Kelompok", "Dari Mana Dapatnya (Sumber)", "Bobot Level-3 / Beta"]]
    for idx, (col, lbl, grp, src) in enumerate(input_catalog_specs, start=1):
        num_key = f"num__{col}"
        if num_key in fi_by_key:
            fi = fi_by_key[num_key]
            imp_str = f"{fi.get('importance_pct', 0):.2f}%"
            sw = fi.get("surrogate_weight")
            b_str = f" (beta {sw:+.3f})" if sw is not None else " (Tiny-GBDT)"
            w_text = imp_str + b_str
        else:
            # Categorical feature: sum importance of OHE dummy columns
            cat_prefix = f"cat__{col}_"
            cat_imp = sum(
                float(fi.get("importance_pct", 0.0))
                for k, fi in fi_by_key.items()
                if k.startswith(cat_prefix)
            )
            cat_betas = [
                f"{k.replace(cat_prefix, '')}: {w:+.2f}"
                for k, w in es_weights.items()
                if k.startswith(cat_prefix) and abs(w) >= 0.02
            ]
            w_text = f"{cat_imp:.2f}% (OHE)" + (f" [{', '.join(cat_betas[:2])}]" if cat_betas else "")
        all_inp_rows.append([str(idx), f"<b>{col}</b><br/>{lbl}", grp, src, w_text])

    story.append(Paragraph("3.6 Daftar Lengkap 42 Input Satu per Satu: Nama, Sumber Data (Ambil Dari Mana), Kelompok & Bobot", style_h3))
    story.append(
        _styled_table(
            all_inp_rows,
            [page_w * 0.045, page_w * 0.275, page_w * 0.16, page_w * 0.32, page_w * 0.20],
            font_size=6.6,
        )
    )
    story.append(Spacer(1, 4))

    # BAB IV: ABLATION, BENCHMARK, CONFUSION MATRIX, LEARNING CURVE & UCI RIIL
    story.append(PageBreak())
    story.append(Paragraph("BAB IV<br/>ABLATION, BENCHMARK 8 MODEL, CONFUSION MATRIX, LEARNING CURVE &amp; UCI RIIL", style_h2))
    story.append(Paragraph("4.1 Ablation Study Tahap Fitur (Holdout 200.000 Baris)", style_h3))
    ab_rows = [["Tahap Eksperimen Ablation", "Fitur", "ROC-AUC", "PR-AUC", "F1 (@0.50)"]]
    for item in art["ablation"]:
        ab_rows.append([item["stage"], str(item["feature_count"]), f"{item['roc_auc']:.4f}", f"{item['pr_auc']:.4f}", f"{item['f1_default_at_05']:.4f}"])
    story.append(_styled_table(ab_rows, [page_w * 0.56, page_w * 0.10, page_w * 0.11, page_w * 0.11, page_w * 0.12], align_right_cols=(1, 2, 3, 4)))
    story.append(Spacer(1, 4))

    bm_rows = [["Arsitektur Model", "Th", "Precision", "Recall", "F1", "ROC-AUC", "PR-AUC", "Brier"]]
    for b in art["benchmarks"]:
        bm_rows.append([b["name"], f"{b['threshold']:.2f}", f"{b['precision']*100:.2f}%", f"{b['recall']*100:.2f}%", f"{b['f1_score']:.4f}", f"{b['roc_auc']:.4f}", f"{b.get('pr_auc', 0):.4f}", f"{b['brier_score']:.4f}"])
    story.append(
        KeepTogether(
            [
                Paragraph("4.2 Perbandingan Benchmark 6 Arsitektur (Holdout 200.000 Baris)", style_h3),
                _styled_table(bm_rows, [page_w * 0.37, page_w * 0.06, page_w * 0.10, page_w * 0.09, page_w * 0.09, page_w * 0.10, page_w * 0.10, page_w * 0.09], align_right_cols=(1, 2, 3, 4, 5, 6, 7)),
            ]
        )
    )
    story.append(Spacer(1, 4))

    c2 = t2["combined_tier2_plus"]
    t2o = t2["tier2_only"]
    cm_rows = [
        ["Rezim Threshold SLA", "TN", "FP", "FN", "TP", "Precision", "Recall", "Spesifisitas / Catatan"],
        ["Tier-3 Kritis (P >= 0.80)", f"{pm_m['tn']:,}", f"{pm_m['fp']:,}", f"{pm_m['fn']:,}", f"{pm_m['tp']:,}", f"{pm_m['precision']*100:.2f}%", f"{pm_m['recall']*100:.2f}%", "Presisi tinggi (minim salah tuduh)"],
        ["Tier-2 Only (0.18 <= P < 0.80)", "-", f"{t2o['actual_safe']:,}", "-", f"{t2o['actual_default']:,}", f"{t2o['precision']*100:.2f}%", f"{t2o['capture_share_of_defaults_pct']:.2f}%", f"Total {t2o['total']:,} penghuni peringatan dini"],
        ["Gabungan Tier-2+ (P >= 0.18)", f"{c2['tn']:,}", f"{c2['fp']:,}", f"{c2['fn']:,}", f"{c2['tp']:,}", f"{c2['precision']*100:.2f}%", f"{c2['recall']*100:.2f}%", f"Spec {c2['specificity']*100:.2f}% · Alert {c2['alert_rate_pct']}%"],
    ]
    story.append(
        KeepTogether(
            [
                Paragraph("4.3 Confusion Matrix & Cakupan Operasional 3-Tier (Holdout 200.000 Baris)", style_h3),
                _styled_table(cm_rows, [page_w * 0.24, page_w * 0.08, page_w * 0.08, page_w * 0.08, page_w * 0.08, page_w * 0.09, page_w * 0.09, page_w * 0.26], align_right_cols=(1, 2, 3, 4, 5, 6)),
            ]
        )
    )
    story.append(Spacer(1, 4))

    lc_rows = [["Jumlah Data Latih", "Crit Th", "Warn Th", "ROC-AUC", "PR-AUC", "Tier-3 Prec", "Tier-3 TP / FP", "Tier-2+ Recall", "Brier"]]
    for r in art["learning_curve"]:
        lc_rows.append([
            f"{r['train_rows']:,}",
            f"{r['calibrated_threshold']:.3f}",
            f"{r['warning_threshold']:.2f}",
            f"{r['roc_auc']:.4f}",
            f"{r['pr_auc']:.4f}",
            f"{r['tier3_precision']*100:.2f}%",
            f"{r['tier3_tp']:,} / {r['tier3_fp']:,}",
            f"{r['tier2_plus_recall']*100:.2f}%",
            f"{r['brier_score']:.4f}",
        ])
    story.append(
        KeepTogether(
            [
                Paragraph("4.4 Uji Stabilitas Kurva Pembelajaran (Learning Curve 2.400 -> 800.000 Baris)", style_h3),
                _styled_table(lc_rows, [page_w * 0.14, page_w * 0.09, page_w * 0.09, page_w * 0.10, page_w * 0.10, page_w * 0.11, page_w * 0.15, page_w * 0.12, page_w * 0.10], align_right_cols=(0, 1, 2, 3, 4, 5, 6, 7, 8)),
            ]
        )
    )
    story.append(Spacer(1, 4))

    uci_rows = [["Model Uji Data Manusia Riil (UCI 30.000 · Holdout 6.000)", "Th", "Precision", "Recall", "F1", "ROC-AUC", "PR-AUC", "TP / FP"]]
    for b in uci.get("baseline_benchmarks", []):
        uci_rows.append([b["name"], f"{b['threshold']:.2f}", f"{b['precision']*100:.2f}%", f"{b['recall']*100:.2f}%", f"{b['f1_score']:.4f}", f"{b['roc_auc']:.4f}", f"{b['pr_auc']:.4f}", f"{b['tp']} / {b['fp']}"])
    story.append(
        KeepTogether(
            [
                Paragraph(f"4.5 Benchmark Empiris Data Manusia Riil (UCI Credit Default · {uci['total_rows']:,} Baris · Default {uci['default_rate_pct']}%)", style_h3),
                _styled_table(uci_rows, [page_w * 0.36, page_w * 0.06, page_w * 0.10, page_w * 0.09, page_w * 0.09, page_w * 0.10, page_w * 0.10, page_w * 0.10], align_right_cols=(1, 2, 3, 4, 5, 6, 7)),
                Spacer(1, 2),
                Paragraph(uci_cmp["summary"], style_body),
            ]
        )
    )
    story.append(Spacer(1, 4))
    story.append(
        KeepTogether(
            [
                _fit_image(CHARTS_DIR / "ablation_and_benchmarks.png", page_w),
                Paragraph("Gambar 3. Kenaikan AUC pada Ablation Study (Stage 0 -> Stage 3) dan perbandingan model benchmark.", style_caption),
            ]
        )
    )
    crl_chart_path = CHARTS_DIR / "confusion_roc_learning_chart.png"
    if crl_chart_path.exists():
        story.append(
            KeepTogether(
                [
                    _fit_image(crl_chart_path, page_w),
                    Paragraph("Gambar 3b. Confusion Matrix 2x2 Holdout 200k (kiri), Kurva ROC (tengah), dan Learning Curve 2.400 -> 800.000 baris (kanan).", style_caption),
                ]
            )
        )
    story.append(Spacer(1, 4))

    story.append(Paragraph("4.6 Komparasi Data &amp; Performa Empiris Lintas-Studi (KostKu UAS vs Riset Internasional)", style_h3))
    story.append(
        Paragraph(
            "Sebagai pembanding eksternal, tabel berikut menyandingkan skala dataset, domain, dan capaian <i>ROC-AUC</i> yang dipublikasikan pada studi gagal bayar internasional terhadap hasil pipeline KostKu (dengan catatan kejujuran akademik bahwa tiap studi menggunakan populasi dan tingkat kesulitan fitur masing-masing):",
            style_body,
        )
    )
    cross_rows = [
        ["Studi / Peneliti", "Domain & Ukuran Data (N)", "Algoritma & Fitur", "ROC-AUC", "Posisi & Relevansi ke KostKu"],
        ["Berg et al. (2020, RFS)", "E-Commerce Jerman (N > 250.000 transaksi riil)", "Credit Bureau vs Digital Footprint vs Gabungan", "0,683 / 0,696 / 0,736", "Membuktikan sinyal non-finansial menaikkan AUC (+0,053); sejalan dengan fitur SmartLock & Cold-Start KostKu (0,8269)."],
        ["Yeh & Lien (2009, ESWA)", "UCI Credit Card Default Taiwan (N = 30.000 riil)", "6 Model Kredit + Uji Langsung Pipeline KostKu", "0,7781 (KostKu on UCI)", "Menjadi jangkar empiris manusia riil bagi perilaku dunning & rasio tagihan/limit."],
        ["Bussmann et al. (2021, Comp. Econ.)", "Kredit UMKM Eropa (N = 15.045 SME riil)", "Logistic Regression vs XGBoost + SHAP", "0,8100 -> 0,9300", "Lonjakan +0,12 AUC dari LR ke tree-ensemble + SHAP sejalan dengan Hierarchy XGBoost-RF + Shapley KostKu."],
        ["Lessmann et al. (2015, EJOR)", "Benchmark 8 Dataset Kredit (41 Klasifier)", "Model Tunggal vs Heterogeneous Ensemble", "Ensemble Unggul Signifikan", "Mengonfirmasi keunggulan arsitektur bertingkat (Level-1 -> Meta-Arbitrator) dibanding single classifier."],
        ["Grinsztajn et al. (2022, NeurIPS)", "45 Benchmark Data Tabular Heterogen", "Tree-Based (XGBoost/RF) vs Deep Learning", "Tree Unggul Konsisten", "Justifikasi ilmiah pemilihan XGBoost/RF/LightGBM dibanding Neural Network."],
        ["KostKu UAS (2026 · FIK UDINUS)", "1.000.000 Baris (Empirical-Anchored: 30k UCI + 2.713 Ledger)", "Hierarchical XGBoost->RF + Platt + Tiny-GBDT", "0,9489 (P=93,64% · ECE=0,0249)", "Unggul di presisi & reduksi alarm palsu (-57,6% s/d -79,6% FP vs Single AI)."],
    ]
    story.append(_styled_table(cross_rows, [page_w * 0.18, page_w * 0.21, page_w * 0.18, page_w * 0.14, page_w * 0.29], font_size=6.5))
    story.append(Spacer(1, 4))
    cross_chart_path = CHARTS_DIR / "cross_study_literature_chart.png"
    if cross_chart_path.exists():
        story.append(
            KeepTogether(
                [
                    _fit_image(cross_chart_path, page_w),
                    Paragraph("Gambar 3c. Komparasi ROC-AUC dan skala dataset (log-scale) antara studi gagal bayar internasional terpublikasi dan pipeline KostKu UAS.", style_caption),
                ]
            )
        )

    story.append(Spacer(1, 5))
    story.append(Paragraph("4.4 Uji Signifikansi Statistik &amp; Wilson 95% Confidence Interval (Holdout N = 200.000)", style_h3))
    story.append(
        Paragraph(
            "Untuk memastikan keunggulan presisi <b>Hierarchical XGBoost -&gt; RF</b> bukan kebetulan sampel, dilakukan perhitungan <b>Wilson 95% Confidence Interval (CI)</b> dan uji statistik <b>Two-Proportion Z-Test</b> langsung dari matriks konfusi 200.000 baris holdout:",
            style_body,
        )
    )
    stat_rows = [
        ["Arsitektur Model (200.000 Holdout)", "Precision", "Wilson 95% CI", "TP / FP / FN", "Z-Score vs Utama", "Signifikansi"],
        ["Hierarchical XGBoost -> RF (Utama)", "93,64%", "[93,45%, 93,82%]", "59.576 / 4.048 / 22.555", "Baseline (0,00)", "Referensi"],
        ["HistGradientBoosting (Scikit-learn)", "87,73%", "[87,50%, 87,96%]", "68.381 / 9.564 / 13.750", "Z = 37,51", "p < 0,0001 (***)"],
        ["LightGBM Single-Stage", "87,69%", "[87,46%, 87,92%]", "68.440 / 9.608 / 13.691", "Z = 37,73", "p < 0,0001 (***)"],
        ["XGBoost Single-Stage", "87,42%", "[87,18%, 87,65%]", "66.382 / 9.555 / 15.749", "Z = 39,02", "p < 0,0001 (***)"],
        ["Fallback Cold-Start (0 DB KostKu)", "84,53%", "[84,22%, 84,83%]", "45.797 / 8.383 / 36.334", "Z = 50,72", "p < 0,0001 (***)"],
        ["Flat Random Forest", "79,48%", "[79,21%, 79,75%]", "68.811 / 17.762 / 13.320", "Z = 76,94", "p < 0,0001 (***)"],
        ["Decision Tree (CART)", "77,65%", "[77,37%, 77,93%]", "66.298 / 19.084 / 15.833", "Z = 84,30", "p < 0,0001 (***)"],
        ["Logistic Regression (Balanced)", "77,33%", "[77,05%, 77,60%]", "67.674 / 19.843 / 14.457", "Z = 85,82", "p < 0,0001 (***)"],
    ]
    story.append(_styled_table(stat_rows, [page_w * 0.25, page_w * 0.09, page_w * 0.16, page_w * 0.21, page_w * 0.13, page_w * 0.16], align_right_cols=(1, 2, 3, 4), font_size=6.5))
    story.append(Spacer(1, 4))

    story.append(Paragraph("4.5 Analisis Kesalahan (Error &amp; Failure Analysis) &amp; Mitigasi Zona Borderline", style_h3))
    story.append(
        Paragraph(
            "Pada threshold kritis kalibrasi (<i>τ = 0,805</i> pada 3-Tier SLA dan evaluasi biner <i>TP = 59.576</i>, <i>FP = 4.048</i>, <i>FN = 22.555</i>), kesalahan terpusat pada dua pola utama: "
            "(1) <b>False Positive (4.048 kasus / 2,02% populasi holdout)</b> muncul ketika penghuni memiliki tekanan kas bebas negatif atau lonjakan beban kWh akibat cuaca panas bersamaan dengan riwayat telat ringan, namun akhirnya melunasi tagihan tepat waktu sebelum jatuh tempo; "
            "(2) <b>False Negative (22.555 kasus pada ambang keras)</b> umumnya merupakan kasus <i>borderline</i> di rentang probabilitas <b>38,0%–80,4% (Tier 2 Waspada)</b> — sebagian besar telah tertangkap oleh sistem peringatan preventif Tier 2 (<i>recall</i> gabungan Tier 2 + Tier 3 jauh lebih tinggi tanpa menuduh kritis), serta dimitigasi oleh <b>Conformal Prediction Band 90%</b> (margin melebar hingga ±10,4% di desil 70%–80% agar operator tahu prediksi belum stabil) dan <b>Simulator Cost-Benefit Elkan (2001)</b> untuk menurunkan ambang bila biaya gagal bayar lebih mahal daripada biaya pengingat.",
            style_body,
        )
    )
    story.append(Spacer(1, 3))

    story.append(Paragraph("4.6 Analisis Kompleksitas Komputasi, Ukuran Artefak &amp; Efisiensi Edge", style_h3))
    story.append(
        Paragraph(
            "Dari sisi rekayasa sistem, inferensi penuh server (<i>XGBoost Env + Fin -&gt; Meta-RF 3-Level</i>) membutuhkan proses Python/scikit-learn dengan latensi jaringan live <b>p50 = 371,1 ms (p95 = 603,6 ms)</b> pada endpoint <i>/api/predict</i>. Agar tetap responsif saat server luring atau di perangkat pengguna, model didistilasi menjadi <b>Edge Tiny-GBDT</b> (85 pohon depth-5 untuk Full-DB + 30 pohon depth-4 untuk Cold-Start) dalam berkas <i>dataminingArtifacts.json</i> (<b>767,9 KB</b> mentah; chunk JS Vite terkompresi <i>datamining-artifacts</i> <b>63,64 KB gzipped</b>). Kompleksitas waktu inferensi Edge per prediksi hanyalah <b>O(T · D) = O(85 · 5) = 425 perbandingan skalar (&lt; 1 ms di browser)</b> dengan memori konstan <b>O(1)</b>, tanpa ketergantungan GPU maupun API LLM eksternal.",
            style_body,
        )
    )
    stat_chart_path = CHARTS_DIR / "statistical_error_complexity_chart.png"
    if stat_chart_path.exists():
        story.append(
            KeepTogether(
                [
                    _fit_image(stat_chart_path, page_w),
                    Paragraph("Gambar 3d. Uji signifikansi statistik Wilson 95% CI (kiri), pelebaran margin Conformal 90% di zona borderline (tengah), dan efisiensi latensi Edge Tiny-GBDT vs server Python (kanan).", style_caption),
                ]
            )
        )

    # BAB V: AUDIT KORELASI 1M & FEATURE IMPORTANCE
    story.append(PageBreak())
    story.append(Paragraph("BAB V<br/>AUDIT KORELASI DATASET 1M &amp; FEATURE IMPORTANCE LEVEL-3", style_h2))
    corr_rows = [["Fitur Kunci", "Nama Kolom Teknis", "Pearson r", "Spearman rho", "Status di Edge Surrogate"]]
    for c in art["correlation_audit"]["target_correlations"][:15]:
        status_sur = "Aktif (Tree + Linear)" if not c.get("pruned_from_surrogate") else "Aktif di Tiny-GBDT (extra_cols)"
        if c["key"] not in ("Late_Rent_Interact", "Thermal_AC_Load", "Discretionary_Cash") and c.get("pruned_from_surrogate"):
            status_sur = "Dipruning (Kolinear)"
        corr_rows.append([c["label"], c["key"], f"{c['pearson_r']:+.4f}", f"{c['spearman_rho']:+.4f}", status_sur])
    story.append(_styled_table(corr_rows, [page_w * 0.30, page_w * 0.22, page_w * 0.12, page_w * 0.13, page_w * 0.23], align_right_cols=(2, 3)))
    story.append(Spacer(1, 4))
    story.append(
        KeepTogether(
            [
                _fit_image(CHARTS_DIR / "correlation_and_importance.png", page_w),
                Paragraph("Gambar 4. Top-15 Korelasi Pearson terhadap Payment_Status dan Top-12 Feature Importance Model Hirarki Level-3.", style_caption),
            ]
        )
    )

    # BAB VI: AUDIT LEDGER MULTI-TABEL KOSTKU, BACKTEST, STRESS TEST & PARITAS 7/7
    story.append(PageBreak())
    story.append(Paragraph("BAB VI<br/>AUDIT LEDGER KOSTKU, BACKTEST NYATA, UJI STRESS &amp; PARITAS 7/7 EDGE", style_h2))
    p_l = ledger["production"]
    m_l = ledger["mitra_network"]
    ledger_rows = [
        ["Sumber Ledger DB KostKu", "Transactions", "POS / Partner", "Invoices (Paid/Unpaid)", "Kamar / Kost", "Volume Rupiah", "Total Record"],
        ["db.json (Production)", f"{p_l['transactions']:,}", f"{p_l['pos_orders']:,} / {p_l['partner_orders']:,}", f"{p_l['invoices']} ({p_l['invoices_paid']}/{p_l['invoices_unpaid']})", f"{p_l['unique_rooms']} / {p_l['kosts']}", f"Rp {p_l['volume_idr']:,}", f"{p_l['total_records']:,}"],
        ["demo_db.json (Mitra Network)", f"{m_l['transactions']:,}", f"{m_l['pos_orders']:,} / {m_l['partner_orders']:,}", f"{m_l['invoices']} ({m_l['invoices_paid']}/{m_l['invoices_unpaid']})", f"{m_l['unique_rooms']} / {m_l['kosts']}", f"Rp {m_l['volume_idr']:,}", f"{m_l['total_records']:,}"],
        ["Gabungan Multi-Tabel + 5Y Series", f"{ledger['combined_transactions']:,}", f"{ledger['combined_pos_orders']:,} POS", f"{ledger['combined_invoices']} invoice", f"{hist['combined_daily_points']:,} hari 5Y", f"Rp {ledger['combined_volume_idr']:,}", f"{ledger['combined_ledger_records']:,}"],
    ]
    story.append(
        KeepTogether(
            [
                Paragraph("6.1 Audit Volume Rekaman Ledger Operasional KostKu & Seri Empiris 5 Tahun", style_h3),
                _styled_table(ledger_rows, [page_w * 0.24, page_w * 0.11, page_w * 0.13, page_w * 0.15, page_w * 0.12, page_w * 0.15, page_w * 0.10], align_right_cols=(1, 5, 6), font_size=7.0),
            ]
        )
    )
    story.append(Spacer(1, 4))

    bt = art["kostku_db_backtest"]
    bt_rows = [["Tenant Ref", "Sumber Ledger", "Aktual", "Full-DB", "Cold-Start", "DPD", "Riwayat Telat"]]
    for rec in bt["records_masked"]:
        bt_rows.append([
            rec["tenant_ref"],
            rec["db_source"],
            "Nunggak (1)" if rec["observed_label"] == 1 else "Lancar (0)",
            f"{rec['full_prob_pct']:.2f}%",
            f"{rec['cold_prob_pct']:.2f}%",
            f"{rec['days_past_due']} hr",
            str(rec["late_history_count"]),
        ])
    story.append(
        KeepTogether(
            [
                Paragraph(
                    f"6.2 Backtest Out-of-Sample DB KostKu ({bt['labeled_rows']} rekaman berlabel · Full-DB ROC-AUC = 1,00 · Precision 100% di warn 0,38 &amp; crit 0,805 · FP = 0):",
                    style_h3,
                ),
                _styled_table(bt_rows, [page_w * 0.14, page_w * 0.25, page_w * 0.13, page_w * 0.12, page_w * 0.12, page_w * 0.10, page_w * 0.14], align_right_cols=(3, 4, 5, 6)),
            ]
        )
    )
    story.append(Spacer(1, 4))

    stress_rows = [
        ["Skenario Shock (vs Baseline Masing-Masing)", "Full-DB Safe\n(Base 4,87%)", "Full-DB Borderline\n(Base 23,22%)", "Cold-Start Borderline\n(Base 28,75%)"],
        ["Kurs USD/IDR 16.500 -> 20.000", "4,93% (+0,06%)", "28,09% (+4,87%)", "34,98% (+6,23%)"],
        ["IHSG 7.000 -> 4.800", "4,92% (+0,05%)", "26,44% (+3,22%)", "33,58% (+4,83%)"],
        ["Inflasi CPI 2,35% -> 9,0%", "4,87% (+0,00%)", "24,21% (+0,99%)", "29,31% (+0,56%)"],
        ["Harga Beras Rp 14.000 -> Rp 22.000/kg", "4,94% (+0,07%)", "34,45% (+11,23%)", "43,59% (+14,84%)"],
        ["Krisis Makro Gabungan (IDR 20k + IHSG 4,8k + CPI 9%)", "5,76% (+0,89%)", "73,01% (+49,79%)", "70,75% (+42,00%)"],
        ["Kelembapan Udara 76% -> 95% (Kamar AC)", "4,87% (+0,00%)", "23,59% (+0,37%)", "28,81% (+0,06%)"],
        ["Suhu 29 -> 36°C + Kelembapan 92%", "4,87% (+0,00%)", "23,59% (+0,37%)", "28,81% (+0,06%)"],
        ["SmartLock Access 42 -> 2 (Skip Risk)", "7,73% (+2,86%)", "Aktif di Full-DB", "N/A (0 Histori)"],
    ]
    story.append(
        KeepTogether(
            [
                Paragraph("6.3 Uji Sensitivitas Stress Makro, Pangan, Cuaca & IoT pada Python API", style_h3),
                _styled_table(stress_rows, [page_w * 0.40, page_w * 0.20, page_w * 0.20, page_w * 0.20], align_right_cols=(1, 2, 3)),
            ]
        )
    )
    story.append(Spacer(1, 4))

    parity_rows = [
        ["Skenario Uji (Full-DB & Cold-Start)", "Python XGB->RF", "Edge Tiny-GBDT", "Selisih", "Tier Parity"],
        ["1. Safe AC Tenant (Full-DB)", "4,13%", "3,74%", "-0,39%", "OK (Hijau / success)"],
        ["2. Borderline AC + DPD 4 (Full-DB)", "45,55%", "46,51%", "+0,96%", "OK (Kuning / warning)"],
        ["3. Macro Crisis Borderline (Full-DB)", "73,89%", "63,94%", "-9,95%", "OK (Kuning / warning)"],
        ["4. High Risk Default + Skip (Full-DB)", "96,58%", "96,40%", "-0,18%", "OK (Merah / danger)"],
        ["5. Cold-Start Safe Tenant", "15,48%", "14,91%", "-0,57%", "OK (Hijau / success)"],
        ["6. Cold-Start Stressed Prospect", "94,30%", "95,74%", "+1,44%", "OK (Merah / danger)"],
        ["7. Non-Kost Rp 0 Sewa (Auto)", "11,63%", "12,50%", "+0,87%", "OK (Hijau / success)"],
    ]
    story.append(
        KeepTogether(
            [
                Paragraph("6.4 Paritas Runtime Python Backend vs Browser Edge Tiny-GBDT (85 Full-DB + 30 Cold-Start Trees · 7/7 Match)", style_h3),
                _styled_table(parity_rows, [page_w * 0.36, page_w * 0.15, page_w * 0.16, page_w * 0.11, page_w * 0.22], align_right_cols=(1, 2, 3)),
            ]
        )
    )
    story.append(Spacer(1, 4))
    story.append(
        KeepTogether(
            [
                _fit_image(CHARTS_DIR / "sensitivity_and_parity.png", page_w),
                Paragraph("Gambar 5. Sensitivitas shock makro/kelembapan pada tenant borderline dan paritas 7/7 tier Python API vs Edge.", style_caption),
            ]
        )
    )
    story.append(Spacer(1, 4))
    story.append(Paragraph("6.5 Studi Kasus Numerik End-to-End: 3 Profil Multi-Domain (Hasil Live /api/predict, Mode Full-DB)", style_h3))
    case_rows = [
        ["Profil Studi Kasus", "Input Utama (Gaji / Beban / Buffer)", "Rasio Kunci & Kas (dari API)", "Output AI Live & Zona SLA", "Interpretasi & Aksi Preskriptif"],
        ["Kasus A · Sewa Kost Defisit (DPD=0, Telat=0)", "Gaji Rp 2,0jt · Sewa Rp 1,1jt (AC) · Depo Rp 500rb", "BTI 68,36% · Kas Bebas -Rp 887.270", "83,47% · Merah (Tier 3 Kritis)", "Risiko tinggi murni karena defisit kas meski tanpa riwayat telat -> turunkan sewa atau tambah pendapatan/deposit."],
        ["Kasus B · Iuran Rutin SPP/IPL (Listrik 0)", "Gaji Rp 2,5jt · Iuran Rp 800rb · Buffer Rp 500rb", "Rasio Iuran 32,0% · Kas Bebas +Rp 180.000", "4,22% · Hijau (Tier 1 Aman) · Cold-Start 22,50% Hijau", "Rasio iuran masih sehat; margin kas tipis (+Rp 180rb) sehingga tetap dipantau."],
        ["Kasus C · Cicilan Kritis OJK (Telat=2, DPD=8, Lunas=1)", "Gaji Rp 4,5jt · Cicilan Rp 2,2jt · Agunan Rp 0", "DSR 48,89% (> batas OJK 35%) · Band 90%: 94,73%–98,33%", "96,53% · Merah (Tier 3 Kritis) + Banner DSR > 35%", "Kombinasi DSR 48,89% + histori telat memicu zona Kritis 96,53% dengan interval konformal ±1,8%."],
    ]
    story.append(_styled_table(case_rows, [page_w * 0.18, page_w * 0.20, page_w * 0.18, page_w * 0.18, page_w * 0.26], font_size=6.5))
    story.append(Spacer(1, 2))
    story.append(
        Paragraph(
            "<b>Catatan Kejujuran Analisis:</b> Kasus C menunjukkan keterbatasan nyata: DSR 48,89% saja belum otomatis memicu zona Merah pada model, karena sinyal terkuat berasal dari riwayat keterlambatan dan pelunasan (<i>Late_History_Count</i>, <i>Days_Past_Due</i>, <i>Paid_Invoice_Ratio</i>), bukan rasio beban semata. Karena itu DSR ditampilkan sebagai indikator pendamping (ambang OJK 35%) dan bukan sebagai aturan penentu tier.",
            style_body,
        )
    )
    story.append(Spacer(1, 4))

    # BAB VII: VERIFIKASI PRODUKSI E2E
    story.append(PageBreak())
    story.append(Paragraph("BAB VII<br/>VERIFIKASI PRODUKSI END-TO-END LIVE &amp; KEAMANAN", style_h2))
    e2e_rows = [
        ["Target Produksi Live", "Skenario Pengujian", "Status & Hasil Terverifikasi"],
        ["https://riuph.me/datamining", "HTML Cloudflare Pages (deploy 398394e3)", "HTTP 200 · Vite manualChunks (< 276 kB/chunk, 0 warning) + Mode Sidang UAS 5-Langkah"],
        ["https://riuph.me/api/datamining/macro", "Semarang (nocache vs warm cache)", "HTTP 200 (1128,9ms cold / 156,5ms warm) · Cache HIT Worker"],
        ["https://riuph.me/api/datamining/macro?lat=-7.848&lng=112.0178", "Pin Kustom Kab/Kota Kediri", "HTTP 200 (135,8ms · cache HIT 5ms) · USD/IDR 18.288 · IHSG 5.262,6 · Beras Kediri Rp 13.050/kg · UMK Rp 2.742.806"],
        ["https://riuph.me/api/datamining/macro?maps_url=...3Hi72...", "Resolusi shortlink goo.gl UDINUS Kediri", "HTTP 200 · resolved_maps_coords (-7.81806, 111.99944) -> city_id=255 Kota Kediri"],
        ["https://api-ml.riuph.me/api/health", "Tunnel Python Backend Health", "HTTP 200 (206,8ms) · calibrated_threshold: 0.805 · total_rows: 1.000.000"],
        ["https://api-ml.riuph.me/api/predict (6 payload)", "Safe / Borderline / Humidity 95% / Macro Crisis / Cold-Start / Non-Kost", "HTTP 200 seluruhnya (287–412ms): 5,54% (success) -> 62,01% (warning) -> 90,64% (danger) | Cold-Start 84,89% | Non-Kost 18,19%"],
        ["https://api-ml.riuph.me/api/predict & /api/chat", "Uji Latensi p50/p95 Live (15x request)", "15/15 HTTP 200 · /api/predict p50 371,1 ms (p95 603,6 ms) · /api/chat Counterfactual p50 1.778,5 ms (p95 1.936,1 ms)"],
        ["https://api-ml.riuph.me/api/train/realtime", "POST sensitif tanpa header X-Admin-Token", "HTTP 401 Unauthorized (Fail-closed admin guard aktif di publik)"],
    ]
    story.append(_styled_table(e2e_rows, [page_w * 0.30, page_w * 0.26, page_w * 0.44]))
    story.append(Spacer(1, 4))

    # BAB VIII: COMPLETE TEST SUITES
    story.append(PageBreak())
    story.append(Paragraph("BAB VIII<br/>HASIL LENGKAP PENGUJIAN OTOMATIS (64/64 TEST PASS · ZERO ERROR)", style_h2))
    exec_rows = [
        ["Lapis Pengujian", "Perintah / Berkas Uji", "Total Kasus", "Durasi / Hasil"],
        ["Backend Python Maps & Auth", "python3 test_maps_and_regions.py", "4 / 4 PASS", "0.020s · OK (0 fail)"],
        ["Backend Python API Security & Conformal", "python3 test_api_security.py", "5 / 5 PASS", "OK (Auth + Conformal Full-DB vs Cold-Start)"],
        ["Backend Python AI Chat v3", "python3 test_chat_assistant.py", "13 / 13 PASS", "OK (Counterfactual + Multi-Turn + ECE)"],
        ["TypeScript Static Type-Check", "npx tsc --noEmit (riuph-web)", "Full Codebase", "Exit 0 · 0 type error"],
        ["Edge Engine, XAI, Chat & React UI", "npm test (node --test + esbuild SSR)", "42 / 42 PASS (13 Suites)", "38 Engine/XAI/Chat + 4 React UI · 0 fail"],
        ["Vite Production Code-Splitting", "npm run build (manualChunks + React.lazy)", "8 Chunks JS", "Semua chunk < 280 kB (0 warning)"],
        ["Production Cloudflare E2E & Auth Guard", "curl https://riuph.me/* & https://api-ml.riuph.me/*", "10 / 10 Endpoint Verified", "HTTP 200 OK · Auth Guard HTTP 401"],
    ]
    story.append(
        KeepTogether(
            [
                Paragraph("8.1 Ringkasan Eksekutif Seluruh Suite Pengujian", style_h3),
                _styled_table(exec_rows, [page_w * 0.27, page_w * 0.31, page_w * 0.18, page_w * 0.24]),
            ]
        )
    )
    story.append(Spacer(1, 4))

    py_test_rows = [
        ["No", "Test Method (test_maps_and_regions.py)", "Cakupan Skenario & Asersi Terverifikasi", "Hasil"],
        ["1", "test_location_profiles_for_kediri_and_mataram", "Resolusi koordinat & UMK 2026 + Bapanas city_id untuk Kediri (255, Rp 2.742.806), Mataram (289, Rp 3.019.015), Sleman (224), Depok (182), Sumedang (169)", "PASS"],
        ["2", "test_consent_redirect_html_center_and_ssrf_guards", "Ekstraksi koordinat via consent.google.com?continue=..., fallback HTML og:image center=..., dan penolakan host non-Google / localhost (anti-SSRF)", "PASS"],
        ["3", "test_flask_api_maps_resolve_endpoint", "Flask test_client GET /api/maps/resolve untuk shortlink Kediri & Lombok (HTTP 200) serta penolakan SSRF evil.example.com (HTTP 400)", "PASS"],
        ["4", "test_admin_auth_and_verification_outcome_loop", "Penolakan HTTP 401 tanpa X-Admin-Token pada /api/train/realtime, /api/train/csv, flush-firebase + siklus feedback outcome (/api/verification-log/outcome -> real_world_accuracy_pct 100.0%)", "PASS"],
    ]
    story.append(
        KeepTogether(
            [
                Paragraph("8.2 Rincian Pengujian Backend Python (4/4 Test PASS dalam 0.020s)", style_h3),
                _styled_table(py_test_rows, [page_w * 0.05, page_w * 0.30, page_w * 0.57, page_w * 0.08]),
            ]
        )
    )
    story.append(Spacer(1, 4))

    ts_test_rows = [
        ["Suite", "Test Case Terverifikasi (42 Kasus across 13 Suites)", "Durasi", "Hasil"],
        ["1. formatIdr", "Format Rupiah awalan Rp + pemisah titik ribuan yang konsisten", "31.2ms", "PASS"],
        ["2. predictEdgeCalibrated (4 uji)", "(a) Skor aman < berisiko tinggi; (b) Tarif PLN Permen ESDM 7/2024 & grace period dunning; (c) Non-Kost & Cold-Start 0-histori; (d) Pruning kolinearitas Ridge + audit Backtest DB", "5.4ms", "PASS (4/4)"],
        ["3. parseAndEvaluateCsv (3 uji)", "(a) Evaluasi 36 kolom kanonik CSV dengan label Payment_Status; (b) Pelacakan skippedRows & clamp angka negatif; (c) Validasi error kolom hilang & ekspor katalog 36 fitur", "4.3ms", "PASS (3/3)"],
        ["4. Regional Presets & Maps Security (4 uji)", "(a) Koordinat & sync 17 preset (Kediri, Lombok, Sleman, Depok, Sumedang); (b) Consent continue & HTML fallback anti-non-Google; (c) Prioritas resolved_maps_coords Edge; (d) Humidity di Thermal_AC_Load, Rent/Income > 1.0 & custom fallbackUmkIdr", "3.2ms", "PASS (4/4)"],
        ["5. 7-Scenario Tiny-GBDT Parity & Stress (3 uji)", "(a) Kontrak extra_cols (Late_Rent_Interact, Thermal_AC_Load, Discretionary_Cash) & >= 60/25 trees; (b) 7/7 Tier Parity & batas probabilitas Python API; (c) Monotonisitas kenaikan >= +35% krisis Full-DB & >= +50% Cold-Start", "4.0ms", "PASS (3/3)"],
        ["6. formatThousandDigits (3 uji)", "(a) Pemisah titik standar; (b) Pembulatan float sebelum format; (c) Nol, string kosong & leading zeros", "4.0ms", "PASS (3/3)"],
        ["7. parseThousandDigitsInput (1 uji)", "Strip non-digit & clamp max tanpa merusak pengetikan nol sementara", "1.5ms", "PASS"],
        ["8. Smart Dependents Checkbox Quota (3 uji)", "(a) Auto-bump Dependents_Count -> 1 saat centang; (b) Cegah centang melebihi kuota; (c) Pangkas centang berlebih saat kuota turun", "1.3ms", "PASS (3/3)"],
        ["9. Real/Dummy Data Split & PII Masking (2 uji)", "(a) Sensor penuh nama/email tester tanpa huruf PII terbaca; (b) Pemisahan akun real, dummy, dan tester QA secara bersih", "1.4ms", "PASS (2/2)"],
        ["10. Gmaps URL Parser & Hub Resolver (3 uji)", "(a) Parsing @lat,lng, ?q=, !3d!4d, & koordinat mentah; (b) Resolusi preset UMK & Bapanas terdekat; (c) Filter jarak Haversine properti KostKu nyata", "2.1ms", "PASS (3/3)"],
        ["11. Lecturer XAI Helpers (1 suite)", "Counterfactual What-Ifs, 25 kasus terdekat K-NN, aturan pohon Tiny-GBDT paling sering dilewati, & cross-check Shapley", "6.6ms", "PASS"],
        ["12. Grounded RAG + Chat v3 (9 uji)", "30-intent Grounded RAG, Live Edge What-If, Head-to-Head A vs B, Counterfactual Solver (max_rent/min_income/min_deposit), multi-turn modifiers, apply_payload, & ECE/8-model", "96.3ms", "PASS (9/9)"],
        ["13. React UI Components SSR (4 uji)", "Render SSR LecturerXaiExplainabilitySuite, ThresholdCostBenefitCard, UasPresenterBar, & DataminingFooterCitations (11 link DOI/arXiv + ringkasan)", "55.0ms", "PASS (4/4)"],
    ]
    story.append(Paragraph("8.3 Rincian 13 Suite & 42 Kasus Uji TypeScript/Edge & React UI (dataminingEngine, InputHelpers, projectAssistant & dataminingComponents)", style_h3))
    story.append(_styled_table(ts_test_rows, [page_w * 0.23, page_w * 0.57, page_w * 0.08, page_w * 0.12], font_size=7.0))
    story.append(Spacer(1, 5))

    # BAB IX: KETERBATASAN EMPIRIS & ASISTEN AI
    story.append(PageBreak())
    story.append(Paragraph("BAB IX<br/>KETERBATASAN EMPIRIS &amp; ASISTEN AI TERINTEGRASI", style_h2))
    story.append(
        Paragraph(
            f"<b>9.1 Pengungkapan Keterbatasan Empiris:</b> {ep['honest_disclosure']} Validasi lanjutan pada populasi penghuni baru dipantau melalui pencatatan outcome bulanan pada endpoint <i>/api/verification-log/outcome</i> untuk menghitung <i>real_world_accuracy_pct</i>.",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "<b>9.1b Asisten AI Proyek v3 (30-Intent Grounded RAG + Counterfactual Solver) &amp; Suite XAI 4-Panel:</b> Dashboard dilengkapi asisten tanya jawab interaktif tanpa ketergantungan API LLM berbayar (dengan hook opsional GEMMA/Ollama). Fitur mencakup: (1) normalisasi bahasa gaul Indonesia &amp; koreksi typo domain terbatas (Levenshtein), (2) eksekusi langsung model ML Python/Edge untuk simulasi What-If, perbandingan Head-to-Head A vs B, serta <b>Counterfactual Solver</b> (<i>sewa maksimal</i>, <i>gaji minimal</i>, <i>deposit minimal</i>) lengkap dengan tombol <b>Terapkan ke Form Kalkulasi</b>, (3) multi-turn follow-up modifier &amp; ELI5 berbasis <i>history</i> 6 pesan, (4) <b>Suite XAI 4-Panel</b> (<i>Seandainya...</i>, <i>25 Kasus Serupa</i>, <i>Aturan Pohon</i>, <i>Periksa Silang Shapley</i>), <b>Macro Shock Stress-Test</b> (3 skenario kejutan inflasi pangan, kurs USD/IDR, IHSG, dan suhu), <b>Kurva Sensitivitas Risiko (ICE/PDP 10%–80%)</b>, serta ekspor <b>Unduh HTML</b> &amp; ringkasan WhatsApp, (5) <b>Conformal Prediction 90% Uncertainty Interval</b> (<i>Band 90%</i>) beserta <b>Peringatan DSR &gt; 35% (Standar OJK)</b> pada kartu hasil prediksi dan <b>Simulator Cost-Benefit Threshold Rupiah</b> (<i>Cost-Sensitive Learning</i>, Elkan 2001) di tab Evaluasi &amp; Diagnostik untuk mencari threshold optimal <i>τ*</i>, (6) <b>Skenario Cepat 1-Klik</b> (<i>Demo Kost Defisit</i>, <i>Demo Iuran SPP</i>, <i>Demo Cicilan Kritis</i>) di tab <i>Kalkulasi</i>, tab <b>Data Backtest</b> (Performa AI, perbedaan antar model, 5 kartu <i>Hierarchy ML vs Single AI</i> + <i>Dunning Guard Anti-Overfitting</i>, backtest DB nyata, &amp; UCI 30.000), tombol <b>Mode Sidang UAS</b> (panduan presenter interaktif 5-langkah) di header, serta <b>11 makalah ilmiah bertautan DOI/arXiv</b> di footer, dan (7) guard out-of-scope, sanitasi payload, rate-limit 60/60s, dan telemetri anonim bebas PII melalui <i>GET /api/chat/stats</i>.",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "<b>9.1c Generalisasi Multi-Domain (Sewa Kost, Iuran Rutin &amp; Cicilan/Utang Mikro):</b> Karena arsitektur model dijangkarkan ke 30.000 data kredit riil <i>UCI Default Credit Card Clients</i> (Yeh &amp; Lien, 2009), pola probabilitas gagal bayar pada rasio kewajiban terhadap pendapatan, kas bebas (<i>Discretionary Cash</i>), dana cadangan/agunan, serta keterlambatan historis (<i>DPD</i>) dapat digeneralisasi secara langsung di luar konteks kost. Pada dashboard tersedia selector <b>Profil Kewajiban (Multi-Domain)</b>: (1) <i>Sewa Kost (KostKu)</i>, (2) <i>Iuran Rutin (SPP / IPL / BPJS)</i>, dan (3) <i>Cicilan / Utang Mikro</i> lengkap dengan indikator langsung <b>Debt Service Ratio (DSR ≤ 35%)</b> dan penolan otomatis beban listrik/IoT kamar agar tidak mendistorsi perhitungan kewajiban finansial umum. Asisten AI v3 turut mendukung simulasi What-If dan Counterfactual Solver untuk kata kunci <i>iuran</i>, <i>SPP</i>, <i>IPL</i>, <i>BPJS</i>, <i>cicilan</i>, <i>angsuran</i>, dan <i>utang/pinjaman</i>.",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "<b>9.1d Ancaman Terhadap Validitas (Threats to Validity):</b> "
            "(1) <i>Internal Validity</i>: penggunaan sintesis 1.000.000 baris berisiko menimbulkan <i>overfitting</i> terhadap aturan kausal dunning; hal ini dimitigasi dengan <b>3-Fold Out-of-Fold</b>, regularisasi L1/L2, pruning fitur kolinear, serta <b>4 lapis Dunning Guard</b> (Sub-bab 2.1c); "
            "(2) <i>External Validity</i>: dataset jangkar manusia asli berasal dari domain kartu kredit Taiwan (UCI 30.000 baris), sehingga terdapat potensi <i>domain shift</i> terhadap sewa kost Indonesia; hal ini dimitigasi melalui kalibrasi parameter resmi Indonesia (UMK 2026 17 kota, tarif PLN Permen ESDM 7/2024, harga pangan Bapanas RI) serta validasi silang langsung pada ledger KostKu (<i>db.json + demo_db.json</i>); "
            "(3) <i>Construct Validity</i>: pengukuran kemampuan bayar penghuni baru (<i>Cold-Start</i>) menggunakan proksi <i>Discretionary Cash</i> dan <i>Debt Service Ratio (DSR &gt; 35%)</i> dapat berbeda dengan total tabungan non-gaji yang tidak dideklarasikan pengguna, sehingga sistem menyertakan interval ketidakpastian <b>Conformal Band 90%</b> agar pengelola kost tetap melakukan verifikasi manusia pada kasus ambigu.",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "<b>9.2 Kesimpulan (Menjawab Seluruh Rumusan Masalah BAB I):</b> "
            "(1) Pemodelan risiko multi-sumber dengan <b>42 input</b> (internal kontrak/dunning, perilaku IoT SmartLock/kWh, dan telemetri live Bapanas/FX/IHSG/CPI/Open-Meteo) yang diolah menjadi <b>61 fitur</b> oleh arsitektur <b>Hierarchical XGBoost (Env 0,20 + Fin 0,80) -&gt; Meta-RF + Platt Sigmoid</b> terbukti mencapai <b>ROC-AUC 0,9489</b>, <b>PR-AUC 0,9386</b>, <b>Precision 93,64%</b>, dan <b>ECE 0,0249</b> pada 200.000 baris holdout, sekaligus menekan alarm palsu (<i>False Positive</i>) sebesar <b>-57,6% s/d -79,6%</b> dibanding model tunggal (<i>Single AI</i>) dan tergeneralisasi ke Mode Multi-Domain (Iuran SPP/IPL &amp; Cicilan DSR); "
            "(2) Masalah <i>zero-history trap</i> teratasi melalui <i>Dual-Mode Router</i> ke model <i>Cold-Start Platt Monotonic XGBoost</i> (31 fitur, <b>ROC-AUC 0,8269 · Precision 84,53%</b>); dan "
            "(3) Distilasi ke <i>Tiny-GBDT Edge Surrogate</i> (85 + 30 tree) mencapai <b>7/7 (100%) Tier Parity</b> terhadap API Python, lolos <b>64/64 pengujian otomatis</b>, dan melayani produksi di <i>riuph.me/datamining</i> serta <i>api-ml.riuph.me</i> dengan latensi median <b>371,1 ms</b> (p95 <b>603,6 ms</b>).",
            style_body,
        )
    )
    story.append(
        Paragraph(
            "<b>9.3 Saran Pengembangan Lanjutan:</b> "
            "(1) Memperbanyak pengumpulan label transaksi lapangan longitudinal (<i>N &gt;= 500</i> penghuni/debitur nyata melalui loop <i>/api/verification-log/outcome</i>) untuk menggantikan proporsi data sintesis secara bertahap; "
            "(2) Mengintegrasikan <i>Conformal Prediction</i> guna menghasilkan interval kepercayaan probabilitas yang terjamin secara statistik di zona borderline Kuning; dan "
            "(3) Memperluas granularitas API harga pangan Bapanas ke seluruh 514 kabupaten/kota secara otomatis berbasis koordinat Google Maps.",
            style_body,
        )
    )
    story.append(PageBreak())
    story.append(Paragraph("DAFTAR PUSTAKA", style_h2))
    refs = [
        "1. Badan Pangan Nasional (Bapanas RI). (2026). <i>Panel Harga Pangan Eceran Nasional & Kabupaten/Kota (Beras Medium, Telur Ayam Ras, Cabai, Minyak Goreng)</i>. Jakarta.",
        "2. Badan Pusat Statistik (BPS) & World Bank. (2025). <i>Indikator Inflasi (CPI) dan Pengeluaran Konsumsi Rumah Tangga Indonesia</i>. Jakarta / Washington D.C.",
        "3. Bank Indonesia & Frankfurter ECB. (2026). <i>Kurs Referensi Valuta Asing (USD/IDR, EUR/IDR, SGD/IDR, JPY/IDR)</i>.",
        "4. Breiman, L. (2001). <i>Random Forests</i>. Machine Learning, 45(1), 5–32. (https://doi.org/10.1023/A:1010933404324)",
        "5. Chen, T., & Guestrin, C. (2016). <i>XGBoost: A Scalable Tree Boosting System</i>. Proceedings of KDD, 785–794. (https://doi.org/10.1145/2939672.2939785)",
        "6. Claessens, S., & Kose, M. A. (2018). <i>Frontiers of Macrofinancial Linkages: Exchange Rates, Equity Markets, and Household Vulnerability</i>. BIS Papers, (95), 75–104.",
        "7. Hastie, T., Tibshirani, R., & Friedman, J. (2009). <i>The Elements of Statistical Learning: Data Mining, Inference, and Prediction</i> (2nd ed.). Springer.",
        "8. Kementerian ESDM RI. (2024). <i>Peraturan Menteri ESDM Nomor 7 Tahun 2024 tentang Tarif Tenaga Listrik yang Disediakan oleh PT PLN (Persero)</i>. Jakarta.",
        "9. Keputusan Gubernur UMK/UMP Tahun 2026 (17 Wilayah: DKI Jakarta, Jabar, Banten, Jateng, DIY, Jatim, Bali, NTB, Sumut, Sulsel). (2025).",
        "10. Khandani, A. E., Kim, A. J., & Lo, A. W. (2010). <i>Consumer Credit-Risk Models via Machine-Learning Algorithms</i>. Journal of Banking & Finance, 34(11), 2767–2787.",
        "11. Pedregosa, F., et al. (2011). <i>Scikit-learn: Machine Learning in Python</i>. Journal of Machine Learning Research, 12, 2825–2830.",
        "12. Pratama, A. R., & Hidayat, N. (2023). <i>Penerapan Algoritma Random Forest untuk Prediksi Keterlambatan Pembayaran Sewa Properti Komersial</i>. JTIIK, 10(4), 811–820.",
        "13. Yeh, I.-C., & Lien, C.-H. (2009). <i>The Comparisons of Data Mining Techniques for the Predictive Accuracy of Probability of Default of Credit Card Clients (UCI / OpenML ID 42477)</i>. Expert Systems with Applications, 36(2), 2473–2480. (https://doi.org/10.1016/j.eswa.2007.12.020)",
        "14. MacQueen, J. (1967). <i>Some Methods for Classification and Analysis of Multivariate Observations</i>. Proceedings of the 5th Berkeley Symposium on Mathematical Statistics and Probability, 1, 281–297.",
        "15. Platt, J. C. (1999). <i>Probabilistic Outputs for Support Vector Machines and Comparisons to Regularized Likelihood Methods</i>. Advances in Large Margin Classifiers, 61–74.",
        "16. Wolpert, D. H. (1992). <i>Stacked Generalization</i>. Neural Networks, 5(2), 241–259. (https://doi.org/10.1016/S0893-6080(05)80023-1)",
        "17. Elkan, C. (2001). <i>The Foundations of Cost-Sensitive Learning</i>. Proceedings of the 17th International Joint Conference on Artificial Intelligence (IJCAI), 973–978.",
        "18. Berg, T., Burg, V., Gombović, A., &amp; Puri, M. (2020). <i>On the Rise of FinTechs: Credit Scoring Using Digital Footprints</i>. The Review of Financial Studies, 33(7), 2845–2897. (https://doi.org/10.1093/rfs/hhz099)",
        "19. Bussmann, N., Giudici, P., Marinelli, D., &amp; Papenbrock, J. (2021). <i>Explainable Machine Learning in Credit Risk Management</i>. Computational Economics, 57(1), 203–216. (https://doi.org/10.1007/s10614-020-10042-0)",
        "20. Grinsztajn, L., Oyallon, E., &amp; Varoquaux, G. (2022). <i>Why do tree-based models still outperform deep learning on typical tabular data?</i> Advances in Neural Information Processing Systems (NeurIPS), 35, 507–520. (https://arxiv.org/abs/2207.08815)",
        "21. Guo, C., Pleiss, G., Sun, Y., &amp; Weinberger, K. Q. (2017). <i>On Calibration of Modern Neural Networks</i>. Proceedings of the 34th International Conference on Machine Learning (ICML), PMLR 70, 1321–1330. (https://arxiv.org/abs/1706.04599)",
        "22. Ke, G., Meng, Q., Finley, T., Wang, T., Chen, W., Ma, W., Ye, Q., &amp; Liu, T.-Y. (2017). <i>LightGBM: A Highly Efficient Gradient Boosting Decision Tree</i>. Advances in Neural Information Processing Systems (NIPS), 30, 3146–3154.",
        "23. Lessmann, S., Baesens, B., Seow, H.-V., &amp; Thomas, L. C. (2015). <i>Benchmarking state-of-the-art classification algorithms for credit scoring: An update of research</i>. European Journal of Operational Research, 247(1), 124–136. (https://doi.org/10.1016/j.ejor.2015.05.030)",
        "24. Lundberg, S. M., &amp; Lee, S.-I. (2017). <i>A Unified Approach to Interpreting Model Predictions</i>. Advances in Neural Information Processing Systems (NIPS), 30, 4765–4774. (https://doi.org/10.48550/arXiv.1705.07874)",
        "25. Wachter, S., Mittelstadt, B., &amp; Russell, C. (2018). <i>Counterfactual Explanations without Opening the Black Box: Automated Decisions and the GDPR</i>. Harvard Journal of Law &amp; Technology, 31(2), 841–887. (https://doi.org/10.48550/arXiv.1711.00399)",
    ]
    for r in refs:
        story.append(Paragraph(r, style_ref))

    story.append(
        Paragraph(
            "<b>9.4 Tautan Deploy Live &amp; Full Source Code:</b> Dashboard Web: <i>https://riuph.me/datamining</i> · Backend ML API: <i>https://api-ml.riuph.me</i> · Repositori Frontend: <i>https://github.com/renartacayle/riuph-web</i> · Repositori ML &amp; Pipeline: <i>https://github.com/renartacayle/uts_penambangan_data_kostku</i>.",
            style_body,
        )
    )

    story.append(PageBreak())
    story.append(Paragraph("LAMPIRAN A<br/>PANDUAN REPRODUKSIBILITAS KODE &amp; VERIFIKASI OTOMATIS", style_h2))
    repro_rows = [
        ["Tahap / Komponen", "Perintah CLI Reproduksi (Seed = 42)", "Hasil Terverifikasi"],
        ["1. Training 1M Baris & Ekspor Artefak", "cd uts_penambangan_data_kostku && python3 ml_pipeline.py", "Hasilkan model .joblib, model_artifacts.json (8 model, ECE, cohort), & dataminingArtifacts.json."],
        ["2. Regenerasi 6 Grafik Evaluasi (300 DPI)", "python3 generate_ai_workflow_charts.py", "Hasilkan flowchart, training/thinking, kmeans, calibration, tradeoff, ROC/LC, & cross-study PNG."],
        ["3. Build Laporan PDF UAS FIK UDINUS", "python3 build_final_report_pdf.py", "Hasilkan LAPORAN_UAS_PENAMBANGAN_DATA_A11_KOSTKU.pdf (4-4-3-3 cm, Times New Roman)."],
        ["4. Uji Backend Python (22/22 PASS)", "python3 test_api_security.py && python3 test_chat_assistant.py && python3 test_maps_and_regions.py", "5/5 Security & Conformal + 13/13 Chat v3 + 4/4 Maps/Auth PASS."],
        ["5. Uji Frontend & Edge (38/38 PASS)", "cd riuph-web && npx tsc --noEmit && npm test && npm run build", "0 TS error, 38/38 PASS (12 suites), build Vite ter-split < 276 kB/chunk."],
        ["6. Jalankan API Produksi Lokal/Tunnel", "python3 api_server.py (port 5050)", "Endpoint /api/health, /api/predict, /api/chat, /api/chat/stats, /api/maps/resolve."],
    ]
    story.append(_styled_table(repro_rows, [page_w * 0.25, page_w * 0.43, page_w * 0.32], font_size=6.8))
    story.append(Spacer(1, 5))
    story.append(
        Paragraph(
            "<b>Catatan Audit Otomatis:</b> Seluruh ringkasan metrik, pemetaan CRISP-DM, hasil uji, dan daftar sitasi internasional juga tersedia dalam format terstruktur <i>machine-readable</i> pada berkas <b>UAS_AUDIT_MANIFEST.json</b> di repositori ML serta skema <i>SoftwareApplication JSON-LD</i> pada halaman web <i>https://riuph.me/datamining</i>.",
            style_body,
        )
    )

    doc = SimpleDocTemplate(
        str(OUTPUT_PDF),
        pagesize=A4,
        leftMargin=40 * mm,
        rightMargin=30 * mm,
        topMargin=40 * mm,
        bottomMargin=30 * mm,
        title="Laporan UAS Penambangan Data - KostKu Default Risk Pipeline (UDINUS)",
        author="Oscar Herdian Wijaya (A11.2025.16309) - FIK UDINUS",
    )
    doc.build(story, onFirstPage=_draw_cover_only, onLaterPages=_draw_footer)
    shutil.copy2(OUTPUT_PDF, ARTIFACT_PDF)
    print(f"PDF generated: {OUTPUT_PDF} ({OUTPUT_PDF.stat().st_size / 1024:.1f} KB)")
    print(f"PDF copied to artifact: {ARTIFACT_PDF}")


if __name__ == "__main__":
    build_pdf()
