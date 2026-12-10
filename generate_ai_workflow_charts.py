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
    fig, ax = plt.subplots(figsize=(15.5, 9.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    # Header
    ax.text(
        0.5,
        0.972,
        "FLOWCHART END-TO-END CARA KERJA AI KOSTKU (INPUT -> PREPROCESSING -> DUAL-MODE THINKING -> OUTPUT)",
        ha="center",
        va="center",
        fontsize=12.0,
        fontweight="bold",
        color="#0F172A",
    )

    # Place band badges cleanly on left/right so no cross-band arrows touch header text
    bands = [
        (0.765, 0.175, "#EFF6FF", "#93C5FD", "LAPIS 1 · INPUT MULTI-SUMBER (36 KOLOM KANONIK)", 0.025),
        (0.505, 0.220, "#F8FAFC", "#CBD5E1", "LAPIS 2 · VALIDASI, FEATURE ENGINEERING (58 FITUR) & ROUTER ANTI-LEAKAGE", 0.025),
        (0.205, 0.260, "#F0FDF4", "#86EFAC", "LAPIS 3 · MESIN THINKING DUAL-MODE (PYTHON HIRARKI vs EDGE TINY-GBDT)", 0.025),
        (0.015, 0.155, "#FFF7ED", "#FDBA74", "LAPIS 4 · OUTPUT SKOR RISIKO, EXPLAINABILITY & CLOSED-LOOP FEEDBACK", 0.025),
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
            alpha=0.65,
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

    # Lapis 1 boxes (y=0.780, h=0.125)
    _box(ax, 0.028, 0.780, 0.225, 0.122,
         "1A. Operasional DB KostKu",
         "Sewa, Deposit, DPD, Riwayat Telat,\nSmartLock 30h, Komplain, Review,\nTipe Kamar, Kantin & Kerusakan",
         "#FFFFFF", "#2563EB")
    _box(ax, 0.270, 0.780, 0.225, 0.122,
         "1B. Profil & Google Maps",
         "Pendapatan, Status Kerja, Kontrak,\nResolusi goo.gl / Pin Koordinat ->\n17 Kota Kepgub UMK 2026",
         "#FFFFFF", "#2563EB")
    _box(ax, 0.512, 0.780, 0.225, 0.122,
         "1C. Telemetri Live Eksternal",
         "Yahoo & ECB: USD/IDR, IHSG, DXY\nBapanas RI: 7 Pangan (Beras/Telur)\nOpen-Meteo: Suhu & Kelembapan RH",
         "#FFFFFF", "#0D9488")
    _box(ax, 0.754, 0.780, 0.218, 0.122,
         "1D. Regulasi & Benchmark",
         "PLN Permen ESDM 7/2024 (kWh),\nGrace Period Dunning (2 Hari),\nWorld Bank CPI & Biaya KHL",
         "#FFFFFF", "#475569")

    # Lapis 2 boxes (strictly below band title at 0.725-0.014=0.711)
    _box(ax, 0.032, 0.525, 0.295, 0.155,
         "2A. Validasi, Sanitasi & Clamping",
         "Penanganan Missing/Outlier, Non-Kost Auto-Zero\nBill/Income [0,0..3,0] · Rent/Income [0,0..2,5]\nStandarisasi Z-Score Numerik + OHE Kategorikal",
         "#FFFFFF", "#475569")
    _box(ax, 0.352, 0.525, 0.340, 0.155,
         "2B. Engineering Domain & Interaksi (58 Fitur)",
         "Late_Rent_Interact · Discretionary_Cash · Paid_Ratio\nThermal_AC_Load = kWh*(1 + 0,05*dT + 0,008*dRH)\nMacro_Stress_Idx & Food_Inflation_Pressure",
         "#FFFFFF", "#1D4ED8")
    _box(ax, 0.718, 0.532, 0.250, 0.140,
         "2C. Router Mode Otomatis",
         "Cek: Sewa > Rp 0 &\nAda Riwayat DB KostKu?\n(Hindari Zero-History Trap)",
         "#FEF9C3", "#CA8A04", title_color="#854D0E")

    # Clean straight arrows from Lapis 1 -> Lapis 2 without crossing headers
    _arrow(ax, 0.140, 0.780, 0.140, 0.684, color="#2563EB")
    _arrow(ax, 0.382, 0.780, 0.250, 0.684, color="#2563EB")
    _arrow(ax, 0.624, 0.780, 0.540, 0.684, color="#0D9488")
    _arrow(ax, 0.863, 0.780, 0.620, 0.684, color="#475569")
    _arrow(ax, 0.327, 0.602, 0.352, 0.602, color="#1D4ED8")
    _arrow(ax, 0.692, 0.602, 0.718, 0.602, color="#CA8A04")

    # Lapis 3 boxes (top <= 0.425 so well below Lapis 3 header at 0.451)
    _box(ax, 0.030, 0.330, 0.195, 0.092,
         "Level-1A: Env Expert",
         "XGBoost Makro, Pangan,\nCuaca/AC, SmartLock (w=0,25)",
         "#FFFFFF", "#0F766E")
    _box(ax, 0.030, 0.220, 0.195, 0.092,
         "Level-1B: Fin Expert",
         "XGBoost Dunning, DPD, Deposit,\nKas & Tagihan (w=0,75)",
         "#FFFFFF", "#1D4ED8")
    _box(ax, 0.260, 0.272, 0.165, 0.105,
         "Level-2 Soft-Vote\n+ 6 Fitur Meta",
         "env, fin, soft_vote,\nenv*fin, max, |env-fin|",
         "#EFF6FF", "#1E40AF")
    _box(ax, 0.455, 0.272, 0.215, 0.105,
         "Level-3 Meta-RF / Edge",
         "Python API: Meta-RF Final\nBrowser Edge: 75-Tree Tiny-GBDT\n(+3 extra_cols · 7/7 Parity)",
         "#DCFCE7", "#15803D", title_color="#14532D")

    # Cold-Start box
    _box(ax, 0.705, 0.230, 0.262, 0.180,
         "Jalur Cold-Start / Non-Kost (0 DB)",
         "Platt Monotonic XGBoost (25 Fitur):\nRasio Sewa vs UMK 2026, KHL Bapanas,\nCPI, USD/IDR & IHSG\nEdge: 30-Tree Tiny-GBDT Depth-4\nThreshold Kritis 0,38 · Warn 0,25",
         "#FFFBEB", "#D97706", title_color="#92400E")

    # Clean downward arrows from Router 2C in open center/right zone
    _arrow(ax, 0.760, 0.532, 0.565, 0.382, color="#15803D", label="YA (Full-DB 36 Fitur)", lx_off=0.0, ly_off=0.015)
    _arrow(ax, 0.855, 0.532, 0.855, 0.413, color="#D97706", label="TIDAK (0 Histori / Non-Kost)", ly_off=0.008)
    _arrow(ax, 0.225, 0.376, 0.260, 0.338, color="#0F766E")
    _arrow(ax, 0.225, 0.266, 0.260, 0.305, color="#1D4ED8")
    _arrow(ax, 0.425, 0.325, 0.455, 0.325, color="#1E40AF")

    # Lapis 4 Output boxes (top at 0.132, well below header at 0.156)
    _box(ax, 0.032, 0.028, 0.305, 0.104,
         "4A. Output Probabilitas & Explainability",
         "Skor Tunggakan P (0%–100%) + Skor Aman (1-P)\nTop Risk Drivers & Protective Drivers per Fitur\nBreakdown Level-1 Env, Level-1 Fin, & Level-3",
         "#FFFFFF", "#EA580C")
    _box(ax, 0.358, 0.028, 0.320, 0.104,
         "4B. Klasifikasi 3-Tier SLA Preskriptif",
         "Tier 1 Hijau (<18%): Aman / Relasi Terjaga\nTier 2 Kuning (18–80%): Preventif / Split-Payment\nTier 3 Merah (>=80% · Prec 90,07%): Tindak Tegas",
         "#FFFFFF", "#DC2626")
    _box(ax, 0.698, 0.028, 0.270, 0.104,
         "4C. Closed-Loop Ground-Truth Audit",
         "Simpan Prediksi ke Verification Log\nUpdate Outcome Nyata (/outcome)\nHitung Real-World Accuracy Live",
         "#FFFFFF", "#7C3AED")

    _arrow(ax, 0.520, 0.272, 0.200, 0.136, color="#15803D")
    _arrow(ax, 0.565, 0.272, 0.518, 0.136, color="#15803D")
    _arrow(ax, 0.836, 0.230, 0.560, 0.136, color="#D97706")
    _arrow(ax, 0.337, 0.080, 0.358, 0.080, color="#EA580C")
    _arrow(ax, 0.678, 0.080, 0.698, 0.080, color="#7C3AED")

    _save_both(fig, "ai_architecture_flowchart.png")


def build_training_and_thinking_chart() -> None:
    fig = plt.figure(figsize=(15.8, 7.2))
    gs = fig.add_gridspec(2, 2, width_ratios=[1.05, 1.15], height_ratios=[1.55, 0.72], wspace=0.22, hspace=0.35)

    # Panel Kiri Atas: Vertical Training & Distillation Pipeline Flowchart
    ax_tr = fig.add_subplot(gs[:, 0])
    ax_tr.set_xlim(0, 1)
    ax_tr.set_ylim(0, 1)
    ax_tr.axis("off")
    ax_tr.set_title("Pipeline Pelatihan 1 Juta Baris & Distilasi Pengetahuan", fontsize=11.0, fontweight="bold", pad=10, color="#0F172A")

    steps = [
        (0.84, "1. Penjangkaran Data Empiris Nyata", "UCI Credit (30k) + Yahoo 5Y + Open-Meteo 5Y +\nBapanas RI + Kepgub UMK 2026 + 2.251 Ledger KostKu", "#EFF6FF", "#2563EB"),
        (0.69, "2. Sintesis Cohort Terkalibrasi (1.000.000 Baris)", "Default Rate 25,52% · 8% Tail-Stress Makro (IDR 20,5k)\n6% Ekor Sewa Tinggi + Coupling KHL & Thermal T+RH", "#F0FDF4", "#16A34A"),
        (0.54, "3. Stratified Split (800k Train / 200k Holdout)", "Z-Score + OneHotEncoder dipelajari murni pada\n800k data latih (Zero Holdout/Target Leakage)", "#F8FAFC", "#475569"),
        (0.39, "4. Training OOF Anti-Leakage (3-Fold Stratified CV)", "Full-DB: XGBoost Env (0,25) + Fin (0,75) -> Meta-RF\nCold-Start: Platt Monotonic XGBoost (3-Fold OOF Logit)", "#EEF2FF", "#4F46E5"),
        (0.24, "5. Kalibrasi Threshold Operasional (F0.5 & Youden J)", "Full-DB: Crit = 0,80 (Prec 90,07%) · Warn = 0,18 (Rec 82,14%)\nCold-Start: Crit = 0,38 · Warn = 0,25", "#FFF7ED", "#EA580C"),
        (0.08, "6. Teacher -> Student Tiny-GBDT Distillation", "Distilasi log-odds ke 75 Tree Depth-5 (Full-DB) &\n30 Tree Depth-4 (Cold-Start) -> dataminingArtifacts.json", "#FAF5FF", "#7C3AED"),
    ]
    for sy, stitle, sbody, sfc, sec in steps:
        _box(ax_tr, 0.04, sy, 0.92, 0.115, stitle, sbody, sfc, sec, title_size=8.6, body_size=7.4)
    for idx in range(len(steps) - 1):
        y_top = steps[idx][0]
        y_bot = steps[idx + 1][0] + 0.115
        _arrow(ax_tr, 0.50, y_top, 0.50, y_bot, color="#334155")

    # Panel Kanan Atas: Internal "Thinking" Level-1 -> Level-2 -> Level-3 across 3 Real Scenarios
    ax_th = fig.add_subplot(gs[0, 1])
    stages = ["Level-1A\nEnv Expert", "Level-1B\nFin Expert", "Level-2\nSoft-Vote", "Level-3\nMeta-RF Final"]
    safe_vals = [16.81, 1.55, 5.37, 4.87]
    bord_vals = [62.77, 40.31, 45.93, 62.01]
    cris_vals = [91.04, 40.31, 52.99, 90.72]

    x = np.arange(len(stages))
    bw = 0.25
    b1 = ax_th.bar(x - bw, safe_vals, bw, label="1. Safe AC Tenant (Hijau)", color="#10B981")
    b2 = ax_th.bar(x, bord_vals, bw, label="2. Borderline AC + DPD 4 (Kuning)", color="#F59E0B")
    b3 = ax_th.bar(x + bw, cris_vals, bw, label="3. Macro Crisis Borderline (Merah)", color="#DC2626")

    for bar in list(b1) + list(b2) + list(b3):
        h = bar.get_height()
        ax_th.text(bar.get_x() + bar.get_width() / 2, h + 1.5, f"{h:.1f}%", ha="center", va="bottom", fontsize=7.3, fontweight="bold")

    ax_th.axhline(80, color="#991B1B", linestyle="--", linewidth=1.1, label="Threshold Merah (80%)")
    ax_th.axhline(18, color="#B45309", linestyle=":", linewidth=1.1, label="Threshold Kuning (18%)")
    ax_th.set_ylim(0, 128)
    ax_th.set_xticks(x)
    ax_th.set_xticklabels(stages, fontsize=8.8)
    ax_th.set_ylabel("Probabilitas Risiko (%)")
    ax_th.set_title('Anatomi "Thinking" Internal AI (Level-1 -> Level-2 -> Level-3 Meta-RF)', fontsize=10.5, fontweight="bold", pad=10)
    ax_th.grid(axis="y", linestyle="--", alpha=0.6)
    ax_th.legend(loc="upper left", fontsize=7.2, ncol=2, frameon=True)

    ax_th.annotate(
        "Sinergi Env (91%) + Fin (40%)\ndiamplifikasi ke 90,72%!",
        xy=(3 + bw, 92.5),
        xytext=(1.75, 76.0),
        arrowprops=dict(arrowstyle="->", color="#7F1D1D", lw=1.2),
        fontsize=7.3,
        fontweight="bold",
        color="#7F1D1D",
        bbox=dict(boxstyle="round,pad=0.22", fc="#FEF2F2", ec="#DC2626", lw=0.8),
    )

    # Panel Kanan Bawah: Bobot Keputusan Domain pada Level-3 Meta-RF
    ax_dom = fig.add_subplot(gs[1, 1])
    doms = ["Makro & Pangan\n(Langsung Level-3)", "Kamar, IoT & Fasilitas\n(Langsung Level-3)", "Kontrak & Tagihan\n(Langsung Level-3)", "Composite Meta\n(Env + Fin + Interaksi)"][:]
    vals = [4.75, 7.47, 42.78, 45.00]
    cols = ["#D97706", "#0F766E", "#1D4ED8", "#7C3AED"]
    yd = np.arange(len(doms))
    bars_d = ax_dom.barh(yd, vals, color=cols, height=0.60)
    for bar in bars_d:
        w = bar.get_width()
        ax_dom.text(w + 0.8, bar.get_y() + bar.get_height() / 2, f"{w:.2f}%", va="center", ha="left", fontsize=8.2, fontweight="bold")
    ax_dom.set_xlim(0, 54)
    ax_dom.set_yticks(yd)
    ax_dom.set_yticklabels(doms, fontsize=8.2)
    ax_dom.set_xlabel("Kontribusi Importance pada Meta-RF Level-3 (%)")
    ax_dom.set_title("Distribusi Bobot Thinking Berdasarkan Domain Fitur (Total 100%)", fontsize=9.8, fontweight="bold", pad=6)
    ax_dom.grid(axis="x", linestyle="--", alpha=0.6)

    fig.suptitle("Mekanisme Training, Distilasi & Penalaran Bertingkat AI KostKu", fontsize=12.8, fontweight="bold", y=0.98)
    _save_both(fig, "ai_training_and_thinking_chart.png")


if __name__ == "__main__":
    build_architecture_flowchart()
    build_training_and_thinking_chart()
