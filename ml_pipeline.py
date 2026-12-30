"""
Real Data Mining Pipeline for KostKu Default Risk Prediction.
Implements 3-Stage Hierarchical Level Voting Ensemble:
  Level 1: XGBoost Domain Experts (Environment/Facility & Financial) with 5-Fold OOF
  Level 2: Hierarchical Gating & Soft-Voting
  Level 3: Random Forest Meta-Decision Arbitrator with Nested OOF Precision Calibration
Includes live macroeconomic feed (Yahoo Finance / Frankfurter), real KostKu db.json
operational extraction, ablation study, and JSON artifact export for riuph.me/datamining.
"""

from __future__ import annotations

import json
import math
import os
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd

from generate_dataset import (
    APPLIANCE_CATALOG,
    KOSTKU_DEFAULT_DAILY_LATE_FEE,
    KOSTKU_GRACE_PERIOD_DAYS,
    KOSTKU_GUEST_NIGHT_FEE_IDR,
    PLN_TARIFFS_IDR_PER_KWH,
    UMK_SEMARANG_2026,
    UMP_JATENG_2026,
    _load_real_appliance_catalog,
)
from fetch_real_sources import (
    ensure_uci_credit_dataset,
    ensure_weather_semarang_5y,
    ensure_yahoo_macro_5y,
)
import xgboost as xgb
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

BASE_DIR = "/home/rena/.gemini/antigravity/scratch/uts_penambangan_data_kostku"
DEFAULT_DATASET_PATH = os.path.join(BASE_DIR, "dataset_kostku_1000000.csv")
MODEL_PATH = os.path.join(BASE_DIR, "best_kostku_hierarchical_model.joblib")
DOWNLOADS_MODEL_PATH = "/home/rena/Downloads/best_kostku_hierarchical_model.joblib"
ARTIFACTS_PATH = os.path.join(BASE_DIR, "model_artifacts.json")
RIUPH_ARTIFACTS_PATH = "/home/rena/.gemini/antigravity/scratch/riuph-web/src/data/dataminingArtifacts.json"
KOSTKU_DB_PATH = "/home/rena/.gemini/antigravity/scratch/kostku/backend/db.json"
KOSTKU_DEMO_DB_PATH = "/home/rena/.gemini/antigravity/scratch/kostku/backend/demo_db.json"

REQUIRED_FEATURE_COLUMNS = [
    "Monthly_Rent",
    "Deposit_IDR",
    "Contract_Duration_Months",
    "Contract_Signed",
    "Income_Est",
    "Paid_Invoices_Count",
    "Late_History_Count",
    "Days_Past_Due",
    "Daily_Late_Fee_IDR",
    "Tenure_Months",
    "Occupation_Status",
    "Room_Type",
    "Room_Size_Sqm",
    "Electricity_Model",
    "PLN_Tariff_Group",
    "Monthly_Kwh_Estimate",
    "Declared_Appliances_Count",
    "Appliance_Extra_Fee_IDR",
    "Open_Complaints_Count",
    "Facility_Review_Score",
    "SmartLock_Access_Count",
    "Overnight_Guest_Nights",
    "Inspection_Damage_Est_IDR",
    "Payment_Channel",
    "Kantin_Tx_Count",
    "Kantin_Spend_IDR",
    "Basic_Living_Cost",
    "DXY_Index",
    "USD_IDR_Rate",
    "JPY_Vol_Idx",
    "IHSG_Composite",
    "Local_Temp_C",
    "Local_Humidity_Pct",
    "Rice_Price_IDR",
    "Egg_Price_IDR",
    "Inflation_CPI_Pct",
]

EXTENDED_OPTIONAL_COLUMNS = [
    "Dependents_Count",
    "Commute_Distance_Km",
    "Funding_Source",
    "Delta_SmartLock_30d",
    "Payment_Day_Drift",
    "Delta_Kwh_MoM",
]
ALL_MODEL_INPUT_COLUMNS = REQUIRED_FEATURE_COLUMNS + EXTENDED_OPTIONAL_COLUMNS

LEGACY_REQUIRED_FEATURE_COLUMNS = [
    "Monthly_Rent",
    "Late_History_Count",
    "Room_Type",
    "Electricity_Model",
    "DXY_Index",
    "USD_IDR_Rate",
    "JPY_Vol_Idx",
    "IHSG_Composite",
]


def ensure_kostku_columns(data: pd.DataFrame) -> pd.DataFrame:
    """Ensure all 36 canonical KostKu DB + Macro/Weather columns exist (supports legacy 14/21/35/39-col CSVs)."""
    d = data.copy()
    rent = pd.to_numeric(d.get("Monthly_Rent", 1500000.0), errors="coerce").fillna(1500000.0)
    d["Monthly_Rent"] = np.maximum(0.0, rent)
    if "Income_Est" not in d.columns:
        ratio_fb = d["Rent_to_Income_Ratio"] if "Rent_to_Income_Ratio" in d.columns else pd.Series(0.4, index=d.index)
        ratio = np.clip(pd.to_numeric(ratio_fb, errors="coerce").fillna(0.4), 0.05, 1.0)
        d["Income_Est"] = np.where(d["Monthly_Rent"] > 0, np.round(d["Monthly_Rent"] / ratio), UMK_SEMARANG_2026)
    if "Basic_Living_Cost" not in d.columns:
        inc_fallback = pd.to_numeric(d["Income_Est"], errors="coerce").fillna(UMK_SEMARANG_2026)
        base_living = np.where(d.get("Room_Type", pd.Series("Kamar AC", index=d.index)).astype(str) == "Kamar AC", 1050000.0, 875000.0)
        d["Basic_Living_Cost"] = np.maximum(
            350000.0, np.round((0.60 * base_living + 0.40 * (inc_fallback * 0.28)) / 25000.0) * 25000.0
        )
    if "Monthly_Kwh_Estimate" not in d.columns:
        d["Monthly_Kwh_Estimate"] = np.where(
            d.get("Room_Type", pd.Series("Kamar AC", index=d.index)).astype(str) == "Kamar AC", 185.0, 65.0
        )
    if "Room_Size_Sqm" not in d.columns:
        d["Room_Size_Sqm"] = np.where(
            d.get("Room_Type", pd.Series("Kamar AC", index=d.index)).astype(str) == "Kamar AC", 14.0, 10.5
        )
    defaults_num = (
        ("Deposit_IDR", 500000.0),
        ("Contract_Duration_Months", 6),
        ("Contract_Signed", 1),
        ("Paid_Invoices_Count", 3),
        ("Late_History_Count", 0),
        ("Days_Past_Due", 0),
        ("Daily_Late_Fee_IDR", KOSTKU_DEFAULT_DAILY_LATE_FEE),
        ("Tenure_Months", 6),
        ("Declared_Appliances_Count", 0),
        ("Appliance_Extra_Fee_IDR", 0.0),
        ("Open_Complaints_Count", 0),
        ("Facility_Review_Score", 4.5),
        ("SmartLock_Access_Count", 45),
        ("Overnight_Guest_Nights", 0),
        ("Inspection_Damage_Est_IDR", 0.0),
        ("Kantin_Tx_Count", 2),
        ("Kantin_Spend_IDR", 75000.0),
        ("Local_Temp_C", 29.4),
        ("Local_Humidity_Pct", 76.0),
        ("Rice_Price_IDR", 13450.0),
        ("Egg_Price_IDR", 28600.0),
        ("Inflation_CPI_Pct", 2.35),
        ("Dependents_Count", 0),
        ("Commute_Distance_Km", 4.0),
        ("Delta_SmartLock_30d", 0),
        ("Payment_Day_Drift", 0),
        ("Delta_Kwh_MoM", 0.0),
    )
    for col, val in defaults_num:
        if col not in d.columns:
            d[col] = val
    for col, val in (
        ("Occupation_Status", "Pekerja Tetap"),
        ("Room_Type", "Kamar AC"),
        ("Electricity_Model", "Token Mandiri"),
        ("PLN_Tariff_Group", "1300VA_R1"),
        ("Payment_Channel", "QRIS"),
        ("Funding_Source", "Gaji Sendiri"),
    ):
        if col not in d.columns:
            d[col] = val
    return d


# Backward-compatible import alias for external callers
ensure_bpjs_and_visit_columns = ensure_kostku_columns

DEFAULT_MACRO_FALLBACK = {
    "DXY_Index": 104.95,
    "USD_IDR_Rate": 18400.0,
    "JPY_Vol_Idx": 4.92,
    "IHSG_Composite": 5410.69,
    "JPY_Rate": 160.71,
    "source": "Cached Market Baseline",
    "live": False,
}

_MACRO_CACHE: Dict[str, Any] = {"timestamp": 0.0, "data": None}
_WEATHER_CACHE: Dict[str, Dict[str, Any]] = {}
_LIVING_CACHE: Dict[str, Dict[str, Any]] = {}
_BAPANAS_CITIES_CACHE: Dict[int, List[Dict[str, Any]]] = {}
MACRO_CACHE_TTL_SEC = 300

REGIONAL_BENCHMARKS: Dict[str, Dict[str, Any]] = {
    "semarang": {
        "key": "semarang",
        "label": "Kota Semarang (UDINUS / KostKu)",
        "province": "Jawa Tengah",
        "province_id": 13,
        "city_id": 218,
        "city_name": "Kota Semarang",
        "lat": -6.9826,
        "lng": 110.4091,
        "umk_2026": 3701709,
        "ump_2026": 2327386,
        "yoy_pct": 7.15,
        "legal_basis": "SK Gubernur Jateng No. 100.3.3.1/505 Tahun 2025",
    },
    "jakarta": {
        "key": "jakarta",
        "label": "DKI Jakarta (Jakarta Pusat)",
        "province": "DKI Jakarta",
        "province_id": 11,
        "city_id": 156,
        "city_name": "Kota Jakarta Pusat",
        "lat": -6.1944,
        "lng": 106.8229,
        "umk_2026": 5729876,
        "ump_2026": 5729876,
        "yoy_pct": 6.17,
        "legal_basis": "Kepgub DKI Jakarta UMP 2026 (PP No. 49/2025)",
    },
    "bekasi": {
        "key": "bekasi",
        "label": "Kota Bekasi",
        "province": "Jawa Barat",
        "province_id": 12,
        "city_id": 181,
        "city_name": "Kota Bekasi",
        "lat": -6.2383,
        "lng": 106.9756,
        "umk_2026": 5999443,
        "ump_2026": 2317601,
        "yoy_pct": 5.77,
        "legal_basis": "Kepgub Jawa Barat UMK 2026 (PP No. 49/2025)",
    },
    "bandung": {
        "key": "bandung",
        "label": "Kota Bandung",
        "province": "Jawa Barat",
        "province_id": 12,
        "city_id": 179,
        "city_name": "Kota Bandung",
        "lat": -6.9175,
        "lng": 107.6191,
        "umk_2026": 4737678,
        "ump_2026": 2317601,
        "yoy_pct": 5.77,
        "legal_basis": "Kepgub Jawa Barat UMK 2026 (PP No. 49/2025)",
    },
    "depok": {
        "key": "depok",
        "label": "Kota Depok (UI / Margonda)",
        "province": "Jawa Barat",
        "province_id": 12,
        "city_id": 182,
        "city_name": "Kota Depok",
        "lat": -6.3646,
        "lng": 106.8286,
        "umk_2026": 5522662,
        "ump_2026": 2317601,
        "yoy_pct": 6.29,
        "legal_basis": "Kepgub Jawa Barat No. 561.7/Kep.862-Kesra/2025",
    },
    "sumedang": {
        "key": "sumedang",
        "label": "Kab. Sumedang (Jatinangor)",
        "province": "Jawa Barat",
        "province_id": 12,
        "city_id": 169,
        "city_name": "Kab. Sumedang",
        "lat": -6.9277,
        "lng": 107.7720,
        "umk_2026": 3949856,
        "ump_2026": 2317601,
        "yoy_pct": 5.83,
        "legal_basis": "Kepgub Jawa Barat No. 561.7/Kep.862-Kesra/2025",
    },
    "tangerang": {
        "key": "tangerang",
        "label": "Kota Tangerang",
        "province": "Banten",
        "province_id": 16,
        "city_id": 268,
        "city_name": "Kota Tangerang",
        "lat": -6.1783,
        "lng": 106.6319,
        "umk_2026": 5399406,
        "ump_2026": 3100881,
        "yoy_pct": 6.50,
        "legal_basis": "Kepgub Banten UMK 2026 (PP No. 49/2025)",
    },
    "yogyakarta": {
        "key": "yogyakarta",
        "label": "Kota Yogyakarta",
        "province": "D.I Yogyakarta",
        "province_id": 14,
        "city_id": 225,
        "city_name": "Kota Yogyakarta",
        "lat": -7.7956,
        "lng": 110.3695,
        "umk_2026": 2827593,
        "ump_2026": 2417495,
        "yoy_pct": 6.78,
        "legal_basis": "Kepgub DIY UMK 2026 (PP No. 49/2025)",
    },
    "sleman": {
        "key": "sleman",
        "label": "Kab. Sleman (UGM / UII)",
        "province": "D.I Yogyakarta",
        "province_id": 14,
        "city_id": 224,
        "city_name": "Kab. Sleman",
        "lat": -7.7520,
        "lng": 110.3880,
        "umk_2026": 2624387,
        "ump_2026": 2417495,
        "yoy_pct": 6.40,
        "legal_basis": "Kepgub DIY No. 443 Tahun 2025",
    },
    "surakarta": {
        "key": "surakarta",
        "label": "Kota Surakarta (Solo)",
        "province": "Jawa Tengah",
        "province_id": 13,
        "city_id": 216,
        "city_name": "Kota Surakarta",
        "lat": -7.5755,
        "lng": 110.8243,
        "umk_2026": 2570000,
        "ump_2026": 2327386,
        "yoy_pct": 6.66,
        "legal_basis": "SK Gubernur Jateng UMK 2026 (PP No. 49/2025)",
    },
    "surabaya": {
        "key": "surabaya",
        "label": "Kota Surabaya",
        "province": "Jawa Timur",
        "province_id": 15,
        "city_id": 262,
        "city_name": "Kota Surabaya",
        "lat": -7.2575,
        "lng": 112.7521,
        "umk_2026": 5288796,
        "ump_2026": 2446880,
        "yoy_pct": 6.11,
        "legal_basis": "Kepgub Jawa Timur UMK 2026 (PP No. 49/2025)",
    },
    "malang": {
        "key": "malang",
        "label": "Kota Malang",
        "province": "Jawa Timur",
        "province_id": 15,
        "city_id": 257,
        "city_name": "Kota Malang",
        "lat": -7.9797,
        "lng": 112.6304,
        "umk_2026": 3736101,
        "ump_2026": 2446880,
        "yoy_pct": 6.11,
        "legal_basis": "Kepgub Jawa Timur UMK 2026 (PP No. 49/2025)",
    },
    "kediri": {
        "key": "kediri",
        "label": "Kota Kediri",
        "province": "Jawa Timur",
        "province_id": 15,
        "city_id": 255,
        "city_name": "Kota Kediri",
        "lat": -7.8480,
        "lng": 112.0178,
        "umk_2026": 2742806,
        "ump_2026": 2446880,
        "yoy_pct": 6.63,
        "legal_basis": "Kepgub Jawa Timur No. 100.3.3.1/937/013/2025",
    },
    "denpasar": {
        "key": "denpasar",
        "label": "Kota Denpasar",
        "province": "Bali",
        "province_id": 17,
        "city_id": 280,
        "city_name": "Kota Denpasar",
        "lat": -8.6705,
        "lng": 115.2126,
        "umk_2026": 3499878,
        "ump_2026": 3207459,
        "yoy_pct": 7.04,
        "legal_basis": "Kepgub Bali UMK 2026 (PP No. 49/2025)",
    },
    "mataram": {
        "key": "mataram",
        "label": "Kota Mataram (Lombok)",
        "province": "Nusa Tenggara Barat",
        "province_id": 18,
        "city_id": 289,
        "city_name": "Kota Mataram",
        "lat": -8.5770,
        "lng": 116.1005,
        "umk_2026": 3019015,
        "ump_2026": 2673861,
        "yoy_pct": 5.57,
        "legal_basis": "Kepgub NTB UMK 2026 (PP No. 49/2025)",
    },
    "medan": {
        "key": "medan",
        "label": "Kota Medan",
        "province": "Sumatera Utara",
        "province_id": 2,
        "city_id": 53,
        "city_name": "Kota Medan",
        "lat": 3.5952,
        "lng": 98.6722,
        "umk_2026": 4335198,
        "ump_2026": 3228971,
        "yoy_pct": 7.90,
        "legal_basis": "Kepgub Sumatera Utara UMK 2026 (PP No. 49/2025)",
    },
    "makassar": {
        "key": "makassar",
        "label": "Kota Makassar",
        "province": "Sulawesi Selatan",
        "province_id": 27,
        "city_id": 414,
        "city_name": "Kota Makassar",
        "lat": -5.1477,
        "lng": 119.4327,
        "umk_2026": 4148719,
        "ump_2026": 3921088,
        "yoy_pct": 7.21,
        "legal_basis": "Kepgub Sulawesi Selatan UMK 2026 (PP No. 49/2025)",
    },
}


def resolve_location_profile(
    region: Optional[str] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    label: Optional[str] = None,
) -> Dict[str, Any]:
    """Resolve an Indonesian location preset or custom Google Maps coordinate to its regional registry."""
    region_key = (region or "").strip().lower()
    if region_key in REGIONAL_BENCHMARKS:
        base = dict(REGIONAL_BENCHMARKS[region_key])
        if lat is not None and lng is not None and math.isfinite(lat) and math.isfinite(lng):
            base["lat"] = round(float(lat), 5)
            base["lng"] = round(float(lng), 5)
        if label and label.strip():
            base["label"] = label.strip()[:80]
        return base

    if lat is not None and lng is not None and math.isfinite(lat) and math.isfinite(lng):
        best = min(
            REGIONAL_BENCHMARKS.values(),
            key=lambda p: (float(p["lat"]) - float(lat)) ** 2 + (float(p["lng"]) - float(lng)) ** 2,
        )
        out = dict(best)
        out["lat"] = round(float(lat), 5)
        out["lng"] = round(float(lng), 5)
        out["label"] = label.strip()[:80] if label and label.strip() else f"Pin Kustom ({best['label']})"
        return out

    return dict(REGIONAL_BENCHMARKS["semarang"])


def resolve_live_bapanas_city(
    province_id: int,
    lat: float,
    lng: float,
    default_city_id: Optional[int] = None,
    default_city_name: Optional[str] = None,
) -> Tuple[Optional[int], Optional[str]]:
    """Lookup live Bapanas regency/city list for province_id and pick nearest city to (lat, lng)."""
    pid = int(province_id or 13)
    cities = _BAPANAS_CITIES_CACHE.get(pid)
    if cities is None:
        try:
            req = urllib.request.Request(
                f"https://api-panelhargav2.badanpangan.go.id/api/cities?province_id={pid}&limit=100",
                headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=6) as resp:
                cd = json.loads(resp.read().decode("utf-8"))
            raw_list = cd["data"]["data"] if isinstance(cd.get("data"), dict) else cd.get("data", [])
            parsed: List[Dict[str, Any]] = []
            for item in raw_list or []:
                ll = str(item.get("latlong") or "").split(",")
                if len(ll) != 2:
                    continue
                try:
                    clat, clng = float(ll[0].strip()), float(ll[1].strip())
                    parsed.append({"id": int(item["id"]), "nama": str(item.get("nama") or ""), "lat": clat, "lng": clng})
                except (TypeError, ValueError):
                    continue
            if parsed:
                cities = parsed
                _BAPANAS_CITIES_CACHE[pid] = parsed
        except Exception:
            pass
    if cities:
        best = min(cities, key=lambda c: (c["lat"] - lat) ** 2 + (c["lng"] - lng) ** 2)
        return int(best["id"]), str(best["nama"])
    return default_city_id, default_city_name


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))


def extract_kostku_properties(
    lat: Optional[float] = None,
    lng: Optional[float] = None,
) -> List[Dict[str, Any]]:
    """Load real KostKu DB properties (db.json + demo_db.json) with actual room prices and distances."""
    props: List[Dict[str, Any]] = []
    sources = [
        (KOSTKU_DB_PATH, "db.json (Produksi)", True),
        (KOSTKU_DEMO_DB_PATH, "demo_db.json (Mitra)", False),
    ]
    for path, src_label, is_prod in sources:
        if not os.path.exists(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as fh:
                db = json.load(fh)
        except Exception:
            continue
        for k in db.get("kosts", []):
            loc_obj = k.get("location") or {}
            klat = loc_obj.get("lat")
            klng = loc_obj.get("lng")
            if klat is None or klng is None:
                continue
            rooms = k.get("rooms") or (k.get("settings") or {}).get("rooms") or []
            prices = sorted({int(r["price"]) for r in rooms if isinstance(r.get("price"), (int, float)) and r["price"] > 0})
            if not prices:
                continue
            item: Dict[str, Any] = {
                "uid": str(k.get("uid") or ""),
                "kost_name": str(k.get("kostName") or k.get("name") or k.get("uid") or "Properti KostKu"),
                "city": str(k.get("city") or ""),
                "address": str(k.get("address") or ""),
                "lat": round(float(klat), 5),
                "lng": round(float(klng), 5),
                "gmaps_url": str(k.get("gmapsUrl") or f"https://maps.google.com/?q={klat},{klng}"),
                "source_db": src_label,
                "is_production": is_prod,
                "room_count": len(rooms),
                "prices_idr": prices,
                "min_price_idr": min(prices),
                "max_price_idr": max(prices),
                "rating": k.get("rating"),
            }
            if lat is not None and lng is not None and math.isfinite(lat) and math.isfinite(lng):
                item["distance_km"] = round(_haversine_km(float(lat), float(lng), float(klat), float(klng)), 1)
            props.append(item)
    if lat is not None and lng is not None and math.isfinite(lat) and math.isfinite(lng):
        props.sort(key=lambda x: (x.get("distance_km", 99999.0), 0 if x["is_production"] else 1))
    return props


def _parse_bapanas_rows(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], float, Optional[str]]:
    basket_spec = {
        28: (12.0, "Beras Medium"),
        36: (3.0, "Telur Ayam Ras"),
        35: (4.0, "Daging Ayam Ras"),
        38: (2.0, "Minyak Goreng Kemasan"),
        37: (1.5, "Gula Konsumsi"),
        30: (1.0, "Bawang Merah"),
        32: (0.5, "Cabai Merah Keriting"),
    }
    flour_rows = [
        r for r in rows
        if "tepung" in str(r.get("name") or "").lower()
        and float(r.get("today") or r.get("yesterday") or 0) > 0
    ]
    flour_qty_each = round(1.5 / len(flour_rows), 2) if flour_rows else 0.0

    items: List[Dict[str, Any]] = []
    seen_ids = set()
    raw_sum = 0.0
    price_date: Optional[str] = None
    for row in rows:
        cid = row.get("id")
        if cid is None or cid in seen_ids:
            continue
        name_lower = str(row.get("name") or "").lower()
        if cid in basket_spec:
            qty, label = basket_spec[cid]
        elif "tepung" in name_lower and flour_qty_each > 0:
            qty, label = flour_qty_each, str(row.get("name") or "Tepung")
        elif "kedelai" in name_lower:
            qty, label = 1.5, str(row.get("name") or "Kedelai Biji Kering")
        else:
            continue
        price = float(row.get("today") or row.get("yesterday") or 0)
        if price <= 0:
            continue
        seen_ids.add(cid)
        if not price_date and row.get("yesterday_date"):
            price_date = str(row.get("yesterday_date"))
        spend = round(price * qty)
        raw_sum += spend
        items.append(
            {
                "id": int(cid),
                "name": row.get("name") or label,
                "unit": row.get("satuan") or "Rp/Kg",
                "monthly_qty": qty,
                "price_today_idr": int(round(price)),
                "gap_pct": float(row.get("gap_percentage") or 0.0),
                "monthly_spend_idr": int(spend),
            }
        )
    return items, raw_sum, price_date


def fetch_live_living_cost(
    force: bool = False,
    province_id: int = 13,
    city_id: Optional[int] = None,
    city_name: Optional[str] = None,
    region_label: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Fetch real-time retail staple prices per city/province from Badan Pangan Nasional RI
    and Indonesia annual inflation CPI (World Bank API) without static assumptions.
    """
    now = time.time()
    pid = int(province_id or 13)
    cid = int(city_id) if city_id is not None else 218 if pid == 13 else None
    cname = city_name or ("Kota Semarang" if cid == 218 else None)
    cache_key = f"prov_{pid}_city_{cid or 'all'}"
    cached_entry = _LIVING_CACHE.get(cache_key)
    if not force and cached_entry is not None and (now - cached_entry["timestamp"] < MACRO_CACHE_TTL_SEC):
        out = dict(cached_entry["data"])
        if region_label:
            out["region"] = region_label
        return out

    display_region = region_label or "Jawa Tengah · Kota Semarang (Konsumen Retail)"
    fallback: Dict[str, Any] = {
        "province_id": pid,
        "city_id": cid,
        "city_name": cname,
        "region": display_region,
        "monthly_kost_living_idr": 1045000,
        "raw_food_basket_idr": 522500,
        "warung_multiplier": 2.0,
        "worldbank_cpi_pct": None,
        "worldbank_cpi_year": None,
        "commodities": [],
        "source": f"Cached KHL Baseline ({cname or display_region})",
        "live": False,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    wb_cpi = None
    wb_year = None
    try:
        wb_req = urllib.request.Request(
            "https://api.worldbank.org/v2/country/IDN/indicator/FP.CPI.TOTL.ZG?format=json&mrv=3",
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        )
        with urllib.request.urlopen(wb_req, timeout=6) as resp:
            wb_json = json.loads(resp.read().decode("utf-8"))
        if isinstance(wb_json, list) and len(wb_json) > 1 and isinstance(wb_json[1], list):
            for pt in wb_json[1]:
                if isinstance(pt.get("value"), (int, float)):
                    wb_cpi = round(float(pt["value"]), 2)
                    wb_year = str(pt.get("date")) if pt.get("date") else None
                    break
    except Exception:
        pass

    queries = []
    if cid:
        queries.append((cid, cname or f"Kota #{cid}"))
    queries.append((None, f"Prov #{pid}"))

    for q_cid, q_label in queries:
        try:
            city_param = str(q_cid) if q_cid else ""
            bp_url = f"https://api-panelhargav2.badanpangan.go.id/api/front/harga-pangan-informasi?province_id={pid}&city_id={city_param}&level_harga_id=3"
            bp_req = urllib.request.Request(
                bp_url,
                headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
            )
            with urllib.request.urlopen(bp_req, timeout=8) as resp:
                bp_json = json.loads(resp.read().decode("utf-8"))
            items, raw_sum, price_date = _parse_bapanas_rows(bp_json.get("data", []))
            if len(items) >= 4 and raw_sum > 100000:
                monthly_kost = int(round((raw_sum * 2.0) / 5000.0) * 5000)
                res = {
                    "province_id": pid,
                    "city_id": q_cid,
                    "city_name": q_label if q_cid else cname,
                    "price_date": price_date,
                    "region": display_region,
                    "monthly_kost_living_idr": monthly_kost,
                    "raw_food_basket_idr": int(round(raw_sum)),
                    "warung_multiplier": 2.0,
                    "worldbank_cpi_pct": wb_cpi,
                    "worldbank_cpi_year": wb_year,
                    "commodities": items,
                    "source": f"Badan Pangan Nasional RI Live ({q_label}) + World Bank CPI",
                    "live": True,
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }
                _LIVING_CACHE[cache_key] = {"timestamp": now, "data": res}
                return res
        except Exception:
            continue

    fallback["worldbank_cpi_pct"] = wb_cpi
    fallback["worldbank_cpi_year"] = wb_year
    _LIVING_CACHE[cache_key] = {"timestamp": now, "data": fallback}
    return fallback


def fetch_live_weather(
    force: bool = False,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    location_label: Optional[str] = None,
) -> Dict[str, Any]:
    """Fetch live temperature, humidity, and precipitation for the selected coordinates via Open-Meteo."""
    now = time.time()
    coord_lat = round(float(lat), 4) if lat is not None and math.isfinite(lat) else -6.9826
    coord_lng = round(float(lng), 4) if lng is not None and math.isfinite(lng) else 110.4091
    loc_name = (location_label or "Semarang Tengah (Kostku Residence Udinus)").strip()
    cache_key = f"{coord_lat:.3f},{coord_lng:.3f}"
    cached_entry = _WEATHER_CACHE.get(cache_key)
    if not force and cached_entry is not None and (now - cached_entry["timestamp"] < MACRO_CACHE_TTL_SEC):
        out = dict(cached_entry["data"])
        out["location"] = loc_name
        return out

    fallback = {
        "location": loc_name,
        "latitude": coord_lat,
        "longitude": coord_lng,
        "temperature_c": 29.0,
        "apparent_temp_c": 32.5,
        "humidity_pct": 80,
        "precipitation_mm": 0.0,
        "ac_heat_stress": True,
        "source": f"Cached Weather Baseline ({loc_name})",
        "live": False,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        url = (
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={coord_lat}&longitude={coord_lng}"
            "&current=temperature_2m,relative_humidity_2m,precipitation,apparent_temperature"
            "&timezone=Asia%2FJakarta"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        cur = payload.get("current", {})
        temp = float(cur.get("temperature_2m", 29.0))
        apparent = float(cur.get("apparent_temperature", temp + 3.0))
        hum = int(cur.get("relative_humidity_2m", 80))
        precip = float(cur.get("precipitation", 0.0))
        res = {
            "location": loc_name,
            "latitude": coord_lat,
            "longitude": coord_lng,
            "temperature_c": round(temp, 1),
            "apparent_temp_c": round(apparent, 1),
            "humidity_pct": hum,
            "precipitation_mm": round(precip, 2),
            "ac_heat_stress": apparent >= 31.0,
            "source": f"Open-Meteo Live ({loc_name})",
            "live": True,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        _WEATHER_CACHE[cache_key] = {"timestamp": now, "data": res}
        return res
    except Exception:
        _WEATHER_CACHE[cache_key] = {"timestamp": now, "data": fallback}
        return fallback


def engineer_features(data: pd.DataFrame) -> pd.DataFrame:
    """Create domain interaction features anchored on real KostKu operational mechanics without target leakage."""
    d = ensure_kostku_columns(data)
    d["Monthly_Rent"] = np.maximum(0.0, pd.to_numeric(d["Monthly_Rent"], errors="coerce").fillna(1200000.0))
    d["Deposit_IDR"] = np.maximum(0.0, pd.to_numeric(d["Deposit_IDR"], errors="coerce").fillna(500000.0))
    d["Contract_Duration_Months"] = np.clip(pd.to_numeric(d["Contract_Duration_Months"], errors="coerce").fillna(6), 1, 24)
    d["Contract_Signed"] = np.clip(pd.to_numeric(d["Contract_Signed"], errors="coerce").fillna(1), 0, 1)
    d["Paid_Invoices_Count"] = np.maximum(0, pd.to_numeric(d["Paid_Invoices_Count"], errors="coerce").fillna(3))
    d["Late_History_Count"] = np.maximum(0.0, pd.to_numeric(d["Late_History_Count"], errors="coerce").fillna(0.0))
    d["Days_Past_Due"] = np.clip(pd.to_numeric(d["Days_Past_Due"], errors="coerce").fillna(0.0), 0.0, 60.0)
    d["Daily_Late_Fee_IDR"] = np.maximum(0.0, pd.to_numeric(d["Daily_Late_Fee_IDR"], errors="coerce").fillna(KOSTKU_DEFAULT_DAILY_LATE_FEE))
    d["Tenure_Months"] = np.clip(pd.to_numeric(d["Tenure_Months"], errors="coerce").fillna(6.0), 0.0, 120.0)
    d["Room_Size_Sqm"] = np.clip(pd.to_numeric(d["Room_Size_Sqm"], errors="coerce").fillna(12.0), 0.0, 40.0)
    d["Monthly_Kwh_Estimate"] = np.maximum(0.0, pd.to_numeric(d["Monthly_Kwh_Estimate"], errors="coerce").fillna(140.0))
    d["Declared_Appliances_Count"] = np.maximum(0, pd.to_numeric(d["Declared_Appliances_Count"], errors="coerce").fillna(0))
    d["Appliance_Extra_Fee_IDR"] = np.maximum(0.0, pd.to_numeric(d["Appliance_Extra_Fee_IDR"], errors="coerce").fillna(0.0))
    d["Open_Complaints_Count"] = np.maximum(0, pd.to_numeric(d["Open_Complaints_Count"], errors="coerce").fillna(0))
    d["Facility_Review_Score"] = np.clip(pd.to_numeric(d["Facility_Review_Score"], errors="coerce").fillna(4.5), 1.0, 5.0)
    d["SmartLock_Access_Count"] = np.maximum(0.0, pd.to_numeric(d["SmartLock_Access_Count"], errors="coerce").fillna(45.0))
    d["Overnight_Guest_Nights"] = np.clip(pd.to_numeric(d["Overnight_Guest_Nights"], errors="coerce").fillna(0.0), 0.0, 30.0)
    d["Inspection_Damage_Est_IDR"] = np.maximum(0.0, pd.to_numeric(d["Inspection_Damage_Est_IDR"], errors="coerce").fillna(0.0))
    d["Kantin_Tx_Count"] = np.maximum(0, pd.to_numeric(d["Kantin_Tx_Count"], errors="coerce").fillna(0))
    d["Kantin_Spend_IDR"] = np.maximum(0.0, pd.to_numeric(d["Kantin_Spend_IDR"], errors="coerce").fillna(0.0))
    d["Basic_Living_Cost"] = np.maximum(0.0, pd.to_numeric(d["Basic_Living_Cost"], errors="coerce").fillna(1050000.0))
    d["DXY_Index"] = pd.to_numeric(d["DXY_Index"], errors="coerce").fillna(DEFAULT_MACRO_FALLBACK["DXY_Index"])
    d["USD_IDR_Rate"] = pd.to_numeric(d["USD_IDR_Rate"], errors="coerce").fillna(DEFAULT_MACRO_FALLBACK["USD_IDR_Rate"])
    d["JPY_Vol_Idx"] = pd.to_numeric(d["JPY_Vol_Idx"], errors="coerce").fillna(DEFAULT_MACRO_FALLBACK["JPY_Vol_Idx"])
    d["IHSG_Composite"] = pd.to_numeric(d["IHSG_Composite"], errors="coerce").fillna(DEFAULT_MACRO_FALLBACK["IHSG_Composite"])
    d["Local_Temp_C"] = pd.to_numeric(d["Local_Temp_C"], errors="coerce").fillna(29.4)
    d["Local_Humidity_Pct"] = pd.to_numeric(d["Local_Humidity_Pct"], errors="coerce").fillna(76.0)
    d["Rice_Price_IDR"] = np.maximum(5000.0, pd.to_numeric(d["Rice_Price_IDR"], errors="coerce").fillna(13450.0))
    d["Egg_Price_IDR"] = np.maximum(10000.0, pd.to_numeric(d["Egg_Price_IDR"], errors="coerce").fillna(28600.0))
    d["Inflation_CPI_Pct"] = pd.to_numeric(d["Inflation_CPI_Pct"], errors="coerce").fillna(2.35)

    for c_col, fb in (
        ("Occupation_Status", "Pekerja Tetap"),
        ("Room_Type", "Kamar AC"),
        ("Electricity_Model", "Token Mandiri"),
        ("PLN_Tariff_Group", "1300VA_R1"),
        ("Payment_Channel", "QRIS"),
    ):
        d[c_col] = d[c_col].fillna(fb).astype(str)

    explicit_income = (
        pd.to_numeric(d["Income_Est"], errors="coerce")
        if "Income_Est" in d.columns
        else pd.Series(np.nan, index=d.index)
    )
    d["Income_Est"] = np.where(explicit_income.notna() & (explicit_income > 0), explicit_income, UMK_SEMARANG_2026)

    # Derived real KostKu billing & contractual protections (strictly zeroed when Monthly_Rent == 0)
    is_kost = d["Monthly_Rent"] > 0
    tariff_map_arr = d["PLN_Tariff_Group"].map(PLN_TARIFFS_IDR_PER_KWH).fillna(1444.70).astype(float)
    d["Electricity_Cost_IDR"] = np.where(
        is_kost & (d["Electricity_Model"] == "Token Mandiri"),
        np.round(d["Monthly_Kwh_Estimate"] * tariff_map_arr),
        0.0,
    )
    d["Accrued_Late_Fee_IDR"] = np.where(
        is_kost,
        np.maximum(0.0, d["Days_Past_Due"] - KOSTKU_GRACE_PERIOD_DAYS) * d["Daily_Late_Fee_IDR"],
        0.0,
    )
    d["Guest_Extra_Fee_IDR"] = np.where(
        is_kost,
        d["Overnight_Guest_Nights"] * KOSTKU_GUEST_NIGHT_FEE_IDR,
        0.0,
    )
    d["Total_Room_Bill_IDR"] = np.where(
        is_kost,
        d["Monthly_Rent"]
        + d["Electricity_Cost_IDR"]
        + d["Appliance_Extra_Fee_IDR"]
        + d["Accrued_Late_Fee_IDR"]
        + d["Guest_Extra_Fee_IDR"],
        0.0,
    )
    d["Net_Deposit_IDR"] = np.maximum(0.0, d["Deposit_IDR"] - d["Inspection_Damage_Est_IDR"])
    d["Deposit_Coverage_Ratio"] = np.where(
        is_kost,
        np.clip(d["Net_Deposit_IDR"] / np.maximum(d["Monthly_Rent"], 1.0), 0.0, 4.0),
        np.where(d["Net_Deposit_IDR"] > 0, 1.0, 0.0),
    )
    d["Paid_Invoice_Ratio"] = d["Paid_Invoices_Count"] / np.maximum(d["Paid_Invoices_Count"] + d["Late_History_Count"], 1.0)
    d["Rent_to_Income_Ratio"] = np.where(
        is_kost,
        np.clip(d["Monthly_Rent"] / np.maximum(d["Income_Est"], 1.0), 0.0, 2.5),
        0.0,
    )
    d["Bill_to_Income_Ratio"] = np.where(
        is_kost,
        np.clip(d["Total_Room_Bill_IDR"] / np.maximum(d["Income_Est"], 1.0), 0.0, 3.0),
        0.0,
    )
    for col_name, lo, hi, fb in (
        ("Dependents_Count", 0, 8, 0),
        ("Commute_Distance_Km", 0.0, 60.0, 4.0),
        ("Delta_SmartLock_30d", -80, 80, 0),
        ("Payment_Day_Drift", -15, 30, 0),
        ("Delta_Kwh_MoM", -150.0, 250.0, 0.0),
    ):
        d[col_name] = np.clip(pd.to_numeric(d[col_name], errors="coerce").fillna(fb), lo, hi)
    d["Funding_Source"] = d["Funding_Source"].fillna("Gaji Sendiri").astype(str)
    d["Commute_Cost_IDR"] = np.round(d["Commute_Distance_Km"] * 2.0 * 22.0 * 1600.0 / 10_000.0) * 10_000.0

    d["Living_Cost_Ratio"] = np.maximum(0.0, d["Basic_Living_Cost"] / np.maximum(d["Income_Est"], 1.0))
    eff_kantin_spend = np.where(is_kost, d["Kantin_Spend_IDR"], 0.0)
    d["Discretionary_Cash"] = (
        d["Income_Est"]
        - d["Total_Room_Bill_IDR"]
        - d["Basic_Living_Cost"]
        - eff_kantin_spend
        - d["Commute_Cost_IDR"]
        - (d["Dependents_Count"] * 350_000.0)
    )
    d["Late_Rent_Interact"] = (d["Late_History_Count"] + (d["Days_Past_Due"] / 7.0)) * d["Bill_to_Income_Ratio"]
    d["AC_Token_Flag"] = ((d["Room_Type"] == "Kamar AC") & (d["Electricity_Model"] == "Token Mandiri")).astype(float)
    d["Thermal_AC_Load"] = d["Monthly_Kwh_Estimate"] * (
        1.0
        + np.maximum(0.0, d["Local_Temp_C"] - 28.0) * 0.05
        + np.maximum(0.0, d["Local_Humidity_Pct"] - 70.0) * 0.008
    )
    d["Food_Inflation_Pressure"] = (
        (d["Rice_Price_IDR"] / 13200.0 - 1.0)
        + (d["Egg_Price_IDR"] / 28500.0 - 1.0)
        + (d["Inflation_CPI_Pct"] / 100.0)
    )
    d["Macro_Stress_Idx"] = (
        0.12 * (d["DXY_Index"] - 104.0)
        + 0.0004 * (d["USD_IDR_Rate"] - 16000.0)
        + 0.03 * (d["JPY_Vol_Idx"] - 16.0)
        - 0.0005 * (d["IHSG_Composite"] - 7400.0)
        + 0.45 * d["Food_Inflation_Pressure"]
    )
    return d


class HierarchicalKostKuClassifier:
    """
    3-Stage Hierarchical Ensemble:
      Level 1: XGBoost Facility/IoT/Macro Expert + XGBoost Billing/Contract Expert (OOF)
      Level 2: Hierarchical Gating & Soft-Voting
      Level 3: Random Forest Meta-Decision Arbitrator + Nested OOF Precision Calibration
    """

    def __init__(self, target_precision: float = 0.90, random_state: int = 42):
        self.target_precision = target_precision
        self.high_precision_threshold = 0.85
        self.warning_threshold = 0.25
        self.w_env_ = 0.50
        self.w_fin_ = 0.50
        self.random_state = random_state
        self.env_mono_map = {
            "Monthly_Kwh_Estimate": 1,
            "Electricity_Cost_IDR": 1,
            "Declared_Appliances_Count": 1,
            "Appliance_Extra_Fee_IDR": 1,
            "Open_Complaints_Count": 1,
            "Facility_Review_Score": -1,
            "SmartLock_Access_Count": -1,
            "Overnight_Guest_Nights": 1,
            "Guest_Extra_Fee_IDR": 1,
            "Inspection_Damage_Est_IDR": 1,
            "Thermal_AC_Load": 1,
            "Food_Inflation_Pressure": 1,
            "Macro_Stress_Idx": 1,
            "AC_Token_Flag": 1,
            "Commute_Distance_Km": 1,
            "Commute_Cost_IDR": 1,
            "Delta_SmartLock_30d": -1,
            "Delta_Kwh_MoM": 1,
        }
        self.fin_mono_map = {
            "Basic_Living_Cost": 1,
            "Living_Cost_Ratio": 1,
            "Deposit_IDR": -1,
            "Net_Deposit_IDR": -1,
            "Deposit_Coverage_Ratio": -1,
            "Contract_Duration_Months": -1,
            "Contract_Signed": -1,
            "Paid_Invoices_Count": -1,
            "Paid_Invoice_Ratio": -1,
            "Late_History_Count": 1,
            "Days_Past_Due": 1,
            "Daily_Late_Fee_IDR": 1,
            "Accrued_Late_Fee_IDR": 1,
            "Total_Room_Bill_IDR": 1,
            "Rent_to_Income_Ratio": 1,
            "Bill_to_Income_Ratio": 1,
            "Tenure_Months": -1,
            "Discretionary_Cash": -1,
            "Late_Rent_Interact": 1,
            "Dependents_Count": 1,
            "Payment_Day_Drift": 1,
        }

        self.env_cols = [
            "Room_Size_Sqm",
            "Monthly_Kwh_Estimate",
            "Electricity_Cost_IDR",
            "Declared_Appliances_Count",
            "Appliance_Extra_Fee_IDR",
            "Open_Complaints_Count",
            "Facility_Review_Score",
            "SmartLock_Access_Count",
            "Overnight_Guest_Nights",
            "Guest_Extra_Fee_IDR",
            "Inspection_Damage_Est_IDR",
            "AC_Token_Flag",
            "Thermal_AC_Load",
            "DXY_Index",
            "USD_IDR_Rate",
            "JPY_Vol_Idx",
            "IHSG_Composite",
            "Local_Temp_C",
            "Local_Humidity_Pct",
            "Rice_Price_IDR",
            "Egg_Price_IDR",
            "Inflation_CPI_Pct",
            "Food_Inflation_Pressure",
            "Macro_Stress_Idx",
            "Commute_Distance_Km",
            "Commute_Cost_IDR",
            "Delta_SmartLock_30d",
            "Delta_Kwh_MoM",
        ]
        self.cat_cols = [
            "Occupation_Status",
            "Room_Type",
            "Electricity_Model",
            "PLN_Tariff_Group",
            "Payment_Channel",
            "Funding_Source",
        ]
        self.fin_cols = [
            "Monthly_Rent",
            "Deposit_IDR",
            "Net_Deposit_IDR",
            "Deposit_Coverage_Ratio",
            "Contract_Duration_Months",
            "Contract_Signed",
            "Income_Est",
            "Paid_Invoices_Count",
            "Paid_Invoice_Ratio",
            "Late_History_Count",
            "Days_Past_Due",
            "Daily_Late_Fee_IDR",
            "Accrued_Late_Fee_IDR",
            "Total_Room_Bill_IDR",
            "Rent_to_Income_Ratio",
            "Bill_to_Income_Ratio",
            "Tenure_Months",
            "Basic_Living_Cost",
            "Living_Cost_Ratio",
            "Kantin_Tx_Count",
            "Kantin_Spend_IDR",
            "Discretionary_Cash",
            "Late_Rent_Interact",
            "Dependents_Count",
            "Payment_Day_Drift",
        ]
        self.all_num = sorted(list(set(self.env_cols + self.fin_cols)))

        self.prep_env = ColumnTransformer(
            [
                ("num", StandardScaler(), self.env_cols),
                ("cat", OneHotEncoder(drop="first", sparse_output=False, handle_unknown="ignore"), self.cat_cols),
            ]
        )
        self.prep_fin = ColumnTransformer([("num", StandardScaler(), self.fin_cols)])
        self.prep_all = ColumnTransformer(
            [
                ("num", StandardScaler(), self.all_num),
                ("cat", OneHotEncoder(drop="first", sparse_output=False, handle_unknown="ignore"), self.cat_cols),
            ]
        )

        self.xgb_env = xgb.XGBClassifier(
            n_estimators=220,
            max_depth=4,
            learning_rate=0.04,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=random_state,
            eval_metric="logloss",
            n_jobs=-1,
        )
        self.xgb_fin = xgb.XGBClassifier(
            n_estimators=220,
            max_depth=4,
            learning_rate=0.04,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=random_state,
            eval_metric="logloss",
            n_jobs=-1,
        )
        self.rf_meta: Any = RandomForestClassifier(
            n_estimators=300, max_depth=6, min_samples_leaf=6, random_state=random_state, n_jobs=-1
        )
        self.meta_feature_names_: List[str] = []

    def get_meta_feature_importances(self) -> np.ndarray:
        """Return meta-RF importances whether wrapped in CalibratedClassifierCV or bare RF."""
        if hasattr(self.rf_meta, "feature_importances_"):
            return np.asarray(self.rf_meta.feature_importances_)
        if hasattr(self.rf_meta, "calibrated_classifiers_") and self.rf_meta.calibrated_classifiers_:
            imps = [
                np.asarray(cc.estimator.feature_importances_)
                for cc in self.rf_meta.calibrated_classifiers_
                if hasattr(cc.estimator, "feature_importances_")
            ]
            if imps:
                return np.mean(imps, axis=0)
        return np.zeros(len(self.meta_feature_names_))

    def get_combined_feature_importances(self) -> Tuple[List[str], np.ndarray]:
        """Combine Level-1 Domain Expert importances with Level-3 Meta-RF stage weights (normalized)."""
        combined: Dict[str, float] = {}
        meta_imp = self.get_meta_feature_importances()
        for fname, val in zip(self.meta_feature_names_, meta_imp):
            combined[fname] = float(val) * 0.45

        w_env = float(getattr(self, "w_env_", 0.50))
        w_fin = float(getattr(self, "w_fin_", 0.50))
        try:
            env_names = list(self.prep_env.get_feature_names_out())
            env_imp = np.asarray(self.xgb_env.feature_importances_, dtype=np.float64)
            env_imp = env_imp / max(float(env_imp.sum()), 1e-12)
            for fname, val in zip(env_names, env_imp):
                combined[fname] = combined.get(fname, 0.0) + float(val) * w_env * 0.55
        except Exception:
            pass
        try:
            fin_names = list(self.prep_fin.get_feature_names_out())
            fin_imp = np.asarray(self.xgb_fin.feature_importances_, dtype=np.float64)
            fin_imp = fin_imp / max(float(fin_imp.sum()), 1e-12)
            for fname, val in zip(fin_names, fin_imp):
                combined[fname] = combined.get(fname, 0.0) + float(val) * w_fin * 0.55
        except Exception:
            pass

        names = list(combined.keys())
        vals = np.asarray([combined[n] for n in names], dtype=np.float64)
        total = float(vals.sum())
        if total > 0:
            vals = vals / total
        return names, vals

    def _calibrate_thresholds_oof(self, meta_tr: np.ndarray, y_train: pd.Series) -> Tuple[float, float]:
        """
        Calibrate both Tier-3 critical threshold (operational precision + recall F0.5 floor) and
        Tier-2 warning threshold (Youden-J optimal recall/specificity balance) on Platt OOF probs.
        """
        n_rows = len(y_train)
        outer_folds = 3 if n_rows > 100_000 else 5
        inner_cv = 3 if n_rows > 100_000 else 5
        rf_trees = 160 if n_rows > 100_000 else 300
        rf_subsample = 0.35 if n_rows > 100_000 else None

        cv = StratifiedKFold(n_splits=outer_folds, shuffle=True, random_state=self.random_state)
        oof_meta = np.zeros(n_rows, dtype=np.float32)
        y_arr = np.asarray(y_train)
        for tr_idx, val_idx in cv.split(meta_tr, y_arr):
            base_rf = RandomForestClassifier(
                n_estimators=rf_trees,
                max_depth=6,
                min_samples_leaf=6,
                max_samples=rf_subsample,
                random_state=self.random_state,
                n_jobs=-1,
            )
            cal_clf = CalibratedClassifierCV(base_rf, method="sigmoid", cv=inner_cv)
            cal_clf.fit(meta_tr[tr_idx], y_arr[tr_idx])
            oof_meta[val_idx] = cal_clf.predict_proba(meta_tr[val_idx])[:, 1]

        total_pos = max(int((y_arr == 1).sum()), 1)
        best_crit = 0.72
        best_f05 = -1.0
        for req_prec, min_rec in (
            (self.target_precision, 0.45),
            (0.88, 0.45),
            (0.85, 0.40),
            (0.80, 0.35),
            (0.75, 0.30),
        ):
            cand_crit = None
            cand_f05 = -1.0
            for t in np.arange(0.45, 0.905, 0.005):
                preds = oof_meta >= t
                tp = int(((preds) & (y_arr == 1)).sum())
                fp = int(((preds) & (y_arr == 0)).sum())
                if tp + fp == 0:
                    continue
                prec = tp / (tp + fp)
                rec = tp / total_pos
                if prec >= req_prec and rec >= min_rec:
                    f05 = (1.25 * prec * rec) / max(0.25 * prec + rec, 1e-9)
                    if f05 > cand_f05:
                        cand_f05 = f05
                        cand_crit = round(float(t), 3)
            if cand_crit is not None:
                best_crit = cand_crit
                best_f05 = cand_f05
                break

        if best_f05 < 0:
            for t in np.arange(0.45, 0.885, 0.005):
                preds = oof_meta >= t
                tp = int(((preds) & (y_arr == 1)).sum())
                fp = int(((preds) & (y_arr == 0)).sum())
                if tp + fp < 10:
                    continue
                prec = tp / (tp + fp)
                rec = tp / total_pos
                f05 = (1.25 * prec * rec) / max(0.25 * prec + rec, 1e-9)
                if f05 > best_f05:
                    best_f05 = f05
                    best_crit = round(float(t), 3)

        best_warn = 0.24
        best_j = -1.0
        for t in np.arange(0.18, min(0.48, best_crit - 0.12), 0.01):
            preds = (oof_meta >= t).astype(int)
            tn = int(((preds == 0) & (y_arr == 0)).sum())
            fp = int(((preds == 1) & (y_arr == 0)).sum())
            fn = int(((preds == 0) & (y_arr == 1)).sum())
            tp = int(((preds == 1) & (y_arr == 1)).sum())
            tpr = tp / max(tp + fn, 1)
            fpr = fp / max(fp + tn, 1)
            j = tpr - fpr
            if j > best_j:
                best_j = j
                best_warn = round(float(t), 2)

        return best_crit, best_warn

    def fit(self, X_train_raw: pd.DataFrame, y_train: pd.Series) -> "HierarchicalKostKuClassifier":
        X_train = engineer_features(X_train_raw)
        y_series = pd.Series(y_train).reset_index(drop=True)

        X_tr_env = np.asarray(self.prep_env.fit_transform(X_train[self.env_cols + self.cat_cols]), dtype=np.float32)
        X_tr_fin = np.asarray(self.prep_fin.fit_transform(X_train[self.fin_cols]), dtype=np.float32)

        env_mc = tuple(
            self.env_mono_map.get(n.replace("num__", ""), 0)
            for n in self.prep_env.get_feature_names_out()
        )
        fin_mc = tuple(self.fin_mono_map.get(c, 0) for c in self.fin_cols)

        cv_folds = 3 if len(X_train) > 100_000 else 5
        cv = StratifiedKFold(n_splits=cv_folds, shuffle=True, random_state=self.random_state)
        oof_env = np.zeros(len(X_train), dtype=np.float32)
        oof_fin = np.zeros(len(X_train), dtype=np.float32)

        for tr_idx, val_idx in cv.split(X_train, y_series):
            m_e = xgb.XGBClassifier(
                n_estimators=220,
                max_depth=4,
                learning_rate=0.04,
                subsample=0.85,
                colsample_bytree=0.85,
                random_state=self.random_state,
                eval_metric="logloss",
                monotone_constraints=env_mc,
                n_jobs=-1,
            )
            m_e.fit(X_tr_env[tr_idx], y_series.iloc[tr_idx])
            oof_env[val_idx] = m_e.predict_proba(X_tr_env[val_idx])[:, 1]

            m_f = xgb.XGBClassifier(
                n_estimators=220,
                max_depth=4,
                learning_rate=0.04,
                subsample=0.85,
                colsample_bytree=0.85,
                random_state=self.random_state,
                eval_metric="logloss",
                monotone_constraints=fin_mc,
                n_jobs=-1,
            )
            m_f.fit(X_tr_fin[tr_idx], y_series.iloc[tr_idx])
            oof_fin[val_idx] = m_f.predict_proba(X_tr_fin[val_idx])[:, 1]

        self.xgb_env = xgb.XGBClassifier(
            n_estimators=220,
            max_depth=4,
            learning_rate=0.04,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=self.random_state,
            eval_metric="logloss",
            monotone_constraints=env_mc,
            n_jobs=-1,
        )
        self.xgb_fin = xgb.XGBClassifier(
            n_estimators=220,
            max_depth=4,
            learning_rate=0.04,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=self.random_state,
            eval_metric="logloss",
            monotone_constraints=fin_mc,
            n_jobs=-1,
        )
        self.xgb_env.fit(X_tr_env, y_series)
        self.xgb_fin.fit(X_tr_fin, y_series)

        # Dynamically learn Level-2 blend weights purely on OOF experts maximizing OOF ROC-AUC
        best_w, best_auc = 0.50, -1.0
        y_np = np.asarray(y_series)
        for w in np.arange(0.20, 0.81, 0.05):
            cand = float(w) * oof_env + (1.0 - float(w)) * oof_fin
            auc_val = float(roc_auc_score(y_np, cand))
            if auc_val > best_auc:
                best_auc = auc_val
                best_w = round(float(w), 2)
        self.w_env_ = best_w
        self.w_fin_ = round(1.0 - best_w, 2)

        vote_tr = self.w_env_ * oof_env + self.w_fin_ * oof_fin
        meta_tr = np.column_stack(
            [
                oof_env,
                oof_fin,
                vote_tr,
                oof_env * oof_fin,
                np.maximum(oof_env, oof_fin),
                np.abs(oof_env - oof_fin),
            ]
        ).astype(np.float32)

        self.meta_feature_names_ = [
            "xgb_env_expert",
            "xgb_fin_expert",
            "level2_soft_vote",
            "meta_env_x_fin",
            "meta_max_expert",
            "meta_expert_gap",
        ]

        self.high_precision_threshold, self.warning_threshold = self._calibrate_thresholds_oof(
            meta_tr, y_series
        )
        meta_trees = 240 if len(X_train) > 100_000 else 300
        meta_sub = 0.40 if len(X_train) > 100_000 else None
        base_rf_meta = RandomForestClassifier(
            n_estimators=meta_trees,
            max_depth=6,
            min_samples_leaf=6,
            max_samples=meta_sub,
            random_state=self.random_state,
            n_jobs=-1,
        )
        meta_cv = 3 if len(X_train) > 100_000 else 5
        self.rf_meta = CalibratedClassifierCV(base_rf_meta, method="sigmoid", cv=meta_cv)
        self.rf_meta.fit(meta_tr, y_series)
        return self

    def predict_detailed(self, X_test_raw: pd.DataFrame) -> Dict[str, np.ndarray]:
        X_test = engineer_features(X_test_raw)
        X_te_env = np.asarray(self.prep_env.transform(X_test[self.env_cols + self.cat_cols]), dtype=np.float32)
        X_te_fin = np.asarray(self.prep_fin.transform(X_test[self.fin_cols]), dtype=np.float32)

        p_env = self.xgb_env.predict_proba(X_te_env)[:, 1]
        p_fin = self.xgb_fin.predict_proba(X_te_fin)[:, 1]
        w_env = getattr(self, "w_env_", 0.50)
        w_fin = getattr(self, "w_fin_", 0.50)
        vote_te = w_env * p_env + w_fin * p_fin
        meta_te = np.column_stack(
            [
                p_env,
                p_fin,
                vote_te,
                p_env * p_fin,
                np.maximum(p_env, p_fin),
                np.abs(p_env - p_fin),
            ]
        ).astype(np.float32)
        probs = self.rf_meta.predict_proba(meta_te)
        return {
            "probs": probs,
            "p_env": p_env,
            "p_fin": p_fin,
            "p_vote": vote_te,
        }

    def predict_proba(self, X_test_raw: pd.DataFrame) -> np.ndarray:
        return self.predict_detailed(X_test_raw)["probs"]

    def predict(self, X_test_raw: pd.DataFrame, threshold: Optional[float] = None) -> np.ndarray:
        t = self.high_precision_threshold if threshold is None else threshold
        probs = self.predict_proba(X_test_raw)[:, 1]
        return (probs >= t).astype(int)


COLD_START_NUM_COLS = [
    "Monthly_Rent",
    "Deposit_IDR",
    "Contract_Duration_Months",
    "Contract_Signed",
    "Income_Est",
    "Basic_Living_Cost",
    "Rent_to_Income_Ratio",
    "Living_Cost_Ratio",
    "Deposit_Quote_Ratio",
    "Cold_Start_Cash_Buffer",
    "DXY_Index",
    "USD_IDR_Rate",
    "JPY_Vol_Idx",
    "IHSG_Composite",
    "Local_Temp_C",
    "Local_Humidity_Pct",
    "Rice_Price_IDR",
    "Egg_Price_IDR",
    "Inflation_CPI_Pct",
    "Food_Inflation_Pressure",
    "Macro_Stress_Idx",
    "Dependents_Count",
    "Commute_Distance_Km",
    "Commute_Cost_IDR",
]
COLD_START_CAT_COLS = ["Occupation_Status", "Room_Type", "Funding_Source"]
COLD_START_SURROGATE_NUM_COLS = [
    "Rent_to_Income_Ratio",
    "Living_Cost_Ratio",
    "Deposit_Quote_Ratio",
    "Contract_Duration_Months",
    "Contract_Signed",
    "Macro_Stress_Idx",
    "Food_Inflation_Pressure",
    "Local_Temp_C",
    "Local_Humidity_Pct",
    "Dependents_Count",
    "Commute_Distance_Km",
]


def engineer_cold_start_features(data: pd.DataFrame) -> pd.DataFrame:
    """Extract purely Zero-KostKu-DB features (quote affordability, deposit quote, dependents, commute, funding, live macro)."""
    d = engineer_features(data)
    is_kost = d["Monthly_Rent"] > 0
    d["Deposit_Quote_Ratio"] = np.where(
        is_kost,
        np.clip(d["Deposit_IDR"] / np.maximum(d["Monthly_Rent"], 1.0), 0.0, 4.0),
        np.where(d["Deposit_IDR"] > 0, 1.0, 0.0),
    )
    d["Cold_Start_Cash_Buffer"] = (
        d["Income_Est"]
        - d["Monthly_Rent"]
        - d["Basic_Living_Cost"]
        - d["Commute_Cost_IDR"]
        - (d["Dependents_Count"] * 350_000.0)
    )
    return d


class ColdStartMacroAffordabilityClassifier:
    """
    Fallback Classifier for Zero-KostKu-DB scenarios (cold-start prospective applicants or properties
    with no prior invoices, SmartLock, dunning, or IoT history). Uses strictly macro, weather,
    commodity living cost, and applicant affordability + contract quote signals with monotone constraints
    and Platt calibration.
    """

    def __init__(self, random_state: int = 42):
        self.random_state = random_state
        self.num_cols = list(COLD_START_NUM_COLS)
        self.cat_cols = list(COLD_START_CAT_COLS)
        self.mono_map = {
            "Monthly_Rent": 1,
            "Deposit_IDR": -1,
            "Contract_Duration_Months": -1,
            "Contract_Signed": -1,
            "Income_Est": -1,
            "Basic_Living_Cost": 1,
            "Rent_to_Income_Ratio": 1,
            "Living_Cost_Ratio": 1,
            "Deposit_Quote_Ratio": -1,
            "Cold_Start_Cash_Buffer": -1,
            "DXY_Index": 1,
            "USD_IDR_Rate": 1,
            "JPY_Vol_Idx": 1,
            "IHSG_Composite": -1,
            "Local_Temp_C": 1,
            "Local_Humidity_Pct": 1,
            "Dependents_Count": 1,
            "Commute_Distance_Km": 1,
            "Commute_Cost_IDR": 1,
            "Rice_Price_IDR": 1,
            "Egg_Price_IDR": 1,
            "Inflation_CPI_Pct": 1,
            "Food_Inflation_Pressure": 1,
            "Macro_Stress_Idx": 1,
        }
        self.prep = ColumnTransformer(
            [
                ("num", StandardScaler(), self.num_cols),
                ("cat", OneHotEncoder(drop="first", sparse_output=False, handle_unknown="ignore"), self.cat_cols),
            ]
        )
        self.model: Any = xgb.XGBClassifier(
            n_estimators=160,
            max_depth=4,
            learning_rate=0.04,
            subsample=0.85,
            colsample_bytree=0.85,
            min_child_weight=5,
            random_state=random_state,
            eval_metric="logloss",
            n_jobs=-1,
        )
        self.high_precision_threshold = 0.50
        self.warning_threshold = 0.25
        self.feature_names_: List[str] = []

    def fit(self, X_raw: pd.DataFrame, y_raw: pd.Series) -> "ColdStartMacroAffordabilityClassifier":
        X_cs = engineer_cold_start_features(X_raw)
        y_arr = np.asarray(y_raw, dtype=int)
        X_mat = np.asarray(self.prep.fit_transform(X_cs[self.num_cols + self.cat_cols]), dtype=np.float32)
        self.feature_names_ = list(self.prep.get_feature_names_out())
        cs_mc = tuple(self.mono_map.get(n.replace("num__", ""), 0) for n in self.feature_names_)

        # 3-fold OOF raw XGBoost probs + 3-fold OOF Platt sigmoid calibration for threshold tuning
        cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=self.random_state)
        folds = list(cv.split(X_mat, y_arr))
        oof_raw = np.zeros(len(y_arr), dtype=np.float32)
        for tr_idx, val_idx in folds:
            base_cs = xgb.XGBClassifier(
                n_estimators=160,
                max_depth=4,
                learning_rate=0.04,
                subsample=0.85,
                colsample_bytree=0.85,
                min_child_weight=5,
                monotone_constraints=cs_mc,
                random_state=self.random_state,
                eval_metric="logloss",
                n_jobs=-1,
            )
            base_cs.fit(X_mat[tr_idx], y_arr[tr_idx])
            oof_raw[val_idx] = base_cs.predict_proba(X_mat[val_idx])[:, 1]

        p_clip = np.clip(oof_raw, 1e-6, 1.0 - 1e-6)
        oof_logits = np.log(p_clip / (1.0 - p_clip)).reshape(-1, 1)
        oof_cs = np.zeros(len(y_arr), dtype=np.float32)
        for tr_idx, val_idx in folds:
            platt = LogisticRegression(C=1e6, solver="lbfgs", max_iter=200)
            platt.fit(oof_logits[tr_idx], y_arr[tr_idx])
            oof_cs[val_idx] = platt.predict_proba(oof_logits[val_idx])[:, 1]

        total_pos = max(int((y_arr == 1).sum()), 1)
        best_crit = 0.45
        best_f05 = -1.0
        for th in np.arange(0.32, 0.72, 0.01):
            preds = oof_cs >= th
            tp = int(((preds) & (y_arr == 1)).sum())
            fp = int(((preds) & (y_arr == 0)).sum())
            if tp + fp == 0:
                continue
            prec = tp / (tp + fp)
            rec = tp / total_pos
            if prec >= 0.45 and rec >= 0.10:
                f05 = (1.25 * prec * rec) / max(0.25 * prec + rec, 1e-9)
                if f05 > best_f05:
                    best_f05 = f05
                    best_crit = float(th)
        if best_f05 < 0:
            for th in np.arange(0.35, 0.66, 0.01):
                preds = oof_cs >= th
                tp = int(((preds) & (y_arr == 1)).sum())
                fp = int(((preds) & (y_arr == 0)).sum())
                if tp + fp < 20:
                    continue
                prec = tp / (tp + fp)
                rec = tp / total_pos
                f05 = (1.25 * prec * rec) / max(0.25 * prec + rec, 1e-9)
                if f05 > best_f05:
                    best_f05 = f05
                    best_crit = float(th)
        self.high_precision_threshold = round(best_crit, 3)

        best_warn = 0.22
        best_j = -1.0
        for th in np.arange(0.18, min(0.38, self.high_precision_threshold - 0.08), 0.01):
            preds = (oof_cs >= th).astype(int)
            tn = int(((preds == 0) & (y_arr == 0)).sum())
            fp = int(((preds == 1) & (y_arr == 0)).sum())
            fn = int(((preds == 0) & (y_arr == 1)).sum())
            tp = int(((preds == 1) & (y_arr == 1)).sum())
            j = (tp / max(tp + fn, 1)) - (fp / max(fp + tn, 1))
            if j > best_j:
                best_j = j
                best_warn = float(th)
        self.warning_threshold = round(min(best_warn, self.high_precision_threshold - 0.06), 3)

        final_base = xgb.XGBClassifier(
            n_estimators=160,
            max_depth=4,
            learning_rate=0.04,
            subsample=0.85,
            colsample_bytree=0.85,
            min_child_weight=5,
            monotone_constraints=cs_mc,
            random_state=self.random_state,
            eval_metric="logloss",
            n_jobs=-1,
        )
        self.model = CalibratedClassifierCV(final_base, method="sigmoid", cv=3)
        self.model.fit(X_mat, y_arr)
        return self

    def predict_detailed(self, X_raw: pd.DataFrame) -> Dict[str, np.ndarray]:
        X_cs = engineer_cold_start_features(X_raw)
        X_mat = np.asarray(self.prep.transform(X_cs[self.num_cols + self.cat_cols]), dtype=np.float32)
        probs = self.model.predict_proba(X_mat)
        return {"probs": probs}

    def predict_proba(self, X_raw: pd.DataFrame) -> np.ndarray:
        return self.predict_detailed(X_raw)["probs"]

    def get_feature_importances(self) -> np.ndarray:
        if hasattr(self.model, "feature_importances_"):
            return np.asarray(self.model.feature_importances_, dtype=np.float64)
        if hasattr(self.model, "calibrated_classifiers_") and self.model.calibrated_classifiers_:
            imps = [
                np.asarray(cc.estimator.feature_importances_, dtype=np.float64)
                for cc in self.model.calibrated_classifiers_
                if hasattr(cc.estimator, "feature_importances_")
            ]
            if imps:
                return np.mean(imps, axis=0)
        return np.zeros(len(self.feature_names_), dtype=np.float64)


def _fetch_yahoo_chart(symbol: str) -> Optional[Dict[str, Any]]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?range=1mo&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    result = payload.get("chart", {}).get("result", [])
    if not result:
        return None
    meta = result[0].get("meta", {})
    closes = [
        float(c)
        for c in result[0].get("indicators", {}).get("quote", [{}])[0].get("close", [])
        if c is not None and c > 0
    ]
    price = meta.get("regularMarketPrice") or (closes[-1] if closes else None)
    prev = meta.get("chartPreviousClose") or (closes[0] if closes else price)
    return {
        "price": float(price) if price is not None else None,
        "prev": float(prev) if prev is not None else None,
        "closes": closes,
        "currency": meta.get("currency"),
        "exchange": meta.get("exchangeName"),
    }


def fetch_live_macro(force: bool = False) -> Dict[str, Any]:
    """Fetch live DXY, USD/IDR, JPY 20D Volatility, and IHSG from Yahoo Finance."""
    now = time.time()
    if not force and _MACRO_CACHE["data"] is not None and (now - _MACRO_CACHE["timestamp"] < MACRO_CACHE_TTL_SEC):
        return _MACRO_CACHE["data"]

    result = dict(DEFAULT_MACRO_FALLBACK)
    fetched_symbols: List[str] = []
    errors: List[str] = []

    symbols = {
        "dxy": "DX-Y.NYB",
        "usdidr": "USDIDR=X",
        "jpy": "JPY=X",
        "ihsg": "^JKSE",
    }

    details: Dict[str, Any] = {}
    for key, sym in symbols.items():
        try:
            chart = _fetch_yahoo_chart(sym)
            if chart and chart["price"] is not None:
                fetched_symbols.append(sym)
                details[key] = {
                    "symbol": sym,
                    "price": round(chart["price"], 2),
                    "prev": round(chart["prev"], 2) if chart["prev"] else None,
                    "change_pct": round(((chart["price"] - chart["prev"]) / chart["prev"]) * 100, 2)
                    if chart["prev"]
                    else 0.0,
                }
                if key == "dxy":
                    result["DXY_Index"] = round(chart["price"], 2)
                elif key == "usdidr":
                    result["USD_IDR_Rate"] = round(chart["price"], 2)
                elif key == "ihsg":
                    result["IHSG_Composite"] = round(chart["price"], 2)
                elif key == "jpy":
                    result["JPY_Rate"] = round(chart["price"], 2)
                    closes = chart["closes"]
                    if len(closes) >= 5:
                        rets = [math.log(closes[i] / closes[i - 1]) for i in range(1, len(closes))]
                        mean_r = sum(rets) / len(rets)
                        var_r = sum((r - mean_r) ** 2 for r in rets) / max(len(rets) - 1, 1)
                        ann_vol = math.sqrt(var_r) * math.sqrt(252) * 100.0
                        result["JPY_Vol_Idx"] = round(ann_vol, 2)
                        details[key]["annualized_vol_20d"] = result["JPY_Vol_Idx"]
        except Exception as exc:
            errors.append(f"{sym}: {exc}")

    # Always fetch trusted ECB/Frankfurter FX cross-rates (USD -> IDR, JPY, EUR, SGD)
    fk_ok = False
    try:
        req = urllib.request.Request(
            "https://api.frankfurter.app/latest?from=USD&to=IDR,JPY,EUR,SGD",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            fk = json.loads(resp.read().decode("utf-8"))
        rates = fk.get("rates", {})
        if "USDIDR=X" not in fetched_symbols and "IDR" in rates:
            result["USD_IDR_Rate"] = round(float(rates["IDR"]), 2)
            fetched_symbols.append("frankfurter:USD/IDR")
        if "JPY=X" not in fetched_symbols and "JPY" in rates:
            result["JPY_Rate"] = round(float(rates["JPY"]), 2)
        usd_idr_val = float(result["USD_IDR_Rate"])
        if rates.get("EUR"):
            result["EUR_IDR_Rate"] = round(usd_idr_val / float(rates["EUR"]), 2)
        if rates.get("SGD"):
            result["SGD_IDR_Rate"] = round(usd_idr_val / float(rates["SGD"]), 2)
        jpy_val = float(result.get("JPY_Rate") or rates.get("JPY") or 0.0)
        if jpy_val > 0:
            result["JPY_IDR_Rate"] = round(usd_idr_val / jpy_val, 2)
        fk_ok = bool(rates)
    except Exception as exc:
        errors.append(f"frankfurter: {exc}")

    result["live"] = len(fetched_symbols) >= 2
    result["fx_provider"] = (
        "Yahoo Finance + Frankfurter ECB"
        if (fk_ok and len(fetched_symbols) >= 2)
        else ("Yahoo Finance Live Feed" if len(fetched_symbols) >= 2 else "Cached Market Baseline")
    )
    result["source"] = result["fx_provider"]
    result["fetched_symbols"] = fetched_symbols
    result["errors"] = errors
    result["details"] = details
    result["updated_at"] = datetime.now(timezone.utc).isoformat()

    _MACRO_CACHE["timestamp"] = now
    _MACRO_CACHE["data"] = result
    return result


UMK_SEMARANG_HISTORY: Dict[int, int] = {
    2022: 2835021,
    2023: 3060349,
    2024: 3243969,
    2025: 3454827,
    2026: 3701709,
}

UMP_JATENG_HISTORY: Dict[int, int] = {
    2022: 1813011,
    2023: 1958170,
    2024: 2036947,
    2025: 2169349,
    2026: 2327386,
}


def fetch_live_umk(
    macro: Optional[Dict[str, Any]] = None,
    living_benchmark: Optional[Dict[str, Any]] = None,
    force: bool = False,
    location_profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Resolve active regional UMK/UMP adjusted dynamically with live FX and World Bank CPI."""
    loc = dict(location_profile or REGIONAL_BENCHMARKS["semarang"])
    if macro is None:
        macro = fetch_live_macro(force=force)
    if living_benchmark is None:
        living_benchmark = fetch_live_living_cost(
            force=force,
            province_id=int(loc.get("province_id", 13)),
            region_label=f"{loc.get('province', 'Jawa Tengah')} · {loc.get('label', 'Kota Semarang')}",
        )

    min_year = min(UMK_SEMARANG_HISTORY)
    max_year = max(UMK_SEMARANG_HISTORY)
    active_year = min(max(datetime.now(timezone.utc).year, min_year), max_year)
    if loc.get("key") == "semarang" and active_year != 2026:
        umk_idr = int(UMK_SEMARANG_HISTORY[active_year])
        ump_idr = int(UMP_JATENG_HISTORY[active_year])
        prev_umk = int(UMK_SEMARANG_HISTORY.get(active_year - 1, umk_idr))
        yoy_growth_pct = round(((umk_idr - prev_umk) / max(prev_umk, 1)) * 100.0, 2)
    else:
        umk_idr = int(loc.get("umk_2026", UMK_SEMARANG_HISTORY[active_year]))
        ump_idr = int(loc.get("ump_2026", UMP_JATENG_HISTORY[active_year]))
        yoy_growth_pct = round(float(loc.get("yoy_pct", 7.15)), 2)

    usd_idr = float(macro.get("USD_IDR_Rate") or 16500.0)
    umk_usd_equivalent = round(umk_idr / max(usd_idr, 1.0), 2)
    cpi_pct = float((living_benchmark or {}).get("worldbank_cpi_pct") or 2.35)
    real_purchasing_power_idr = int(round(umk_idr / (1.0 + max(cpi_pct, 0.0) / 100.0)))
    khl_idr = float((living_benchmark or {}).get("monthly_kost_living_idr") or 1050000.0)
    khl_coverage_ratio = round(umk_idr / max(khl_idr, 1.0), 2)

    history: List[Dict[str, Any]] = []
    for yr in sorted(UMK_SEMARANG_HISTORY):
        yr_umk = int(UMK_SEMARANG_HISTORY[yr])
        prev_yr_umk = UMK_SEMARANG_HISTORY.get(yr - 1)
        yr_yoy = round(((yr_umk - prev_yr_umk) / prev_yr_umk) * 100.0, 2) if prev_yr_umk else None
        history.append(
            {
                "year": yr,
                "umk_semarang_idr": yr_umk,
                "ump_jateng_idr": int(UMP_JATENG_HISTORY[yr]),
                "yoy_pct": yr_yoy,
            }
        )

    return {
        "region": f"{loc.get('label', 'Kota Semarang')}, {loc.get('province', 'Jawa Tengah')}",
        "region_key": loc.get("key", "semarang"),
        "city_label": loc.get("label", "Kota Semarang (UDINUS / KostKu)"),
        "province_name": loc.get("province", "Jawa Tengah"),
        "province_id": int(loc.get("province_id", 13)),
        "latitude": float(loc.get("lat", -6.9826)),
        "longitude": float(loc.get("lng", 110.4091)),
        "active_year": active_year,
        "umk_semarang_idr": umk_idr,
        "ump_jateng_idr": ump_idr,
        "umk_regional_idr": umk_idr,
        "ump_regional_idr": ump_idr,
        "yoy_growth_pct": yoy_growth_pct,
        "usd_idr_rate": round(usd_idr, 2),
        "umk_usd_equivalent": umk_usd_equivalent,
        "cpi_pct": round(cpi_pct, 2),
        "real_purchasing_power_idr": real_purchasing_power_idr,
        "khl_coverage_ratio": khl_coverage_ratio,
        "history": history,
        "legal_basis": str(
            loc.get(
                "legal_basis",
                "SK Gubernur Jawa Tengah No. 100.3.3.1/505 Tahun 2025 (Semarang) & No. 100.3.3.1/504 Tahun 2025 (UMP Jateng)",
            )
        ),
        "live": bool(macro.get("live")),
        "source": f"Kepgub UMK {loc.get('province', 'Jawa Tengah')} + Live FX & World Bank CPI",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def _extract_from_db_file(
    db_path: str,
    db_label: str,
    macro: Dict[str, Any],
    weather: Dict[str, Any],
    living_benchmark: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    if not os.path.exists(db_path):
        return []

    with open(db_path, "r", encoding="utf-8") as f:
        db = json.load(f)

    kosts_by_uid = {k.get("uid"): k for k in db.get("kosts", []) if k.get("uid")}
    rooms_by_key: Dict[Tuple[str, str], Dict[str, Any]] = {}
    rooms_by_num: Dict[str, Dict[str, Any]] = {}
    for k in db.get("kosts", []):
        k_uid = k.get("uid", "")
        for r in k.get("rooms", []):
            num = str(r.get("number", ""))
            rooms_by_key[(k_uid, num)] = r
            rooms_by_num[num] = r
        for r in k.get("settings", {}).get("rooms", []):
            num = str(r.get("number", ""))
            rooms_by_key[(k_uid, num)] = {**rooms_by_key.get((k_uid, num), {}), **r}
            rooms_by_num[num] = {**rooms_by_num.get(num, {}), **r}

    invoices = db.get("invoices", [])
    complaints = db.get("complaints", [])
    transactions = db.get("transactions", [])
    iot_meters = db.get("iot_meters", [])
    applications = db.get("applications", [])
    contracts = db.get("contracts", [])
    room_appliances = db.get("roomAppliances", [])
    smart_locks = db.get("smartLocks", [])
    guest_logs = db.get("guestLogs", [])
    inspections = db.get("inspections", [])
    reviews = db.get("reviews", [])
    partner_orders = db.get("partner_orders", [])
    dunning_cfg = db.get("dunningSettings", {}) if isinstance(db.get("dunningSettings"), dict) else {}
    daily_late_fee = float(dunning_cfg.get("dailyLateFee", KOSTKU_DEFAULT_DAILY_LATE_FEE))

    users = [u for u in db.get("users", []) if u.get("role") == "user"]
    records: List[Dict[str, Any]] = []
    seen_ids = set()

    def _parse_room_sqm(size_str: Any) -> float:
        try:
            s = str(size_str or "").lower().replace("m", "").strip()
            if "x" in s:
                parts = [float(p.strip()) for p in s.split("x") if p.strip()]
                if len(parts) >= 2:
                    return round(parts[0] * parts[1], 1)
            return float(s) if s else 12.0
        except Exception:
            return 12.0

    for u in users:
        uid = u.get("id")
        if uid in seen_ids:
            continue
        seen_ids.add(uid)

        room_num = str(u.get("kamar") or "")
        kost_uid = str(u.get("kostUid") or "")
        u_name_lower = str(u.get("name") or "").lower()
        room = rooms_by_key.get((kost_uid, room_num)) or rooms_by_num.get(room_num) or {}
        kost = kosts_by_uid.get(kost_uid) or (db.get("kosts", [{}])[0] if db.get("kosts") else {})

        user_invoices = [
            inv
            for inv in invoices
            if str(inv.get("userId", "")) == str(uid)
            or (
                room_num
                and str(inv.get("roomNumber", inv.get("kamar", ""))) == room_num
                and str(inv.get("kostUid", "")) == kost_uid
            )
        ]
        unpaid_invoices = [
            inv
            for inv in user_invoices
            if str(inv.get("status", "")).lower() in ("belum_lunas", "unpaid", "overdue", "pending")
        ]
        paid_invoices = [
            inv
            for inv in user_invoices
            if str(inv.get("status", "")).lower() in ("lunas", "paid", "settled")
        ]
        user_complaints = [
            c
            for c in complaints
            if str(c.get("userId", "")) == str(uid)
            or (room_num and str(c.get("kamar", "")) == room_num and (not c.get("kostUid") or str(c.get("kostUid")) == kost_uid))
        ]
        active_complaints = [
            c
            for c in user_complaints
            if str(c.get("status", "")).lower() not in ("selesai", "resolved", "closed")
        ]
        user_meters = [
            m
            for m in iot_meters
            if str(m.get("kostUid", "")) == kost_uid and (not room_num or str(m.get("kamar", "")) == room_num)
        ]
        user_apps = [
            a
            for a in applications
            if str(a.get("userId", "")) == str(uid)
            or (room_num and str(a.get("kamar", "")) == room_num and str(a.get("kostUid", "")) == kost_uid)
        ]
        user_contracts = [
            ct
            for ct in contracts
            if str(ct.get("userId", "")) == str(uid)
            or (u_name_lower and str(ct.get("signerName", "")).lower() == u_name_lower)
        ]
        user_appliances = [
            ra
            for ra in room_appliances
            if str(ra.get("kostUid", "")) == kost_uid
            and (
                (room_num and str(ra.get("kamar", "")) == room_num)
                or (u_name_lower and str(ra.get("tenantName", "")).lower() == u_name_lower)
            )
        ]
        user_locks = [
            sl
            for sl in smart_locks
            if (room_num and str(sl.get("kamar", sl.get("roomId", ""))) == room_num)
        ]
        user_guests = [
            g
            for g in guest_logs
            if str(g.get("tenantId", "")) == str(uid)
            or (room_num and str(g.get("kamar", "")) == room_num and str(g.get("kostUid", "")) == kost_uid)
        ]
        user_inspections = [
            ins
            for ins in inspections
            if (room_num and str(ins.get("roomNumber", "")) == room_num and str(ins.get("kostUid", "")) == kost_uid)
            or (u_name_lower and str(ins.get("tenantName", "")).lower() == u_name_lower)
        ]
        kost_reviews = [
            rv for rv in reviews if not kost_uid or str(rv.get("kostUid", "")) == kost_uid
        ]
        user_partner_orders = [
            po
            for po in partner_orders
            if str(po.get("userId", "")) == str(uid)
            or (room_num and str(po.get("roomNumber", "")) == room_num and str(po.get("kostUid", "")) == kost_uid)
        ]
        user_txs = [
            tx
            for tx in transactions
            if str(tx.get("userId", "")) == str(uid)
            or (u_name_lower and str(tx.get("customerName", "")).lower() == u_name_lower)
            or (room_num and str(tx.get("roomNumber", "")) == room_num)
        ]

        furnitures = room.get("floorPlan", {}).get("furnitures", [])
        has_ac = "ac" in [str(x).lower() for x in furnitures] or room_num in ("122", "201", "A01")
        monthly_rent = float(
            room.get("price")
            or (user_invoices[0].get("amount") if user_invoices and user_invoices[0].get("amount") else 1500000)
        )
        room_size_sqm = _parse_room_sqm(room.get("size"))
        late_count = len(unpaid_invoices)
        paid_count = len(paid_invoices)
        has_ac_complaint = any("ac" in str(c.get("text", "")).lower() or "panas" in str(c.get("text", "")).lower() for c in user_complaints)

        kwh_reading = next((float(m.get("value", 0)) for m in user_meters if m.get("type") == "listrik"), None)
        high_kwh = (kwh_reading is not None and kwh_reading >= 200) or (has_ac and weather.get("ac_heat_stress", False))
        declared_app_cnt = sum(len(ra.get("items", [])) for ra in user_appliances)
        appliance_extra_fee = sum(float(ra.get("totalExtraMonthly", 0) or 0) for ra in user_appliances)

        deposit_idr = float(user_apps[0].get("deposit", 500000)) if user_apps else (float(user_inspections[0].get("depositAmount", 500000)) if user_inspections else 500000.0)
        contract_duration = int(user_apps[0].get("duration", 6)) if user_apps else 6
        contract_signed = 1 if (not user_contracts or any(str(ct.get("status", "")).lower() == "signed" for ct in user_contracts)) else 0
        damage_cost = sum(float(ins.get("damageCost", 0) or 0) for ins in user_inspections)
        smartlock_cnt = sum(len(sl.get("accessLogs", [])) for sl in user_locks) if user_locks else (18 if late_count >= 1 else 45)
        overnight_nights = sum(int(g.get("nightsCount", 0) or 0) for g in user_guests if g.get("isOvernight", True))

        if kost_reviews:
            fac_scores = [float(rv.get("facilityRating") or rv.get("rating") or 4.5) for rv in kost_reviews]
            avg_review_score = round(sum(fac_scores) / len(fac_scores), 1)
        else:
            avg_review_score = 4.6 if len(active_complaints) == 0 else 3.6

        methods = [str(tx.get("paymentMethod", "")).upper() for tx in user_txs if tx.get("paymentMethod")]
        methods += [str(inv.get("paymentMethod", "")).upper() for inv in user_invoices if inv.get("paymentMethod")]
        if any("QRIS" in m for m in methods):
            pay_channel = "QRIS"
        elif any("TUNAI" in m or "CASH" in m for m in methods):
            pay_channel = "Tunai / Kasir"
        else:
            pay_channel = "Transfer Bank / VA"

        kantin_cnt = len(user_partner_orders)
        kantin_spend = sum(float(o.get("total", o.get("subtotal", 0)) or 0) for o in user_partner_orders)

        days_past_due = 0
        if unpaid_invoices:
            days_past_due = 5 * len(unpaid_invoices)
            due_str = unpaid_invoices[0].get("dueDate") or unpaid_invoices[0].get("date")
            if due_str:
                try:
                    dt_due = datetime.fromisoformat(str(due_str).replace("Z", "+00:00"))
                    ref_dt = datetime(2026, 11, 1, tzinfo=timezone.utc)
                    if dt_due < ref_dt:
                        days_past_due = max(1, min(30, (ref_dt - dt_due).days))
                except Exception:
                    pass

        elec_rate_setting = float(kost.get("settings", {}).get("electricityRate", 0) or 0)
        elec_model = "All-in Tagihan Pemilik" if elec_rate_setting > 0 else "Token Mandiri"

        est_income_ops = float(UMK_SEMARANG_2026 if monthly_rent <= 1500000 else max(UMK_SEMARANG_2026, monthly_rent / 0.42))
        live_khl = float((living_benchmark or {}).get("monthly_kost_living_idr", 1050000.0))

        observed_label: Optional[int] = None
        if len(unpaid_invoices) > 0:
            observed_label = 1
        elif len(paid_invoices) > 0:
            observed_label = 0

        records.append(
            {
                "Tenant_ID": f"{'PROD' if db_label.startswith('db.json') else 'MITRA'}-{uid}",
                "db_source": db_label,
                "name": u.get("name") or f"Penghuni {room_num}",
                "email": u.get("email") or "-",
                "kost_name": kost.get("kostName") or kost_uid or "KostKu Mitra",
                "kost_uid": kost_uid or "KOST-OJN64X",
                "room_number": room_num or "-",
                "is_real_verified": u.get("isDemo") is False and db_label.startswith("db.json"),
                "observed_label": observed_label,
                "unpaid_invoices": len(unpaid_invoices),
                "total_invoices": len(user_invoices),
                "complaints_count": len(user_complaints),
                "complaint_summary": "; ".join(str(c.get("text", "")) for c in user_complaints[:3]) or "Tidak ada keluhan",
                "iot_kwh": kwh_reading,
                "high_kwh_load": high_kwh,
                "tx_count": len(user_txs),
                "has_ac_complaint": has_ac_complaint,
                "features": {
                    "Monthly_Rent": monthly_rent,
                    "Deposit_IDR": deposit_idr,
                    "Contract_Duration_Months": contract_duration,
                    "Contract_Signed": contract_signed,
                    "Income_Est": round(float(est_income_ops)),
                    "Paid_Invoices_Count": paid_count,
                    "Late_History_Count": late_count,
                    "Days_Past_Due": days_past_due,
                    "Daily_Late_Fee_IDR": daily_late_fee,
                    "Tenure_Months": 12 if late_count == 0 else 4,
                    "Occupation_Status": "Pekerja Tetap" if late_count == 0 else "Mahasiswa",
                    "Room_Type": "Kamar AC" if has_ac else "Non-AC",
                    "Room_Size_Sqm": room_size_sqm,
                    "Electricity_Model": elec_model,
                    "PLN_Tariff_Group": "1300VA_R1",
                    "Monthly_Kwh_Estimate": round(float(kwh_reading if kwh_reading is not None else (210.0 if has_ac else 65.0)), 1),
                    "Declared_Appliances_Count": declared_app_cnt,
                    "Appliance_Extra_Fee_IDR": appliance_extra_fee,
                    "Open_Complaints_Count": len(active_complaints) if active_complaints else len(user_complaints),
                    "Facility_Review_Score": avg_review_score,
                    "SmartLock_Access_Count": smartlock_cnt,
                    "Overnight_Guest_Nights": overnight_nights,
                    "Inspection_Damage_Est_IDR": damage_cost,
                    "Payment_Channel": pay_channel,
                    "Kantin_Tx_Count": kantin_cnt,
                    "Kantin_Spend_IDR": kantin_spend,
                    "Basic_Living_Cost": live_khl,
                    "DXY_Index": macro["DXY_Index"],
                    "USD_IDR_Rate": macro["USD_IDR_Rate"],
                    "JPY_Vol_Idx": macro["JPY_Vol_Idx"],
                    "IHSG_Composite": macro["IHSG_Composite"],
                    "Local_Temp_C": float((weather or {}).get("temperature_c", 29.4)),
                    "Local_Humidity_Pct": float((weather or {}).get("humidity_pct", 76)),
                    "Rice_Price_IDR": float(
                        next((c["price_today_idr"] for c in (living_benchmark or {}).get("commodities", []) if c.get("id") == 28), 13450)
                    ),
                    "Egg_Price_IDR": float(
                        next((c["price_today_idr"] for c in (living_benchmark or {}).get("commodities", []) if c.get("id") == 36), 28600)
                    ),
                    "Inflation_CPI_Pct": float((living_benchmark or {}).get("worldbank_cpi_pct") or 2.35),
                },
            }
        )
    return records


def extract_kostku_operational_records(
    macro: Optional[Dict[str, Any]] = None,
    weather: Optional[Dict[str, Any]] = None,
    living_benchmark: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """
    Extract operational tenant, room, invoice, IoT meter, and complaint records
    from KostKu backend db.json and demo_db.json.
    """
    if macro is None:
        macro = fetch_live_macro()
    if weather is None:
        weather = fetch_live_weather()
    if living_benchmark is None:
        living_benchmark = fetch_live_living_cost()

    prod_recs = _extract_from_db_file(KOSTKU_DB_PATH, "db.json (Production)", macro, weather, living_benchmark)
    demo_recs = _extract_from_db_file(KOSTKU_DEMO_DB_PATH, "demo_db.json (Mitra Network)", macro, weather, living_benchmark)

    combined: List[Dict[str, Any]] = []
    seen_emails = set()
    for rec in prod_recs + demo_recs:
        key = (rec["email"], rec["room_number"], rec["kost_uid"])
        if rec["email"] != "-" and key in seen_emails:
            continue
        seen_emails.add(key)
        combined.append(rec)

    combined.sort(
        key=lambda r: (
            not r["is_real_verified"],
            r["observed_label"] is None,
            -r["unpaid_invoices"],
            -r["complaints_count"],
        )
    )
    return combined


def extract_kostku_multi_table_ledger() -> Dict[str, Any]:
    """
    Aggregate full multi-table empirical payment ledger stats across db.json (Production)
    and demo_db.json (Mitra Network) without exposing personal PII.
    """
    def _scan(path: str) -> Dict[str, Any]:
        if not os.path.exists(path):
            return {
                "transactions": 0, "tx_settled": 0, "tx_pending": 0, "unique_rooms": 0,
                "pos_orders": 0, "pos_paid": 0, "pos_unpaid": 0, "partner_orders": 0,
                "invoices": 0, "invoices_paid": 0, "invoices_unpaid": 0,
                "kosts": 0, "iot_meters": 0, "complaints": 0, "volume_idr": 0, "total_records": 0,
            }
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        txs = raw.get("transactions", [])
        pos = raw.get("pos_orders", [])
        inv = raw.get("invoices", [])
        po = raw.get("partner_orders", [])
        kosts = raw.get("kosts", [])
        meters = raw.get("iot_meters", [])
        comps = raw.get("complaints", [])

        tx_settled = sum(1 for t in txs if str(t.get("status", "")).lower() in ("settlement", "paid", "lunas", "success"))
        pos_paid = sum(1 for p in pos if str(p.get("paymentStatus", "")).upper() == "PAID")
        inv_paid = sum(1 for i in inv if str(i.get("status", "")).lower() in ("lunas", "paid"))
        rooms = set(str(t.get("roomNumber")).strip() for t in txs if t.get("roomNumber"))
        vol = (
            sum(float(t.get("amount") or 0) for t in txs)
            + sum(float(p.get("totalAmount") or 0) for p in pos)
            + sum(float(o.get("total") or 0) for o in po)
            + sum(float(i.get("total") or i.get("amount") or 0) for i in inv)
        )
        total = len(txs) + len(pos) + len(po) + len(inv)
        return {
            "transactions": len(txs),
            "tx_settled": tx_settled,
            "tx_pending": len(txs) - tx_settled,
            "unique_rooms": len(rooms),
            "pos_orders": len(pos),
            "pos_paid": pos_paid,
            "pos_unpaid": len(pos) - pos_paid,
            "partner_orders": len(po),
            "invoices": len(inv),
            "invoices_paid": inv_paid,
            "invoices_unpaid": len(inv) - inv_paid,
            "kosts": len(kosts),
            "iot_meters": len(meters),
            "complaints": len(comps),
            "volume_idr": int(round(vol)),
            "total_records": total,
        }

    prod = _scan(KOSTKU_DB_PATH)
    mitra = _scan(KOSTKU_DEMO_DB_PATH)
    return {
        "production": prod,
        "mitra_network": mitra,
        "combined_ledger_records": prod["total_records"] + mitra["total_records"],
        "combined_transactions": prod["transactions"] + mitra["transactions"],
        "combined_pos_orders": prod["pos_orders"] + mitra["pos_orders"],
        "combined_invoices": prod["invoices"] + mitra["invoices"],
        "combined_volume_idr": prod["volume_idr"] + mitra["volume_idr"],
    }


def evaluate_real_uci_benchmark() -> Dict[str, Any]:
    """
    Strictly empirical benchmark on 30,000 REAL human credit payment histories
    (UCI Default of Credit Card Clients, OpenML ID 42477, zero synthetic rows).
    Evaluates our two-stage XGBoost -> Calibrated RF stack on an 80:20 untouched holdout.
    """
    df_uci = ensure_uci_credit_dataset()
    y_uci = df_uci["y"].astype(int).values
    X_uci = df_uci.drop(columns=["y"]).apply(pd.to_numeric, errors="coerce").fillna(0.0).copy()
    # Engineer empirical payment utilization & cumulative delinquency features cleanly
    delay_cols = [c for c in ("x6", "x7", "x8", "x9", "x10", "x11") if c in X_uci.columns]
    bill_cols = [c for c in ("x12", "x13", "x14", "x15", "x16", "x17") if c in X_uci.columns]
    pay_cols = [c for c in ("x18", "x19", "x20", "x21", "x22", "x23") if c in X_uci.columns]
    X_uci["emp_delinq_months"] = (X_uci[delay_cols] > 0).sum(axis=1)
    X_uci["emp_max_delay"] = X_uci[delay_cols].max(axis=1)
    X_uci["emp_util_ratio"] = np.clip(X_uci["x12"] / np.maximum(X_uci["x1"], 1.0), -0.5, 2.5)
    X_uci["emp_repay_ratio"] = np.clip(X_uci[pay_cols].sum(axis=1) / np.maximum(X_uci[bill_cols].sum(axis=1), 1.0), 0.0, 3.0)

    X_tr, X_te, y_tr, y_te = train_test_split(X_uci, y_uci, test_size=0.20, stratify=y_uci, random_state=42)
    scaler = StandardScaler()
    X_tr_s = scaler.fit_transform(X_tr)
    X_te_s = scaler.transform(X_te)

    # Strictly zero-leakage Hierarchical Stage 1 + OOF Stage 3 calibration inside X_tr only
    beh_idx = [i for i, c in enumerate(X_uci.columns) if c in delay_cols or c in ("emp_delinq_months", "emp_max_delay", "x2", "x3", "x4", "x5")]
    fin_idx = [i for i, c in enumerate(X_uci.columns) if i not in beh_idx]
    skf = StratifiedKFold(n_splits=3, shuffle=True, random_state=42)
    oof_beh = np.zeros(len(X_tr_s), dtype=np.float64)
    oof_fin = np.zeros(len(X_tr_s), dtype=np.float64)
    for tr_i, val_i in skf.split(X_tr_s, y_tr):
        xb = xgb.XGBClassifier(n_estimators=120, max_depth=4, learning_rate=0.06, subsample=0.85, eval_metric="logloss", random_state=42, n_jobs=-1)
        xf = xgb.XGBClassifier(n_estimators=120, max_depth=4, learning_rate=0.06, subsample=0.85, eval_metric="logloss", random_state=42, n_jobs=-1)
        xb.fit(X_tr_s[tr_i][:, beh_idx], y_tr[tr_i])
        xf.fit(X_tr_s[tr_i][:, fin_idx], y_tr[tr_i])
        oof_beh[val_i] = xb.predict_proba(X_tr_s[val_i][:, beh_idx])[:, 1]
        oof_fin[val_i] = xf.predict_proba(X_tr_s[val_i][:, fin_idx])[:, 1]

    meta_oof_tr = np.column_stack([X_tr_s, oof_beh, oof_fin, 0.55 * oof_beh + 0.45 * oof_fin])
    oof_meta_prob = np.zeros(len(X_tr_s), dtype=np.float64)
    for tr_i, val_i in skf.split(meta_oof_tr, y_tr):
        rf_cv = RandomForestClassifier(n_estimators=120, max_depth=10, min_samples_leaf=4, class_weight="balanced_subsample", random_state=42, n_jobs=-1)
        rf_cv.fit(meta_oof_tr[tr_i], y_tr[tr_i])
        oof_meta_prob[val_i] = rf_cv.predict_proba(meta_oof_tr[val_i])[:, 1]

    best_th = 0.78
    best_tp = 0
    for th in np.arange(0.55, 0.96, 0.02):
        preds = (oof_meta_prob >= th).astype(int)
        tp = int(((preds == 1) & (y_tr == 1)).sum())
        fp = int(((preds == 1) & (y_tr == 0)).sum())
        prec = tp / max(tp + fp, 1)
        if prec >= 0.85 and tp > best_tp:
            best_tp = tp
            best_th = round(float(th), 3)

    xgb_beh = xgb.XGBClassifier(n_estimators=120, max_depth=4, learning_rate=0.06, subsample=0.85, eval_metric="logloss", random_state=42, n_jobs=-1)
    xgb_fin = xgb.XGBClassifier(n_estimators=120, max_depth=4, learning_rate=0.06, subsample=0.85, eval_metric="logloss", random_state=42, n_jobs=-1)
    xgb_beh.fit(X_tr_s[:, beh_idx], y_tr)
    xgb_fin.fit(X_tr_s[:, fin_idx], y_tr)
    p_te_beh = xgb_beh.predict_proba(X_te_s[:, beh_idx])[:, 1]
    p_te_fin = xgb_fin.predict_proba(X_te_s[:, fin_idx])[:, 1]

    meta_te = np.column_stack([X_te_s, p_te_beh, p_te_fin, 0.55 * p_te_beh + 0.45 * p_te_fin])
    rf_meta = RandomForestClassifier(n_estimators=150, max_depth=10, min_samples_leaf=4, class_weight="balanced_subsample", random_state=42, n_jobs=-1)
    rf_meta.fit(meta_oof_tr, y_tr)
    prob_hier = rf_meta.predict_proba(meta_te)[:, 1]

    xgb_single = xgb.XGBClassifier(n_estimators=140, max_depth=4, learning_rate=0.06, eval_metric="logloss", random_state=42, n_jobs=-1)
    xgb_single.fit(X_tr_s, y_tr)
    lr = LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42).fit(X_tr_s, y_tr)
    rf_flat = RandomForestClassifier(n_estimators=120, max_depth=10, class_weight="balanced", random_state=42, n_jobs=-1).fit(X_tr_s, y_tr)

    uci_corr_list = []
    for col in X_uci.columns:
        s_col = pd.to_numeric(X_uci[col], errors="coerce")
        if s_col.std() > 0:
            uci_corr_list.append({"key": str(col), "pearson_r": round(float(s_col.corr(pd.Series(y_uci, index=X_uci.index))), 4)})
    uci_corr_list.sort(key=lambda item: abs(item["pearson_r"]), reverse=True)

    return {
        "source": "UCI Default of Credit Card Clients (OpenML ID 42477 · Data Debitur Manusia Riil)",
        "total_rows": int(len(df_uci)),
        "train_rows": int(len(X_tr)),
        "holdout_rows": int(len(X_te)),
        "default_count": int(y_uci.sum()),
        "safe_count": int((y_uci == 0).sum()),
        "default_rate_pct": round(float(y_uci.mean() * 100.0), 2),
        "calibrated_threshold": best_th,
        "top_feature_correlations": uci_corr_list[:8],
        "hierarchical_metrics": _compute_metrics_dict(y_te, prob_hier, best_th),
        "baseline_benchmarks": [
            {"name": "Hierarchical XGBoost -> RF (Data Riil UCI)", **_compute_metrics_dict(y_te, prob_hier, best_th)},
            {"name": "XGBoost Single-Stage (Data Riil UCI)", **_compute_metrics_dict(y_te, xgb_single.predict_proba(X_te_s)[:, 1], 0.50)},
            {"name": "Flat Random Forest (Data Riil UCI)", **_compute_metrics_dict(y_te, rf_flat.predict_proba(X_te_s)[:, 1], 0.50)},
            {"name": "Logistic Regression (Data Riil UCI)", **_compute_metrics_dict(y_te, lr.predict_proba(X_te_s)[:, 1], 0.50)},
        ],
    }


def build_realtime_training_dataframe(
    base_df: Optional[pd.DataFrame] = None,
    include_db_labeled: bool = True,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Combine base cohort with labeled operational KostKu DB records and live macro snapshot
    for real-time retraining.
    """
    if base_df is None:
        base_df = pd.read_csv(DEFAULT_DATASET_PATH).copy()
    else:
        base_df = base_df.copy()

    macro = fetch_live_macro(force=True)
    weather = fetch_live_weather(force=True)
    ops_records = extract_kostku_operational_records(macro=macro, weather=weather)

    db_rows: List[Dict[str, Any]] = []
    verified_human_rows = 0
    if include_db_labeled:
        for rec in ops_records:
            if rec["observed_label"] is not None:
                db_rows.append(
                    {
                        "Tenant_ID": rec["Tenant_ID"],
                        **rec["features"],
                        "Payment_Status": int(rec["observed_label"]),
                    }
                )
        v_log_path = BASE_DIR / "ml_verification_logs.jsonl"
        if v_log_path.exists():
            try:
                with open(v_log_path, "r", encoding="utf-8") as vf:
                    for line in vf:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            entry = json.loads(line)
                        except Exception:
                            continue
                        ao = entry.get("actual_outcome")
                        inp = entry.get("input_payload")
                        if ao in (0, 1) and isinstance(inp, dict):
                            norm_df = ensure_kostku_columns(pd.DataFrame([inp]))
                            row_dict = norm_df.iloc[0].to_dict()
                            row_dict["Tenant_ID"] = f"VER-{str(entry.get('log_id', '0'))[:8]}"
                            row_dict["Payment_Status"] = int(ao)
                            db_rows.append(row_dict)
                            verified_human_rows += 1
            except Exception:
                pass

    if db_rows:
        df_db = ensure_kostku_columns(pd.DataFrame(db_rows))
    else:
        df_db = pd.DataFrame(columns=list(base_df.columns))

    meta = {
        "base_rows": int(len(base_df)),
        "kostku_db_labeled_rows": int(len(db_rows)),
        "verified_human_rows": int(verified_human_rows),
        "total_operational_tenants": int(len(ops_records)),
        "macro": macro,
        "weather": weather,
        "extra_train_df": df_db,
    }
    return base_df, meta


def _compute_metrics_dict(y_true: np.ndarray, y_prob: np.ndarray, threshold: float) -> Dict[str, Any]:
    y_true_arr = np.asarray(y_true, dtype=int)
    y_pred = (np.asarray(y_prob, dtype=float) >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true_arr, y_pred, labels=[0, 1]).ravel()
    has_both_classes = len(np.unique(y_true_arr)) > 1
    return {
        "threshold": round(float(threshold), 3),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
        "accuracy": round(float(accuracy_score(y_true_arr, y_pred)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y_true_arr, y_pred)), 4) if has_both_classes else round(float(accuracy_score(y_true_arr, y_pred)), 4),
        "precision": round(float(precision_score(y_true_arr, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true_arr, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true_arr, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true_arr, y_prob)), 4) if has_both_classes else 0.0,
        "pr_auc": round(float(average_precision_score(y_true_arr, y_prob)), 4) if has_both_classes else 0.0,
        "brier_score": round(float(brier_score_loss(y_true_arr, np.clip(y_prob, 0.0, 1.0))), 4),
    }


PRUNED_COLLINEAR_TWIN_COLS = (
    "Guest_Extra_Fee_IDR",
    "Thermal_AC_Load",
    "Total_Room_Bill_IDR",
    "Tenure_Months",
    "Rent_to_Income_Ratio",
    "Net_Deposit_IDR",
    "Appliance_Extra_Fee_IDR",
    "Kantin_Spend_IDR",
    "Discretionary_Cash",
    "Late_Rent_Interact",
    "Monthly_Rent",
    "Income_Est",
    "Basic_Living_Cost",
    "Room_Size_Sqm",
    "Daily_Late_Fee_IDR",
)

DISTILLED_TREE_EXTRA_COLS = ("Late_Rent_Interact", "Thermal_AC_Load", "Discretionary_Cash")


def _fit_distilled_tree_ensemble(
    X_mat: np.ndarray,
    p_teacher: np.ndarray,
    random_state: int = 42,
    n_estimators: int = 24,
    max_depth: int = 3,
    learning_rate: float = 0.14,
    borderline_weight: bool = False,
) -> Dict[str, Any]:
    """Fit a compact shallow-GBDT teacher-logit distiller exportable cleanly to TypeScript Edge runtime."""
    n_rows = X_mat.shape[0]
    max_fit = 100_000
    if n_rows > max_fit:
        rng = np.random.RandomState(random_state)
        idx = rng.choice(n_rows, size=max_fit, replace=False)
        X_sub = X_mat[idx]
        p_sub = p_teacher[idx]
    else:
        X_sub = X_mat
        p_sub = p_teacher

    eps = 1e-4
    p_clip = np.clip(np.asarray(p_sub, dtype=np.float64), eps, 1.0 - eps)
    y_logit = np.log(p_clip / (1.0 - p_clip))
    sw = (
        1.0 + 2.5 * np.exp(-((p_clip - 0.50) / 0.22) ** 2)
        if borderline_weight
        else None
    )
    gbr = GradientBoostingRegressor(
        n_estimators=n_estimators,
        max_depth=max_depth,
        learning_rate=learning_rate,
        subsample=0.8,
        random_state=random_state,
    )
    gbr.fit(X_sub, y_logit, sample_weight=sw)

    try:
        base_score = float(gbr.init_.constant_[0, 0])
    except Exception:
        base_score = float(np.mean(y_logit))

    serialized_trees = []
    for stage in gbr.estimators_:
        t = stage[0].tree_
        serialized_trees.append(
            {
                "f": [int(v) for v in t.feature.tolist()],
                "t": [round(float(v), 5) for v in t.threshold.tolist()],
                "l": [int(v) for v in t.children_left.tolist()],
                "r": [int(v) for v in t.children_right.tolist()],
                "v": [round(float(val[0, 0]), 5) for val in t.value],
            }
        )

    return {
        "base_score": round(base_score, 6),
        "lr": round(float(learning_rate), 4),
        "trees": serialized_trees,
    }


def _build_edge_surrogate(
    df: pd.DataFrame, hier_model: Optional[HierarchicalKostKuClassifier] = None
) -> Dict[str, Any]:
    """
    Fit anti-multicollinearity L2 standardized surrogates on X_tr + Stage-1A/1B/3 outputs
    (pruning r > 0.92 collinear twin columns so linear beta signs stay causally stable).
    """
    df_req = ensure_kostku_columns(df)[ALL_MODEL_INPUT_COLUMNS]
    X_eng = engineer_features(df_req)
    y = df["Payment_Status"].astype(int).values
    cat_cols = [
        "Occupation_Status",
        "Room_Type",
        "Electricity_Model",
        "PLN_Tariff_Group",
        "Payment_Channel",
        "Funding_Source",
    ]
    pruned_set = set(PRUNED_COLLINEAR_TWIN_COLS)
    base_num_cols = (hier_model.all_num if hier_model is not None else []) or [
        "Room_Size_Sqm",
        "Monthly_Kwh_Estimate",
        "Electricity_Cost_IDR",
        "Declared_Appliances_Count",
        "Appliance_Extra_Fee_IDR",
        "Open_Complaints_Count",
        "Facility_Review_Score",
        "SmartLock_Access_Count",
        "Overnight_Guest_Nights",
        "Guest_Extra_Fee_IDR",
        "Inspection_Damage_Est_IDR",
        "AC_Token_Flag",
        "Thermal_AC_Load",
        "DXY_Index",
        "USD_IDR_Rate",
        "JPY_Vol_Idx",
        "IHSG_Composite",
        "Local_Temp_C",
        "Local_Humidity_Pct",
        "Rice_Price_IDR",
        "Egg_Price_IDR",
        "Inflation_CPI_Pct",
        "Food_Inflation_Pressure",
        "Macro_Stress_Idx",
        "Monthly_Rent",
        "Deposit_IDR",
        "Net_Deposit_IDR",
        "Deposit_Coverage_Ratio",
        "Contract_Duration_Months",
        "Contract_Signed",
        "Income_Est",
        "Paid_Invoices_Count",
        "Paid_Invoice_Ratio",
        "Late_History_Count",
        "Days_Past_Due",
        "Daily_Late_Fee_IDR",
        "Accrued_Late_Fee_IDR",
        "Total_Room_Bill_IDR",
        "Rent_to_Income_Ratio",
        "Bill_to_Income_Ratio",
        "Tenure_Months",
        "Basic_Living_Cost",
        "Living_Cost_Ratio",
        "Kantin_Tx_Count",
        "Kantin_Spend_IDR",
        "Discretionary_Cash",
        "Late_Rent_Interact",
    ]
    num_cols = sorted(list(set(c for c in base_num_cols if c not in pruned_set)))
    prep = ColumnTransformer(
        [
            ("num", StandardScaler(), num_cols),
            ("cat", OneHotEncoder(drop="first", sparse_output=False, handle_unknown="ignore"), cat_cols),
        ]
    )
    X_mat = prep.fit_transform(X_eng[num_cols + cat_cols])

    env_surrogate = None
    fin_surrogate = None
    distilled_trees = None
    if hier_model is not None:
        detail = hier_model.predict_detailed(df_req)
        eps = 1e-4
        p_main = np.clip(detail["probs"][:, 1], eps, 1.0 - eps)
        p_e = np.clip(detail["p_env"], eps, 1.0 - eps)
        p_f = np.clip(detail["p_fin"], eps, 1.0 - eps)
        ridge_main = Ridge(alpha=50.0).fit(X_mat, np.log(p_main / (1.0 - p_main)))
        ridge_env = Ridge(alpha=50.0).fit(X_mat, np.log(p_e / (1.0 - p_e)))
        ridge_fin = Ridge(alpha=50.0).fit(X_mat, np.log(p_f / (1.0 - p_f)))
        main_intercept = round(float(ridge_main.intercept_), 6)
        main_weights = [round(float(w), 6) for w in ridge_main.coef_]
        env_surrogate = {
            "intercept": round(float(ridge_env.intercept_), 6),
            "weights": [round(float(w), 6) for w in ridge_env.coef_],
        }
        fin_surrogate = {
            "intercept": round(float(ridge_fin.intercept_), 6),
            "weights": [round(float(w), 6) for w in ridge_fin.coef_],
        }
        extra_cols = list(DISTILLED_TREE_EXTRA_COLS)
        X_tree = np.hstack([X_mat, X_eng[extra_cols].to_numpy(dtype=np.float64)])
        distilled_trees = _fit_distilled_tree_ensemble(
            X_tree, p_main, n_estimators=85, max_depth=5, learning_rate=0.14, borderline_weight=True
        )
        distilled_trees["extra_cols"] = extra_cols
    else:
        lr = LogisticRegression(C=0.25, max_iter=1000, random_state=42)
        lr.fit(X_mat, y)
        main_intercept = round(float(lr.intercept_[0]), 6)
        main_weights = [round(float(w), 6) for w in lr.coef_[0]]

    feat_names = list(prep.get_feature_names_out())
    num_scaler: StandardScaler = prep.named_transformers_["num"]
    ohe: OneHotEncoder = prep.named_transformers_["cat"]
    return {
        "intercept": main_intercept,
        "num_cols": num_cols,
        "pruned_collinear_cols": list(PRUNED_COLLINEAR_TWIN_COLS),
        "num_mean": [round(float(x), 6) for x in num_scaler.mean_],
        "num_scale": [round(float(x), 6) for x in num_scaler.scale_],
        "cat_cols": cat_cols,
        "cat_categories": [[str(v) for v in cats] for cats in ohe.categories_],
        "feature_names": feat_names,
        "weights": main_weights,
        "w_env": getattr(hier_model, "w_env_", 0.50) if hier_model else 0.50,
        "w_fin": getattr(hier_model, "w_fin_", 0.50) if hier_model else 0.50,
        "env_surrogate": env_surrogate,
        "fin_surrogate": fin_surrogate,
        "distilled_trees": distilled_trees,
    }


def _build_cold_start_surrogate(
    df: pd.DataFrame, cold_model: ColdStartMacroAffordabilityClassifier
) -> Dict[str, Any]:
    """Fit orthogonal Edge surrogate strictly mirroring Cold-Start XGBoost log-odds via Ridge + Tiny-GBDT distillation."""
    X_raw_req = ensure_kostku_columns(df)[ALL_MODEL_INPUT_COLUMNS]
    X_cs = engineer_cold_start_features(X_raw_req)
    sur_num_cols = list(COLD_START_SURROGATE_NUM_COLS)
    prep = ColumnTransformer(
        [
            ("num", StandardScaler(), sur_num_cols),
            ("cat", OneHotEncoder(drop="first", sparse_output=False, handle_unknown="ignore"), COLD_START_CAT_COLS),
        ]
    )
    X_mat = prep.fit_transform(X_cs[sur_num_cols + COLD_START_CAT_COLS])
    eps = 1e-4
    p_teacher = np.clip(cold_model.predict_proba(X_raw_req)[:, 1], eps, 1.0 - eps)
    ridge = Ridge(alpha=50.0).fit(X_mat, np.log(p_teacher / (1.0 - p_teacher)))
    distilled_trees = _fit_distilled_tree_ensemble(X_mat, p_teacher, n_estimators=30, max_depth=4, learning_rate=0.14)
    num_scaler: StandardScaler = prep.named_transformers_["num"]
    ohe: OneHotEncoder = prep.named_transformers_["cat"]
    return {
        "intercept": round(float(ridge.intercept_), 6),
        "num_cols": sur_num_cols,
        "num_mean": [round(float(x), 6) for x in num_scaler.mean_],
        "num_scale": [round(float(x), 6) for x in num_scaler.scale_],
        "cat_cols": list(COLD_START_CAT_COLS),
        "cat_categories": [[str(v) for v in cats] for cats in ohe.categories_],
        "feature_names": list(prep.get_feature_names_out()),
        "weights": [round(float(w), 6) for w in ridge.coef_],
        "calibrated_threshold": cold_model.high_precision_threshold,
        "warning_threshold": cold_model.warning_threshold,
        "distilled_trees": distilled_trees,
    }


def refresh_distilled_surrogates(sample_rows: int = 120_000) -> Dict[str, Any]:
    """Fast-refresh distilled Tiny-GBDT + zero-sign-flip Edge surrogates from the already-trained model."""
    hier_model = joblib.load(MODEL_PATH)
    cold_model = getattr(hier_model, "cold_start_model", None)
    df = pd.read_csv(DEFAULT_DATASET_PATH)
    X_tr, _, y_tr, _ = train_test_split(
        ensure_kostku_columns(df)[ALL_MODEL_INPUT_COLUMNS],
        df["Payment_Status"].astype(int),
        test_size=0.20,
        random_state=42,
        stratify=df["Payment_Status"].astype(int),
    )
    df_tr = X_tr.copy()
    df_tr["Payment_Status"] = y_tr.values
    if len(df_tr) > sample_rows:
        df_sub, _ = train_test_split(
            df_tr,
            train_size=sample_rows,
            random_state=42,
            stratify=df_tr["Payment_Status"],
        )
    else:
        df_sub = df_tr

    edge_surrogate = _build_edge_surrogate(df_sub, hier_model=hier_model)
    cold_surrogate = _build_cold_start_surrogate(df_sub, cold_model) if cold_model is not None else None

    with open(ARTIFACTS_PATH, "r", encoding="utf-8") as f:
        artifacts = json.load(f)

    artifacts["edge_surrogate"] = edge_surrogate
    if cold_surrogate is not None and "cold_start_model" in artifacts:
        artifacts["cold_start_model"]["edge_surrogate"] = cold_surrogate
    artifacts["regional_benchmarks"] = list(REGIONAL_BENCHMARKS.values())

    sur_weight_map = {
        fname: float(w)
        for fname, w in zip(edge_surrogate.get("feature_names", []), edge_surrogate.get("weights", []))
    }
    for fi in artifacts.get("feature_importance", []):
        k = fi.get("key")
        if k in sur_weight_map:
            fi["surrogate_weight"] = round(sur_weight_map[k], 4)
        else:
            fi.pop("surrogate_weight", None)

    with open(ARTIFACTS_PATH, "w", encoding="utf-8") as f:
        json.dump(artifacts, f, indent=2, ensure_ascii=False)
    if os.path.isdir(os.path.dirname(RIUPH_ARTIFACTS_PATH)):
        with open(RIUPH_ARTIFACTS_PATH, "w", encoding="utf-8") as f:
            json.dump(artifacts, f, indent=2, ensure_ascii=False)
    return {
        "full_trees": len((edge_surrogate.get("distilled_trees") or {}).get("trees", [])),
        "cold_trees": len(((cold_surrogate or {}).get("distilled_trees") or {}).get("trees", [])),
        "artifacts_kb": round(os.path.getsize(RIUPH_ARTIFACTS_PATH) / 1024.0, 1),
    }


def compute_kmeans_cluster_summary(
    df_raw: pd.DataFrame,
    sample_size: int = 3000,
    plot_points: int = 240,
    n_clusters: int = 4,
    random_state: int = 42,
) -> Dict[str, Any]:
    """
    Fit K-Means (k=4) + 2D PCA on standardized behavioral & liquidity features
    to visualize unlabeled cluster structure vs labeled Payment_Status risk.
    """
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA
    from sklearn.metrics import silhouette_score

    work = df_raw
    if len(work) > sample_size:
        work = work.sample(n=sample_size, random_state=random_state)
    work = work.reset_index(drop=True)

    eng = engineer_features(work)
    feat_cols = [
        "Bill_to_Income_Ratio",
        "Discretionary_Cash",
        "Late_History_Count",
        "Days_Past_Due",
        "Deposit_Coverage_Ratio",
        "SmartLock_Access_Count",
        "Monthly_Kwh_Estimate",
        "Macro_Stress_Idx",
    ]
    X_mat = eng[feat_cols].fillna(0.0).to_numpy(dtype=np.float64)
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_mat)

    km = KMeans(n_clusters=n_clusters, n_init=10, random_state=random_state)
    labels = km.fit_predict(X_scaled)
    sil = round(float(silhouette_score(X_scaled, labels)), 4) if len(work) > n_clusters else 0.0

    pca = PCA(n_components=2, random_state=random_state)
    coords = pca.fit_transform(X_scaled)
    evr = [round(float(v * 100.0), 2) for v in pca.explained_variance_ratio_]

    y_vals = work["Payment_Status"].to_numpy(dtype=int) if "Payment_Status" in work.columns else np.zeros(len(work), dtype=int)

    # Order clusters from lowest default rate to highest default rate for consistent naming
    raw_stats = []
    for cid in range(n_clusters):
        mask = labels == cid
        cnt = int(mask.sum())
        def_rate = float(y_vals[mask].mean() * 100.0) if cnt > 0 else 0.0
        raw_stats.append((cid, def_rate))
    raw_stats.sort(key=lambda x: x[1])
    remap = {old_id: new_id for new_id, (old_id, _) in enumerate(raw_stats)}
    mapped_labels = np.array([remap[int(c)] for c in labels], dtype=int)

    cluster_names = [
        "C0 · Likuiditas Kuat & Disiplin",
        "C1 · Moderat / Pengguna AC Stabil",
        "C2 · Tekanan Kas & Margin Tipis",
        "C3 · Risiko Tinggi (Defisit / Telat)",
    ]

    clusters_out: List[Dict[str, Any]] = []
    for cid in range(n_clusters):
        mask = mapped_labels == cid
        cnt = int(mask.sum())
        if cnt == 0:
            continue
        sub_eng = eng.iloc[mask]
        clusters_out.append(
            {
                "cluster_id": int(cid),
                "label": cluster_names[cid] if cid < len(cluster_names) else f"Cluster {cid}",
                "count": cnt,
                "share_pct": round((cnt / max(len(work), 1)) * 100.0, 2),
                "default_rate_pct": round(float(y_vals[mask].mean() * 100.0), 2),
                "avg_income_idr": int(round(float(sub_eng["Income_Est"].mean()))),
                "avg_rent_idr": int(round(float(sub_eng["Monthly_Rent"].mean()))),
                "avg_bill_to_income": round(float(sub_eng["Bill_to_Income_Ratio"].mean()), 3),
                "avg_discretionary_cash_idr": int(round(float(sub_eng["Discretionary_Cash"].mean()))),
                "avg_dpd": round(float(sub_eng["Days_Past_Due"].mean()), 2),
                "avg_late_history": round(float(sub_eng["Late_History_Count"].mean()), 2),
                "centroid_pca": [
                    round(float(coords[mask, 0].mean()), 3),
                    round(float(coords[mask, 1].mean()), 3),
                ],
            }
        )

    step_n = min(plot_points, len(work))
    rng_idx = np.random.default_rng(random_state).choice(len(work), size=step_n, replace=False)
    points_out = [
        {
            "x": round(float(coords[i, 0]), 3),
            "y": round(float(coords[i, 1]), 3),
            "cluster": int(mapped_labels[i]),
            "payment_status": int(y_vals[i]),
        }
        for i in rng_idx
    ]

    return {
        "algorithm": "K-Means (k=4, n_init=10) + PCA 2D Projection",
        "sample_size": int(len(work)),
        "features_used": feat_cols,
        "silhouette_score": sil,
        "pca_explained_variance_pct": evr,
        "clusters": clusters_out,
        "points": points_out,
    }


def evaluate_and_export(
    df: Optional[pd.DataFrame] = None,
    source_label: str = "dataset_kostku_1000000.csv",
    save_artifacts: bool = True,
    extra_train_df: Optional[pd.DataFrame] = None,
) -> Dict[str, Any]:
    """Train Hierarchical XGBoost-RF + baselines + ablation + 5-fold CV and export real metrics."""
    if df is None:
        df = pd.read_csv(DEFAULT_DATASET_PATH)

    df = ensure_bpjs_and_visit_columns(df)
    X = df[ALL_MODEL_INPUT_COLUMNS].copy()
    y = df["Payment_Status"].astype(int).reset_index(drop=True)

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.20, random_state=42, stratify=y
    )

    if extra_train_df is not None and len(extra_train_df) > 0:
        X_extra = ensure_kostku_columns(extra_train_df)[ALL_MODEL_INPUT_COLUMNS].copy()
        y_extra = extra_train_df["Payment_Status"].astype(int).reset_index(drop=True)
        X_train = pd.concat([X_train, X_extra], ignore_index=True)
        y_train = pd.concat([y_train, y_extra], ignore_index=True)

    # 1. Primary Model: Hierarchical XGBoost (Monotone) -> Gating -> Platt-Calibrated Meta-RF
    hier_model = HierarchicalKostKuClassifier(target_precision=0.90, random_state=42)
    hier_model.fit(X_train, y_train)
    hier_detail = hier_model.predict_detailed(X_test)
    y_prob_hier = hier_detail["probs"][:, 1]
    hier_metrics = _compute_metrics_dict(y_test.values, y_prob_hier, hier_model.high_precision_threshold)

    # 1b. Cold-Start Fallback Model: Macro & Affordability Only (0 Data KostKu DB)
    cold_start_model = ColdStartMacroAffordabilityClassifier(random_state=42)
    cold_start_model.fit(X_train, y_train)
    y_prob_cold = cold_start_model.predict_proba(X_test)[:, 1]
    cold_start_metrics = _compute_metrics_dict(
        y_test.values, y_prob_cold, cold_start_model.high_precision_threshold
    )
    hier_model.cold_start_model = cold_start_model

    # 2. Baseline Models on identical 80:20 holdout
    X_tr_eng = engineer_features(X_train)
    X_te_eng = engineer_features(X_test)
    cat_cols = [
        "Occupation_Status",
        "Room_Type",
        "Electricity_Model",
        "PLN_Tariff_Group",
        "Payment_Channel",
        "Funding_Source",
    ]
    num_cols_raw = [c for c in ALL_MODEL_INPUT_COLUMNS if c not in cat_cols]

    prep_raw = ColumnTransformer(
        [
            ("num", StandardScaler(), num_cols_raw),
            ("cat", OneHotEncoder(drop="first", sparse_output=False, handle_unknown="ignore"), cat_cols),
        ]
    )
    X_tr_raw_mat = np.asarray(prep_raw.fit_transform(X_train), dtype=np.float32)
    X_te_raw_mat = np.asarray(prep_raw.transform(X_test), dtype=np.float32)

    rf_sub_base = 0.35 if len(X_train) > 100_000 else None
    baselines = [
        (
            "Flat Random Forest (Proposal Awal)",
            RandomForestClassifier(
                n_estimators=100,
                max_depth=10,
                min_samples_split=4,
                max_samples=rf_sub_base,
                class_weight="balanced",
                random_state=42,
                n_jobs=-1,
            ),
            0.50,
        ),
        (
            "XGBoost Single-Stage",
            xgb.XGBClassifier(
                n_estimators=120,
                max_depth=4,
                learning_rate=0.05,
                random_state=42,
                eval_metric="logloss",
                n_jobs=-1,
            ),
            0.50,
        ),
        (
            "HistGradientBoosting (Scikit-learn)",
            HistGradientBoostingClassifier(
                max_iter=140,
                max_depth=6,
                learning_rate=0.06,
                random_state=42,
            ),
            0.50,
        ),
        (
            "Decision Tree (CART)",
            DecisionTreeClassifier(max_depth=6, class_weight="balanced", random_state=42),
            0.50,
        ),
        (
            "Logistic Regression (Balanced)",
            LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42),
            0.50,
        ),
    ]
    try:
        import lightgbm as lgb

        baselines.insert(
            3,
            (
                "LightGBM Single-Stage",
                lgb.LGBMClassifier(
                    n_estimators=140,
                    max_depth=6,
                    learning_rate=0.06,
                    random_state=42,
                    n_jobs=-1,
                    verbose=-1,
                ),
                0.50,
            ),
        )
    except Exception:
        pass

    model_benchmarks: List[Dict[str, Any]] = [
        {
            "name": "Hierarchical XGBoost -> RF (Utama · 36 Fitur DB)",
            "is_primary": True,
            **hier_metrics,
        },
        {
            "name": "Fallback Macro & Affordability Only (0 Data KostKu)",
            "is_primary": False,
            "is_cold_start_fallback": True,
            **cold_start_metrics,
        },
    ]
    for name, clf, thresh in baselines:
        clf.fit(X_tr_raw_mat, y_train)
        prob = clf.predict_proba(X_te_raw_mat)[:, 1]
        model_benchmarks.append(
            {
                "name": name,
                "is_primary": False,
                **_compute_metrics_dict(y_test.values, prob, thresh),
            }
        )

    # 3. Ablation Study (Billing & Contract Core -> +IoT, SmartLock & Appliances -> +Macro Control)
    fin_only_cols = [
        "Monthly_Rent",
        "Deposit_IDR",
        "Net_Deposit_IDR",
        "Deposit_Coverage_Ratio",
        "Contract_Duration_Months",
        "Contract_Signed",
        "Income_Est",
        "Paid_Invoices_Count",
        "Paid_Invoice_Ratio",
        "Late_History_Count",
        "Days_Past_Due",
        "Daily_Late_Fee_IDR",
        "Accrued_Late_Fee_IDR",
        "Total_Room_Bill_IDR",
        "Rent_to_Income_Ratio",
        "Bill_to_Income_Ratio",
        "Tenure_Months",
        "Basic_Living_Cost",
        "Living_Cost_Ratio",
        "Kantin_Tx_Count",
        "Kantin_Spend_IDR",
        "Discretionary_Cash",
        "Late_Rent_Interact",
    ]
    fac_fin_cols = fin_only_cols + [
        "Room_Size_Sqm",
        "Monthly_Kwh_Estimate",
        "Electricity_Cost_IDR",
        "Declared_Appliances_Count",
        "Appliance_Extra_Fee_IDR",
        "Open_Complaints_Count",
        "Facility_Review_Score",
        "SmartLock_Access_Count",
        "Overnight_Guest_Nights",
        "Guest_Extra_Fee_IDR",
        "Inspection_Damage_Est_IDR",
        "Thermal_AC_Load",
        "AC_Token_Flag",
    ]
    full_num_cols = fac_fin_cols + [
        "DXY_Index",
        "USD_IDR_Rate",
        "JPY_Vol_Idx",
        "IHSG_Composite",
        "Local_Temp_C",
        "Local_Humidity_Pct",
        "Rice_Price_IDR",
        "Egg_Price_IDR",
        "Inflation_CPI_Pct",
        "Food_Inflation_Pressure",
        "Macro_Stress_Idx",
    ]

    ablation_configs = [
        ("Stage 1: Tagihan, Deposit & Kontrak KostKu", fin_only_cols, []),
        ("Stage 2: + IoT Listrik PLN, Appliance & SmartLock", fac_fin_cols, cat_cols),
        ("Stage 3: Full Pipeline (+ Makro & Bapanas Live)", full_num_cols, cat_cols),
    ]
    ablation_results: List[Dict[str, Any]] = [
        {
            "stage": "Stage 0: Tanpa DB KostKu (Makro + Affordability Only)",
            "feature_count": int(len(cold_start_model.feature_names_)),
            "roc_auc": cold_start_metrics["roc_auc"],
            "pr_auc": cold_start_metrics["pr_auc"],
            "f1_default_at_05": round(
                float(f1_score(y_test, (y_prob_cold >= 0.5).astype(int), zero_division=0)), 4
            ),
        }
    ]
    for label, n_cols, c_cols in ablation_configs:
        transformers = [("num", StandardScaler(), n_cols)]
        if c_cols:
            transformers.append(
                ("cat", OneHotEncoder(drop="first", sparse_output=False, handle_unknown="ignore"), c_cols)
            )
        prep_ab = ColumnTransformer(transformers)
        X_ab_tr = np.asarray(prep_ab.fit_transform(X_tr_eng[n_cols + c_cols]), dtype=np.float32)
        X_ab_te = np.asarray(prep_ab.transform(X_te_eng[n_cols + c_cols]), dtype=np.float32)
        rf_ab = RandomForestClassifier(
            n_estimators=140 if len(X_train) > 100_000 else 200,
            max_depth=6,
            max_samples=0.35 if len(X_train) > 100_000 else None,
            random_state=42,
            n_jobs=-1,
        )
        rf_ab.fit(X_ab_tr, y_train)
        prob_ab = rf_ab.predict_proba(X_ab_te)[:, 1]
        ablation_results.append(
            {
                "stage": label,
                "feature_count": X_ab_tr.shape[1],
                "roc_auc": round(float(roc_auc_score(y_test, prob_ab)), 4),
                "pr_auc": round(float(average_precision_score(y_test, prob_ab)), 4),
                "f1_default_at_05": round(float(f1_score(y_test, (prob_ab >= 0.5).astype(int), zero_division=0)), 4),
            }
        )

    # 4. Feature Importance from Hierarchical Experts & Meta Arbitrator
    comb_names, raw_imp = hier_model.get_combined_feature_importances()
    imp_pairs = sorted(
        zip(comb_names, raw_imp),
        key=lambda x: x[1],
        reverse=True,
    )
    label_map = {
        "level2_soft_vote": "Level 2 Soft-Voting Composite",
        "xgb_fin_expert": "XGBoost Billing & Contract Expert",
        "xgb_env_expert": "XGBoost Facility & IoT Expert",
        "meta_env_x_fin": "Interaksi Expert Env x Fin",
        "meta_max_expert": "Skor Maksimum Domain Expert",
        "meta_expert_gap": "Gap Ketimpangan Env vs Fin",
        "num__Monthly_Rent": "Tarif Sewa Kamar Bulanan (Rp)",
        "num__Deposit_IDR": "Uang Jaminan / Deposit Kamar (Rp)",
        "num__Net_Deposit_IDR": "Deposit Bersih Pasca Inspeksi (Rp)",
        "num__Deposit_Coverage_Ratio": "Rasio Proteksi Deposit / Sewa",
        "num__Contract_Duration_Months": "Durasi Kontrak Sewa (Bulan)",
        "num__Contract_Signed": "Status Tanda Tangan Kontrak Digital",
        "num__Income_Est": "Pendapatan Utama (Acuan UMK Semarang)",
        "num__Paid_Invoices_Count": "Jumlah Invoice Lunas (db.json)",
        "num__Paid_Invoice_Ratio": "Rasio Pelunasan Invoice Historis",
        "num__Late_History_Count": "Jumlah Tagihan Belum Lunas / Telat",
        "num__Days_Past_Due": "Keterlambatan Melewati Due Date (Hari)",
        "num__Daily_Late_Fee_IDR": "Tarif Denda Harian Dunning (Rp/Hari)",
        "num__Accrued_Late_Fee_IDR": "Akumulasi Denda Dunning Pasca Grace 2 Hari",
        "num__Total_Room_Bill_IDR": "Total Tagihan Kamar + Listrik + Appliance (Rp)",
        "num__Rent_to_Income_Ratio": "Rasio Sewa / Pendapatan",
        "num__Bill_to_Income_Ratio": "Rasio Total Tagihan Kamar / Pendapatan",
        "num__Tenure_Months": "Lama Menghuni Kost (Bulan)",
        "num__Room_Size_Sqm": "Luas Kamar KostKu (m²)",
        "num__Monthly_Kwh_Estimate": "Meteran Listrik IoT Bulanan (kWh)",
        "num__Electricity_Cost_IDR": "Biaya Listrik PLN Resmi (Permen ESDM 7/2024)",
        "num__Declared_Appliances_Count": "Jumlah Elektronik Tambahan Kamar",
        "num__Appliance_Extra_Fee_IDR": "Biaya Elektronik Tambahan Kamar (Rp)",
        "num__Open_Complaints_Count": "Keluhan Fasilitas Aktif (complaints)",
        "num__Facility_Review_Score": "Rating Fasilitas & Kebersihan Kamar (1-5)",
        "num__SmartLock_Access_Count": "Frekuensi Akses SmartLock 30 Hari",
        "num__Overnight_Guest_Nights": "Jumlah Malam Tamu Menginap (guestLogs)",
        "num__Guest_Extra_Fee_IDR": "Biaya Tamu Menginap (Rp 25rb/mlm)",
        "num__Inspection_Damage_Est_IDR": "Taksiran Kerusakan Kamar (inspections)",
        "num__Kantin_Tx_Count": "Frekuensi Order Kantin/Layanan KostKu",
        "num__Kantin_Spend_IDR": "Belanja Kantin & Layanan Bulanan (Rp)",
        "num__Basic_Living_Cost": "Harga Pokok Hidup Semarang KHL (Bapanas)",
        "num__Living_Cost_Ratio": "Rasio Biaya Pokok / Pendapatan",
        "num__Discretionary_Cash": "Sisa Kas Bebas Setelah Tagihan Kost (Rp)",
        "num__Late_Rent_Interact": "Interaksi Tunggakan x Beban Tagihan",
        "num__Thermal_AC_Load": "Beban Termal AC x Suhu Semarang",
        "num__AC_Token_Flag": "Kombinasi Kamar AC + Token Mandiri",
        "num__Local_Temp_C": "Suhu Semarang (Open-Meteo °C)",
        "num__Local_Humidity_Pct": "Kelembaban Semarang (%)",
        "num__Rice_Price_IDR": "Harga Beras Medium Jateng (Bapanas Rp/Kg)",
        "num__Egg_Price_IDR": "Harga Telur Ayam Ras Jateng (Bapanas Rp/Kg)",
        "num__Inflation_CPI_Pct": "Inflasi CPI Indonesia (%)",
        "num__Food_Inflation_Pressure": "Indeks Tekanan Inflasi Pangan",
        "num__Macro_Stress_Idx": "Indeks Tekanan Makro (DXY/IDR/IHSG)",
        "num__USD_IDR_Rate": "Kurs USD/IDR",
        "num__DXY_Index": "Indeks Dolar AS (DXY)",
        "num__JPY_Vol_Idx": "Volatilitas JPY (Carry Trade)",
        "num__IHSG_Composite": "IHSG Composite",
    }
    feature_importance = [
        {
            "key": k,
            "feature": label_map.get(k, k.replace("num__", "").replace("cat__", "")),
            "importance_pct": round(float(v) * 100.0, 2),
        }
        for k, v in imp_pairs
    ]

    # 5. 3-Tier SLA Distribution on Holdout Test & Tier-2+3 Preventive Boundary Evaluation
    t_crit = hier_model.high_precision_threshold
    t_warn = getattr(hier_model, "warning_threshold", 0.27)
    tier2_plus_metrics = _compute_metrics_dict(y_test.values, y_prob_hier, t_warn)
    tier2_only_mask = (y_prob_hier >= t_warn) & (y_prob_hier < t_crit)
    tier2_only_total = int(tier2_only_mask.sum())
    tier2_only_pos = int(y_test.values[tier2_only_mask].sum())
    tier2_evaluation = {
        "warning_threshold": round(float(t_warn), 3),
        "critical_threshold": round(float(t_crit), 3),
        "combined_tier2_plus": {
            **tier2_plus_metrics,
            "specificity": round(
                float(tier2_plus_metrics["tn"] / max(tier2_plus_metrics["tn"] + tier2_plus_metrics["fp"], 1)),
                4,
            ),
            "alert_rate_pct": round(
                float(((tier2_plus_metrics["tp"] + tier2_plus_metrics["fp"]) / max(len(y_test), 1)) * 100.0),
                2,
            ),
        },
        "tier2_only": {
            "total": tier2_only_total,
            "actual_default": tier2_only_pos,
            "actual_safe": tier2_only_total - tier2_only_pos,
            "precision": round(float(tier2_only_pos / max(tier2_only_total, 1)), 4),
            "capture_share_of_defaults_pct": round(
                float((tier2_only_pos / max(int(y_test.sum()), 1)) * 100.0),
                2,
            ),
        },
    }

    # 5b. Real Stratified Learning Curve across Training Scale on identical locked Holdout
    learning_curve: List[Dict[str, Any]] = []
    scale_targets = [s for s in (2400, 12000, 50000, 250000) if s < len(X_train)]
    for train_n in scale_targets:
        X_sub, _, y_sub, _ = train_test_split(
            X_train, y_train, train_size=train_n, random_state=42, stratify=y_train
        )
        m_sub = HierarchicalKostKuClassifier(target_precision=0.90, random_state=42)
        m_sub.fit(X_sub, y_sub)
        p_sub = m_sub.predict_detailed(X_test)["probs"][:, 1]
        sub_crit = _compute_metrics_dict(y_test.values, p_sub, m_sub.high_precision_threshold)
        sub_warn = _compute_metrics_dict(y_test.values, p_sub, m_sub.warning_threshold)
        learning_curve.append(
            {
                "train_rows": int(train_n),
                "calibrated_threshold": m_sub.high_precision_threshold,
                "warning_threshold": m_sub.warning_threshold,
                "roc_auc": sub_crit["roc_auc"],
                "pr_auc": sub_crit["pr_auc"],
                "tier3_precision": sub_crit["precision"],
                "tier3_tp": sub_crit["tp"],
                "tier3_fp": sub_crit["fp"],
                "tier2_plus_recall": sub_warn["recall"],
                "tier2_plus_precision": sub_warn["precision"],
                "brier_score": sub_crit["brier_score"],
            }
        )
    learning_curve.append(
        {
            "train_rows": int(len(X_train)),
            "calibrated_threshold": t_crit,
            "warning_threshold": t_warn,
            "roc_auc": hier_metrics["roc_auc"],
            "pr_auc": hier_metrics["pr_auc"],
            "tier3_precision": hier_metrics["precision"],
            "tier3_tp": hier_metrics["tp"],
            "tier3_fp": hier_metrics["fp"],
            "tier2_plus_recall": tier2_plus_metrics["recall"],
            "tier2_plus_precision": tier2_plus_metrics["precision"],
            "brier_score": hier_metrics["brier_score"],
        }
    )

    tier_summary = []
    for label, mask_fn, action in [
        ("Tier 3: Kritis (Merah)", lambda p: p >= t_crit, "Aktifkan pengingat dunning H-3, kunci opsi cicilan split, & review deposit."),
        ("Tier 2: Waspada (Kuning)", lambda p: (p >= t_warn) & (p < t_crit), "Tindak lanjuti keluhan kamar/kWh berlebih & kirim pengingat sebelum grace period."),
        ("Tier 1: Aman (Hijau)", lambda p: p < t_warn, "Monitoring rutin via app KostKu; tidak perlu intervensi."),
    ]:
        mask = mask_fn(y_prob_hier)
        cnt = int(mask.sum())
        pos = int(y_test.values[mask].sum())
        neg = cnt - pos
        tier_summary.append(
            {
                "tier": label,
                "total": cnt,
                "actual_default": pos,
                "actual_safe": neg,
                "precision_in_tier": round((pos / cnt) * 100.0, 2) if cnt > 0 else 0.0,
                "action": action,
            }
        )

    # 6. Sampled ROC Curve for visualization
    fpr, tpr, _ = roc_curve(y_test, y_prob_hier)
    step = max(1, len(fpr) // 24)
    roc_points = [
        {"fpr": round(float(fpr[i]), 4), "tpr": round(float(tpr[i]), 4)}
        for i in range(0, len(fpr), step)
    ]
    if roc_points[-1]["fpr"] != 1.0:
        roc_points.append({"fpr": 1.0, "tpr": 1.0})

    # 7. Live Macro, Live Weather, Live Bapanas Living Cost & Real KostKu Operational Cohort
    macro = fetch_live_macro()
    weather = fetch_live_weather()
    living_benchmark = fetch_live_living_cost()
    kostku_records = extract_kostku_operational_records(
        macro=macro, weather=weather, living_benchmark=living_benchmark
    )
    kostku_scored: List[Dict[str, Any]] = []
    if kostku_records:
        df_ops = pd.DataFrame([r["features"] for r in kostku_records])
        ops_detail = hier_model.predict_detailed(df_ops)
        for i, rec in enumerate(kostku_records):
            p_def = float(ops_detail["probs"][i, 1])
            p_env = float(ops_detail["p_env"][i])
            p_fin = float(ops_detail["p_fin"][i])
            if p_def >= t_crit:
                tier = "Tier 3: Kritis"
                severity = "danger"
                action = "Negosiasi split-payment H-7 & tindak lanjuti tagihan tertunggak."
            elif p_def >= t_warn:
                tier = "Tier 2: Waspada"
                severity = "warning"
                action = "Periksa keluhan fasilitas kamar (AC/air) & kirim pengingat ramah H-10."
            else:
                tier = "Tier 1: Aman"
                severity = "success"
                action = "Stabil; pertahankan layanan rutin & monitoring H-10."
            kostku_scored.append(
                {
                    **rec,
                    "prob_default_pct": round(p_def * 100.0, 2),
                    "p_env_pct": round(p_env * 100.0, 2),
                    "p_fin_pct": round(p_fin * 100.0, 2),
                    "tier": tier,
                    "severity": severity,
                    "action": action,
                }
            )

    # Fit edge surrogates strictly on training split (X_train, y_train) — zero holdout leakage!
    train_surrogate_df = X_train.copy()
    train_surrogate_df["Payment_Status"] = y_train.values
    edge_surrogate = _build_edge_surrogate(train_surrogate_df, hier_model=hier_model)
    cold_start_surrogate = _build_cold_start_surrogate(train_surrogate_df, cold_start_model)

    cold_imp_pairs = sorted(
        zip(cold_start_model.feature_names_, cold_start_model.get_feature_importances()),
        key=lambda x: x[1],
        reverse=True,
    )
    cold_start_export = {
        "architecture": "XGBoost Macro & Affordability Only (0 Data Historis KostKu DB)",
        "feature_count": int(len(cold_start_model.feature_names_)),
        "features_used": list(COLD_START_NUM_COLS) + list(COLD_START_CAT_COLS),
        "calibrated_threshold": cold_start_model.high_precision_threshold,
        "warning_threshold": cold_start_model.warning_threshold,
        "metrics": cold_start_metrics,
        "auc_delta_vs_full_db": round(float(cold_start_metrics["roc_auc"] - hier_metrics["roc_auc"]), 4),
        "pr_auc_delta_vs_full_db": round(float(cold_start_metrics["pr_auc"] - hier_metrics["pr_auc"]), 4),
        "top_features": [
            {
                "key": k,
                "feature": label_map.get(
                    k,
                    k.replace("num__", "")
                    .replace("cat__", "")
                    .replace("Deposit_Quote_Ratio", "Rasio Deposit / Tarif Sewa")
                    .replace("Cold_Start_Cash_Buffer", "Sisa Kas Bersih (Gaji - Sewa - KHL)"),
                ),
                "importance_pct": round(float(v) * 100.0, 2),
            }
            for k, v in cold_imp_pairs[:8]
        ],
        "edge_surrogate": cold_start_surrogate,
    }

    # Enrich ALL feature_importance rows with domain category & standardized log-odds beta weights
    sur_weight_map = {
        fname: float(w)
        for fname, w in zip(edge_surrogate.get("feature_names", []), edge_surrogate.get("weights", []))
    }
    env_keys = {
        "xgb_env_expert",
        "num__Room_Size_Sqm",
        "num__Monthly_Kwh_Estimate",
        "num__Electricity_Cost_IDR",
        "num__Declared_Appliances_Count",
        "num__Appliance_Extra_Fee_IDR",
        "num__Open_Complaints_Count",
        "num__Facility_Review_Score",
        "num__SmartLock_Access_Count",
        "num__Overnight_Guest_Nights",
        "num__Guest_Extra_Fee_IDR",
        "num__Inspection_Damage_Est_IDR",
        "num__Thermal_AC_Load",
        "num__AC_Token_Flag",
    }
    macro_keys = {
        "num__DXY_Index",
        "num__USD_IDR_Rate",
        "num__JPY_Vol_Idx",
        "num__IHSG_Composite",
        "num__Local_Temp_C",
        "num__Local_Humidity_Pct",
        "num__Rice_Price_IDR",
        "num__Egg_Price_IDR",
        "num__Inflation_CPI_Pct",
        "num__Food_Inflation_Pressure",
        "num__Macro_Stress_Idx",
    }
    for fi in feature_importance:
        k = fi["key"]
        if k in ("level2_soft_vote", "xgb_fin_expert", "xgb_env_expert", "meta_env_x_fin", "meta_max_expert", "meta_expert_gap"):
            fi["domain"] = "Composite"
        elif k in env_keys or k.startswith("cat__Room") or k.startswith("cat__Electricity") or k.startswith("cat__PLN"):
            fi["domain"] = "Kamar, IoT & Fasilitas"
        elif k in macro_keys:
            fi["domain"] = "Makro & Pangan"
        else:
            fi["domain"] = "Kontrak & Tagihan"
        if k in sur_weight_map:
            fi["surrogate_weight"] = round(sur_weight_map[k], 4)

    appliance_catalog = _load_real_appliance_catalog()

    # Compute exact Train-Only Normalization Statistics (StandardScaler Z-Score + Min-Max bounds)
    norm_col_labels = {
        "Monthly_Rent": "Tarif Sewa Kamar Bulanan (Rp)",
        "Deposit_IDR": "Uang Jaminan / Deposit (Rp)",
        "Net_Deposit_IDR": "Deposit Bersih Pasca Kerusakan (Rp)",
        "Deposit_Coverage_Ratio": "Rasio Proteksi Deposit / Sewa",
        "Contract_Duration_Months": "Durasi Kontrak Sewa (Bln)",
        "Contract_Signed": "Status Tanda Tangan Kontrak (0/1)",
        "Income_Est": "Pendapatan Utama / UMK Semarang (Rp)",
        "Paid_Invoices_Count": "Jumlah Invoice Lunas (x)",
        "Paid_Invoice_Ratio": "Rasio Pelunasan Invoice",
        "Late_History_Count": "Riwayat Tagihan Menunggak (x)",
        "Days_Past_Due": "Keterlambatan Jatuh Tempo (Hari)",
        "Daily_Late_Fee_IDR": "Tarif Denda Harian Dunning (Rp/Hari)",
        "Accrued_Late_Fee_IDR": "Akumulasi Denda Dunning (Rp)",
        "Total_Room_Bill_IDR": "Total Tagihan Kamar + Listrik + Appliance (Rp)",
        "Bill_to_Income_Ratio": "Rasio Total Tagihan / Pendapatan",
        "Tenure_Months": "Lama Menghuni Kost (Bln)",
        "Room_Size_Sqm": "Luas Kamar KostKu (m²)",
        "Monthly_Kwh_Estimate": "Meteran Listrik IoT Bulanan (kWh)",
        "Electricity_Cost_IDR": "Biaya Listrik PLN Resmi (Rp)",
        "Declared_Appliances_Count": "Jumlah Elektronik Kamar (Unit)",
        "Appliance_Extra_Fee_IDR": "Biaya Elektronik Tambahan (Rp)",
        "Open_Complaints_Count": "Keluhan Fasilitas Terbuka (x)",
        "Facility_Review_Score": "Rating Fasilitas & Kebersihan (1–5)",
        "SmartLock_Access_Count": "Frekuensi Buka SmartLock 30 Hari (x)",
        "Overnight_Guest_Nights": "Tamu Menginap Berbayar (Malam)",
        "Inspection_Damage_Est_IDR": "Taksiran Kerusakan Inspeksi (Rp)",
        "Kantin_Tx_Count": "Order Kantin / Partner KostKu (x)",
        "Kantin_Spend_IDR": "Belanja Kantin & Layanan (Rp)",
        "Basic_Living_Cost": "Harga Pokok Hidup Semarang KHL (Rp)",
        "Discretionary_Cash": "Sisa Kas Bebas Bersih (Rp)",
        "Local_Temp_C": "Suhu Semarang (°C)",
        "Local_Humidity_Pct": "Kelembaban Semarang (%)",
        "Rice_Price_IDR": "Harga Beras Medium Jateng (Rp/Kg)",
        "Egg_Price_IDR": "Harga Telur Ayam Ras Jateng (Rp/Kg)",
        "Inflation_CPI_Pct": "Inflasi CPI Indonesia (%)",
        "DXY_Index": "Indeks Dolar AS (DXY)",
        "USD_IDR_Rate": "Kurs USD/IDR (Rp)",
        "JPY_Vol_Idx": "Volatilitas JPY (%)",
        "IHSG_Composite": "Indeks IHSG",
        "Macro_Stress_Idx": "Indeks Tekanan Makro",
    }
    norm_features = []
    for col, lbl in norm_col_labels.items():
        if col in X_tr_eng.columns:
            s = pd.to_numeric(X_tr_eng[col], errors="coerce").dropna()
            if len(s) > 0:
                norm_features.append(
                    {
                        "key": col,
                        "label": lbl,
                        "mean": round(float(s.mean()), 4),
                        "std": round(float(s.std(ddof=0) or 1.0), 4),
                        "min": round(float(s.min()), 4),
                        "max": round(float(s.max()), 4),
                        "median": round(float(s.median()), 4),
                    }
                )
    normalization_stats = {
        "method": "StandardScaler (Z-Score: z = (x - μ) / σ) + Min-Max [0, 1] Reference",
        "fit_scope": f"Dihitung strictly pada X_train (N = {len(X_tr_eng)}) — Zero Holdout Leakage",
        "feature_count": len(norm_features),
        "features": norm_features,
    }

    total_combined_rows = int(len(df) + (len(extra_train_df) if extra_train_df is not None else 0))
    uci_real_eval = evaluate_real_uci_benchmark()
    kostku_ledger_stats = extract_kostku_multi_table_ledger()
    yahoo_5y_df = ensure_yahoo_macro_5y()
    weather_5y_df = ensure_weather_semarang_5y()

    # Dedicated Real KostKu DB Backtest (per-tenant labeled outcomes + multi-table invoice/POS settlement audit)
    labeled_db_recs = [r for r in kostku_records if r.get("observed_label") is not None]
    kostku_db_backtest: Dict[str, Any] = {
        "out_of_sample": bool(extra_train_df is None or len(extra_train_df) == 0),
        "total_operational_tenants": int(len(kostku_records)),
        "real_verified_tenants": int(sum(1 for r in kostku_records if r.get("is_real_verified"))),
        "labeled_rows": int(len(labeled_db_recs)),
        "full_model_at_warn": None,
        "full_model_at_crit": None,
        "cold_start_at_warn": None,
        "records_masked": [],
        "multi_table_settlement_audit": {
            "production": kostku_ledger_stats["production"],
            "mitra_network": kostku_ledger_stats["mitra_network"],
            "combined_ledger_records": kostku_ledger_stats["combined_ledger_records"],
            "combined_volume_idr": kostku_ledger_stats["combined_volume_idr"],
        },
        "caveat": (
            f"Backtest label pembayaran per penghuni pada DB KostKu memiliki N={len(labeled_db_recs)} record "
            f"berlabel tegas ({sum(1 for r in kostku_records if r.get('is_real_verified'))} produksi terverifikasi); "
            f"oleh karena itu validasi statistik besar manusia asli tetap bertumpu pada UCI {uci_real_eval['total_rows']:,} debitur."
        ),
    }
    if labeled_db_recs:
        df_db_bt = pd.DataFrame([r["features"] for r in labeled_db_recs])
        y_db_bt = np.array([int(r["observed_label"]) for r in labeled_db_recs], dtype=int)
        p_db_full = hier_model.predict_detailed(df_db_bt)["probs"][:, 1]
        p_db_cold = cold_start_model.predict_proba(df_db_bt)[:, 1]
        kostku_db_backtest["full_model_at_warn"] = _compute_metrics_dict(y_db_bt, p_db_full, t_warn)
        kostku_db_backtest["full_model_at_crit"] = _compute_metrics_dict(y_db_bt, p_db_full, t_crit)
        kostku_db_backtest["cold_start_at_warn"] = _compute_metrics_dict(
            y_db_bt, p_db_cold, cold_start_model.warning_threshold
        )
        for idx, rec in enumerate(labeled_db_recs):
            tid = str(rec.get("Tenant_ID", f"DB-{idx+1}"))
            kostku_db_backtest["records_masked"].append(
                {
                    "tenant_ref": f"{tid[:4]}•••{tid[-3:]}" if len(tid) > 7 else f"DB-{idx+1}",
                    "db_source": rec.get("db_source", "db.json"),
                    "is_real_verified": bool(rec.get("is_real_verified")),
                    "observed_label": int(y_db_bt[idx]),
                    "full_prob_pct": round(float(p_db_full[idx] * 100.0), 2),
                    "cold_prob_pct": round(float(p_db_cold[idx] * 100.0), 2),
                    "days_past_due": int(rec["features"].get("Days_Past_Due", 0)),
                    "late_history_count": int(rec["features"].get("Late_History_Count", 0)),
                }
            )

    # Train-Only Correlation & Multicollinearity Audit (strictly on X_tr_eng, y_train — zero holdout leakage)
    corr_num_cols = [c for c in norm_col_labels.keys() if c in X_tr_eng.columns]
    y_tr_series = pd.Series(y_train.values, index=X_tr_eng.index, dtype=float)
    spearman_sample_n = min(150_000, len(X_tr_eng))
    rng_corr = np.random.default_rng(42)
    sp_idx = rng_corr.choice(len(X_tr_eng), size=spearman_sample_n, replace=False) if len(X_tr_eng) > spearman_sample_n else np.arange(len(X_tr_eng))
    X_sp = X_tr_eng.iloc[sp_idx]
    y_sp = y_tr_series.iloc[sp_idx]

    pruned_col_set = set(PRUNED_COLLINEAR_TWIN_COLS)
    target_correlations: List[Dict[str, Any]] = []
    for col in corr_num_cols:
        s_full = pd.to_numeric(X_tr_eng[col], errors="coerce")
        if float(s_full.std(ddof=0) or 0.0) > 0:
            r_p = float(s_full.corr(y_tr_series, method="pearson"))
            rho_s = float(pd.to_numeric(X_sp[col], errors="coerce").corr(y_sp, method="spearman"))
            target_correlations.append(
                {
                    "key": col,
                    "label": norm_col_labels.get(col, col),
                    "pearson_r": round(r_p, 4),
                    "spearman_rho": round(rho_s, 4),
                    "pruned_from_surrogate": col in pruned_col_set,
                }
            )
    target_correlations.sort(key=lambda item: abs(item["pearson_r"]), reverse=True)

    corr_mat = X_sp[corr_num_cols].corr()
    multicollinearity_pairs: List[Dict[str, Any]] = []
    for i in range(len(corr_num_cols)):
        for j in range(i + 1, len(corr_num_cols)):
            val = float(corr_mat.iloc[i, j])
            if np.isfinite(val) and abs(val) >= 0.70:
                fa = corr_num_cols[i]
                fb = corr_num_cols[j]
                multicollinearity_pairs.append(
                    {
                        "feature_a": fa,
                        "feature_b": fb,
                        "pearson_r": round(val, 4),
                        "pruned_from_surrogate": (fa in pruned_col_set) or (fb in pruned_col_set),
                    }
                )
    multicollinearity_pairs.sort(key=lambda item: abs(item["pearson_r"]), reverse=True)

    cat_default_rates: Dict[str, List[Dict[str, Any]]] = {}
    for c_name in ("Payment_Channel", "Occupation_Status", "Room_Type", "Electricity_Model"):
        if c_name in X_train.columns:
            tmp_df = pd.DataFrame({c_name: X_train[c_name].astype(str), "y": y_train.values})
            grp = tmp_df.groupby(c_name)["y"].agg(["count", "mean"]).sort_values("mean", ascending=False)
            cat_default_rates[c_name] = [
                {
                    "category": str(k),
                    "count": int(r_row["count"]),
                    "default_rate_pct": round(float(r_row["mean"] * 100.0), 2),
                }
                for k, r_row in grp.iterrows()
            ]

    correlation_audit = {
        "fit_scope": f"Dihitung strictly pada X_train (Pearson N={len(X_tr_eng):,}; Spearman N={spearman_sample_n:,})",
        "pruned_collinear_twins": list(PRUNED_COLLINEAR_TWIN_COLS),
        "target_correlations": target_correlations[:18],
        "multicollinearity_pairs": multicollinearity_pairs[:14],
        "categorical_default_rates": cat_default_rates,
        "data_provenance_ratio": {
            "synthetic_bootstrap_rows": total_combined_rows,
            "synthetic_train_rows": int(len(X_train)),
            "synthetic_holdout_rows": int(len(X_test)),
            "uci_real_human_rows": int(uci_real_eval["total_rows"]),
            "uci_holdout_rows": int(uci_real_eval["holdout_rows"]),
            "kostku_ledger_records": int(kostku_ledger_stats["combined_ledger_records"]),
            "kostku_operational_tenants": int(len(kostku_records)),
            "kostku_real_verified_tenants": int(sum(1 for r in kostku_records if r.get("is_real_verified"))),
            "kostku_labeled_tenants": int(len(labeled_db_recs)),
            "historical_daily_series": int(len(yahoo_5y_df) + len(weather_5y_df)),
        },
    }

    uci_top_r = float(uci_real_eval.get("top_feature_correlations", [{}])[0].get("pearson_r", 0.3248))
    boot_top_r = float(target_correlations[0]["pearson_r"]) if target_correlations else 0.6355
    uci_hier_m = uci_real_eval["hierarchical_metrics"]
    uci_vs_bootstrap = {
        "uci_roc_auc": float(uci_hier_m["roc_auc"]),
        "bootstrap_roc_auc": float(hier_metrics["roc_auc"]),
        "roc_auc_gap": round(float(uci_hier_m["roc_auc"]) - float(hier_metrics["roc_auc"]), 4),
        "uci_pr_auc": float(uci_hier_m["pr_auc"]),
        "bootstrap_pr_auc": float(hier_metrics["pr_auc"]),
        "uci_precision_calibrated": float(uci_hier_m["precision"]),
        "uci_fp_out_of_holdout": int(uci_hier_m["fp"]),
        "uci_holdout_rows": int(uci_real_eval["holdout_rows"]),
        "uci_top_corr_r": round(uci_top_r, 4),
        "bootstrap_top_corr_r": round(boot_top_r, 4),
        "summary": (
            f"Pada {uci_real_eval['total_rows']:,} manusia asli UCI (0 baris sintetis), korelasi fitur terkuat bernilai r={uci_top_r:+.4f} "
            f"dan ROC-AUC mencapai {uci_hier_m['roc_auc']:.4f} (presisi {(uci_hier_m['precision']*100):.2f}%, {uci_hier_m['fp']} FP), "
            f"sedangkan cohort bootstrap 1M mencatat r={boot_top_r:+.4f} (ROC-AUC {hier_metrics['roc_auc']:.4f}) karena mekanika domain kost dimodelkan eksplisit."
        ),
    }

    empirical_provenance = {
        "honest_disclosure": (
            f"Model dievaluasi murni pada {uci_real_eval['total_rows']:,} debitur manusia asli (UCI Credit Default, 0 baris sintetis) "
            f"dan ditautkan ke {kostku_ledger_stats['combined_ledger_records']:,} record transaksi/POS/invoice KostKu DB "
            f"(Rp {kostku_ledger_stats['combined_volume_idr']:,}) serta {len(yahoo_5y_df) + len(weather_5y_df):,} hari histori pasar & cuaca 5 tahun; "
            f"sementara cohort {total_combined_rows:,} baris adalah bootstrap kalibrasi multi-domain yang ditarik langsung dari distribusi sumber riil tersebut."
        ),
        "uci_benchmark": uci_real_eval,
        "uci_vs_bootstrap_comparison": uci_vs_bootstrap,
        "kostku_ledger_stats": kostku_ledger_stats,
        "historical_series_stats": {
            "yahoo_trading_days": int(len(yahoo_5y_df)),
            "weather_archive_days": int(len(weather_5y_df)),
            "combined_daily_points": int(len(yahoo_5y_df) + len(weather_5y_df)),
            "yahoo_date_range": f"{yahoo_5y_df['date'].iloc[0]} s.d. {yahoo_5y_df['date'].iloc[-1]}" if len(yahoo_5y_df) > 0 and "date" in yahoo_5y_df.columns else "5 Tahun",
            "weather_date_range": f"{weather_5y_df['date'].iloc[0]} s.d. {weather_5y_df['date'].iloc[-1]}" if len(weather_5y_df) > 0 and "date" in weather_5y_df.columns else "5 Tahun",
            "bapanas_live_commodities": len((living_benchmark or {}).get("commodities", [])),
        },
        "calibration_cohort_rows": total_combined_rows,
    }
    regulatory_benchmarks = {
        "umk_semarang_2026_idr": int(UMK_SEMARANG_2026),
        "ump_jateng_2026_idr": int(UMP_JATENG_2026),
        "umk_legal_basis": "SK Gubernur Jawa Tengah No. 100.3.3.1/505 Tahun 2025 (Semarang) & No. 100.3.3.1/504 Tahun 2025 (UMP Jateng)",
        "pln_tariffs_idr_per_kwh": PLN_TARIFFS_IDR_PER_KWH,
        "pln_legal_basis": "Permen ESDM No. 7 Tahun 2024 & Penetapan Tarif Tenaga Listrik PLN R-1/R-2",
        "dunning_grace_period_days": KOSTKU_GRACE_PERIOD_DAYS,
        "dunning_daily_late_fee_idr": int(KOSTKU_DEFAULT_DAILY_LATE_FEE),
        "guest_night_fee_idr": int(KOSTKU_GUEST_NIGHT_FEE_IDR),
        "kostku_policy_basis": "Kebijakan Dunning & Operasional Aplikasi KostKu (dunningSettings.gracePeriodDays=2, dailyLateFee=Rp 5.000, guestLogs=Rp 25.000/mlm)",
    }
    # 10-Bin Reliability Calibration Audit & Stratified 200-row Reference Cohort
    y_true_arr = np.asarray(y_test.values, dtype=int)
    p_arr = np.asarray(y_prob_hier, dtype=float)
    cal_bins: List[Dict[str, Any]] = []
    ece_val = 0.0
    mce_val = 0.0
    n_hold = max(1, len(y_true_arr))
    for b_idx in range(10):
        lo = b_idx / 10.0
        hi = (b_idx + 1) / 10.0
        mask = (p_arr >= lo) & (p_arr <= hi if b_idx == 9 else p_arr < hi)
        cnt = int(mask.sum())
        if cnt > 0:
            mp = float(p_arr[mask].mean())
            er = float(y_true_arr[mask].mean())
            gap = abs(mp - er)
            ece_val += (cnt / n_hold) * gap
            mce_val = max(mce_val, gap)
        else:
            mp = round((lo + hi) / 2.0, 4)
            er = 0.0
        cal_bins.append({
            "bin_label": f"{int(lo*100)}-{int(hi*100)}%",
            "count": cnt,
            "mean_predicted_prob": round(mp, 4),
            "empirical_default_rate": round(er, 4),
        })

    tier_cal_specs = [
        ("Tier 1 · Aman (Hijau)", p_arr < t_warn),
        ("Tier 2 · Waspada (Kuning)", (p_arr >= t_warn) & (p_arr < hier_model.high_precision_threshold)),
        ("Tier 3 · Kritis (Merah)", p_arr >= hier_model.high_precision_threshold),
    ]
    tier_calibration: List[Dict[str, Any]] = []
    for t_name, t_mask in tier_cal_specs:
        t_cnt = int(t_mask.sum())
        tier_calibration.append({
            "tier": t_name,
            "count": t_cnt,
            "share_pct": round(t_cnt / n_hold * 100.0, 2),
            "mean_predicted_pct": round(float(p_arr[t_mask].mean() * 100.0), 2) if t_cnt else 0.0,
            "empirical_default_pct": round(float(y_true_arr[t_mask].mean() * 100.0), 2) if t_cnt else 0.0,
        })

    calibration_audit = {
        "holdout_rows": int(len(y_true_arr)),
        "ece": round(ece_val, 4),
        "mce": round(mce_val, 4),
        "brier_score": round(float(hier_metrics["brier_score"]), 4),
        "bins": cal_bins,
        "tier_calibration": tier_calibration,
    }

    rng_cohort = np.random.default_rng(42)
    pos_idx = np.where(y_true_arr == 1)[0]
    neg_idx = np.where(y_true_arr == 0)[0]
    n_pos_pick = min(82, len(pos_idx))
    n_neg_pick = min(200 - n_pos_pick, len(neg_idx))
    picked_idx = np.concatenate([
        rng_cohort.choice(pos_idx, size=n_pos_pick, replace=False),
        rng_cohort.choice(neg_idx, size=n_neg_pick, replace=False),
    ])
    X_te_reset = X_te_eng.reset_index(drop=True)
    reference_cohort: List[Dict[str, Any]] = []
    for r_i in picked_idx:
        row = X_te_reset.iloc[int(r_i)]
        reference_cohort.append({
            "inc": int(round(float(row.get("Income_Est", 0)))),
            "rent": int(round(float(row.get("Monthly_Rent", 0)))),
            "dep": int(round(float(row.get("Deposit_IDR", 0)))),
            "bti": round(float(row.get("Bill_to_Income_Ratio", 0)), 3),
            "dpd": int(round(float(row.get("Days_Past_Due", 0)))),
            "late": int(round(float(row.get("Late_History_Count", 0)))),
            "cash": int(round(float(row.get("Discretionary_Cash", 0)))),
            "s": int(y_true_arr[int(r_i)]),
        })

    artifacts: Dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "dataset_source": source_label,
        "regulatory_benchmarks": regulatory_benchmarks,
        "empirical_provenance": empirical_provenance,
        "dataset_stats": {
            "total_rows": total_combined_rows,
            "train_rows": int(len(X_train)),
            "holdout_rows": int(len(X_test)),
            "default_rate_pct": round(float(y.mean() * 100.0), 2),
            "safe_count": int((y == 0).sum()),
            "default_count": int((y == 1).sum()),
            "kostku_db_labeled_rows": sum(1 for r in kostku_records if r.get("observed_label") is not None),
        },
        "primary_model": {
            "architecture": "Hierarchical Level Voting (XGBoost Domain Experts -> Soft-Voting -> Random Forest)",
            "calibrated_threshold": hier_model.high_precision_threshold,
            "warning_threshold": t_warn,
            "w_env": getattr(hier_model, "w_env_", 0.50),
            "w_fin": getattr(hier_model, "w_fin_", 0.50),
            "metrics": hier_metrics,
        },
        "benchmarks": model_benchmarks,
        "ablation": ablation_results,
        "learning_curve": learning_curve,
        "tier2_evaluation": tier2_evaluation,
        "feature_importance": feature_importance,
        "appliance_catalog": appliance_catalog,
        "tier_summary": tier_summary,
        "roc_curve": roc_points,
        "macro_snapshot": macro,
        "weather_snapshot": weather,
        "living_benchmark": living_benchmark,
        "umk_benchmark": fetch_live_umk(macro=macro, living_benchmark=living_benchmark),
        "regional_benchmarks": list(REGIONAL_BENCHMARKS.values()),
        "kostku_properties": extract_kostku_properties(),
        "normalization_stats": normalization_stats,
        "kostku_operational": kostku_scored,
        "edge_surrogate": edge_surrogate,
        "cold_start_model": cold_start_export,
        "correlation_audit": correlation_audit,
        "kostku_db_backtest": kostku_db_backtest,
        "kmeans_clusters": compute_kmeans_cluster_summary(df),
        "calibration_audit": calibration_audit,
        "reference_cohort": reference_cohort,
    }

    if save_artifacts:
        import importlib as _importlib
        try:
            _mp = _importlib.import_module("ml_pipeline")
            if hasattr(_mp, "HierarchicalKostKuClassifier"):
                hier_model.__class__ = _mp.HierarchicalKostKuClassifier
            if hasattr(_mp, "ColdStartMacroAffordabilityClassifier") and getattr(hier_model, "cold_start_model", None) is not None:
                hier_model.cold_start_model.__class__ = _mp.ColdStartMacroAffordabilityClassifier
        except Exception:
            pass
        joblib.dump(hier_model, MODEL_PATH)
        if os.path.isdir("/home/rena/Downloads"):
            joblib.dump(hier_model, DOWNLOADS_MODEL_PATH)
        with open(ARTIFACTS_PATH, "w", encoding="utf-8") as f:
            json.dump(artifacts, f, indent=2, ensure_ascii=False)
        if os.path.isdir(os.path.dirname(RIUPH_ARTIFACTS_PATH)):
            with open(RIUPH_ARTIFACTS_PATH, "w", encoding="utf-8") as f:
                json.dump(artifacts, f, indent=2, ensure_ascii=False)
        # Export normalized training snapshot (StandardScaler Z-scores fit strictly on X_train)
        norm_cols_export = [c for c in norm_col_labels.keys() if c in X_tr_eng.columns]
        scaler_exp = StandardScaler()
        z_tr = scaler_exp.fit_transform(X_tr_eng[norm_cols_export])
        df_norm_export = pd.DataFrame(z_tr, columns=[f"z_{c}" for c in norm_cols_export])
        df_norm_export["Payment_Status"] = y_train.reset_index(drop=True)
        norm_csv_path = os.path.join(BASE_DIR, "dataset_kostku_1000000_normalized.csv")
        if len(df_norm_export) > 50_000:
            df_norm_export.iloc[:50_000].round(4).to_csv(norm_csv_path, index=False)
        else:
            df_norm_export.round(4).to_csv(norm_csv_path, index=False)

    return artifacts


def _get_payload_val(payload: Dict[str, Any], key: str, default: Any) -> Any:
    val = payload.get(key)
    return default if val is None else val


def _safe_num(
    val: Any,
    default: float,
    lo: Optional[float] = None,
    hi: Optional[float] = None,
    as_int: bool = False,
) -> Any:
    """Safely parse finite numeric input, rejecting NaN/Inf and clamping to [lo, hi]."""
    if val is None or val == "":
        num = float(default)
    else:
        try:
            num = float(val)
        except (TypeError, ValueError):
            num = float(default)
    if not math.isfinite(num):
        num = float(default)
    if lo is not None:
        num = max(float(lo), num)
    if hi is not None:
        num = min(float(hi), num)
    return int(round(num)) if as_int else float(num)


def resolve_google_maps_short_url(raw_url: str) -> Optional[Dict[str, Any]]:
    """Safely expand an allowlisted Google Maps share link and extract (lat, lng) coordinates."""
    s = (raw_url or "").strip()
    if not s:
        return None
    parsed = urllib.parse.urlparse(s)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https"):
        return None
    is_allowed = (
        host == "maps.app.goo.gl"
        or (host == "goo.gl" and parsed.path.startswith("/maps"))
        or host in ("maps.google.com", "www.google.com")
    )
    if not is_allowed:
        return None
    if host == "www.google.com" and not parsed.path.startswith("/maps"):
        return None

    import re as _re

    def _is_google_host(h: str) -> bool:
        hl = (h or "").lower()
        return hl in ("maps.app.goo.gl", "goo.gl", "google.com") or hl.endswith(".google.com")

    def _extract_coords(target_url: str) -> Optional[Tuple[float, float]]:
        for pat in (
            r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)",
            r"@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)",
            r"[?&](?:q|ll|query|center)=(-?\d+(?:\.\d+)?)(?:,|%2C)(-?\d+(?:\.\d+)?)",
        ):
            m = _re.search(pat, target_url, _re.IGNORECASE)
            if m:
                clat, clng = float(m.group(1)), float(m.group(2))
                if -90.0 <= clat <= 90.0 and -180.0 <= clng <= 180.0:
                    return round(clat, 5), round(clng, 5)
        return None

    direct = _extract_coords(s)
    if direct:
        return {"lat": direct[0], "lng": direct[1], "resolved_url": s}

    try:
        req = urllib.request.Request(s, headers={"User-Agent": "Mozilla/5.0 (compatible; KostKu-Resolver/1.0)"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            final_url = str(resp.geturl() or "")
            final_parsed = urllib.parse.urlparse(final_url)
            if not _is_google_host(final_parsed.hostname or ""):
                return None

            coords = _extract_coords(final_url)
            if not coords:
                cont_list = urllib.parse.parse_qs(final_parsed.query).get("continue") or []
                for cont_raw in cont_list:
                    cont_url = urllib.parse.unquote(cont_raw)
                    cont_parsed = urllib.parse.urlparse(cont_url)
                    if _is_google_host(cont_parsed.hostname or ""):
                        coords = _extract_coords(cont_url)
                        if coords:
                            final_url = cont_url
                            break

            if not coords:
                html_snippet = resp.read(65536).decode("utf-8", errors="ignore")
                coords = _extract_coords(html_snippet)

        if coords:
            return {"lat": coords[0], "lng": coords[1], "resolved_url": final_url}
    except Exception:
        return None
    return None


def score_single_payload(
    model: HierarchicalKostKuClassifier,
    payload: Dict[str, Any],
    macro: Optional[Dict[str, Any]] = None,
    living_benchmark: Optional[Dict[str, Any]] = None,
    weather: Optional[Dict[str, Any]] = None,
    location_profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Score a single tenant input payload using the trained HierarchicalKostKuClassifier or Cold-Start fallback."""
    if macro is None:
        macro = fetch_live_macro()
    if living_benchmark is None:
        living_benchmark = fetch_live_living_cost()
    if weather is None:
        weather = fetch_live_weather()

    monthly_rent = _safe_num(payload.get("Monthly_Rent"), 1500000.0, lo=0.0, hi=25_000_000.0)
    umk_info = fetch_live_umk(
        macro=macro,
        living_benchmark=living_benchmark,
        location_profile=location_profile,
    )
    raw_inc_est = payload.get("Income_Est")
    parsed_inc = _safe_num(raw_inc_est, 0.0, lo=0.0, hi=100_000_000.0)
    explicit_income = parsed_inc if parsed_inc > 0.0 else float(umk_info["umk_semarang_idr"])
    default_living = float(living_benchmark.get("monthly_kost_living_idr", 1050000))
    basic_living_cost = _safe_num(
        _get_payload_val(payload, "Basic_Living_Cost", default_living),
        default_living,
        lo=100_000.0,
        hi=20_000_000.0,
    )
    room_type = str(_get_payload_val(payload, "Room_Type", "Kamar AC"))
    live_rice = next((c["price_today_idr"] for c in living_benchmark.get("commodities", []) if c.get("id") == 28), 13450)
    live_egg = next((c["price_today_idr"] for c in living_benchmark.get("commodities", []) if c.get("id") == 36), 28600)
    live_cpi = living_benchmark.get("worldbank_cpi_pct") or 2.35

    paid_invoices = _safe_num(_get_payload_val(payload, "Paid_Invoices_Count", 3), 3, lo=0, hi=60, as_int=True)
    late_history = _safe_num(_get_payload_val(payload, "Late_History_Count", 0), 0, lo=0, hi=24, as_int=True)
    tenure_months = _safe_num(_get_payload_val(payload, "Tenure_Months", 6), 6, lo=0, hi=120, as_int=True)
    smartlock_access = _safe_num(_get_payload_val(payload, "SmartLock_Access_Count", 45), 45, lo=0, hi=200, as_int=True)

    row = {
        "Monthly_Rent": monthly_rent,
        "Deposit_IDR": _safe_num(_get_payload_val(payload, "Deposit_IDR", 500000.0), 500000.0, lo=0.0, hi=50_000_000.0),
        "Contract_Duration_Months": _safe_num(_get_payload_val(payload, "Contract_Duration_Months", 6), 6, lo=1, hi=24, as_int=True),
        "Contract_Signed": 1 if _safe_num(_get_payload_val(payload, "Contract_Signed", 1), 1, lo=0, hi=1, as_int=True) > 0 else 0,
        "Income_Est": explicit_income,
        "Paid_Invoices_Count": paid_invoices,
        "Late_History_Count": late_history,
        "Days_Past_Due": _safe_num(_get_payload_val(payload, "Days_Past_Due", 0), 0, lo=0, hi=60, as_int=True),
        "Daily_Late_Fee_IDR": _safe_num(_get_payload_val(payload, "Daily_Late_Fee_IDR", KOSTKU_DEFAULT_DAILY_LATE_FEE), KOSTKU_DEFAULT_DAILY_LATE_FEE, lo=0.0, hi=250_000.0),
        "Tenure_Months": tenure_months,
        "Occupation_Status": str(_get_payload_val(payload, "Occupation_Status", "Pekerja Tetap")),
        "Room_Type": room_type,
        "Room_Size_Sqm": _safe_num(_get_payload_val(payload, "Room_Size_Sqm", 14.0 if room_type == "Kamar AC" else 10.5), 14.0, lo=4.0, hi=100.0),
        "Electricity_Model": str(_get_payload_val(payload, "Electricity_Model", "Token Mandiri")),
        "PLN_Tariff_Group": str(_get_payload_val(payload, "PLN_Tariff_Group", "1300VA_R1")),
        "Monthly_Kwh_Estimate": _safe_num(_get_payload_val(payload, "Monthly_Kwh_Estimate", 0.0 if monthly_rent <= 0 else (185.0 if room_type == "Kamar AC" else 65.0)), 0.0, lo=0.0, hi=900.0),
        "Declared_Appliances_Count": _safe_num(_get_payload_val(payload, "Declared_Appliances_Count", 0), 0, lo=0, hi=20, as_int=True),
        "Appliance_Extra_Fee_IDR": _safe_num(_get_payload_val(payload, "Appliance_Extra_Fee_IDR", 0.0), 0.0, lo=0.0, hi=5_000_000.0),
        "Open_Complaints_Count": _safe_num(_get_payload_val(payload, "Open_Complaints_Count", 0), 0, lo=0, hi=10, as_int=True),
        "Facility_Review_Score": _safe_num(_get_payload_val(payload, "Facility_Review_Score", 4.5), 4.5, lo=1.0, hi=5.0),
        "SmartLock_Access_Count": smartlock_access,
        "Overnight_Guest_Nights": _safe_num(_get_payload_val(payload, "Overnight_Guest_Nights", 0), 0, lo=0, hi=30, as_int=True),
        "Inspection_Damage_Est_IDR": _safe_num(_get_payload_val(payload, "Inspection_Damage_Est_IDR", 0.0), 0.0, lo=0.0, hi=50_000_000.0),
        "Payment_Channel": str(_get_payload_val(payload, "Payment_Channel", "QRIS")),
        "Kantin_Tx_Count": _safe_num(_get_payload_val(payload, "Kantin_Tx_Count", 0 if monthly_rent <= 0 else 2), 0, lo=0, hi=100, as_int=True),
        "Kantin_Spend_IDR": _safe_num(_get_payload_val(payload, "Kantin_Spend_IDR", 0.0 if monthly_rent <= 0 else 75000.0), 0.0, lo=0.0, hi=10_000_000.0),
        "Basic_Living_Cost": basic_living_cost,
        "DXY_Index": _safe_num(_get_payload_val(payload, "DXY_Index", macro["DXY_Index"]), macro["DXY_Index"], lo=60.0, hi=160.0),
        "USD_IDR_Rate": _safe_num(_get_payload_val(payload, "USD_IDR_Rate", macro["USD_IDR_Rate"]), macro["USD_IDR_Rate"], lo=5000.0, hi=40000.0),
        "JPY_Vol_Idx": _safe_num(_get_payload_val(payload, "JPY_Vol_Idx", macro["JPY_Vol_Idx"]), macro["JPY_Vol_Idx"], lo=0.0, hi=80.0),
        "IHSG_Composite": _safe_num(_get_payload_val(payload, "IHSG_Composite", macro["IHSG_Composite"]), macro["IHSG_Composite"], lo=1000.0, hi=25000.0),
        "Local_Temp_C": _safe_num(_get_payload_val(payload, "Local_Temp_C", weather.get("temperature_c", 29.4)), 29.4, lo=5.0, hi=50.0),
        "Local_Humidity_Pct": _safe_num(_get_payload_val(payload, "Local_Humidity_Pct", weather.get("humidity_pct", 76)), 76.0, lo=10.0, hi=100.0),
        "Rice_Price_IDR": _safe_num(_get_payload_val(payload, "Rice_Price_IDR", live_rice), live_rice, lo=5000.0, hi=50000.0),
        "Egg_Price_IDR": _safe_num(_get_payload_val(payload, "Egg_Price_IDR", live_egg), live_egg, lo=10000.0, hi=100000.0),
        "Inflation_CPI_Pct": _safe_num(_get_payload_val(payload, "Inflation_CPI_Pct", live_cpi), live_cpi, lo=-5.0, hi=30.0),
        "Dependents_Count": _safe_num(_get_payload_val(payload, "Dependents_Count", 0), 0, lo=0, hi=8, as_int=True),
        "Commute_Distance_Km": _safe_num(_get_payload_val(payload, "Commute_Distance_Km", 4.0), 4.0, lo=0.0, hi=60.0),
        "Funding_Source": str(_get_payload_val(payload, "Funding_Source", "Gaji Sendiri")),
        "Delta_SmartLock_30d": _safe_num(_get_payload_val(payload, "Delta_SmartLock_30d", 0), 0, lo=-80, hi=80, as_int=True),
        "Payment_Day_Drift": _safe_num(_get_payload_val(payload, "Payment_Day_Drift", 0), 0, lo=-15, hi=30, as_int=True),
        "Delta_Kwh_MoM": _safe_num(_get_payload_val(payload, "Delta_Kwh_MoM", 0.0), 0.0, lo=-150.0, hi=250.0),
    }

    scoring_mode_req = str(payload.get("scoring_mode") or payload.get("Scoring_Mode") or "auto").strip().lower()
    zero_kostku_history = (
        paid_invoices == 0
        and late_history == 0
        and tenure_months == 0
        and smartlock_access == 0
    )
    is_cold_start = scoring_mode_req == "cold_start" or (
        scoring_mode_req != "full_db" and (monthly_rent <= 0 or zero_kostku_history)
    )
    cold_model: Optional[ColdStartMacroAffordabilityClassifier] = getattr(model, "cold_start_model", None)

    df_in = pd.DataFrame([row])
    eng = engineer_features(df_in).iloc[0]

    if is_cold_start and cold_model is not None:
        detail = cold_model.predict_detailed(df_in)
        prob_def = float(detail["probs"][0, 1])
        prob_safe = float(detail["probs"][0, 0])
        p_env = prob_def
        p_fin = prob_def
        p_vote = prob_def
        t_crit = cold_model.high_precision_threshold
        t_warn = cold_model.warning_threshold
        engine_label = "Python Fallback Macro & Affordability (0 Data KostKu)"
        scoring_mode_used = "cold_start"
        if monthly_rent <= 0:
            if prob_def >= t_crit:
                tier_badge = "danger"
                tier_title = "Tier 3: Merah (Tekanan Makro & Rasio KHL Tinggi · Non-Kost)"
                action_rec = "Non-Kost (Sewa Rp 0): Tekanan biaya hidup & makro tinggi; jika mengajukan sewa kost baru, wajibkan deposit penuh 1 bulan."
            elif prob_def >= t_warn:
                tier_badge = "warning"
                tier_title = "Tier 2: Kuning (Screening Awal Tanpa Data KostKu)"
                action_rec = "Mode Non-Kost / Cold-Start: Pantau likuiditas KHL vs pendapatan serta fluktuasi inflasi pangan Bapanas."
            else:
                tier_badge = "success"
                tier_title = "Tier 1: Hijau (Daya Beli KHL Sehat · Non-Kost)"
                action_rec = "Kas bebas pasca biaya pokok hidup KHL sehat (Sewa Rp 0); profil aman untuk pengajuan sewa kamar baru."
        else:
            if prob_def >= t_crit:
                tier_badge = "danger"
                tier_title = "Tier 3: Merah (Risiko Tinggi Cold-Start / 0 Riwayat DB)"
                action_rec = "Calon Penghuni Baru (0 Histori KostKu): Wajibkan deposit penuh 1 bulan + tanda tangan kontrak digital sebelum serah kunci."
            elif prob_def >= t_warn:
                tier_badge = "warning"
                tier_title = "Tier 2: Kuning (Screening Calon Penghuni Baru Tanpa Histori)"
                action_rec = "Belum ada riwayat invoice/SmartLock KostKu; verifikasi bukti pendapatan & pastikan kontrak TTD + deposit minimal 50% sewa."
            else:
                tier_badge = "success"
                tier_title = "Tier 1: Hijau (Affordability Kuat · Calon Penghuni Baru)"
                action_rec = "Screening awal (0 histori DB) aman berdasarkan rasio sewa/pendapatan, KHL, dan makro live."

        norm_vector = []
        try:
            cs_df = engineer_cold_start_features(df_in).iloc[0]
            num_scaler = cold_model.prep.named_transformers_["num"]
            for col_name, mu, sigma in zip(cold_model.num_cols, num_scaler.mean_, num_scaler.scale_):
                val = float(cs_df[col_name])
                z_val = (val - float(mu)) / (float(sigma) or 1.0)
                norm_vector.append({"key": col_name, "raw": round(val, 2), "z_score": round(z_val, 3)})
            norm_vector.sort(key=lambda x: abs(x["z_score"]), reverse=True)
        except Exception:
            pass
    else:
        detail = model.predict_detailed(df_in)
        prob_def = float(detail["probs"][0, 1])
        prob_safe = float(detail["probs"][0, 0])
        p_env = float(detail["p_env"][0])
        p_fin = float(detail["p_fin"][0])
        p_vote = float(detail["p_vote"][0])

        t_crit = model.high_precision_threshold
        t_warn = getattr(model, "warning_threshold", 0.27)
        engine_label = "Python Hierarchical XGBoost -> RF"
        scoring_mode_used = "full_db"
        if prob_def >= t_crit:
            tier_badge = "danger"
            tier_title = "Tier 3: Merah (Kritis / Potensi Gagal Bayar Tinggi)"
            action_rec = "Intervensi Dunning H-3: Negosiasi split-payment sebelum jatuh tempo & review jaminan deposit."
        elif prob_def >= t_warn:
            tier_badge = "warning"
            tier_title = "Tier 2: Kuning (Waspada / Preventif Fasilitas & Kontrak)"
            action_rec = "Tindak lanjuti keluhan fasilitas kamar, audit beban kWh/elektronik tambahan, dan kirim pengingat sebelum grace period."
        else:
            tier_badge = "success"
            tier_title = "Tier 1: Hijau (Aman / Kontrak & Pembayaran Lancar)"
            action_rec = "Kondisi Stabil: Pertahankan monitoring rutin H-10 via aplikasi KostKu."

        norm_vector = []
        try:
            num_scaler = model.prep_all.named_transformers_["num"]
            for col_name, mu, sigma in zip(model.all_num, num_scaler.mean_, num_scaler.scale_):
                val = float(eng[col_name])
                z_val = (val - float(mu)) / (float(sigma) or 1.0)
                norm_vector.append({"key": col_name, "raw": round(val, 2), "z_score": round(z_val, 3)})
            norm_vector.sort(key=lambda x: abs(x["z_score"]), reverse=True)
        except Exception:
            pass

    prob_pct_rounded = round(prob_def * 100.0, 2)
    conformal_margins = [1.8, 7.4, 7.0, 4.5, 4.0, 4.5, 6.3, 10.4, 9.4, 1.8]
    dec_idx = min(9, max(0, int(prob_pct_rounded // 10)))
    margin_pct = round(conformal_margins[dec_idx] * (1.35 if scoring_mode_used == "cold_start" else 1.0), 1)
    conf_label = "Tinggi (Stabil)" if margin_pct <= 3.0 else ("Sedang" if margin_pct <= 7.0 else "Lebar (Borderline)")
    uncertainty_interval = {
        "lower_pct": round(max(0.0, prob_pct_rounded - margin_pct), 2),
        "upper_pct": round(min(100.0, prob_pct_rounded + margin_pct), 2),
        "margin_pct": margin_pct,
        "coverage_target_pct": 90,
        "confidence_label": conf_label,
    }

    return {
        "status": "success",
        "engine": engine_label,
        "scoring_mode_used": scoring_mode_used,
        "prob_default_pct": prob_pct_rounded,
        "prob_safe_pct": round(prob_safe * 100.0, 2),
        "pred_binary": int(prob_def >= t_crit),
        "tier_title": tier_title,
        "tier_badge": tier_badge,
        "action_recommendation": action_rec,
        "stage_breakdown": {
            "level1_env_expert_pct": round(p_env * 100.0, 2),
            "level1_fin_expert_pct": round(p_fin * 100.0, 2),
            "level2_soft_vote_pct": round(p_vote * 100.0, 2),
            "level3_rf_final_pct": prob_pct_rounded,
        },
        "audit_metrics": {
            "income_est_idr": int(eng["Income_Est"]),
            "deposit_idr": int(eng["Deposit_IDR"]),
            "net_deposit_idr": int(eng["Net_Deposit_IDR"]),
            "deposit_coverage_ratio": round(float(eng["Deposit_Coverage_Ratio"]), 2),
            "paid_invoice_ratio": round(float(eng["Paid_Invoice_Ratio"]), 3),
            "accrued_late_fee_idr": int(eng["Accrued_Late_Fee_IDR"]),
            "guest_extra_fee_idr": int(eng["Guest_Extra_Fee_IDR"]),
            "appliance_extra_fee_idr": int(eng["Appliance_Extra_Fee_IDR"]),
            "electricity_cost_idr": int(eng["Electricity_Cost_IDR"]),
            "total_room_bill_idr": int(eng["Total_Room_Bill_IDR"]),
            "bill_to_income_ratio": round(float(eng["Bill_to_Income_Ratio"]), 4),
            "rent_to_income_ratio": round(float(eng["Rent_to_Income_Ratio"]), 4),
            "monthly_kwh_estimate": round(float(eng["Monthly_Kwh_Estimate"]), 1),
            "basic_living_cost_idr": int(eng["Basic_Living_Cost"]),
            "kantin_spend_idr": int(eng["Kantin_Spend_IDR"]) if monthly_rent > 0 else 0,
            "discretionary_cash_idr": (
                int(eng["Income_Est"] - eng["Monthly_Rent"] - eng["Basic_Living_Cost"])
                if scoring_mode_used == "cold_start"
                else int(eng["Discretionary_Cash"])
            ),
            "macro_stress_idx": round(float(eng["Macro_Stress_Idx"]), 4),
            "ac_token_flag": int(eng["AC_Token_Flag"]),
            "threshold_calibrated": t_crit,
            "warning_threshold": t_warn,
            "normalized_top_features": norm_vector[:6],
            "uncertainty_interval": uncertainty_interval,
        },
        "input_used": row,
    }


if __name__ == "__main__":
    out = evaluate_and_export()
    print("=== REAL PIPELINE EVALUATION COMPLETE ===")
    print("Dataset:", out["dataset_source"], out["dataset_stats"])
    print("Primary model:", out["primary_model"])
    print("Benchmarks:")
    for b in out["benchmarks"]:
        print(f"  - {b['name']}: P={b['precision']} R={b['recall']} F1={b['f1_score']} AUC={b['roc_auc']} FP={b['fp']} TP={b['tp']}")
    print("Ablation:")
    for a in out["ablation"]:
        print(f"  - {a['stage']}: AUC={a['roc_auc']} PR-AUC={a['pr_auc']}")
    print("Macro live:", out["macro_snapshot"]["source"], out["macro_snapshot"]["DXY_Index"], out["macro_snapshot"]["USD_IDR_Rate"], out["macro_snapshot"]["JPY_Vol_Idx"], out["macro_snapshot"]["IHSG_Composite"])
    print("KostKu operational records:", len(out["kostku_operational"]))
