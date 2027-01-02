"""Generate high-resolution (300 DPI) AI Architecture Flowchart and Training/Thinking Anatomy charts."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
import numpy as np

WS_CHARTS = Path("/home/rena/.gemini/antigravity/scratch/uts_penambangan_data_kostku/report_charts")
ART_CHARTS = Path("/home/rena/.gemini/antigravity/brain/8090b981-64b6-4157-b388-69fa3cfe18aa/report_charts")
WS_CHARTS.mkdir(parents=True, exist_ok=True)
ART_CHARTS.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 9.5,
})


def _save_both(fig: plt.Figure, filename: str) -> None:
    p_ws = WS_CHARTS / filename
    p_art = ART_CHARTS / filename
    fig.savefig(p_ws, dpi=300, bbox_inches="tight", facecolor="white")
    shutil.copy2(p_ws, p_art)
    plt.close(fig)
    print(f"Saved {filename}: {p_ws.stat().st_size} bytes")


def _box(
    ax: plt.Axes,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    body: str,
    fc: str,
    ec: str,
    title_color: str = "#0F172A",
    body_color: str = "#1E293B",
    title_size: float = 9.0,
    body_size: float = 7.6,
    lw: float = 1.4,
) -> None:
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.008,rounding_size=0.015",
        facecolor=fc,
        edgecolor=ec,
        linewidth=lw,
        zorder=2,
    )
    ax.add_patch(patch)
    if body:
        ax.text(
            x + w / 2,
            y + h * 0.72,
            title,
            ha="center",
            va="center",
            fontsize=title_size,
            fontweight="bold",
            color=title_color,
            zorder=3,
        )
        ax.text(
            x + w / 2,
            y + h * 0.34,
            body,
            ha="center",
            va="center",
            fontsize=body_size,
            color=body_color,
            linespacing=1.28,
            zorder=3,
        )
    else:
        ax.text(
            x + w / 2,
            y + h / 2,
            title,
            ha="center",
            va="center",
            fontsize=title_size,
            fontweight="bold",
            color=title_color,
            linespacing=1.25,
            zorder=3,
        )


def _arrow(
    ax: plt.Axes,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    color: str = "#334155",
    label: str = "",
    lx_off: float = 0.0,
    ly_off: float = 0.0,
    rad: float = 0.0,
) -> None:
    arr = FancyArrowPatch(
        (x1, y1),
        (x2, y2),
        arrowstyle="-|>,head_length=5.5,head_width=3.5",
        connectionstyle=f"arc3,rad={rad}",
        color=color,
        linewidth=1.5,
        zorder=4,
    )
    ax.add_patch(arr)
    if label:
        mx = (x1 + x2) / 2 + lx_off
        my = (y1 + y2) / 2 + ly_off
        ax.text(
            mx,
            my,
            label,
            ha="center",
            va="center",
            fontsize=7.3,
            fontweight="bold",
            color=color,
            bbox=dict(boxstyle="round,pad=0.18", fc="white", ec=color, lw=0.7),
            zorder=5,
        )


def build_architecture_flowchart() -> None:
    fig, ax = plt.subplots(figsize=(15.6, 10.0), dpi=180)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # Header
    ax.text(
        0.5,
        0.974,
        "ARSITEKTUR END-TO-END AI KOSTKU MULTI-DOMAIN (42 INPUT -> 61 FITUR -> HIERARCHICAL 3-LEVEL -> XAI & 3-TIER SLA)",
        ha="center",
        va="center",
        fontsize=11.6,
        fontweight="bold",
        color="#0F172A",
    )

    bands = [
        (0.770, 0.175, "#EFF6FF", "#93C5FD", "LAPIS 1 · INPUT MULTI-SUMBER & MULTI-DOMAIN (42 INPUT MODEL)", 0.025),
        (0.515, 0.215, "#F8FAFC", "#CBD5E1", "LAPIS 2 · VALIDASI, FEATURE ENGINEERING (61 FITUR) & SMART ROUTER", 0.025),
        (0.205, 0.268, "#F0FDF4", "#86EFAC", "LAPIS 3 · MESIN THINKING DUAL-MODE (PYTHON HIERARCHY ML vs BROWSER EDGE TINY-GBDT)", 0.025),
        (0.015, 0.155, "#FFF7ED", "#FDBA74", "LAPIS 4 · EXPLAINABLE AI (XAI), COST-BENEFIT & PRESKRIPTIF 3-TIER SLA", 0.025),
    ]
    for by, bh, bfc, bec, blabel, lx in bands:
        rect = FancyBboxPatch(
            (0.015, by),
            0.97,
            bh,
            boxstyle="round,pad=0.005,rounding_size=0.012",
            facecolor=bfc,
            edgecolor=bec,
            linewidth=1.1,
            alpha=0.68,
            zorder=0,
        )
        ax.add_patch(rect)
        ax.text(
            lx,
            by + bh - 0.011,
            blabel,
            ha="left",
            va="center",
            fontsize=7.8,
            fontweight="bold",
            color="#1E293B",
            bbox=dict(boxstyle="round,pad=0.18", fc="white", ec=bec, lw=0.7),
            zorder=6,
        )

    # Lapis 1 boxes
    _box(ax, 0.028, 0.785, 0.225, 0.122,
         "1A. Kewajiban & DB Operasional",
         "Mode: Sewa Kost / Iuran SPP-IPL / Cicilan DSR\nDeposit/Agunan, DPD, Telat, Kontrak,\nSmartLock 30h, Komplain, Kantin & Review",
         "#FFFFFF", "#2563EB", title_size=8.6, body_size=7.2)
    _box(ax, 0.270, 0.785, 0.225, 0.122,
         "1B. Profil & Google Maps",
         "Pendapatan, Status Kerja, Tanggungan,\nResolusi goo.gl / Pin Koordinat ->\n17 Kota Kepgub UMK/UMP 2026",
         "#FFFFFF", "#2563EB", title_size=8.6, body_size=7.2)
    _box(ax, 0.512, 0.785, 0.225, 0.122,
         "1C. Telemetri Live Eksternal",
         "Yahoo & ECB: USD/IDR, IHSG, DXY, JPY\nBapanas RI: 9+ Pangan (Beras/Telur/Tepung)\nOpen-Meteo: Suhu & Kelembapan RH",
         "#FFFFFF", "#0D9488", title_size=8.6, body_size=7.2)
    _box(ax, 0.754, 0.785, 0.218, 0.122,
         "1D. Regulasi & Benchmark",
         "PLN Permen ESDM 7/2024 (kWh),\nGrace Period Dunning (2 Hari),\nWorld Bank CPI & Biaya KHL",
         "#FFFFFF", "#475569", title_size=8.6, body_size=7.2)

    # Lapis 2 boxes
    _box(ax, 0.030, 0.535, 0.290, 0.152,
         "2A. Sanitasi & Anti-Leakage [N x 42]",
         "SimpleImputer (Median/Modus) · Non-Kost Auto-Zero\nClamping Rasio: Bill/Inc [0..3], Rent/Inc [0..2,5]\nStandardScaler Z-Score & OHE (Fit di 800k Train)",
         "#FFFFFF", "#475569", title_size=8.6, body_size=7.3)
    _box(ax, 0.345, 0.535, 0.345, 0.152,
         "2B. Feature Engineering Domain [N x 61]",
         "Bill_to_Income / DSR · Discretionary_Cash · Paid_Ratio\nThermal_AC_Load = kWh*(1 + 0,05*dT + 0,008*dRH)\nLate_Rent_Interact · Macro_Stress_Idx · Food_Pressure",
         "#FFFFFF", "#1D4ED8", title_size=8.6, body_size=7.3)
    _box(ax, 0.715, 0.540, 0.255, 0.142,
         "2C. Dual-Mode Router Otomatis",
         "Cek: Tagihan > Rp 0 &\nAda Histori DB KostKu?\n(Cegah Zero-History Trap)",
         "#FEF9C3", "#CA8A04", title_color="#854D0E", title_size=8.6, body_size=7.4)

    # Clean vertical/orthogonal Lapis 1 -> Lapis 2 arrows
    _arrow(ax, 0.140, 0.785, 0.140, 0.690, color="#2563EB")
    _arrow(ax, 0.382, 0.785, 0.245, 0.690, color="#2563EB")
    _arrow(ax, 0.624, 0.785, 0.530, 0.690, color="#0D9488")
    _arrow(ax, 0.863, 0.785, 0.625, 0.690, color="#475569")
    _arrow(ax, 0.320, 0.611, 0.345, 0.611, color="#1D4ED8", label="[N x 61]", ly_off=0.022)
    _arrow(ax, 0.690, 0.611, 0.715, 0.611, color="#CA8A04")

    # Lapis 3 boxes
    _box(ax, 0.028, 0.335, 0.200, 0.095,
         "Level-1A: Env Expert",
         "XGBoost Monotonic (3-Fold OOF)\nMakro, Pangan, Cuaca/AC (w = 0,20)",
         "#FFFFFF", "#0F766E", title_size=8.5, body_size=7.2)
    _box(ax, 0.028, 0.222, 0.200, 0.095,
         "Level-1B: Fin Expert",
         "XGBoost Monotonic (3-Fold OOF)\nDunning, DPD, Deposit, Kas (w = 0,80)",
         "#FFFFFF", "#1D4ED8", title_size=8.5, body_size=7.2)
    _box(ax, 0.258, 0.275, 0.175, 0.108,
         "Level-2 Meta-Fusion\n[N x 6 Meta-Fitur]",
         "p_env, p_fin, soft_vote,\np_env*p_fin, max, |p_env-p_fin|",
         "#EFF6FF", "#1E40AF", title_size=8.4, body_size=7.2)
    _box(ax, 0.460, 0.240, 0.220, 0.175,
         "Level-3 Meta-RF + Platt",
         "Python: Meta-RF + Platt Sigmoid\nAUC 0,9489 · Prec 93,64% · ECE 0,0249\nEdge: 85-Tree Tiny-GBDT Depth-5\n(7/7 Tier Parity vs Python API)",
         "#DCFCE7", "#15803D", title_color="#14532D", title_size=8.6, body_size=7.2)

    _box(ax, 0.705, 0.232, 0.265, 0.185,
         "Jalur Cold-Start / Non-Kost (0 DB)",
         "Platt Monotonic XGBoost (31 Fitur):\nRasio Beban vs UMK, KHL Bapanas,\nCPI, USD/IDR, IHSG & Suhu\nAUC 0,8269 · Prec 84,53% · Th 0,62\nEdge: 30-Tree Tiny-GBDT Depth-4",
         "#FFFBEB", "#D97706", title_color="#92400E", title_size=8.5, body_size=7.2)

    # Clean Lapis 2 -> Lapis 3 arrows
    _arrow(ax, 0.755, 0.540, 0.570, 0.418, color="#15803D", label="YA (Full-DB 42 Fitur)", ly_off=0.012)
    _arrow(ax, 0.855, 0.540, 0.855, 0.420, color="#D97706", label="TIDAK (0 Histori / Non-Kost)", ly_off=0.010)
    _arrow(ax, 0.228, 0.382, 0.258, 0.342, color="#0F766E")
    _arrow(ax, 0.228, 0.269, 0.258, 0.310, color="#1D4ED8")
    _arrow(ax, 0.433, 0.329, 0.460, 0.329, color="#1E40AF")

    # Lapis 4 Output boxes
    _box(ax, 0.028, 0.028, 0.310, 0.106,
         "4A. Suite XAI 4-Panel, ICE/PDP & Stress-Test",
         "Seandainya... · 25 Kasus Serupa · Aturan Pohon · Shapley\nMacro Shock (3 Skenario) · Kurva ICE/PDP (10%–80%)\nEkspor Laporan HTML & Ringkasan WhatsApp",
         "#FFFFFF", "#EA580C", title_size=8.5, body_size=7.1)
    _box(ax, 0.358, 0.028, 0.320, 0.106,
         "4B. 3-Tier SLA & Cost-Benefit (Elkan, 2001)",
         "Hijau (< 38%): Aman · Kuning (38–80,4%): Preventif\nMerah (>= 80,5% · Prec 93,64%): Eskalasi & Deposit\nSimulator Threshold Optimal tau* (Rupiah/100 Kasus)",
         "#FFFFFF", "#DC2626", title_size=8.5, body_size=7.1)
    _box(ax, 0.698, 0.028, 0.272, 0.106,
         "4C. Asisten AI v3 & Self-Learning Loop",
         "30-Intent RAG + Counterfactual Solver + Terapkan Form\nMode Sidang UAS 5-Langkah · Batch CSV Multi-Domain\nFeedback Outcome (/outcome) -> Retrain Real-Time",
         "#FFFFFF", "#7C3AED", title_size=8.5, body_size=7.1)

    _arrow(ax, 0.515, 0.240, 0.210, 0.138, color="#15803D")
    _arrow(ax, 0.570, 0.240, 0.520, 0.138, color="#15803D")
    _arrow(ax, 0.835, 0.232, 0.575, 0.138, color="#D97706")
    _arrow(ax, 0.338, 0.081, 0.358, 0.081, color="#EA580C")
    _arrow(ax, 0.678, 0.081, 0.698, 0.081, color="#7C3AED")

    _save_both(fig, "ai_architecture_flowchart.png")


def build_training_and_thinking_chart() -> None:
    import json
    from collections import defaultdict

    base_dir = Path(__file__).resolve().parent
    art_path = base_dir / "model_artifacts.json"
    dom_sums = defaultdict(float)
    if art_path.exists():
        with open(art_path, "r", encoding="utf-8") as f:
            art = json.load(f)
        for item in art.get("feature_importance", []):
            dom_sums[item.get("domain", "Lainnya")] += float(item.get("importance_pct", 0))

    fig = plt.figure(figsize=(15.8, 7.4), dpi=180)
    gs = fig.add_gridspec(2, 2, width_ratios=[1.05, 1.15], height_ratios=[1.55, 0.76], wspace=0.22, hspace=0.36)

    # Panel Kiri: Vertical Training & Distillation Pipeline
    ax_tr = fig.add_subplot(gs[:, 0])
    ax_tr.set_xlim(0, 1)
    ax_tr.set_ylim(0, 1)
    ax_tr.axis("off")
    ax_tr.set_title("Pipeline Pelatihan 1 Juta Baris & Distilasi Pengetahuan", fontsize=11.0, fontweight="bold", pad=10, color="#0F172A")

    steps = [
        (0.84, "1. Penjangkaran Data Empiris Nyata", "UCI Credit (30k) + Yahoo 5Y + Open-Meteo 5Y +\nBapanas RI + Kepgub UMK 2026 + 2.713 Ledger KostKu", "#EFF6FF", "#2563EB"),
        (0.69, "2. Sintesis Cohort Terkalibrasi (1.000.000 Baris)", "Default Rate 41,07% (589.347 Aman / 410.653 Nunggak)\nTail-Stress Makro + Coupling KHL & Thermal T+RH", "#F0FDF4", "#16A34A"),
        (0.54, "3. Stratified Split (800k Train / 200k Holdout)", "SimpleImputer + StandardScaler Z-Score + OHE fit murni\npada 800k data latih (Zero Holdout/Target Leakage)", "#F8FAFC", "#475569"),
        (0.39, "4. Training OOF Anti-Leakage (3-Fold Stratified CV)", "Full-DB: XGBoost Env (0,20) + Fin (0,80) -> Meta-RF\nBenchmark: LightGBM (0,9517) & HistGB (0,9518)", "#EEF2FF", "#4F46E5"),
        (0.24, "5. Kalibrasi Platt Sigmoid & Audit ECE (10-Bin)", "Full-DB: Crit = 0,805 (Prec 93,64%) · Warn = 0,38\nECE = 0,0249 · Brier = 0,0882 · Cold-Start Crit = 0,62", "#FFF7ED", "#EA580C"),
        (0.08, "6. Teacher -> Student Tiny-GBDT Distillation", "Distilasi log-odds ke 85 Tree Depth-5 (Full-DB) &\n30 Tree Depth-4 (Cold-Start) · 7/7 Tier Parity", "#FAF5FF", "#7C3AED"),
    ]
    for sy, stitle, sbody, sfc, sec in steps:
        _box(ax_tr, 0.04, sy, 0.92, 0.115, stitle, sbody, sfc, sec, title_size=8.6, body_size=7.3)
    for idx in range(len(steps) - 1):
        y_top = steps[idx][0]
        y_bot = steps[idx + 1][0] + 0.115
        _arrow(ax_tr, 0.50, y_top, 0.50, y_bot, color="#334155")

    # Panel Kanan Atas: Internal "Thinking" Level-1 -> Level-2 -> Level-3 across 3 Real Scenarios
    ax_th = fig.add_subplot(gs[0, 1])
    stages = ["Level-1A\nEnv Expert", "Level-1B\nFin Expert", "Level-2\nSoft-Vote", "Level-3\nMeta-RF Final"]
    safe_vals = [23.97, 1.27, 5.81, 4.13]
    bord_vals = [63.83, 41.55, 46.01, 45.55]
    cris_vals = [84.80, 41.55, 50.20, 73.89]

    x = np.arange(len(stages))
    bw = 0.25
    b1 = ax_th.bar(x - bw, safe_vals, bw, label="1. Safe AC Tenant (Hijau)", color="#10B981")
    b2 = ax_th.bar(x, bord_vals, bw, label="2. Borderline AC + DPD 4 (Kuning)", color="#F59E0B")
    b3 = ax_th.bar(x + bw, cris_vals, bw, label="3. Macro Crisis Borderline (Kuning Tinggi)", color="#DC2626")

    for bar in list(b1) + list(b2) + list(b3):
        h = bar.get_height()
        ax_th.text(bar.get_x() + bar.get_width() / 2, h + 1.5, f"{h:.1f}%", ha="center", va="bottom", fontsize=7.3, fontweight="bold")

    ax_th.axhline(80.5, color="#991B1B", linestyle="--", linewidth=1.1, label="Threshold Merah (80,5%)")
    ax_th.axhline(38.0, color="#B45309", linestyle=":", linewidth=1.1, label="Threshold Kuning (38,0%)")
    ax_th.set_ylim(0, 128)
    ax_th.set_xticks(x)
    ax_th.set_xticklabels(stages, fontsize=8.8)
    ax_th.set_ylabel("Probabilitas Risiko (%)")
    ax_th.set_title('Anatomi "Thinking" Internal AI (Level-1 -> Level-2 -> Level-3 Meta-RF)', fontsize=10.5, fontweight="bold", pad=10)
    ax_th.grid(axis="y", linestyle="--", alpha=0.6)
    ax_th.legend(loc="upper left", fontsize=7.2, ncol=2, frameon=True)

    ax_th.annotate(
        "Sinergi Env (84,8%) + Fin (41,6%)\ndiamplifikasi ke 73,89%!",
        xy=(3 + bw, 75.5),
        xytext=(1.70, 92.0),
        arrowprops=dict(arrowstyle="->", color="#7F1D1D", lw=1.2),
        fontsize=7.3,
        fontweight="bold",
        color="#7F1D1D",
        bbox=dict(boxstyle="round,pad=0.22", fc="#FEF2F2", ec="#DC2626", lw=0.8),
    )

    # Panel Kanan Bawah: Bobot Keputusan Domain pada Level-3 Meta-RF (dinamis dari model_artifacts.json)
    ax_dom = fig.add_subplot(gs[1, 1])
    doms = [
        "Makro & Pangan\n(Langsung Level-3)",
        "Kamar, IoT & Fasilitas\n(Langsung Level-3)",
        "Composite Meta\n(Env + Fin + Interaksi)",
        "Kontrak & Tagihan\n(Langsung Level-3)",
    ]
    vals = [
        round(dom_sums.get("Makro & Pangan", 2.36), 2),
        round(dom_sums.get("Kamar, IoT & Fasilitas", 5.03), 2),
        round(dom_sums.get("Composite", 44.99), 2),
        round(dom_sums.get("Kontrak & Tagihan", 47.60), 2),
    ]
    cols = ["#D97706", "#0F766E", "#1D4ED8", "#7C3AED"]
    yd = np.arange(len(doms))
    bars_d = ax_dom.barh(yd, vals, color=cols, height=0.60)
    for bar in bars_d:
        w = bar.get_width()
        ax_dom.text(w + 0.8, bar.get_y() + bar.get_height() / 2, f"{w:.2f}%", va="center", ha="left", fontsize=8.2, fontweight="bold")
    ax_dom.set_xlim(0, 56)
    ax_dom.set_yticks(yd)
    ax_dom.set_yticklabels(doms, fontsize=8.2)
    ax_dom.set_xlabel("Kontribusi Importance pada Meta-RF Level-3 (%)")
    ax_dom.set_title("Distribusi Bobot Thinking Berdasarkan Domain Fitur (Model Terbaru)", fontsize=9.8, fontweight="bold", pad=6)
    ax_dom.grid(axis="x", linestyle="--", alpha=0.6)

    fig.suptitle("Mekanisme Training, Distilasi & Penalaran Bertingkat AI KostKu", fontsize=12.8, fontweight="bold", y=0.98)
    _save_both(fig, "ai_training_and_thinking_chart.png")


def build_kmeans_cluster_chart() -> None:
    """Generate side-by-side K-Means Unlabeled vs Labeled (Payment_Status) PCA 2D scatter + cluster risk bars."""
    import json
    from pathlib import Path
    artifacts_path = Path(__file__).resolve().parent / "datamining_artifacts.json"
    if not artifacts_path.exists():
        return
    with open(artifacts_path, "r", encoding="utf-8") as f:
        art = json.load(f)
    km = art.get("kmeans_clusters") or {}
    pts = km.get("points") or []
    clusters = km.get("clusters") or []
    if not pts or not clusters:
        return

    fig = plt.figure(figsize=(12.2, 5.2), dpi=180)
    gs = GridSpec(1, 3, width_ratios=[1.05, 1.05, 1.0], wspace=0.26, left=0.055, right=0.975, top=0.84, bottom=0.14)

    xs = np.array([p["x"] for p in pts])
    ys = np.array([p["y"] for p in pts])
    cl = np.array([p["cluster"] for p in pts])
    ps = np.array([p["payment_status"] for p in pts])
    evr = km.get("pca_explained_variance_pct", [27.3, 22.6])
    sil = km.get("silhouette_score", 0.178)

    c_colors = ["#10B981", "#2563EB", "#F59E0B", "#DC2626"]
    c_short = ["C0 Aman", "C1 Moderat", "C2 Tekanan Kas", "C3 Kritis"]

    # Panel 1: Unlabeled K-Means
    ax1 = fig.add_subplot(gs[0, 0])
    for cid in range(4):
        m = cl == cid
        ax1.scatter(xs[m], ys[m], s=22, alpha=0.78, color=c_colors[cid], label=c_short[cid], edgecolors="white", linewidths=0.3)
    for c in clusters:
        cx, cy = c["centroid_pca"]
        ax1.scatter([cx], [cy], s=110, marker="X", color="#0F172A", edgecolors="white", linewidths=0.8, zorder=5)
    ax1.set_title(f"1. Tanpa Label (K-Means Unsupervised)\nSilhouette = {sil:.4f}", fontsize=9.8, fontweight="bold")
    ax1.set_xlabel(f"PCA-1 ({evr[0]}% var)")
    ax1.set_ylabel(f"PCA-2 ({evr[1]}% var)")
    ax1.grid(True, linestyle="--", alpha=0.5)
    ax1.legend(loc="upper right", fontsize=7.2, frameon=True)

    # Panel 2: Labeled Ground-Truth (Payment_Status)
    ax2 = fig.add_subplot(gs[0, 1])
    m0 = ps == 0
    m1 = ps == 1
    ax2.scatter(xs[m0], ys[m0], s=22, alpha=0.75, color="#10B981", label="Label 0 · Lunas", edgecolors="white", linewidths=0.3)
    ax2.scatter(xs[m1], ys[m1], s=24, alpha=0.82, color="#DC2626", label="Label 1 · Nunggak", edgecolors="white", linewidths=0.3)
    ax2.set_title("2. Berlabel (Overlay Payment_Status)\nValidasi Separasi Risiko Klaster", fontsize=9.8, fontweight="bold")
    ax2.set_xlabel(f"PCA-1 ({evr[0]}% var)")
    ax2.set_ylabel(f"PCA-2 ({evr[1]}% var)")
    ax2.grid(True, linestyle="--", alpha=0.5)
    ax2.legend(loc="upper right", fontsize=7.5, frameon=True)

    # Panel 3: Default Rate per K-Means Cluster
    ax3 = fig.add_subplot(gs[0, 2])
    y_pos = np.arange(len(clusters))
    rates = [c["default_rate_pct"] for c in clusters]
    lbls = [f"C{c['cluster_id']} ({c['share_pct']:.0f}%)" for c in clusters]
    bars = ax3.barh(y_pos, rates, color=[c_colors[c["cluster_id"]] for c in clusters], height=0.55)
    for bar, r in zip(bars, rates):
        ax3.text(r + 1.5, bar.get_y() + bar.get_height() / 2, f"{r:.1f}%", va="center", ha="left", fontsize=8.2, fontweight="bold")
    ax3.set_xlim(0, 100)
    ax3.set_yticks(y_pos)
    ax3.set_yticklabels(lbls, fontsize=8.5)
    ax3.set_xlabel("Tingkat Nunggak Riil per Klaster (%)")
    ax3.set_title("3. Profil Risiko Tiap Klaster\n(Tanpa Melihat Label saat Clustering)", fontsize=9.8, fontweight="bold")
    ax3.grid(axis="x", linestyle="--", alpha=0.5)

    fig.suptitle("Visualisasi Data Understanding: K-Means Clustering (Tanpa Label vs Berlabel)", fontsize=12.2, fontweight="bold", y=0.96)
    _save_both(fig, "kmeans_clusters_chart.png")


def build_reliability_calibration_chart() -> None:
    """Generate 10-bin Reliability Diagram (ECE) + 8-Model ROC-AUC vs Precision comparison."""
    import json
    from matplotlib.gridspec import GridSpec

    base_dir = Path(__file__).resolve().parent
    art_path = base_dir / "model_artifacts.json"
    if not art_path.exists():
        art_path = base_dir / "datamining_artifacts.json"
    if not art_path.exists():
        return
    with open(art_path, "r", encoding="utf-8") as f:
        art = json.load(f)

    cal = art.get("calibration_audit") or {}
    bins = cal.get("bins") or []
    benchmarks = art.get("benchmarks") or []
    if not bins or not benchmarks:
        return

    fig = plt.figure(figsize=(12.2, 5.2), dpi=180)
    gs = GridSpec(1, 2, width_ratios=[1.0, 1.25], wspace=0.28, left=0.06, right=0.97, top=0.83, bottom=0.14)

    # Panel 1: 10-Bin Reliability Diagram
    ax1 = fig.add_subplot(gs[0, 0])
    xs = [b["mean_predicted_prob"] for b in bins]
    ys = [b["empirical_default_rate"] for b in bins]
    ax1.plot([0, 1], [0, 1], linestyle="--", color="#94A3B8", linewidth=1.2, label="Kalibrasi Sempurna (y = x)")
    ax1.plot(xs, ys, marker="o", color="#1D4ED8", linewidth=2.2, markersize=6, label="Hierarchy ML (XGBoost + RF)")
    for b in bins:
        ax1.annotate(
            f"{b['count']:,}",
            (b["mean_predicted_prob"], b["empirical_default_rate"]),
            textcoords="offset points",
            xytext=(0, 7),
            ha="center",
            fontsize=6.8,
            color="#475569",
        )
    ece = cal.get("ece", 0.0249)
    mce = cal.get("mce", 0.1039)
    brier = cal.get("brier_score", 0.0882)
    ax1.set_title(
        f"1. Reliability Diagram (10-Bin Holdout)\nECE = {ece:.4f} · MCE = {mce:.4f} · Brier = {brier:.4f}",
        fontsize=9.8,
        fontweight="bold",
    )
    ax1.set_xlabel("Mean Predicted Probability")
    ax1.set_ylabel("Empirical Default Rate")
    ax1.set_xlim(0, 1.02)
    ax1.set_ylim(0, 1.05)
    ax1.grid(True, linestyle="--", alpha=0.5)
    ax1.legend(loc="upper left", fontsize=7.8, frameon=True)

    # Panel 2: 8-Model ROC-AUC vs Precision Comparison
    ax2 = fig.add_subplot(gs[0, 1])
    names = [b["name"].replace(" (Scikit-learn)", "").replace(" (Level-1 XGB -> Meta RF)", "") for b in benchmarks]
    rocs = [b["roc_auc"] * 100.0 for b in benchmarks]
    precs = [b["precision"] * 100.0 for b in benchmarks]
    y_pos = np.arange(len(names))
    h = 0.36
    bars1 = ax2.barh(y_pos + h / 2, rocs, height=h, color="#2563EB", label="ROC-AUC (%)")
    bars2 = ax2.barh(y_pos - h / 2, precs, height=h, color="#10B981", label="Precision (%)")
    for bar, v in zip(bars1, rocs):
        ax2.text(v + 0.5, bar.get_y() + bar.get_height() / 2, f"{v:.2f}%", va="center", ha="left", fontsize=7.2)
    for bar, v in zip(bars2, precs):
        ax2.text(v + 0.5, bar.get_y() + bar.get_height() / 2, f"{v:.2f}%", va="center", ha="left", fontsize=7.2)
    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(names, fontsize=7.8)
    ax2.invert_yaxis()
    ax2.set_xlim(50, 104)
    ax2.set_xlabel("Skor Evaluasi Holdout (%)")
    ax2.set_title("2. Benchmark 8 Algoritma (ROC-AUC vs Precision)", fontsize=9.8, fontweight="bold")
    ax2.grid(axis="x", linestyle="--", alpha=0.5)
    ax2.legend(loc="lower right", fontsize=7.8, frameon=True)

    fig.suptitle("Audit Kalibrasi Probabilitas (ECE) & Perbandingan 8 Model Klasifikasi", fontsize=12.2, fontweight="bold", y=0.96)
    _save_both(fig, "reliability_calibration_chart.png")


def build_single_vs_hierarchical_chart() -> None:
    """Generate False Positives reduction & Precision vs ROC-AUC frontier (Single AI vs Hierarchical ML)."""
    import json
    from matplotlib.gridspec import GridSpec

    base_dir = Path(__file__).resolve().parent
    art_path = base_dir / "model_artifacts.json"
    if not art_path.exists():
        return
    with open(art_path, "r", encoding="utf-8") as f:
        art = json.load(f)

    bms = [b for b in (art.get("benchmarks") or []) if not b.get("is_cold_start_fallback")]
    if not bms:
        return

    fig = plt.figure(figsize=(12.4, 5.2), dpi=180)
    gs = GridSpec(1, 2, width_ratios=[1.15, 1.05], wspace=0.28, left=0.17, right=0.97, top=0.82, bottom=0.14)

    # Panel 1: False Positives (Salah Tuduh) across 7 full-feature models
    ax1 = fig.add_subplot(gs[0, 0])
    bms_sorted = sorted(bms, key=lambda x: x["fp"])
    labels = [
        b["name"]
        .replace(" (Utama · 36 Fitur DB)", "\n(Utama)")
        .replace(" (Scikit-learn)", "")
        .replace(" (Proposal Awal)", "")
        for b in bms_sorted
    ]
    fps = [b["fp"] for b in bms_sorted]
    colors = ["#10B981" if b.get("is_primary") else "#94A3B8" if b["fp"] < 10000 else "#DC2626" for b in bms_sorted]
    y_pos = np.arange(len(labels))
    bars = ax1.barh(y_pos, fps, color=colors, height=0.58)
    for bar, v in zip(bars, fps):
        ax1.text(v + 350, bar.get_y() + bar.get_height() / 2, f"{v:,}", va="center", ha="left", fontsize=7.8, fontweight="bold")
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels(labels, fontsize=7.8)
    ax1.invert_yaxis()
    ax1.set_xlim(0, max(fps) * 1.18)
    ax1.set_xlabel("Jumlah False Positive (Kasus Salah Blokir dari 200k Holdout)")
    ax1.set_title("1. Reduksi Alarm Palsu (False Positive)\nHierarchy ML -57,6% s/d -79,6% vs Single AI", fontsize=9.8, fontweight="bold")
    ax1.grid(axis="x", linestyle="--", alpha=0.5)

    # Panel 2: Precision (%) vs ROC-AUC (%) frontier
    ax2 = fig.add_subplot(gs[0, 1])
    for b in bms:
        x = b["roc_auc"] * 100.0
        y = b["precision"] * 100.0
        is_p = bool(b.get("is_primary"))
        short = (
            b["name"]
            .replace("Hierarchical XGBoost -> RF (Utama · 36 Fitur DB)", "Hierarchy ML (Utama)")
            .replace(" (Scikit-learn)", "")
            .replace(" (Proposal Awal)", "")
            .replace(" (Balanced)", "")
            .replace(" Single-Stage", " Single")
        )
        ax2.scatter(
            [x],
            [y],
            s=140 if is_p else 70,
            color="#10B981" if is_p else "#2563EB" if x > 94 else "#DC2626",
            edgecolors="#0F172A" if is_p else "white",
            linewidths=1.4 if is_p else 0.7,
            zorder=5 if is_p else 3,
        )
        dx, dy = (-2.6, -1.4) if is_p else (0.15, 0.45)
        if "LightGBM" in short:
            dx, dy = (-0.8, -1.55)
        elif "HistGradient" in short:
            dx, dy = (-1.9, 1.15)
        elif "XGBoost Single" in short:
            dx, dy = (-2.4, -1.1)
        elif "CART" in short:
            dx, dy = (0.25, -1.45)
        elif "Logistic" in short:
            dx, dy = (-0.25, 1.25)
        ax2.annotate(
            f"{short}\n({x:.2f}%, {y:.2f}%)",
            (x, y),
            xytext=(x + dx, y + dy),
            fontsize=6.8,
            fontweight="bold" if is_p else "normal",
            arrowprops={"arrowstyle": "-", "color": "#94A3B8", "lw": 0.7} if not is_p else None,
        )
    ax2.set_xlim(89.5, 96.8)
    ax2.set_ylim(75.5, 95.8)
    ax2.set_xlabel("ROC-AUC (%)")
    ax2.set_ylabel("Precision (%)")
    ax2.set_title("2. Frontier Precision vs ROC-AUC\nMengapa Tidak Pakai Single AI?", fontsize=9.8, fontweight="bold")
    ax2.grid(True, linestyle="--", alpha=0.5)

    fig.suptitle("Bukti Empiris 200k Holdout: Hierarchical ML vs Single AI (Model Tunggal)", fontsize=12.2, fontweight="bold", y=0.96)
    _save_both(fig, "single_vs_hierarchical_tradeoff_chart.png")


def build_confusion_roc_learning_chart() -> None:
    """Generate 3-panel Confusion Matrix 2x2, ROC Curve, and Log-Scale Learning Curve."""
    import json
    from matplotlib.gridspec import GridSpec

    base_dir = Path(__file__).resolve().parent
    art_path = base_dir / "model_artifacts.json"
    if not art_path.exists():
        return
    with open(art_path, "r", encoding="utf-8") as f:
        art = json.load(f)

    pm_m = (art.get("primary_model") or {}).get("metrics") or {}
    roc = art.get("roc_curve") or []
    lc = art.get("learning_curve") or []
    if not pm_m or not roc or not lc:
        return

    fig = plt.figure(figsize=(13.0, 4.7), dpi=180)
    gs = GridSpec(1, 3, width_ratios=[0.95, 1.0, 1.15], wspace=0.28, left=0.06, right=0.97, top=0.82, bottom=0.16)

    # Panel 1: Confusion Matrix 2x2
    ax1 = fig.add_subplot(gs[0, 0])
    cm = np.array([[pm_m["tn"], pm_m["fp"]], [pm_m["fn"], pm_m["tp"]]], dtype=float)
    ax1.imshow(cm, cmap="Blues", aspect="auto")
    ax1.set_xticks([0, 1])
    ax1.set_yticks([0, 1])
    ax1.set_xticklabels(["Pred: Aman (0)", "Pred: Nunggak (1)"], fontsize=7.8)
    ax1.set_yticklabels(["Aktual: Aman (0)", "Aktual: Nunggak (1)"], fontsize=7.8)
    lbls = [["TN", "FP"], ["FN", "TP"]]
    max_cm = cm.max()
    for i in range(2):
        for j in range(2):
            val = int(cm[i, j])
            txt_col = "white" if cm[i, j] > max_cm * 0.52 else "#0F172A"
            ax1.text(j, i, f"{lbls[i][j]}\n{val:,}", ha="center", va="center", color=txt_col, fontsize=9.2, fontweight="bold")
    ax1.set_title(f"1. Confusion Matrix (N=200k)\nPrecision {pm_m['precision']*100:.2f}% · Acc {pm_m['accuracy']*100:.2f}%", fontsize=9.5, fontweight="bold")

    # Panel 2: ROC Curve
    ax2 = fig.add_subplot(gs[0, 1])
    fprs = [p["fpr"] for p in roc]
    tprs = [p["tpr"] for p in roc]
    ax2.plot([0, 1], [0, 1], linestyle="--", color="#94A3B8", linewidth=1.1, label="Random (0.50)")
    ax2.plot(fprs, tprs, color="#0B2545", linewidth=2.2, label=f"Hierarchy ML (AUC={pm_m['roc_auc']:.4f})")
    ax2.fill_between(fprs, tprs, alpha=0.10, color="#2563EB")
    ax2.set_xlabel("False Positive Rate (FPR)")
    ax2.set_ylabel("True Positive Rate (TPR)")
    ax2.set_title(f"2. Kurva ROC Holdout\nROC-AUC = {pm_m['roc_auc']:.4f} · PR-AUC = {pm_m['pr_auc']:.4f}", fontsize=9.5, fontweight="bold")
    ax2.grid(True, linestyle="--", alpha=0.5)
    ax2.legend(loc="lower right", fontsize=7.5)

    # Panel 3: Learning Curve (2.4k -> 800k)
    ax3 = fig.add_subplot(gs[0, 2])
    rows = [x["train_rows"] for x in lc]
    rocs = [x["roc_auc"] * 100.0 for x in lc]
    prs = [x["pr_auc"] * 100.0 for x in lc]
    t3p = [x["tier3_precision"] * 100.0 for x in lc]
    ax3.plot(rows, rocs, marker="o", color="#2563EB", linewidth=2.0, label="ROC-AUC (%)")
    ax3.plot(rows, prs, marker="s", color="#0EA5E9", linewidth=1.8, label="PR-AUC (%)")
    ax3.plot(rows, t3p, marker="^", color="#10B981", linewidth=1.8, label="Tier-3 Precision (%)")
    ax3.set_xscale("log")
    ax3.set_ylim(91.5, 96.5)
    ax3.set_xlabel("Ukuran Data Latih (Skala Log)")
    ax3.set_ylabel("Skor Evaluasi Holdout (%)")
    ax3.set_title("3. Learning Curve (2.400 -> 800.000 Baris)\nStabilitas Konvergensi & Anti-Overfitting", fontsize=9.5, fontweight="bold")
    ax3.grid(True, which="both", linestyle="--", alpha=0.45)
    ax3.legend(loc="lower right", fontsize=7.2)

    fig.suptitle("Evaluasi Lengkap Holdout 200.000 Baris: Confusion Matrix, ROC Curve & Learning Curve", fontsize=12.0, fontweight="bold", y=0.96)
    _save_both(fig, "confusion_roc_learning_chart.png")


def build_cross_study_literature_chart() -> None:
    """Compare KostKu UAS metrics & dataset scale against verified international peer-reviewed studies."""
    from matplotlib.gridspec import GridSpec

    fig = plt.figure(figsize=(13.2, 5.2), dpi=180)
    gs = GridSpec(1, 2, width_ratios=[1.28, 1.0], wspace=0.30, left=0.26, right=0.97, top=0.82, bottom=0.15)

    # Panel 1: Published ROC-AUC (%) Cross-Study Comparison
    ax1 = fig.add_subplot(gs[0, 0])
    studies = [
        ("Berg et al. (2020) · Bureau Only (N>250k)", 68.30, "#94A3B8"),
        ("Berg et al. (2020) · Digital Footprint (Cold)", 69.60, "#64748B"),
        ("Berg et al. (2020) · Bureau + Footprint", 73.60, "#475569"),
        ("KostKu Pipeline on UCI 30k Real (Yeh 2009)", 77.81, "#0EA5E9"),
        ("Bussmann et al. (2021) · LogReg (15k SME)", 81.00, "#F59E0B"),
        ("KostKu Cold-Start Fallback (0 DB KostKu)", 82.69, "#2563EB"),
        ("Bussmann et al. (2021) · XGBoost+SHAP", 93.00, "#D97706"),
        ("KostKu Hierarchy ML (Full 42 Fitur, 200k)", 94.89, "#10B981"),
    ]
    y_pos = np.arange(len(studies))
    vals = [s[1] for s in studies]
    cols = [s[2] for s in studies]
    bars = ax1.barh(y_pos, vals, color=cols, height=0.60)
    for bar, v in zip(bars, vals):
        ax1.text(v + 0.6, bar.get_y() + bar.get_height() / 2, f"{v:.2f}%", va="center", ha="left", fontsize=7.6, fontweight="bold")
    ax1.set_yticks(y_pos)
    ax1.set_yticklabels([s[0] for s in studies], fontsize=7.5)
    ax1.invert_yaxis()
    ax1.set_xlim(55, 102)
    ax1.set_xlabel("ROC-AUC (%) pada Uji Out-of-Sample / Holdout")
    ax1.set_title("1. Perbandingan ROC-AUC Lintas-Studi\n(Riset Internasional vs Pipeline KostKu)", fontsize=9.6, fontweight="bold")
    ax1.grid(axis="x", linestyle="--", alpha=0.5)

    # Panel 2: Dataset Scale (Log Scale) with Provenance Transparency
    ax2 = fig.add_subplot(gs[0, 1])
    ds_items = [
        ("Bussmann et al.\n(2021 · SME Riil)", 15045, "#F59E0B", "15.045 (Riil SME)"),
        ("Yeh & Lien\n(2009 · UCI Riil)", 30000, "#0EA5E9", "30.000 (Riil UCI)"),
        ("Berg et al.\n(2020 · FinTech Riil)", 250000, "#64748B", ">250.000 (Riil E-Com)"),
        ("KostKu UAS\n(Anchored 1M)", 1000000, "#10B981", "1.000.000 (Anchored)"),
    ]
    x_pos = np.arange(len(ds_items))
    n_vals = [d[1] for d in ds_items]
    d_cols = [d[2] for d in ds_items]
    bars2 = ax2.bar(x_pos, n_vals, color=d_cols, width=0.52)
    ax2.set_yscale("log")
    ax2.set_ylim(5000, 3500000)
    for bar, d in zip(bars2, ds_items):
        ax2.text(bar.get_x() + bar.get_width() / 2, d[1] * 1.22, d[3], ha="center", va="bottom", fontsize=7.2, fontweight="bold")
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels([d[0] for d in ds_items], fontsize=7.6)
    ax2.set_ylabel("Jumlah Observasi (Skala Log)")
    ax2.set_title("2. Skala Dataset & Transparansi Provenance\n(Riil Lapangan vs Empirical-Anchored)", fontsize=9.6, fontweight="bold")
    ax2.grid(axis="y", which="both", linestyle="--", alpha=0.45)

    fig.suptitle("Komparasi Empiris Lintas-Studi: Posisi Riset KostKu Terhadap Literatur Internasional", fontsize=12.0, fontweight="bold", y=0.96)
    _save_both(fig, "cross_study_literature_chart.png")


def build_statistical_error_complexity_chart() -> None:
    """Generate 3-panel chart for Sub-bab 4.4 (Wilson 95% CI), 4.5 (Conformal Band 90% Error Zone), and 4.6 (Latency/Edge Complexity)."""
    fig = plt.figure(figsize=(13.5, 4.7), dpi=180)
    gs = fig.add_gridspec(1, 3, width_ratios=[1.15, 1.05, 0.9], wspace=0.28, left=0.145, right=0.975, top=0.80, bottom=0.15)

    # Panel 1: Forest Plot Precision & Wilson 95% CI (200k Holdout)
    ax1 = fig.add_subplot(gs[0, 0])
    ci_models = [
        ("Hierarchical XGB -> RF", 93.64, 93.45, 93.82, "Ref", "#10B981"),
        ("HistGradientBoosting", 87.73, 87.50, 87.96, "Z=37,51", "#2563EB"),
        ("LightGBM Single", 87.69, 87.46, 87.92, "Z=37,73", "#2563EB"),
        ("XGBoost Single", 87.42, 87.18, 87.65, "Z=39,02", "#2563EB"),
        ("Cold-Start (0 DB)", 84.53, 84.22, 84.83, "Z=50,72", "#F59E0B"),
        ("Flat Random Forest", 79.48, 79.21, 79.75, "Z=76,94", "#64748B"),
        ("Decision Tree (CART)", 77.65, 77.37, 77.93, "Z=84,30", "#DC2626"),
        ("Logistic Regression", 77.33, 77.05, 77.60, "Z=85,82", "#DC2626"),
    ]
    y1 = np.arange(len(ci_models))
    for i, (name, mid, lo, hi, ztxt, col) in enumerate(ci_models):
        ax1.errorbar(
            mid, i, xerr=[[mid - lo], [hi - mid]],
            fmt="o", color=col, ecolor=col, elinewidth=2.0, capsize=3.5, markersize=5.5,
        )
        ax1.text(hi + 0.35, i, f"{mid:.2f}% ({ztxt})", va="center", ha="left", fontsize=7.0, fontweight="bold" if i == 0 else "normal", color="#0F172A")
    ax1.axvline(93.64, color="#10B981", linestyle=":", linewidth=1.1, alpha=0.8)
    ax1.set_yticks(y1)
    ax1.set_yticklabels([m[0] for m in ci_models], fontsize=7.6)
    ax1.invert_yaxis()
    ax1.set_xlim(75.5, 100.8)
    ax1.set_xlabel("Precision (%) & Wilson 95% CI")
    ax1.set_title("1. Uji Signifikansi & 95% CI\n(Semua p < 0,0001 vs Utama)", fontsize=9.4, fontweight="bold")
    ax1.grid(axis="x", linestyle="--", alpha=0.45)

    # Panel 2: Conformal Prediction 90% Margin across Probability Deciles
    ax2 = fig.add_subplot(gs[0, 1])
    deciles = np.arange(5, 100, 10)
    full_margins = np.array([1.8, 7.4, 7.0, 4.5, 4.0, 4.5, 6.3, 10.4, 9.4, 1.8])
    cold_margins = np.round(full_margins * 1.35, 1)
    ax2.axvspan(38.0, 80.5, color="#FEF3C7", alpha=0.65, label="Zona Borderline Tier 2 (38–80,5%)")
    ax2.plot(deciles, full_margins, marker="o", color="#0F766E", linewidth=2.0, label="Full-DB Margin (±%)")
    ax2.plot(deciles, cold_margins, marker="s", color="#D97706", linewidth=1.8, linestyle="--", label="Cold-Start 1,35x (±%)")
    ax2.annotate("Puncak Ketidakpastian\n±10,4% (Full) / ±14,0% (CS)", xy=(75, 10.4), xytext=(32, 11.0),
                 arrowprops=dict(arrowstyle="->", color="#92400E", lw=1.0), fontsize=6.8, fontweight="bold", color="#92400E",
                 bbox=dict(boxstyle="round,pad=0.2", fc="#FFFBEB", ec="#D97706", lw=0.7))
    ax2.set_xlim(0, 100)
    ax2.set_ylim(0, 16.0)
    ax2.set_xlabel("Desil Probabilitas Prediksi (%)")
    ax2.set_ylabel("Margin Conformal Band 90% (±%)")
    ax2.set_title("2. Mitigasi Error Zona Borderline\n(Conformal 90% Margin per Desil)", fontsize=9.4, fontweight="bold")
    ax2.legend(loc="upper left", fontsize=6.6, frameon=True)
    ax2.grid(True, linestyle="--", alpha=0.45)

    # Panel 3: Computational Latency & Artifact Efficiency
    ax3 = fig.add_subplot(gs[0, 2])
    lat_items = [
        ("Edge Tiny-GBDT\n(Browser O(1))", 0.8, "#10B981", "< 1 ms\n(425 ops)"),
        ("API /api/predict\n(Python p50)", 371.1, "#2563EB", "371,1 ms\n(median)"),
        ("API /api/predict\n(Python p95)", 603.6, "#7C3AED", "603,6 ms\n(p95)"),
    ]
    x3 = np.arange(len(lat_items))
    bars3 = ax3.bar(x3, [l[1] for l in lat_items], color=[l[2] for l in lat_items], width=0.50)
    ax3.set_ylim(0, 730)
    for bar, l in zip(bars3, lat_items):
        ax3.text(bar.get_x() + bar.get_width() / 2, l[1] + 14, l[3], ha="center", va="bottom", fontsize=7.2, fontweight="bold")
    ax3.set_xticks(x3)
    ax3.set_xticklabels([l[0] for l in lat_items], fontsize=7.4)
    ax3.set_ylabel("Latensi Inferensi (ms)")
    ax3.set_title("3. Kompleksitas & Efisiensi\n(Artefak 63,64 KB Gzipped)", fontsize=9.4, fontweight="bold")
    ax3.grid(axis="y", linestyle="--", alpha=0.45)

    fig.suptitle("Audit Statistik (95% CI), Mitigasi Error Conformal 90% & Efisiensi Inferensi Edge vs Server", fontsize=11.8, fontweight="bold", y=0.96)
    _save_both(fig, "statistical_error_complexity_chart.png")


if __name__ == "__main__":
    build_architecture_flowchart()
    build_training_and_thinking_chart()
    build_kmeans_cluster_chart()
    build_reliability_calibration_chart()
    build_single_vs_hierarchical_chart()
    build_confusion_roc_learning_chart()
    build_cross_study_literature_chart()
    build_statistical_error_complexity_chart()
