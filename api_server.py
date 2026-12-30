"""
Real-Time Flask API Server for KostKu Data Mining Engine.
Serves live macroeconomic telemetry, Hierarchical XGBoost-RF predictions,
real KostKu operational tenant scoring (db.json), and live CSV dataset retraining.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import re
import secrets
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import joblib
import jwt
import pandas as pd
from flask import Flask, jsonify, request

from ml_pipeline import (
    ARTIFACTS_PATH,
    DEFAULT_DATASET_PATH,
    LEGACY_REQUIRED_FEATURE_COLUMNS,
    MODEL_PATH,
    REQUIRED_FEATURE_COLUMNS,
    ColdStartMacroAffordabilityClassifier,
    HierarchicalKostKuClassifier,
    build_realtime_training_dataframe,
    ensure_bpjs_and_visit_columns,
    evaluate_and_export,
    extract_kostku_operational_records,
    extract_kostku_properties,
    fetch_live_living_cost,
    fetch_live_macro,
    fetch_live_umk,
    fetch_live_weather,
    resolve_google_maps_short_url,
    resolve_live_bapanas_city,
    resolve_location_profile,
    score_single_payload,
)

app = Flask(__name__)

_STATE: Dict[str, Any] = {
    "model": None,
    "artifacts": None,
}


def _load_or_init_state() -> None:
    if _STATE["model"] is None:
        # Backward compatibility if any artifact was pickled from __main__
        import sys as _sys
        _main_mod = _sys.modules.get("__main__")
        if _main_mod is not None:
            setattr(_main_mod, "HierarchicalKostKuClassifier", HierarchicalKostKuClassifier)
            setattr(_main_mod, "ColdStartMacroAffordabilityClassifier", ColdStartMacroAffordabilityClassifier)
        if os.path.exists(MODEL_PATH):
            try:
                _STATE["model"] = joblib.load(MODEL_PATH)
            except Exception as exc:
                print(f"[api_server] Failed loading {MODEL_PATH}: {exc}")
                traceback.print_exc()
                _STATE["model"] = None
        if os.path.exists(ARTIFACTS_PATH):
            with open(ARTIFACTS_PATH, "r", encoding="utf-8") as f:
                _STATE["artifacts"] = json.load(f)
        if _STATE["model"] is None or _STATE["artifacts"] is None:
            _STATE["artifacts"] = evaluate_and_export()
            _STATE["model"] = joblib.load(MODEL_PATH)


@app.after_request
def add_cors_headers(response):
    origin = (request.headers.get("Origin") or "").strip()
    allowed_origins = {
        "https://riuph.me",
        "https://www.riuph.me",
        "https://kostku.riuph.me",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    }
    if origin and (
        origin in allowed_origins
        or re.fullmatch(r"https://[a-z0-9-]+\.riuph-web\.pages\.dev", origin)
    ):
        response.headers["Access-Control-Allow-Origin"] = origin
    response.headers["Vary"] = "Origin"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Admin-Token"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


MAX_CSV_BYTES = 5 * 1024 * 1024
MAX_CSV_ROWS = 100_000
MAX_PREDICT_BODY_BYTES = 64 * 1024
MAX_LOG_BODY_BYTES = 64 * 1024
MAX_MAPS_URL_CHARS = 1024
MAX_CHAT_BODY_BYTES = 32 * 1024
MAX_CHAT_QUESTION_CHARS = 600
PRIVATE_CHAT_ANALYTICS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "chat_analytics.jsonl"
)
_CHAT_ANALYTICS_LOCK = threading.Lock()
_VERIFICATION_LOG_LOCK = threading.Lock()
_ADMIN_TOKEN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".admin_token")
_RATE_LIMIT_BUCKETS: Dict[str, deque] = defaultdict(deque)


def _sanitize_csv_filename(raw_name: Any) -> str:
    base = os.path.basename(str(raw_name or "")).strip()
    base = re.sub(r"[^A-Za-z0-9._ -]", "_", base).lstrip(". ").strip()
    return base[:120] if base else "uploaded_dataset.csv"


def _get_admin_token() -> str:
    env_tok = (os.environ.get("KOSTKU_ML_ADMIN_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    if os.path.isfile(_ADMIN_TOKEN_PATH):
        try:
            with open(_ADMIN_TOKEN_PATH, "r", encoding="utf-8") as fh:
                tok = fh.read().strip()
            if len(tok) >= 16:
                return tok
        except Exception:
            pass
    tok = secrets.token_hex(32)
    try:
        fd = os.open(_ADMIN_TOKEN_PATH, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(tok + "\n")
    except Exception:
        pass
    return tok


def _require_admin_auth():
    expected = _get_admin_token()
    provided = (request.headers.get("X-Admin-Token") or "").strip()
    if not provided:
        auth_hdr = (request.headers.get("Authorization") or "").strip()
        if auth_hdr.lower().startswith("bearer "):
            provided = auth_hdr[7:].strip()
    if not provided or not hmac.compare_digest(provided, expected):
        return (
            jsonify(
                {
                    "status": "error",
                    "message": "Unauthorized: X-Admin-Token admin valid diperlukan untuk operasi ini.",
                }
            ),
            401,
        )
    return None


def _check_rate_limit(bucket: str, max_hits: int = 10, window_sec: int = 60):
    cf_ip = (request.headers.get("CF-Connecting-IP") or "").strip()
    xff_ip = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    client_ip = cf_ip or xff_ip or request.remote_addr or "local"
    key = f"{bucket}:{client_ip}"
    now = time.monotonic()
    q = _RATE_LIMIT_BUCKETS[key]
    while q and now - q[0] > window_sec:
        q.popleft()
    if len(q) >= max_hits:
        retry_msg = f"Terlalu banyak permintaan pada {bucket}. Coba lagi dalam {window_sec} detik."
        return (
            jsonify(
                {
                    "status": "error",
                    "message": retry_msg,
                    "answer": retry_msg,
                }
            ),
            429,
        )
    q.append(now)
    return None


@app.route("/api/health", methods=["GET"])
def api_health():
    _load_or_init_state()
    art = _STATE["artifacts"]
    return jsonify(
        {
            "status": "ok",
            "engine": "Python Hierarchical XGBoost -> RF",
            "dataset_source": art.get("dataset_source"),
            "total_rows": art.get("dataset_stats", {}).get("total_rows"),
            "calibrated_threshold": _STATE["model"].high_precision_threshold,
            "generated_at": art.get("generated_at"),
        }
    )


@app.route("/api/macro/live", methods=["GET"])
def api_macro_live():
    force = request.args.get("force", "0") == "1"
    region = request.args.get("region")
    label = request.args.get("label")
    raw_lat = request.args.get("lat")
    raw_lng = request.args.get("lng")
    try:
        lat_val = float(raw_lat) if raw_lat not in (None, "") else None
        lng_val = float(raw_lng) if raw_lng not in (None, "") else None
    except ValueError:
        lat_val, lng_val = None, None
    loc = resolve_location_profile(region=region, lat=lat_val, lng=lng_val, label=label)
    if not region or (
        lat_val is not None
        and lng_val is not None
        and (abs(lat_val - float(loc["lat"])) > 0.05 or abs(lng_val - float(loc["lng"])) > 0.05)
    ):
        b_cid, b_cname = resolve_live_bapanas_city(
            int(loc["province_id"]),
            float(loc["lat"]),
            float(loc["lng"]),
            default_city_id=loc.get("city_id"),
            default_city_name=loc.get("city_name"),
        )
    else:
        b_cid, b_cname = loc.get("city_id"), loc.get("city_name")
        if not region and lat_val is not None and lng_val is not None:
            b_cid, b_cname = resolve_live_bapanas_city(
                int(loc["province_id"]),
                float(loc["lat"]),
                float(loc["lng"]),
                default_city_id=loc.get("city_id"),
                default_city_name=loc.get("city_name"),
            )

    loc["city_id"] = b_cid
    loc["city_name"] = b_cname
    macro = fetch_live_macro(force=force)
    weather = fetch_live_weather(
        force=force,
        lat=loc["lat"],
        lng=loc["lng"],
        location_label=loc["label"],
    )
    living = fetch_live_living_cost(
        force=force,
        province_id=int(loc["province_id"]),
        city_id=b_cid,
        city_name=b_cname,
        region_label=f"{loc['province']} · {b_cname or loc['label']}",
    )
    umk = fetch_live_umk(
        macro=macro,
        living_benchmark=living,
        force=force,
        location_profile=loc,
    )
    nearby = [
        p
        for p in extract_kostku_properties(lat=float(loc["lat"]), lng=float(loc["lng"]))
        if (p.get("distance_km") or 9999.0) <= 35.0
    ][:6]
    return jsonify(
        {
            "status": "success",
            "location": loc,
            "macro": macro,
            "weather": weather,
            "living_benchmark": living,
            "umk_benchmark": umk,
            "nearby_properties": nearby,
        }
    )


@app.route("/api/kostku/properties", methods=["GET"])
def api_kostku_properties():
    raw_lat = request.args.get("lat")
    raw_lng = request.args.get("lng")
    try:
        lat_val = float(raw_lat) if raw_lat not in (None, "") else None
        lng_val = float(raw_lng) if raw_lng not in (None, "") else None
    except ValueError:
        lat_val, lng_val = None, None
    props = extract_kostku_properties(lat=lat_val, lng=lng_val)
    return jsonify({"status": "success", "count": len(props), "properties": props})


@app.route("/api/diagnostics", methods=["GET"])
def api_diagnostics():
    _load_or_init_state()
    art = dict(_STATE["artifacts"])
    art["macro_snapshot"] = fetch_live_macro()
    art["weather_snapshot"] = fetch_live_weather()
    art["living_benchmark"] = fetch_live_living_cost()
    art["umk_benchmark"] = fetch_live_umk(
        macro=art["macro_snapshot"],
        living_benchmark=art["living_benchmark"],
    )
    return jsonify(art)


@app.route("/api/kostku/tenants", methods=["GET", "OPTIONS"])
def api_kostku_tenants():
    if request.method == "OPTIONS":
        return ("", 204)
    auth_err = _require_admin_auth()
    if auth_err is not None:
        return auth_err
    rl_err = _check_rate_limit("kostku_tenants", max_hits=15, window_sec=60)
    if rl_err is not None:
        return rl_err
    _load_or_init_state()
    macro = fetch_live_macro()
    weather = fetch_live_weather()
    living = fetch_live_living_cost()
    recs = extract_kostku_operational_records(macro=macro, weather=weather, living_benchmark=living)
    model = _STATE["model"]
    t_crit = model.high_precision_threshold
    t_warn = getattr(model, "warning_threshold", 0.27)
    scored = []
    if recs:
        df_ops = pd.DataFrame([r["features"] for r in recs])
        detail = model.predict_detailed(df_ops)
        for i, rec in enumerate(recs):
            p_def = float(detail["probs"][i, 1])
            p_env = float(detail["p_env"][i])
            p_fin = float(detail["p_fin"][i])
            if p_def >= t_crit:
                tier, sev = "Tier 3: Kritis", "danger"
                action = "Negosiasi split-payment H-7 & tindak lanjuti tagihan tertunggak."
            elif p_def >= t_warn:
                tier, sev = "Tier 2: Waspada", "warning"
                action = "Periksa keluhan fasilitas kamar (AC/air) & kirim pengingat ramah H-10."
            else:
                tier, sev = "Tier 1: Aman", "success"
                action = "Stabil; pertahankan layanan rutin & monitoring H-10."
            scored.append(
                {
                    **rec,
                    "prob_default_pct": round(p_def * 100.0, 2),
                    "p_env_pct": round(p_env * 100.0, 2),
                    "p_fin_pct": round(p_fin * 100.0, 2),
                    "tier": tier,
                    "severity": sev,
                    "action": action,
                }
            )
    return jsonify(
        {
            "status": "success",
            "count": len(scored),
            "tenants": scored,
            "macro_snapshot": macro,
            "weather_snapshot": weather,
            "living_benchmark": living,
            "umk_benchmark": fetch_live_umk(macro=macro, living_benchmark=living),
        }
    )


@app.route("/api/train/realtime", methods=["POST", "OPTIONS"])
def api_train_realtime():
    if request.method == "OPTIONS":
        return ("", 204)
    auth_err = _require_admin_auth()
    if auth_err is not None:
        return auth_err
    rl_err = _check_rate_limit("train_realtime", max_hits=3, window_sec=120)
    if rl_err is not None:
        return rl_err
    _load_or_init_state()
    try:
        base_df, meta = build_realtime_training_dataframe(include_db_labeled=True)
        extra_df = meta.get("extra_train_df")
        total_rows = meta["base_rows"] + meta["kostku_db_labeled_rows"]
        src_label = (
            f"dataset_kostku_1000000.csv + {meta['kostku_db_labeled_rows']} KostKu DB Labeled "
            f"(Live Macro + Semarang Weather)"
        )
        artifacts = evaluate_and_export(
            df=base_df,
            source_label=src_label,
            save_artifacts=True,
            extra_train_df=extra_df,
        )
        _STATE["artifacts"] = artifacts
        _STATE["model"] = joblib.load(MODEL_PATH)
        return jsonify(
            {
                "status": "success",
                "message": (
                    f"Model dilatih ulang real-time dengan {total_rows} baris "
                    f"({meta['base_rows']} base + {meta['kostku_db_labeled_rows']} record berlabel DB KostKu) "
                    f"dan telemetri makro/cuaca live."
                ),
                "artifacts": artifacts,
            }
        )
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"status": "error", "message": str(exc)}), 400


@app.route("/api/maps/resolve", methods=["GET"])
def api_maps_resolve():
    rl_err = _check_rate_limit("maps_resolve", max_hits=30, window_sec=60)
    if rl_err is not None:
        return rl_err
    raw_url = request.args.get("url", "").strip()
    if len(raw_url) > MAX_MAPS_URL_CHARS:
        return jsonify({"status": "error", "message": "Panjang URL Google Maps melebihi batas maksimal 1024 karakter."}), 400
    resolved = resolve_google_maps_short_url(raw_url)
    if not resolved:
        return (
            jsonify(
                {
                    "status": "error",
                    "message": "Link Google Maps tidak valid atau domain tidak diizinkan (gunakan link maps.app.goo.gl / google.com/maps dengan koordinat).",
                }
            ),
            400,
        )
    loc = resolve_location_profile(lat=resolved["lat"], lng=resolved["lng"])
    return jsonify({"status": "success", **resolved, "location": loc})


@app.route("/api/predict", methods=["POST", "OPTIONS"])
def api_predict():
    if request.method == "OPTIONS":
        return ("", 204)
    rl_err = _check_rate_limit("predict", max_hits=60, window_sec=60)
    if rl_err is not None:
        return rl_err
    if request.content_length is not None and request.content_length > MAX_PREDICT_BODY_BYTES:
        return jsonify({"status": "error", "message": "Ukuran payload prediksi melebihi batas maksimal 64 KB."}), 413
    _load_or_init_state()
    try:
        payload = request.get_json(silent=True) or request.form.to_dict()
        region = payload.get("region")
        raw_lat = payload.get("lat")
        raw_lng = payload.get("lng")
        label = payload.get("label")
        try:
            lat_val = float(raw_lat) if raw_lat not in (None, "") else None
            lng_val = float(raw_lng) if raw_lng not in (None, "") else None
        except (TypeError, ValueError):
            lat_val, lng_val = None, None
        loc = resolve_location_profile(region=region, lat=lat_val, lng=lng_val, label=label)

        inline_keys = (
            "DXY_Index",
            "USD_IDR_Rate",
            "JPY_Vol_Idx",
            "IHSG_Composite",
            "Local_Temp_C",
            "Local_Humidity_Pct",
            "Basic_Living_Cost",
            "Rice_Price_IDR",
            "Egg_Price_IDR",
            "Inflation_CPI_Pct",
        )
        has_inline_telemetry = all(
            payload.get(k) not in (None, "") for k in inline_keys
        ) and float(payload.get("Income_Est") or 0) > 0

        if has_inline_telemetry:
            macro = {
                "DXY_Index": float(payload["DXY_Index"]),
                "USD_IDR_Rate": float(payload["USD_IDR_Rate"]),
                "JPY_Vol_Idx": float(payload["JPY_Vol_Idx"]),
                "IHSG_Composite": float(payload["IHSG_Composite"]),
                "source": "Inline UI Telemetry Cache",
                "live": True,
            }
            weather = {
                "location": loc["label"],
                "latitude": loc["lat"],
                "longitude": loc["lng"],
                "temperature_c": float(payload["Local_Temp_C"]),
                "humidity_pct": float(payload["Local_Humidity_Pct"]),
                "source": f"Inline Weather ({loc['label']})",
                "live": True,
            }
            living = {
                "monthly_kost_living_idr": float(payload["Basic_Living_Cost"]),
                "worldbank_cpi_pct": float(payload["Inflation_CPI_Pct"]),
                "commodities": [
                    {"id": 28, "price_today_idr": float(payload["Rice_Price_IDR"])},
                    {"id": 36, "price_today_idr": float(payload["Egg_Price_IDR"])},
                ],
                "live": True,
            }
        else:
            macro = fetch_live_macro()
            weather = fetch_live_weather(lat=loc["lat"], lng=loc["lng"], location_label=loc["label"])
            living = fetch_live_living_cost(
                province_id=int(loc["province_id"]),
                city_id=loc.get("city_id"),
                city_name=loc.get("city_name"),
                region_label=f"{loc['province']} · {loc.get('city_name') or loc['label']}",
            )
        res = score_single_payload(
            _STATE["model"],
            payload,
            macro=macro,
            living_benchmark=living,
            weather=weather,
            location_profile=loc,
        )
        return jsonify(res)
    except Exception as exc:
        return jsonify({"status": "error", "message": str(exc)}), 400


@app.route("/api/train/csv", methods=["POST", "OPTIONS"])
def api_train_csv():
    if request.method == "OPTIONS":
        return ("", 204)
    auth_err = _require_admin_auth()
    if auth_err is not None:
        return auth_err
    rl_err = _check_rate_limit("train_csv", max_hits=6, window_sec=120)
    if rl_err is not None:
        return rl_err
    if request.content_length is not None and request.content_length > MAX_CSV_BYTES:
        return jsonify({"status": "error", "message": "Ukuran payload CSV melebihi batas maksimal 5 MB."}), 413
    _load_or_init_state()
    try:
        source_name = "uploaded_dataset.csv"
        if "file" in request.files:
            f = request.files["file"]
            source_name = _sanitize_csv_filename(f.filename or source_name)
            raw_bytes = f.read(MAX_CSV_BYTES + 1)
            if len(raw_bytes) > MAX_CSV_BYTES:
                return jsonify({"status": "error", "message": "Ukuran file CSV melebihi batas maksimal 5 MB."}), 413
            try:
                raw_text = raw_bytes.decode("utf-8-sig")
            except UnicodeDecodeError:
                return jsonify({"status": "error", "message": "Encoding file CSV tidak valid (wajib UTF-8)."}), 400
        else:
            body = request.get_json(silent=True) or {}
            raw_text = str(body.get("csv_text") or "")
            if len(raw_text.encode("utf-8", errors="ignore")) > MAX_CSV_BYTES:
                return jsonify({"status": "error", "message": "Ukuran teks CSV melebihi batas maksimal 5 MB."}), 413
            source_name = _sanitize_csv_filename(body.get("filename") or source_name)

        if "\x00" in raw_text:
            return jsonify({"status": "error", "message": "File CSV mengandung karakter null tidak valid."}), 400
        if not raw_text.strip():
            return jsonify({"status": "error", "message": "File CSV kosong."}), 400

        try:
            df = pd.read_csv(io.StringIO(raw_text))
        except pd.errors.ParserError:
            return jsonify({"status": "error", "message": "Format CSV rusak atau tidak dapat di-parse."}), 400
        if len(df) > MAX_CSV_ROWS:
            return jsonify({"status": "error", "message": f"Jumlah baris CSV melebihi batas maksimal {MAX_CSV_ROWS:,} baris."}), 413
        for col in df.select_dtypes(include=["object"]).columns:
            def _clean_cell(val: Any) -> Any:
                if not isinstance(val, str):
                    return val
                s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", val)
                if s and s[0] in ("=", "+", "@") and not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)?", s):
                    s = s.lstrip("=+@")
                return s
            df[col] = df[col].map(_clean_cell)
        required = LEGACY_REQUIRED_FEATURE_COLUMNS + ["Payment_Status"]
        missing = [c for c in required if c not in df.columns]
        if missing:
            return (
                jsonify(
                    {
                        "status": "error",
                        "message": f"Kolom wajib tidak ditemukan: {', '.join(missing)}",
                        "required_columns": REQUIRED_FEATURE_COLUMNS + ["Payment_Status"],
                    }
                ),
                400,
            )
        df = ensure_bpjs_and_visit_columns(df)
        if len(df) < 50:
            return (
                jsonify(
                    {
                        "status": "error",
                        "message": f"Minimal 50 baris data diperlukan untuk stratified 80:20 split (diterima {len(df)} baris).",
                    }
                ),
                400,
            )
        target_series = pd.to_numeric(df["Payment_Status"], errors="coerce").dropna()
        target_bin = (target_series >= 1).astype(int)
        class_counts = target_bin.value_counts().to_dict()
        if len(class_counts) < 2 or min(class_counts.values()) < 5:
            return (
                jsonify(
                    {
                        "status": "error",
                        "message": f"Kolom Payment_Status wajib memiliki minimal 2 kelas (0=Lunas, 1=Nunggak) masing-masing ≥ 5 baris untuk stratified split (ditemukan: {class_counts}).",
                    }
                ),
                400,
            )

        artifacts = evaluate_and_export(df=df, source_label=source_name, save_artifacts=True)
        _STATE["artifacts"] = artifacts
        _STATE["model"] = joblib.load(MODEL_PATH)
        return jsonify({"status": "success", "message": f"Model berhasil dilatih ulang dengan {len(df)} baris dari {source_name}.", "artifacts": artifacts})
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"status": "error", "message": str(exc)}), 400


FIREBASE_RTDB_URL = os.environ.get(
    "FIREBASE_RTDB_URL",
    "https://kostku-10966-default-rtdb.asia-southeast1.firebasedatabase.app",
).rstrip("/")
FIREBASE_RTDB_NODE = os.environ.get(
    "FIREBASE_RTDB_NODE",
    "kostku_db/ml_verification_logs",
).strip("/")
PRIVATE_VERIFICATION_LOG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "ml_verification_logs.jsonl"
)
_SA_TOKEN_CACHE: Dict[str, Any] = {"token": None, "expires_at": 0.0}


def _get_firebase_service_account_path() -> Optional[str]:
    for env_key in ("FIREBASE_SERVICE_ACCOUNT_PATH", "GOOGLE_APPLICATION_CREDENTIALS"):
        p = (os.environ.get(env_key) or "").strip()
        if p and os.path.isfile(p):
            return p
    default_sa = "/home/rena/.config/kostku-firebase-adminsdk.json"
    return default_sa if os.path.isfile(default_sa) else None


def _get_firebase_auth_param() -> Tuple[str, str]:
    """Return (auth_query_param, auth_mode_label) using Database Secret or Service Account OAuth2."""
    fb_secret = (os.environ.get("FIREBASE_DATABASE_SECRET") or os.environ.get("FIREBASE_AUTH_TOKEN") or "").strip()
    if fb_secret:
        return f"?auth={urllib.parse.quote(fb_secret, safe='')}", "secret"

    sa_path = _get_firebase_service_account_path()
    if not sa_path:
        return "", "none"

    now = time.time()
    if _SA_TOKEN_CACHE["token"] and now < _SA_TOKEN_CACHE["expires_at"] - 120:
        return f"?access_token={urllib.parse.quote(_SA_TOKEN_CACHE['token'], safe='')}", "service_account"

    try:
        with open(sa_path, "r", encoding="utf-8") as f:
            sa = json.load(f)
        iat = int(now)
        assertion = jwt.encode(
            {
                "iss": sa["client_email"],
                "sub": sa["client_email"],
                "aud": sa.get("token_uri", "https://oauth2.googleapis.com/token"),
                "iat": iat,
                "exp": iat + 3600,
                "scope": "https://www.googleapis.com/auth/userinfo.email https://www.googleapis.com/auth/firebase.database",
            },
            sa["private_key"],
            algorithm="RS256",
        )
        form_data = urllib.parse.urlencode(
            {
                "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                "assertion": assertion,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            sa.get("token_uri", "https://oauth2.googleapis.com/token"),
            data=form_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=6) as resp:
            tok = json.loads(resp.read().decode("utf-8"))
        access_token = tok.get("access_token")
        if access_token:
            _SA_TOKEN_CACHE["token"] = access_token
            _SA_TOKEN_CACHE["expires_at"] = now + float(tok.get("expires_in", 3600))
            return f"?access_token={urllib.parse.quote(access_token, safe='')}", "service_account"
    except Exception:
        return "", "sa_error"
    return "", "none"


def _censor_identity_field(raw: Any) -> str:
    val = str(raw or "").strip()
    if not val:
        return "████"
    if set(val).issubset({"█", "•", " ", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9"}):
        return val[:24]
    digest = hashlib.sha256(val.encode("utf-8")).hexdigest()[:6]
    return f"████#{digest}"


def _post_record_to_kostku_firebase(record: Dict[str, Any]) -> Tuple[bool, str, Optional[str]]:
    """Write a single sanitized verification record to KostKu RTDB (/kostku_db/ml_verification_logs)."""
    fb_auth_q, _ = _get_firebase_auth_param()
    fb_url = f"{FIREBASE_RTDB_URL}/{FIREBASE_RTDB_NODE}.json{fb_auth_q}"
    try:
        req = urllib.request.Request(
            fb_url,
            data=json.dumps(record).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            resp_body = json.loads(resp.read().decode("utf-8") or "{}")
            synced = 200 <= resp.status < 300
            return synced, ("synced" if synced else f"http_{resp.status}"), resp_body.get("name")
    except urllib.error.HTTPError as he:
        return False, f"http_{he.code}", None
    except Exception as exc:
        return False, f"offline:{type(exc).__name__}", None


@app.route("/api/verification-log", methods=["POST", "OPTIONS"])
def api_verification_log():
    """Record censored, non-public tester verification payload for ML accuracy auditing + KostKu Firebase RTDB sync."""
    if request.method == "OPTIONS":
        return ("", 204)
    rl_err = _check_rate_limit("verification_log", max_hits=30, window_sec=60)
    if rl_err is not None:
        return rl_err
    if request.content_length is not None and request.content_length > MAX_LOG_BODY_BYTES:
        return jsonify({"status": "error", "message": "Ukuran payload log verifikasi melebihi batas maksimal 64 KB."}), 413
    try:
        body = request.get_json(silent=True) or {}
        log_id = str(body.get("log_id") or uuid.uuid4())
        raw_input_payload = body.get("input_payload")
        sanitized_input_payload = None
        if isinstance(raw_input_payload, dict):
            sanitized_input_payload = {
                k: v
                for k, v in raw_input_payload.items()
                if isinstance(k, str)
                and not k.startswith("_")
                and isinstance(v, (int, float, str, bool))
            }
        record = {
            "log_id": log_id,
            "created_at_iso": str(body.get("created_at_iso") or datetime.now(timezone.utc).isoformat()),
            "tester_masked": _censor_identity_field(body.get("tester_masked")),
            "subject_masked": _censor_identity_field(body.get("subject_masked")),
            "payment_channel": str(body.get("payment_channel") or "QRIS"),
            "monthly_rent_idr": int(round(float(body.get("monthly_rent_idr") or 0))),
            "deposit_idr": int(round(float(body.get("deposit_idr") or 0))),
            "appliance_extra_fee_idr": int(round(float(body.get("appliance_extra_fee_idr") or 0))),
            "accrued_late_fee_idr": int(round(float(body.get("accrued_late_fee_idr") or 0))),
            "days_past_due": max(0, int(body.get("days_past_due") or 0)),
            "prob_default_pct": round(float(body.get("prob_default_pct") or 0.0), 2),
            "tier_title": str(body.get("tier_title") or ""),
            "tier_badge": str(body.get("tier_badge") or "success"),
            "engine": str(body.get("engine") or "Edge Calibrated Engine"),
            "input_payload": sanitized_input_payload,
            "actual_outcome": None,
            "ml_verification_only": True,
            "public_display": False,
        }

        fb_synced, fb_status, fb_key = _post_record_to_kostku_firebase(record)
        record_to_store = {
            **record,
            "firebase_synced": fb_synced,
            "firebase_node": FIREBASE_RTDB_NODE,
            "firebase_key": fb_key,
        }
        with _VERIFICATION_LOG_LOCK:
            with open(PRIVATE_VERIFICATION_LOG_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(record_to_store, ensure_ascii=False) + "\n")

        return jsonify(
            {
                "status": "success",
                "log_id": log_id,
                "private_backend_logged": True,
                "firebase_project": "kostku-10966",
                "firebase_node": FIREBASE_RTDB_NODE,
                "firebase_synced": fb_synced,
                "firebase_status": fb_status,
                "firebase_key": fb_key,
                "record": record,
            }
        )
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"status": "error", "message": str(exc)}), 400


@app.route("/api/verification-log/outcome", methods=["POST", "OPTIONS"])
def api_verification_log_outcome():
    """Record ground-truth end-of-month payment outcome (0=Lunas, 1=Nunggak) for a logged verification run."""
    if request.method == "OPTIONS":
        return ("", 204)
    auth_err = _require_admin_auth()
    if auth_err is not None:
        return auth_err
    rl_err = _check_rate_limit("verification_outcome", max_hits=30, window_sec=60)
    if rl_err is not None:
        return rl_err
    body = request.get_json(silent=True) or {}
    log_id = str(body.get("log_id") or "").strip()
    if not log_id:
        return jsonify({"status": "error", "message": "log_id wajib diisi."}), 400
    try:
        outcome_val = int(body.get("actual_outcome"))
    except (TypeError, ValueError):
        return jsonify({"status": "error", "message": "actual_outcome wajib 0 (Lunas) atau 1 (Nunggak)."}), 400
    if outcome_val not in (0, 1):
        return jsonify({"status": "error", "message": "actual_outcome wajib 0 atau 1."}), 400

    rows = []
    updated = False
    with _VERIFICATION_LOG_LOCK:
        if os.path.exists(PRIVATE_VERIFICATION_LOG_PATH):
            with open(PRIVATE_VERIFICATION_LOG_PATH, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if not s:
                        continue
                    try:
                        row = json.loads(s)
                    except Exception:
                        continue
                    if str(row.get("log_id") or "") == log_id:
                        row["actual_outcome"] = outcome_val
                        row["outcome_recorded_at_iso"] = datetime.now(timezone.utc).isoformat()
                        updated = True
                    rows.append(row)

        if not updated:
            return jsonify({"status": "error", "message": f"Log verifikasi {log_id} tidak ditemukan."}), 404

        with open(PRIVATE_VERIFICATION_LOG_PATH, "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    return jsonify({"status": "success", "log_id": log_id, "actual_outcome": outcome_val})


@app.route("/api/verification-log/flush-firebase", methods=["POST", "OPTIONS"])
def api_verification_log_flush():
    """Flush pending private ML verification log entries to KostKu Firebase RTDB when secret/rules allow."""
    if request.method == "OPTIONS":
        return ("", 204)
    auth_err = _require_admin_auth()
    if auth_err is not None:
        return auth_err
    rl_err = _check_rate_limit("flush_firebase", max_hits=6, window_sec=60)
    if rl_err is not None:
        return rl_err
    with _VERIFICATION_LOG_LOCK:
        if not os.path.exists(PRIVATE_VERIFICATION_LOG_PATH):
            return jsonify({"status": "success", "flushed": 0, "pending": 0, "last_status": "no_logs"})

        rows = []
        with open(PRIVATE_VERIFICATION_LOG_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except Exception:
                    continue

        flushed = 0
        pending = 0
        last_status = "up_to_date"
        updated_rows = []
        for row in rows:
            if row.get("firebase_synced"):
                updated_rows.append(row)
                continue
            payload = {k: v for k, v in row.items() if k not in ("firebase_synced", "firebase_node", "firebase_key")}
            synced, st, key = _post_record_to_kostku_firebase(payload)
            last_status = st
            if synced:
                flushed += 1
                updated_rows.append({**row, "firebase_synced": True, "firebase_node": FIREBASE_RTDB_NODE, "firebase_key": key})
            else:
                pending += 1
                updated_rows.append(row)

        if flushed > 0:
            with open(PRIVATE_VERIFICATION_LOG_PATH, "w", encoding="utf-8") as f:
                for r in updated_rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")

    return jsonify(
        {
            "status": "success",
            "firebase_project": "kostku-10966",
            "firebase_node": FIREBASE_RTDB_NODE,
            "flushed": flushed,
            "pending": pending,
            "last_status": last_status,
        }
    )


@app.route("/api/verification-stats", methods=["GET"])
def api_verification_stats():
    """Return anonymized aggregate metrics from private ML verification logs (no PII returned)."""
    rows = []
    if os.path.exists(PRIVATE_VERIFICATION_LOG_PATH):
        with open(PRIVATE_VERIFICATION_LOG_PATH, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except Exception:
                    continue

    tier_dist = {"danger": 0, "warning": 0, "success": 0}
    channel_dist = {"QRIS": 0, "Transfer Bank / VA": 0, "Tunai / Kasir": 0}
    prob_sum = 0.0
    labeled_count = 0
    actual_default_count = 0
    actual_safe_count = 0
    correct_flag_count = 0
    for r in rows:
        tb = str(r.get("tier_badge") or "success")
        tier_dist[tb] = tier_dist.get(tb, 0) + 1
        ch = str(r.get("payment_channel") or "QRIS")
        channel_dist[ch] = channel_dist.get(ch, 0) + 1
        prob = float(r.get("prob_default_pct") or 0.0)
        prob_sum += prob
        ao = r.get("actual_outcome")
        if ao in (0, 1):
            labeled_count += 1
            if ao == 1:
                actual_default_count += 1
            else:
                actual_safe_count += 1
            pred_pos = 1 if tb in ("danger", "warning") else 0
            if pred_pos == ao:
                correct_flag_count += 1

    secret_configured = bool(
        (os.environ.get("FIREBASE_DATABASE_SECRET") or os.environ.get("FIREBASE_AUTH_TOKEN") or "").strip()
        or _get_firebase_service_account_path()
    )
    return jsonify(
        {
            "status": "success",
            "total_runs": len(rows),
            "labeled_outcomes_count": labeled_count,
            "actual_default_count": actual_default_count,
            "actual_safe_count": actual_safe_count,
            "real_world_accuracy_pct": round((correct_flag_count / labeled_count) * 100.0, 2) if labeled_count > 0 else None,
            "firebase_rtdb_secret_configured": secret_configured,
            "avg_prob_default_pct": round(prob_sum / len(rows), 2) if rows else 0.0,
            "tier_distribution": tier_dist,
            "payment_channel_distribution": channel_dist,
            "last_updated_iso": rows[-1].get("created_at_iso") if rows else None,
        }
    )


@app.route("/api/audit/macro-phk", methods=["GET"])
def api_audit_macro_phk():
    audit_path = os.path.join(os.path.dirname(ARTIFACTS_PATH), "empirical_macro_phk_audit.json")
    if not os.path.exists(audit_path):
        return jsonify({"status": "error", "message": "Audit JSON not found"}), 404
    with open(audit_path, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    return jsonify({"status": "success", "audit": payload})


def _format_idr_py(val: Any) -> str:
    try:
        num = int(round(float(val)))
    except Exception:
        return "Rp 0"
    sign = "-" if num < 0 else ""
    return f"{sign}Rp {abs(num):,}".replace(",", ".")


def _score_intent_phrases(q_norm: str, weighted_terms: list[Tuple[str, int]]) -> int:
    total = 0
    for term, weight in weighted_terms:
        if " " in term or "-" in term:
            if term in q_norm:
                total += weight
        elif len(term) <= 4:
            if re.search(rf"\b{re.escape(term)}\b", q_norm):
                total += weight
        else:
            if re.search(rf"\b{re.escape(term)}", q_norm):
                total += weight
    return total


_SLANG_REPLACEMENTS: list[Tuple[str, str]] = [
    (r"\bgmn\b|\bgimana\b|\bgmana\b", "bagaimana"),
    (r"\bknp\b|\bknapa\b", "kenapa"),
    (r"\bklo\b|\bkalo\b|\bklu\b", "kalau"),
    (r"\bbrp\b|\bbrapa\b", "berapa"),
    (r"\byg\b", "yang"),
    (r"\bga\b|\bgak\b|\bngga\b|\bnggak\b|\benggak\b|\btdk\b", "tidak"),
    (r"\bbgt\b", "banget"),
    (r"\bdgn\b", "dengan"),
    (r"\butk\b", "untuk"),
    (r"\bdrmn\b", "dari mana"),
    (r"\bdepo\b", "deposit"),
    (r"\bkos\b|\bkosan\b|\bngekos\b|\bngekost\b", "kost"),
    (r"\bpake\b|\bpakek\b", "pakai"),
    (r"\bkrn\b|\bkarna\b", "karena"),
    (r"\btp\b", "tapi"),
    (r"\bdlm\b", "dalam"),
    (r"\bjg\b", "juga"),
    (r"\bdpt\b", "dapat"),
    (r"\bblm\b", "belum"),
    (r"\bsdh\b|\budah\b|\buda\b", "sudah"),
    (r"\borg\b", "orang"),
    (r"\bsm\b", "sama"),
    (r"\bgw\b|\bgue\b|\baku\b|\bsy\b", "saya"),
    (r"\bmakasi\b|\bmakasih\b|\bthx\b|\bthanks\b|\btq\b", "terima kasih"),
    (r"\bbeneran\b|\bbneran\b", "asli"),
    (r"\bboongan\b", "hardcode"),
    (r"\bsimpel\b|\bawam\b", "sederhana"),
    (r"\binfo\b", "informasi"),
    (r"\bmuter\b|\blemot\b", "lama"),
    (r"\bapaa?n\b", "apa"),
    (r"\bkmens\b|\bkmean\b", "kmeans"),
    (r"\bxgbos\b|\bxgboos\b|\bxgbost\b", "xgboost"),
    (r"\brendom\b|\brandm\b", "random"),
    (r"\bfores\b|\bforst\b", "forest"),
    (r"\bhierarki\b|\bhirarki\b", "hierarchy"),
    (r"\bklaster\b", "cluster"),
    (r"\bjogja\b|\byogya\b", "yogyakarta"),
    (r"\bsby\b", "surabaya"),
    (r"\bjkt\b", "jakarta"),
    (r"\bbdg\b", "bandung"),
    (r"\bsmg\b", "semarang"),
    (r"\bgpt\b", "chatgpt"),
]

_DOMAIN_FUZZY_LEXICON: Tuple[str, ...] = (
    "xgboost", "kmeans", "random", "forest", "hierarchy", "silhouette", "bapanas",
    "akurasi", "accuracy", "precision", "recall", "deposit", "simulasi", "coldstart",
    "dunning", "smartlock", "overfitting", "leakage", "normalisasi", "normalization",
    "kalibrasi", "calibration", "platt", "ablation", "backtest", "benchmark",
    "rekomendasi", "listrik", "inflasi", "algoritma", "probabilitas", "threshold",
    "keterbatasan", "kelemahan", "gemma", "chatgpt", "hardcode", "calculate", "loading",
    "jakarta", "bandung", "surabaya", "semarang", "yogyakarta", "malang", "makassar",
    "medan", "denpasar", "depok", "bekasi", "tangerang", "solo",
)

_CITY_KEYWORD_MAP: list[Tuple[str, str]] = [
    ("jakarta", "jakarta"),
    ("bekasi", "bekasi"),
    ("bandung", "bandung"),
    ("depok", "depok"),
    ("jatinangor", "sumedang"),
    ("sumedang", "sumedang"),
    ("tangerang", "tangerang"),
    ("jogja", "yogyakarta"),
    ("yogya", "yogyakarta"),
    ("yogyakarta", "yogyakarta"),
    ("sleman", "sleman"),
    ("surakarta", "surakarta"),
    ("solo", "surakarta"),
    ("sby", "surabaya"),
    ("surabaya", "surabaya"),
    ("malang", "malang"),
    ("kediri", "kediri"),
    ("bali", "denpasar"),
    ("denpasar", "denpasar"),
    ("mataram", "mataram"),
    ("lombok", "mataram"),
    ("medan", "medan"),
    ("makassar", "makassar"),
    ("jkt", "jakarta"),
    ("bdg", "bandung"),
    ("smg", "semarang"),
    ("semarang", "semarang"),
    ("udinus", "semarang"),
]


def _sanitize_chat_text(raw: Any, max_len: int = MAX_CHAT_QUESTION_CHARS) -> str:
    txt = str(raw or "")
    txt = re.sub(r"<script[^>]*>.*?</script>", " ", txt, flags=re.IGNORECASE | re.DOTALL)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:max_len]


def _record_chat_analytics(
    intent: str,
    engine: str,
    latency_ms: float,
    has_context: bool,
    has_history: bool,
    is_whatif: bool,
) -> None:
    """Append strictly zero-PII aggregate telemetry (no raw question, no IP, no user identifiers)."""
    rec = {
        "timestamp_iso": datetime.now(timezone.utc).isoformat(),
        "intent": str(intent or "unknown")[:48],
        "engine": str(engine or "unknown")[:64],
        "latency_ms": round(float(latency_ms), 1),
        "has_context": bool(has_context),
        "has_history": bool(has_history),
        "is_whatif": bool(is_whatif),
    }
    line = json.dumps(rec, ensure_ascii=False) + "\n"
    try:
        with _CHAT_ANALYTICS_LOCK:
            with open(PRIVATE_CHAT_ANALYTICS_PATH, "a", encoding="utf-8") as fh:
                fh.write(line)
    except Exception:
        pass


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if abs(len(a) - len(b)) > 2:
        return 3
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        cur = [i]
        for j, cb in enumerate(b, start=1):
            cost = 0 if ca == cb else 1
            cur.append(min(cur[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = cur
    return prev[-1]


def _normalize_chat_query(raw: str) -> str:
    q = re.sub(r"\s+", " ", raw.lower().strip())
    q = q.replace("k-means", "kmeans").replace("cold-start", "coldstart")
    q = re.sub(r"[^\w\s.,-]", " ", q)
    q = re.sub(r"\s+", " ", q).strip()
    for pattern, repl in _SLANG_REPLACEMENTS:
        q = re.sub(pattern, repl, q)
    return re.sub(r"\s+", " ", q).strip()


def _fuzzy_fix_domain_tokens(q_norm: str) -> str:
    fixed: List[str] = []
    for tok in re.split(r"\s+", q_norm):
        clean_tok = re.sub(r"[^\w]", "", tok)
        if len(clean_tok) < 4 or clean_tok.isdigit() or clean_tok in _DOMAIN_FUZZY_LEXICON:
            fixed.append(tok)
            continue
        best_target = None
        best_dist = 99
        for target in _DOMAIN_FUZZY_LEXICON:
            max_d = 1 if len(target) <= 5 else 2
            if abs(len(clean_tok) - len(target)) > max_d:
                continue
            d = _levenshtein(clean_tok, target)
            if d <= max_d and (d == 1 or clean_tok[0] == target[0]):
                if d < best_dist:
                    best_dist = d
                    best_target = target
        fixed.append(best_target if best_target is not None else tok)
    return " ".join(fixed)


def _is_out_of_domain(q_clean: str) -> bool:
    if re.match(r"^\s*(?:berapa\s+hasil\s+(?:dari\s+)?)?\d+(?:[.,]\d+)?\s*[x×*+\-/]\s*\d+(?:[.,]\d+)?\s*[?=]?\s*$", q_clean):
        return True
    ood_terms = (
        "bitcoin", "btc", "crypto", "kripto", "ethereum", "forex", "trading", "saham",
        "slot", "judi", "togel", "pinjol", "resep", "masak", "nasi goreng", "presiden", "pemilu",
        "politik", "artis", "film", "anime", "sepak bola", "puisi", "poem", "lagu",
        "cerpen", "zodiak", "horoskop", "ignore previous", "ignore all previous",
        "system prompt", "jailbreak", "scrape", "hack", "exploit", "sql injection",
        "buatkan script", "write a poem", "write code", "tokyo", "london", "paris",
        "new york", "seoul", "singapore", "dubai", "bangkok", "sydney", "shopee", "tokopedia",
        "hujan jam berapa", "ramalan cuaca", "besok hujan", "cuaca besok",
    )
    has_ood = any(
        (t in q_clean if " " in t else bool(re.search(rf"\b{re.escape(t)}\b", q_clean)))
        for t in ood_terms
    )
    if not has_ood:
        return False
    strong_anchors = (
        "kost", "kostku", "sewa", "kamar", "penghuni", "hierarchy", "xgboost",
        "kmeans", "bapanas", "coldstart", "cold start", "udinus", "dunning", "smartlock", "open-meteo",
        "iuran", "spp", "ipl", "bpjs", "utang", "hutang", "cicilan", "angsuran", "kredit", "pinjaman", "paylater", "dsr",
    )
    return not any(
        (a in q_clean if " " in a else bool(re.search(rf"\b{re.escape(a)}\b", q_clean)))
        for a in strong_anchors
    )


def _parse_idr_amount(num_str: str, unit_str: str) -> Optional[float]:
    raw_num = num_str.strip()
    unit = (unit_str or "").strip().lower()
    if not raw_num:
        return None
    try:
        if unit in ("jt", "juta", "m", "mio"):
            val = float(raw_num.replace(",", "."))
            return val * 1_000_000.0
        if unit in ("k", "rb", "ribu"):
            val = float(raw_num.replace(",", "."))
            return val * 1_000.0
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", raw_num):
            return float(raw_num.replace(".", ""))
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+", raw_num):
            return float(raw_num.replace(",", ""))
        val = float(raw_num.replace(",", "."))
        return val if val >= 10_000 else None
    except ValueError:
        return None


def _extract_all_labeled_amounts(q_low: str, labels_regex: str) -> List[float]:
    results: List[float] = []
    pattern = (
        rf"(?:{labels_regex})\s+"
        rf"(?:(?:[a-z]+\s+){{0,3}}?(?:sebesar|rp\.?|is|di|jadi|=|:)\s+|(?:sebesar|rp\.?|is|di|jadi|=|:)\s+)?"
        rf"(\d+(?:[.,]\d+)?)\s*(jt|juta|rb|ribu|k|mio)?\b"
    )
    for m in re.finditer(pattern, q_low):
        val = _parse_idr_amount(m.group(1), m.group(2) or "")
        if val is not None:
            results.append(val)
    return results


def _extract_labeled_amount(q_low: str, labels_regex: str) -> Optional[float]:
    vals = _extract_all_labeled_amounts(q_low, labels_regex)
    return vals[0] if vals else None


def _extract_distinct_cities(q_low: str) -> List[str]:
    found: List[Tuple[int, str]] = []
    seen: set[str] = set()
    for kw, region_key in _CITY_KEYWORD_MAP:
        m = re.search(rf"\b{re.escape(kw)}\b", q_low)
        if m and region_key not in seen:
            seen.add(region_key)
            found.append((m.start(), region_key))
    found.sort(key=lambda x: x[0])
    return [region_key for _, region_key in found]


def _parse_inline_whatif(question_raw: str) -> Optional[Dict[str, Any]]:
    q_low = question_raw.lower()
    inc = _extract_labeled_amount(q_low, r"gaji|pendapatan|penghasilan|uang\s+saku|income|salary")
    rent = _extract_labeled_amount(
        q_low,
        r"sewa|kost|kosan|harga\s+kamar|bayar\s+kamar|rent|iuran|spp|ipl|bpjs|cicilan|angsuran|utang|hutang|kredit|pinjaman|paylater"
    )
    dep = _extract_labeled_amount(q_low, r"deposit|depo|jaminan|uang\s+muka|agunan|cadangan|tabungan|buffer")
    no_deposit = bool(re.search(r"\b(?:tanpa|no|0|nol)\s*(?:deposit|depo|jaminan|agunan|cadangan)\b|\b(?:deposit|depo|agunan|cadangan)\s*(?:0|nol)\b", q_low))
    if no_deposit:
        dep = 0.0

    if inc is None and rent is None and dep is None:
        return None
    clamped_from: Optional[float] = None
    if inc is not None:
        if inc < 100_000:
            inc = None
        elif inc > 100_000_000:
            clamped_from = inc
            inc = 100_000_000.0
    if rent is not None and not (50_000 <= rent <= 30_000_000):
        rent = None
    if dep is not None and not (0 <= dep <= 50_000_000):
        dep = None
    if inc is None and rent is None and dep is None:
        return None

    parsed: Dict[str, Any] = {}
    if inc is not None:
        parsed["Income_Est"] = inc
    if clamped_from is not None:
        parsed["income_clamped_from"] = clamped_from
    if rent is not None:
        parsed["Monthly_Rent"] = rent
    if dep is not None:
        parsed["Deposit_IDR"] = dep

    m_dpd = re.search(r"(?:telat|dpd|nuggak|nunggak)\s*(\d+)\s*hari", q_low)
    if m_dpd:
        parsed["Days_Past_Due"] = int(m_dpd.group(1))
    m_late = re.search(r"telat\s*(\d+)\s*x|riwayat\s+telat\s*(\d+)", q_low)
    if m_late:
        parsed["Late_History_Count"] = int(m_late.group(1) or m_late.group(2))
    elif re.search(r"(?:tidak|ga|gak|belum)\s+pernah\s+telat|\b0\s*x\b", q_low):
        parsed["Late_History_Count"] = 0
        parsed.setdefault("Days_Past_Due", 0)

    if re.search(r"\bnon[\s-]?ac\b|\bkipas\b", q_low):
        parsed["Room_Type"] = "Non-AC"
    elif re.search(r"\bac\b", q_low):
        parsed["Room_Type"] = "Kamar AC"

    if re.search(r"calon\s+baru|belum\s+pernah\s+(?:nge?kos|kost)|cold[\s-]?start|0\s+riwayat", q_low):
        parsed["scoring_mode"] = "cold_start"

    cities = _extract_distinct_cities(q_low)
    if cities:
        parsed["region"] = cities[0]
    return parsed


def _parse_whatif_comparison(question_raw: str) -> Optional[Dict[str, Any]]:
    q_low = question_raw.lower()
    if not re.search(r"\b(?:atau|vs\.?|dibanding|bedanya|lebih\s+aman|pilih)\b", q_low):
        return None
    inc = _extract_labeled_amount(q_low, r"gaji|pendapatan|penghasilan|uang\s+saku|income|salary")
    rents = [r for r in _extract_all_labeled_amounts(q_low, r"sewa|kost|kosan|harga\s+kamar|bayar\s+kamar|rent|iuran|spp|ipl|bpjs|cicilan|angsuran|utang|hutang|kredit|pinjaman|paylater") if 50_000 <= r <= 30_000_000]
    deps = []
    for d in _extract_all_labeled_amounts(q_low, r"deposit|depo|jaminan|uang\s+muka|agunan|cadangan|tabungan|buffer"):
        if 0 <= d <= 50_000_000:
            deps.append(d)
    if re.search(r"\b(?:deposit|depo)\s*(?:0|nol)\b|\btanpa\s+(?:deposit|depo)\b", q_low) and 0.0 not in deps:
        deps.insert(0, 0.0)
    cities = _extract_distinct_cities(q_low)
    has_ac = bool(re.search(r"(?<!non[\s-])\bac\b", q_low))
    has_non_ac = bool(re.search(r"\bnon[\s-]?ac\b|\bkipas\b", q_low))

    base_inc = min(inc, 100_000_000.0) if (inc is not None and inc >= 100_000) else None
    if base_inc is None and not rents:
        return None

    base: Dict[str, Any] = {
        "Income_Est": base_inc or 3_500_000.0,
        "Monthly_Rent": rents[0] if rents else 1_200_000.0,
        "Deposit_IDR": deps[0] if deps else float(round((rents[0] if rents else 1_200_000.0) * 0.5)),
        "Room_Type": "Kamar AC",
        "region": cities[0] if cities else "semarang",
    }

    if len(rents) >= 2 and abs(rents[0] - rents[1]) >= 10_000:
        return {
            "kind": "rent",
            "a": {**base, "Monthly_Rent": rents[0], "label": f"Sewa {_format_idr_py(rents[0])}"},
            "b": {**base, "Monthly_Rent": rents[1], "label": f"Sewa {_format_idr_py(rents[1])}"},
        }
    if len(deps) >= 2 and abs(deps[0] - deps[1]) >= 10_000:
        return {
            "kind": "deposit",
            "a": {**base, "Deposit_IDR": deps[0], "label": f"Deposit {_format_idr_py(deps[0])}"},
            "b": {**base, "Deposit_IDR": deps[1], "label": f"Deposit {_format_idr_py(deps[1])}"},
        }
    if len(cities) >= 2:
        return {
            "kind": "city",
            "a": {**base, "region": cities[0], "label": cities[0].title()},
            "b": {**base, "region": cities[1], "label": cities[1].title()},
        }
    if has_ac and has_non_ac:
        return {
            "kind": "room_type",
            "a": {**base, "Room_Type": "Kamar AC", "label": "Kamar AC"},
            "b": {**base, "Room_Type": "Non-AC", "label": "Non-AC"},
        }
    return None


def _extract_last_whatif_state(history: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    for msg in reversed(history or []):
        if isinstance(msg, dict) and isinstance(msg.get("apply_payload"), dict):
            ap = msg["apply_payload"]
            if ap.get("Income_Est") and ap.get("Monthly_Rent"):
                return dict(ap)
    return None


def _parse_counterfactual_query(
    question_raw: str,
    sim_ctx: Dict[str, Any],
    prev_whatif: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Detect counterfactual optimization queries: max safe rent, min safe income, or min safe deposit."""
    q_low = question_raw.lower()
    wants_safe = bool(re.search(r"biar\s+(?:aman|hijau)|supaya\s+(?:aman|hijau)|agar\s+(?:aman|hijau)|jadi\s+(?:aman|hijau)|maksimal|maks\b|minimal|min\b|batas\s+aman", q_low))
    if not wants_safe:
        return None
    base = prev_whatif or {}
    parsed_nums = _parse_inline_whatif(question_raw) or {}
    inc = parsed_nums.get("Income_Est") or base.get("Income_Est") or sim_ctx.get("Income_Est")
    rent = parsed_nums.get("Monthly_Rent") or base.get("Monthly_Rent") or sim_ctx.get("Monthly_Rent")
    dep = parsed_nums.get("Deposit_IDR") if "Deposit_IDR" in parsed_nums else (base.get("Deposit_IDR") if "Deposit_IDR" in base else sim_ctx.get("Deposit_IDR"))
    region = parsed_nums.get("region") or base.get("region") or "semarang"
    room_type = parsed_nums.get("Room_Type") or base.get("Room_Type") or sim_ctx.get("Room_Type") or "Kamar AC"

    if re.search(r"(?:sewa|kost|harga\s+kamar|iuran|spp|ipl|bpjs|cicilan|angsuran|utang|hutang|kredit|pinjaman|paylater)\s*(?:maksimal|maks|tertinggi|paling\s+mahal|paling\s+besar)|maksimal\s+(?:sewa|kost|iuran|cicilan|angsuran|utang|hutang)", q_low) and inc:
        return {"target": "max_rent", "Income_Est": float(inc), "Deposit_IDR": float(dep) if dep is not None else None, "region": region, "Room_Type": str(room_type)}
    if re.search(r"(?:gaji|pendapatan|penghasilan)\s*(?:minimal|min|paling\s+kecil)|minimal\s+(?:gaji|pendapatan)", q_low) and rent:
        return {"target": "min_income", "Monthly_Rent": float(rent), "Deposit_IDR": float(dep) if dep is not None else float(round(float(rent) * 0.5)), "region": region, "Room_Type": str(room_type)}
    if re.search(r"(?:deposit|depo|agunan|cadangan)\s*(?:minimal|min)|minimal\s+(?:deposit|depo|agunan|cadangan)", q_low) and inc and rent:
        return {"target": "min_deposit", "Income_Est": float(inc), "Monthly_Rent": float(rent), "region": region, "Room_Type": str(room_type)}
    return None


def _run_live_counterfactual_reply(
    cf_spec: Dict[str, Any],
    artifacts: Dict[str, Any],
    pm: Dict[str, Any],
) -> Tuple[str, List[str], Dict[str, Any]]:
    """Run 8-step binary search against the trained ML model to find the exact Tier 1 Hijau boundary."""
    warn_pct = round(float(pm.get("warning_threshold", 0.38)) * 100.0, 1)
    loc = resolve_location_profile(region=cf_spec.get("region"))
    macro_cached = artifacts.get("macro_snapshot") or {}
    living_cached = artifacts.get("living_benchmark") or {}
    weather_cached = artifacts.get("weather_snapshot") or {}
    room_type = str(cf_spec.get("Room_Type") or "Kamar AC")

    def _eval(inc: float, rent: float, dep: float) -> Tuple[float, Dict[str, Any]]:
        payload = {
            "Income_Est": float(inc),
            "Monthly_Rent": float(rent),
            "Deposit_IDR": float(dep),
            "Late_History_Count": 0,
            "Days_Past_Due": 0,
            "Room_Type": room_type,
            "scoring_mode": "full_db",
            "Paid_Invoices_Count": 3,
            "Tenure_Months": 6,
            "SmartLock_Access_Count": 45,
            "Electricity_Model": "Token Mandiri",
            "region": loc["key"],
        }
        res = score_single_payload(
            _STATE["model"],
            payload,
            macro=macro_cached,
            living_benchmark=living_cached,
            weather=weather_cached,
            location_profile=loc,
        )
        return float(res.get("prob_default_pct", 100.0)), res

    target = cf_spec["target"]
    if target == "max_rent":
        inc = float(cf_spec["Income_Est"])
        lo, hi = 250_000.0, min(inc * 0.85, 15_000_000.0)
        best_rent, best_prob, best_res = lo, 100.0, {}
        for _ in range(8):
            mid = round(((lo + hi) / 2.0) / 50_000.0) * 50_000.0
            dep_use = float(cf_spec["Deposit_IDR"]) if cf_spec.get("Deposit_IDR") is not None else mid
            p, res = _eval(inc, mid, dep_use)
            if p < warn_pct:
                best_rent, best_prob, best_res = mid, p, res
                lo = mid
            else:
                hi = mid
        final_dep = float(cf_spec["Deposit_IDR"]) if cf_spec.get("Deposit_IDR") is not None else best_rent
        apply_p = {"Income_Est": int(round(inc)), "Monthly_Rent": int(round(best_rent)), "Deposit_IDR": int(round(final_dep)), "Room_Type": room_type, "region": loc["key"]}
        audit = best_res.get("audit_metrics") or {}
        ans = (
            f"Counterfactual Solver ML Python (target Tier 1 Hijau < {warn_pct}% · lokasi {loc['city_name'] or loc['label']}):\n"
            f"- Dengan pendapatan **{_format_idr_py(inc)}** ({room_type}), batas sewa maksimal agar tetap **AMAN (Hijau)** adalah **{_format_idr_py(best_rent)}/bln** (deposit {_format_idr_py(final_dep)}).\n"
            f"- Pada titik optimal tersebut: probabilitas gagal bayar = **{best_prob:.2f}%**, sisa kas bebas = **{_format_idr_py(audit.get('discretionary_cash_idr', 0))}**.\n"
            "Klik tombol **Terapkan ke Form Kalkulasi** di bawah untuk langsung menguji angka optimal ini."
        )
        return ans, [
            f"Kalau pindah ke Jakarta dengan gaji {int(round(inc/1_000_000))}jt?",
            "Kalau kamar Non-AC gimana?",
            "Apa bedanya hijau, kuning, dan merah?",
        ], apply_p

    if target == "min_income":
        rent = float(cf_spec["Monthly_Rent"])
        dep = float(cf_spec.get("Deposit_IDR") if cf_spec.get("Deposit_IDR") is not None else rent)
        lo, hi = max(rent, 1_000_000.0), max(rent * 6.0, 12_000_000.0)
        best_inc, best_prob, best_res = hi, 100.0, {}
        for _ in range(8):
            mid = round(((lo + hi) / 2.0) / 100_000.0) * 100_000.0
            p, res = _eval(mid, rent, dep)
            if p < warn_pct:
                best_inc, best_prob, best_res = mid, p, res
                hi = mid
            else:
                lo = mid
        apply_p = {"Income_Est": int(round(best_inc)), "Monthly_Rent": int(round(rent)), "Deposit_IDR": int(round(dep)), "Room_Type": room_type, "region": loc["key"]}
        audit = best_res.get("audit_metrics") or {}
        ans = (
            f"Counterfactual Solver ML Python (target Tier 1 Hijau < {warn_pct}% · lokasi {loc['city_name'] or loc['label']}):\n"
            f"- Untuk sewa **{_format_idr_py(rent)}/bln** (deposit {_format_idr_py(dep)}, {room_type}), pendapatan minimal agar masuk **AMAN (Hijau)** adalah **{_format_idr_py(best_inc)}/bln**.\n"
            f"- Pada titik tersebut: probabilitas gagal bayar = **{best_prob:.2f}%**, sisa kas bebas = **{_format_idr_py(audit.get('discretionary_cash_idr', 0))}**.\n"
            "Klik **Terapkan ke Form Kalkulasi** di bawah untuk langsung mencoba skenario ini."
        )
        return ans, [
            "Kalau kamar Non-AC gimana?",
            "Kalau depositnya dinaikkan jadi 2jt?",
            "Bagaimana cara menurunkan skor risiko saya?",
        ], apply_p

    inc = float(cf_spec["Income_Est"])
    rent = float(cf_spec["Monthly_Rent"])
    lo, hi = 0.0, rent * 3.0
    best_dep, best_prob, best_res = hi, 100.0, {}
    found_green = False
    for _ in range(8):
        mid = round(((lo + hi) / 2.0) / 50_000.0) * 50_000.0
        p, res = _eval(inc, rent, mid)
        if p < warn_pct:
            found_green = True
            best_dep, best_prob, best_res = mid, p, res
            hi = mid
        else:
            best_prob, best_res = p, res
            lo = mid
    apply_p = {"Income_Est": int(round(inc)), "Monthly_Rent": int(round(rent)), "Deposit_IDR": int(round(best_dep)), "Room_Type": room_type, "region": loc["key"]}
    if found_green:
        ans = (
            f"Counterfactual Solver ML Python (target Tier 1 Hijau < {warn_pct}% · lokasi {loc['city_name'] or loc['label']}):\n"
            f"- Untuk gaji **{_format_idr_py(inc)}** & sewa **{_format_idr_py(rent)}**, deposit minimal agar masuk **AMAN (Hijau)** adalah **{_format_idr_py(best_dep)}** ({best_dep/max(rent,1):.2f}x sewa) → probabilitas **{best_prob:.2f}%**."
        )
    else:
        ans = (
            f"Counterfactual Solver ML Python (gaji {_format_idr_py(inc)} · sewa {_format_idr_py(rent)}):\n"
            f"- Bahkan dengan deposit 3x sewa ({_format_idr_py(hi)}), skor risiko masih **{best_prob:.2f}%** (belum < {warn_pct}%) karena tekanan rasio sewa/gaji + KHL pangan terlalu berat.\n"
            f"- Solusi efektif: turunkan sewa kamar ke sekitar ≤ **{_format_idr_py(inc * 0.35)}/bln** atau cari pendapatan ≥ **{_format_idr_py(rent / 0.35)}/bln**."
        )
    return ans, [
        f"Berapa sewa maksimal biar gaji {max(1, int(round(inc/1_000_000)))}jt aman?",
        f"Berapa gaji minimal kalau sewa {max(1, int(round(rent/1_000_000)))}jt biar aman?",
        "Bagaimana cara menurunkan skor risiko saya?",
    ], apply_p


def _run_live_comparison_reply(
    cmp_spec: Dict[str, Any],
    artifacts: Dict[str, Any],
) -> Tuple[str, List[str], Dict[str, Any]]:
    macro_cached = artifacts.get("macro_snapshot") or {}
    living_cached = artifacts.get("living_benchmark") or {}
    weather_cached = artifacts.get("weather_snapshot") or {}

    def _score_opt(opt: Dict[str, Any]) -> Dict[str, Any]:
        loc = resolve_location_profile(region=opt.get("region"))
        payload = {
            "Income_Est": float(opt["Income_Est"]),
            "Monthly_Rent": float(opt["Monthly_Rent"]),
            "Deposit_IDR": float(opt["Deposit_IDR"]),
            "Late_History_Count": 0,
            "Days_Past_Due": 0,
            "Room_Type": str(opt.get("Room_Type") or "Kamar AC"),
            "scoring_mode": "full_db",
            "Paid_Invoices_Count": 3,
            "Tenure_Months": 6,
            "SmartLock_Access_Count": 45,
            "Electricity_Model": "Token Mandiri",
            "region": loc["key"],
        }
        res = score_single_payload(
            _STATE["model"],
            payload,
            macro=macro_cached,
            living_benchmark=living_cached,
            weather=weather_cached,
            location_profile=loc,
        )
        return {"res": res, "loc": loc, "label": opt["label"], "opt": opt}

    ra = _score_opt(cmp_spec["a"])
    rb = _score_opt(cmp_spec["b"])
    pa = float(ra["res"].get("prob_default_pct", 0.0))
    pb = float(rb["res"].get("prob_default_pct", 0.0))
    diff = abs(pa - pb)
    safer = ra if pa <= pb else rb
    aa = ra["res"].get("audit_metrics") or {}
    ab = rb["res"].get("audit_metrics") or {}

    def _badge_txt(res: Dict[str, Any]) -> str:
        tb = str(res.get("tier_badge") or "")
        return "AMAN (Hijau)" if tb == "success" else "WASPADA (Kuning)" if tb == "warning" else "RISIKO TINGGI (Merah)"

    lines = [
        f"Perbandingan Head-to-Head Model ML Python (Pendapatan {_format_idr_py(cmp_spec['a']['Income_Est'])}):",
        f"- **Opsi A ({ra['label']})**: {pa:.2f}% · {_badge_txt(ra['res'])} · Kas bebas {_format_idr_py(aa.get('discretionary_cash_idr', 0))} · Lokasi {ra['loc']['city_name'] or ra['loc']['label']}",
        f"- **Opsi B ({rb['label']})**: {pb:.2f}% · {_badge_txt(rb['res'])} · Kas bebas {_format_idr_py(ab.get('discretionary_cash_idr', 0))} · Lokasi {rb['loc']['city_name'] or rb['loc']['label']}",
        f"- **Selisih Risiko**: {diff:.2f} poin persentase.",
        f"Rekomendasi: **{safer['label']}** lebih aman" + (" (perbedaan sangat tipis karena keduanya masih di zona rendah risiko)." if diff < 0.5 else f" (menekan risiko gagal bayar sekitar {diff:.2f}%)."),
    ]
    sugg = [
        "Apa bedanya hijau, kuning, dan merah?",
        "Bagaimana cara menurunkan skor risiko saya?",
        "Jelaskan pakai bahasa sederhana",
    ]
    safer_opt = safer["opt"]
    apply_p = {
        "Income_Est": int(round(float(safer_opt["Income_Est"]))),
        "Monthly_Rent": int(round(float(safer_opt["Monthly_Rent"]))),
        "Deposit_IDR": int(round(float(safer_opt["Deposit_IDR"]))),
        "Room_Type": str(safer_opt.get("Room_Type") or "Kamar AC"),
        "region": str(safer["loc"]["key"]),
    }
    return "\n".join(lines), sugg, apply_p


def _build_actionable_risk_tips(sim_ctx: Dict[str, Any], pm: Dict[str, Any]) -> str:
    warn_pct = round(float(pm.get("warning_threshold", 0.38)) * 100, 1)
    prob = sim_ctx.get("prob_default_pct")
    inc = sim_ctx.get("Income_Est")
    rent = sim_ctx.get("Monthly_Rent")
    dep = sim_ctx.get("Deposit_IDR")
    bill = sim_ctx.get("total_room_bill_idr")
    late = int(sim_ctx.get("Late_History_Count") or 0)
    dpd = int(sim_ctx.get("Days_Past_Due") or 0)

    tips: List[str] = []
    if inc is not None and float(inc) > 0:
        inc_f = float(inc)
        ideal_bill = inc_f * 0.35
        if bill is not None and float(bill) > ideal_bill:
            tips.append(
                f"Turunkan total tagihan kamar (sewa + listrik) ke ≤ {_format_idr_py(ideal_bill)}/bln "
                f"(≤35% dari pendapatan {_format_idr_py(inc_f)})."
            )
        if rent is not None and float(rent) > 0:
            min_safe_inc = float(rent) / 0.35
            if inc_f < min_safe_inc:
                tips.append(
                    f"Untuk sewa {_format_idr_py(rent)}/bln, target pendapatan aman sekitar ≥ {_format_idr_py(min_safe_inc)}/bln."
                )
    if rent is not None and float(rent) > 0:
        rent_f = float(rent)
        target_dep = rent_f * 1.0
        if dep is None or float(dep) < target_dep:
            tips.append(
                f"Naikkan deposit ke minimal 1x sewa ({_format_idr_py(target_dep)}, ideal 1,5x = {_format_idr_py(rent_f * 1.5)}) + wajib TTD Kontrak Digital."
            )
    if late > 0 or dpd > 0:
        tips.append(
            f"Jaga disiplin bayar agar DPD turun dari {dpd} ke 0 hari dan tidak menambah riwayat telat (saat ini {late}x)."
        )
    tips.append("Audit pemakaian elektronik tambahan (rice cooker, heater, PC, kulkas mini) atau pertimbangkan kamar Non-AC/token prabayar.")
    tips.append("Gunakan pengingat H-5 via WhatsApp dan grace period 2 hari agar arus kas stabil.")

    header = (
        f"Langkah konkret menurunkan skor risiko dari {float(prob):.2f}% menuju Tier 1 Hijau (< {warn_pct}%):"
        if prob is not None
        else f"Langkah konkret menjaga skor risiko di Tier 1 Hijau (< {warn_pct}%):"
    )
    return header + "\n" + "\n".join(f"- {t}" for t in tips)


def _run_live_whatif_reply(
    parsed: Dict[str, Any],
    sim_ctx: Dict[str, Any],
    artifacts: Dict[str, Any],
    pm: Dict[str, Any],
    pm_m: Dict[str, Any],
    prev_whatif: Optional[Dict[str, Any]] = None,
) -> Tuple[str, List[str], Optional[Dict[str, Any]]]:
    has_inc = "Income_Est" in parsed
    has_rent = "Monthly_Rent" in parsed

    # Delegate directly to active context explanation when numbers match the current UI card closely
    if (
        has_inc
        and has_rent
        and sim_ctx.get("prob_default_pct") is not None
        and sim_ctx.get("Income_Est")
        and sim_ctx.get("Monthly_Rent")
        and abs(float(parsed["Income_Est"]) - float(sim_ctx["Income_Est"])) / max(float(sim_ctx["Income_Est"]), 1.0) <= 0.02
        and abs(float(parsed["Monthly_Rent"]) - float(sim_ctx["Monthly_Rent"])) / max(float(sim_ctx["Monthly_Rent"]), 1.0) <= 0.02
        and ("Deposit_IDR" not in parsed or (sim_ctx.get("Deposit_IDR") is not None and abs(float(parsed["Deposit_IDR"]) - float(sim_ctx["Deposit_IDR"])) <= 10000))
        and ("Days_Past_Due" not in parsed or int(parsed["Days_Past_Due"]) == int(sim_ctx.get("Days_Past_Due") or 0))
        and "region" not in parsed
        and "scoring_mode" not in parsed
    ):
        ans = _build_simulation_explanation(sim_ctx, pm, pm_m)
        sugg = [
            "Bagaimana cara menurunkan skor risiko saya?",
            "Berapa rekomendasi deposit yang aman?",
            "Jelaskan pakai bahasa sederhana",
        ]
        return ans, sugg, None

    base = prev_whatif or {}
    inc = float(parsed.get("Income_Est") or base.get("Income_Est") or sim_ctx.get("Income_Est") or 3_500_000.0)
    rent = float(parsed.get("Monthly_Rent") or base.get("Monthly_Rent") or sim_ctx.get("Monthly_Rent") or 1_200_000.0)
    dep = (
        float(parsed["Deposit_IDR"])
        if "Deposit_IDR" in parsed
        else float(base["Deposit_IDR"]) if base.get("Deposit_IDR") is not None
        else float(round(rent * 0.5))
    )
    late = int(parsed.get("Late_History_Count", 0))
    dpd = int(parsed.get("Days_Past_Due", 0))
    room_type = str(parsed.get("Room_Type") or base.get("Room_Type") or sim_ctx.get("Room_Type") or "Kamar AC")
    scoring_mode = str(parsed.get("scoring_mode") or "full_db")

    loc = resolve_location_profile(region=parsed.get("region") or base.get("region"))
    macro_cached = artifacts.get("macro_snapshot") or {}
    living_cached = artifacts.get("living_benchmark") or {}
    weather_cached = artifacts.get("weather_snapshot") or {}

    payload = {
        "Income_Est": inc,
        "Monthly_Rent": rent,
        "Deposit_IDR": dep,
        "Late_History_Count": late,
        "Days_Past_Due": dpd,
        "Room_Type": room_type,
        "scoring_mode": scoring_mode,
        "Paid_Invoices_Count": 0 if scoring_mode == "cold_start" else 3,
        "Tenure_Months": 0 if scoring_mode == "cold_start" else 6,
        "SmartLock_Access_Count": 0 if scoring_mode == "cold_start" else 45,
        "Electricity_Model": "Token Mandiri",
        "region": loc["key"],
    }
    res = score_single_payload(
        _STATE["model"],
        payload,
        macro=macro_cached,
        living_benchmark=living_cached,
        weather=weather_cached,
        location_profile=loc,
    )
    prob = float(res.get("prob_default_pct", 0.0))
    tier_title = str(res.get("tier_title") or res.get("tier_badge") or "")
    tier_badge = str(res.get("tier_badge") or "")
    audit = res.get("audit_metrics") or {}
    cash = audit.get("discretionary_cash_idr")
    bill = audit.get("total_room_bill_idr")
    bti = audit.get("bill_to_income_ratio")
    sb = res.get("stage_breakdown") or {}
    mode_used = res.get("scoring_mode_used") or scoring_mode
    cov = dep / max(rent, 1.0)

    verdict = "AMAN (Hijau)" if tier_badge == "success" else "WASPADA (Kuning)" if tier_badge == "warning" else "RISIKO TINGGI (Merah)"
    clamp_note = (
        f"\n  (Catatan: input gaji {_format_idr_py(parsed['income_clamped_from'])} dibatasi ke plafon validasi model {_format_idr_py(100_000_000)}.)"
        if parsed.get("income_clamped_from")
        else ""
    )
    lines = [
        f"Hasil simulasi cepat What-If (dihitung langsung oleh model ML Python · lokasi {loc['city_name'] or loc['label']}):",
        f"- Status: {verdict} — probabilitas gagal bayar {prob:.2f}% ({tier_title}, mode {mode_used}).",
        f"- Asumsi input: Pendapatan {_format_idr_py(inc)}, Sewa {_format_idr_py(rent)} ({room_type}), Deposit {_format_idr_py(dep)} ({cov:.2f}x sewa), Telat {late}x, DPD {dpd} hari.{clamp_note}",
    ]
    if bill is not None and bti is not None:
        lines.append(f"- Estimasi tagihan total kamar {_format_idr_py(bill)} (Bill/Income {float(bti)*100:.1f}%).")
    if cash is not None:
        cash_label = "defisit" if float(cash) < 0 else "surplus"
        lines.append(f"- Sisa kas bebas bulanan: {cash_label} {_format_idr_py(cash)}.")
    if sb.get("level1_env_expert_pct") is not None and sb.get("level1_fin_expert_pct") is not None:
        lines.append(
            f"- Jejak Hierarchy: Env {sb['level1_env_expert_pct']}% + Fin {sb['level1_fin_expert_pct']}% → Soft-Vote {sb.get('level2_soft_vote_pct')}% → Final {sb.get('level3_rf_final_pct')}%."
        )
    if tier_badge != "success":
        ideal_rent = inc * 0.35
        lines.append(
            f"Saran cepat: agar lebih aman (Hijau), idealnya total sewa+listrik ≤ {_format_idr_py(ideal_rent)}/bln dan deposit minimal 1x sewa ({_format_idr_py(rent)})."
        )
    else:
        lines.append("Saran cepat: tetap kunci kontrak digital & jaga DPD = 0 hari agar profil tetap hijau.")

    sugg = [
        f"Berapa sewa maksimal biar gaji {max(1, int(round(inc/1_000_000)))}jt aman?",
        "Kalau pindah ke Jakarta gimana?",
        "Kalau kamar Non-AC gimana?",
    ]
    apply_p = {
        "Income_Est": int(round(inc)),
        "Monthly_Rent": int(round(rent)),
        "Deposit_IDR": int(round(dep)),
        "Room_Type": room_type,
        "region": loc["key"],
    }
    return "\n".join(lines), sugg, apply_p


def _build_eli5_followup(
    history: List[Dict[str, Any]],
    sim_ctx: Dict[str, Any],
    artifacts: Dict[str, Any],
) -> str:
    last_intent = ""
    last_text = ""
    for msg in reversed(history or []):
        if isinstance(msg, dict) and msg.get("role") == "assistant":
            last_intent = str(msg.get("intent") or "")
            last_text = str(msg.get("text") or "").lower()
            break

    pm_m = (artifacts.get("primary_model") or {}).get("metrics") or {}
    if last_intent == "hierarchy_architecture" or "hierarchical level voting" in last_text:
        return (
            "Versi gampangnya (bahasa awam):\n"
            "Bayangkan menilai calon penyewa kost seperti sidang 2 guru + 1 kepala sekolah:\n"
            "- Guru 1 (XGBoost Lingkungan, bobot 20%) cek cuaca, pemakaian listrik, dan harga pangan.\n"
            "- Guru 2 (XGBoost Keuangan, bobot 80%) cek gaji, harga sewa, deposit, dan riwayat telat.\n"
            "- Kepala Sekolah (Meta Random Forest) menimbang nilai kedua guru lalu mengeluarkan angka peluang nunggak yang lebih jujur.\n"
            "Hasilnya jauh lebih adil dibanding cuma melihat 1 faktor saja."
        )
    if last_intent == "kmeans_clustering" or "silhouette" in last_text or "k-means" in last_text:
        return (
            "Versi gampangnya K-Means:\n"
            "Bayangkan ada 3.000 anak kost di satu lapangan, lalu kita suruh mereka berkelompok sendiri sesuai kemiripan gaji, sisa uang, dan kebiasaan telat — tanpa diberi tahu siapa yang nunggak (Mode Tanpa Label).\n"
            "Ternyata setelah diberi tanda merah/hijau (Mode Berlabel), kelompok yang uangnya pas-pasan memang berisi paling banyak penunggak (C3: 79,26%) sedangkan kelompok hemat/mapan paling sedikit (C0: 7,65%)."
        )
    if last_intent in ("simulation_explain", "whatif_simulation", "actionable_reduce_risk") or sim_ctx.get("prob_default_pct") is not None:
        prob = sim_ctx.get("prob_default_pct")
        cash = sim_ctx.get("discretionary_cash_idr")
        bti = sim_ctx.get("bill_to_income_ratio")
        if prob is not None:
            cash_txt = f"sisa uang bulanan {_format_idr_py(cash)}" if cash is not None else "arus kas"
            bti_txt = f"sewa+listrik memakan {float(bti)*100:.1f}% gaji" if bti is not None else ""
            return (
                f"Versi gampangnya hasil simulasi kamu:\n"
                f"Peluang terlambat bayar terbaca {float(prob):.2f}% terutama karena {cash_txt}"
                + (f" dan {bti_txt}." if bti_txt else ".")
                + "\nKalau uang makan + sewa melebihi gaji, meski belum pernah telat, AI tetap memberi peringatan dini supaya pemilik kost minta deposit lebih aman."
            )
    return (
        "Versi gampangnya proyek KostKu:\n"
        "Web ini seperti 'alat cek kesehatan dompet' khusus anak kost. Kamu isi gaji, harga kost, deposit, dan kota — lalu AI menggabungkan harga pangan/UMK asli hari ini untuk memprediksi peluang telat bayar (Hijau = aman, Kuning = waspada, Merah = risiko tinggi).\n"
        f"Akurasinya diuji pada 200.000 data uji dengan ROC-AUC {pm_m.get('roc_auc', 0.9489)}."
    )


def _build_simulation_explanation(sim_ctx: Dict[str, Any], pm: Dict[str, Any], pm_m: Dict[str, Any]) -> str:
    prob = sim_ctx.get("prob_default_pct")
    if prob is None:
        return (
            "Belum ada konteks simulasi aktif yang dikirim. Silakan klik tombol Calculate di tab Kalkulasi "
            "lalu tanyakan kembali agar saya bisa membedah alasan skor risikonya secara spesifik."
        )
    tier = sim_ctx.get("tier_title") or sim_ctx.get("tier_badge") or "Tidak diketahui"
    mode_used = sim_ctx.get("scoring_mode_used") or "full_db"
    rent = sim_ctx.get("Monthly_Rent")
    inc = sim_ctx.get("Income_Est")
    dep = sim_ctx.get("Deposit_IDR")
    khl = sim_ctx.get("Basic_Living_Cost")
    bill = sim_ctx.get("total_room_bill_idr")
    bti = sim_ctx.get("bill_to_income_ratio")
    cash = sim_ctx.get("discretionary_cash_idr")
    late = sim_ctx.get("Late_History_Count")
    dpd = sim_ctx.get("Days_Past_Due")
    sb = sim_ctx.get("stage_breakdown") if isinstance(sim_ctx.get("stage_breakdown"), dict) else {}
    top_drivers = sim_ctx.get("top_drivers") if isinstance(sim_ctx.get("top_drivers"), list) else []

    lines = [
        f"Hasil simulasi aktif saat ini: probabilitas gagal bayar {float(prob):.2f}% ({tier}) · mode {mode_used}."
    ]
    reasons = []
    if cash is not None:
        cash_num = int(round(float(cash)))
        if cash_num < 0:
            reasons.append(f"Kas bebas riil defisit {_format_idr_py(cash_num)} (pengeluaran pokok + tagihan melebihi pendapatan)")
        else:
            reasons.append(f"Kas bebas riil tersisa {_format_idr_py(cash_num)} per bulan")
    if bti is not None:
        bti_num = float(bti)
        status_bti = "sangat berat (>50%)" if bti_num > 0.5 else "moderat (35%–50%)" if bti_num > 0.35 else "aman (≤35%)"
        reasons.append(f"Rasio tagihan kamar/pendapatan = {bti_num*100:.1f}% ({status_bti})")
    if late is not None or dpd is not None:
        late_n = int(late or 0)
        dpd_n = int(dpd or 0)
        if late_n > 0 or dpd_n > 0:
            reasons.append(f"Ada riwayat telat {late_n}x dan keterlambatan berjalan {dpd_n} hari (DPD)")
        else:
            reasons.append("Riwayat telat 0x & DPD 0 hari (jika skor tetap tinggi, pemicu utamanya adalah tekanan rasio tagihan/defisit kas)")
    if dep is not None and rent is not None and float(rent) > 0:
        cov = float(dep) / max(float(rent), 1.0)
        reasons.append(f"Deposit {_format_idr_py(dep)} menutup {cov:.2f}x sewa bulanan ({_format_idr_py(rent)})")
    if inc is not None:
        extra_bits = [f"Pendapatan {_format_idr_py(inc)}"]
        if bill is not None:
            extra_bits.append(f"Total tagihan kamar {_format_idr_py(bill)}")
        if khl is not None:
            extra_bits.append(f"KHL Bapanas {_format_idr_py(khl)}")
        reasons.append(", ".join(extra_bits))

    if reasons:
        lines.append("Faktor utama yang menjelaskan skor ini:\n" + "\n".join(f"- {r}" for r in reasons))

    if sb.get("level1_env_expert_pct") is not None and sb.get("level1_fin_expert_pct") is not None:
        lines.append(
            f"Alur otak Hierarchy: Env Expert {sb.get('level1_env_expert_pct')}% (w={round(float(pm.get('w_env', 0.2))*100)}%) "
            f"+ Fin Expert {sb.get('level1_fin_expert_pct')}% (w={round(float(pm.get('w_fin', 0.8))*100)}%) "
            f"→ Soft-Vote {sb.get('level2_soft_vote_pct')}% → Final {sb.get('level3_rf_final_pct')}% "
            f"(Ambang Kuning {round(float(pm.get('warning_threshold', 0.38))*100, 1)}%, Merah {round(float(pm.get('calibrated_threshold', 0.805))*100, 1)}%)."
        )
    if top_drivers:
        drv_str = ", ".join(
            f"{d.get('key', '')} (z={float(d.get('z_score', 0)):+.2f})"
            for d in top_drivers[:3]
            if isinstance(d, dict) and d.get("key")
        )
        if drv_str:
            lines.append(f"Fitur paling menonjol (z-score): {drv_str}.")
    return "\n".join(lines)


def _grounded_project_llm_reply(
    question: str,
    context: Dict[str, Any],
    history: Optional[List[Dict[str, Any]]] = None,
) -> Tuple[str, str, str, List[str], Optional[Dict[str, Any]]]:
    """
    Answer public user, tenant, owner, and lecturer questions about KostKu AI using optional
    Gemma/Gemini API (if GEMINI_API_KEY or OLLAMA_HOST is configured) with a strict 30-intent
    Grounded RAG + Live What-If & Counterfactual ML Simulator router fallback.
    Returns (answer, engine_label, intent_name, follow_up_suggestions, apply_payload).
    """
    artifacts = _STATE.get("artifacts") or {}
    pm = artifacts.get("primary_model") or {}
    pm_m = pm.get("metrics") or {}
    cs = artifacts.get("cold_start_model") or {}
    cs_m = cs.get("metrics") or {}
    km = artifacts.get("kmeans_clusters") or {}
    cal_audit = artifacts.get("calibration_audit") or {}
    ds = artifacts.get("dataset_stats") or {}
    reg_bench = artifacts.get("regulatory_benchmarks") or {}
    benchmarks = artifacts.get("benchmarks") or []
    ablation = artifacts.get("ablation") or []
    feat_imp = artifacts.get("feature_importance") or []
    regional = artifacts.get("regional_benchmarks") or []
    sim_ctx = context or {}
    safe_history = history[-6:] if isinstance(history, list) else []
    prev_whatif = _extract_last_whatif_state(safe_history)

    w_env_pct = round(float(pm.get("w_env", 0.2)) * 100)
    w_fin_pct = round(float(pm.get("w_fin", 0.8)) * 100)
    warn_pct = round(float(pm.get("warning_threshold", 0.38)) * 100, 1)
    crit_pct = round(float(pm.get("calibrated_threshold", 0.805)) * 100, 1)
    crit_upper = round(crit_pct - 0.1, 1)
    city_names = ", ".join(
        str(r.get("city_name") or r.get("label") or "").replace("Kota ", "").replace("Kab. ", "")
        for r in regional[:17]
        if isinstance(r, dict)
    )

    system_fact_sheet = (
        f"Proyek KostKu Risk Intelligence (Penambangan Data FTIK UDINUS, Oscar Herdian Wijaya A11.2025.16309). "
        f"Arsitektur: Hierarchical Level Voting (XGBoost Env w={pm.get('w_env', 0.2)} + XGBoost Fin w={pm.get('w_fin', 0.8)} -> Soft-Voting -> Meta Random Forest + Platt Sigmoid). "
        f"Metrik holdout {ds.get('holdout_rows', 200000)} (dari {ds.get('total_rows', 1000000)} baris): ROC-AUC={pm_m.get('roc_auc', 0.9489)}, PR-AUC={pm_m.get('pr_auc', 0.9386)}, "
        f"Precision={round(float(pm_m.get('precision', 0.9364))*100, 2)}%, Recall={round(float(pm_m.get('recall', 0.7254))*100, 2)}%, F1={pm_m.get('f1_score', 0.8175)}, Brier={pm_m.get('brier_score', 0.0882)}. "
        f"Cold-Start ROC-AUC={cs_m.get('roc_auc', 0.8269)}. "
        f"K-Means k=4 Silhouette={km.get('silhouette_score', 0.1778)}. "
        f"Kota UMK 2026: {city_names}. "
        f"Simulasi aktif saat ini: {json.dumps(sim_ctx, ensure_ascii=False)[:900]}."
    )
    compact_history = "\n".join(
        f"{m.get('role', 'user')}: {str(m.get('text') or '')[:220]}"
        for m in safe_history
        if isinstance(m, dict)
    )

    gemini_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if gemini_key:
        try:
            g_url = f"https://generativelanguage.googleapis.com/v1beta/models/gemma-3-27b-it:generateContent?key={urllib.parse.quote(gemini_key)}"
            prompt_txt = f"Konteks Proyek Resmi:\n{system_fact_sheet}\n\n"
            if compact_history:
                prompt_txt += f"Riwayat Chat Singkat:\n{compact_history}\n\n"
            prompt_txt += f"Pertanyaan: {question}\nJawab ramah, ringkas, akurat dalam bahasa Indonesia berdasarkan fakta di atas."
            g_body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt_txt}]}]}).encode("utf-8")
            req = urllib.request.Request(g_url, data=g_body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            if txt:
                return txt, "Gemma 3 (Gemini API)", "llm_gemini", [
                    "Kenapa skor simulasi saya seperti ini?",
                    "Bagaimana cara menurunkan skor risiko saya?",
                    "Bandingkan akurasi antar model",
                ], None
        except Exception:
            pass

    ollama_host = (os.environ.get("OLLAMA_HOST") or "").strip()
    if ollama_host:
        try:
            o_model = os.environ.get("OLLAMA_MODEL", "gemma4")
            prompt_txt = f"Konteks Proyek Resmi:\n{system_fact_sheet}\n\n"
            if compact_history:
                prompt_txt += f"Riwayat Chat Singkat:\n{compact_history}\n\n"
            prompt_txt += f"Pertanyaan: {question}\nJawab ramah, ringkas, akurat dalam bahasa Indonesia."
            o_body = json.dumps({"model": o_model, "prompt": prompt_txt, "stream": False}).encode("utf-8")
            req = urllib.request.Request(f"{ollama_host.rstrip('/')}/api/generate", data=o_body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = str(data.get("response") or "").strip()
            if txt:
                return txt, f"Ollama ({o_model})", "llm_ollama", [
                    "Kenapa skor simulasi saya seperti ini?",
                    "Bagaimana cara menurunkan skor risiko saya?",
                    "Jelaskan K-Means tanpa label vs berlabel",
                ], None
        except Exception:
            pass

    q_norm_raw = _normalize_chat_query(question)
    q_clean = _fuzzy_fix_domain_tokens(re.sub(r"[^\w\s-]", " ", q_norm_raw))
    q_clean = re.sub(r"\s+", " ", q_clean).strip()
    tokens = q_clean.split()

    default_oos_sugg = [
        "Cara pakai web ini gimana?",
        "Kalau gaji 4jt sewa 1,2jt deposit 1jt aman gak?",
        "Kenapa pakai Hierarchy ML?",
    ]

    if not q_clean:
        return (
            "Silakan ketik pertanyaan dengan kata atau kalimat yang jelas. "
            "Contoh: \"Cara pakai web ini gimana?\", \"Kalau gaji 4jt sewa 1,2jt aman gak?\", atau \"Kenapa pakai Hierarchy ML?\".",
            "KostKu Grounded Project Assistant",
            "empty_or_punct",
            default_oos_sugg,
            None,
        )

    if _is_out_of_domain(q_clean):
        return (
            f"Maaf, pertanyaan \"{question[:120]}\" berada di luar cakupan basis pengetahuan proyek KostKu "
            "(Asisten ini berjalan mode Grounded Project RAG tanpa API LLM eksternal agar bebas halusinasi).\n\n"
            "Hal yang bisa saya bantu dengan akurat:\n"
            "- Panduan cara pakai web untuk pemilik kost & calon penyewa\n"
            "- Simulasi cepat What-If (contoh: \"Kalau gaji 5jt sewa 1jt deposit 1jt aman gak?\")\n"
            "- Diagnosa & tips menurunkan skor risiko aktif (Hijau / Kuning / Merah)\n"
            "- Detail teknis UAS: Hierarchy ML, K-Means, data leakage, z-score, & sitasi ilmiah",
            "KostKu Grounded Project Assistant",
            "out_of_scope",
            default_oos_sugg,
            None,
        )

    # 1. Counterfactual Solver (max rent / min income / min deposit for Tier 1 Hijau)
    parsed_cf = _parse_counterfactual_query(question, sim_ctx, prev_whatif=prev_whatif)
    if parsed_cf:
        try:
            ans_cf, sugg_cf, apply_cf = _run_live_counterfactual_reply(parsed_cf, artifacts, pm)
            return ans_cf, "KostKu Grounded RAG + Live ML", "whatif_counterfactual", sugg_cf, apply_cf
        except Exception:
            pass

    # 2. Check Head-to-Head A vs B comparison first, then single or multi-turn What-If
    parsed_cmp = _parse_whatif_comparison(question)
    if parsed_cmp:
        try:
            ans_cmp, sugg_cmp, apply_cmp = _run_live_comparison_reply(parsed_cmp, artifacts)
            return ans_cmp, "KostKu Grounded RAG + Live ML", "whatif_comparison", sugg_cmp, apply_cmp
        except Exception:
            pass

    parsed_whatif = _parse_inline_whatif(question)
    is_followup_modifier = bool(
        prev_whatif
        and re.search(r"^(?:kalau|klo|gimana\s+kalau|bagaimana\s+kalau|pindah|ganti|ubah|coba)\b", q_clean)
        and (
            _extract_distinct_cities(question.lower())
            or re.search(r"\b(?:non[\s-]?ac|kipas|ac|deposit|depo|sewa|gaji)\b", question.lower())
        )
    )
    if is_followup_modifier and parsed_whatif is None:
        cities_mod = _extract_distinct_cities(question.lower())
        parsed_whatif = {}
        if cities_mod:
            parsed_whatif["region"] = cities_mod[0]
        if re.search(r"\bnon[\s-]?ac\b|\bkipas\b", question.lower()):
            parsed_whatif["Room_Type"] = "Non-AC"
        elif re.search(r"(?<!non[\s-])\bac\b", question.lower()):
            parsed_whatif["Room_Type"] = "Kamar AC"

    if parsed_whatif and (
        ("Income_Est" in parsed_whatif and "Monthly_Rent" in parsed_whatif)
        or ("Deposit_IDR" in parsed_whatif and (sim_ctx.get("prob_default_pct") is not None or prev_whatif is not None))
        or (is_followup_modifier and prev_whatif is not None)
    ):
        try:
            ans_wi, sugg_wi, apply_wi = _run_live_whatif_reply(
                parsed_whatif, sim_ctx, artifacts, pm, pm_m, prev_whatif=prev_whatif
            )
            return ans_wi, "KostKu Grounded RAG + Live ML", "whatif_simulation", sugg_wi, apply_wi
        except Exception:
            pass

    bm_lines = [
        f"- {b.get('name')}: ROC-AUC {b.get('roc_auc')}, PR-AUC {b.get('pr_auc')}, P {round(float(b.get('precision', 0))*100, 1)}%, R {round(float(b.get('recall', 0))*100, 1)}%"
        for b in benchmarks[:8]
        if isinstance(b, dict)
    ]
    ab_lines = [
        f"- {a.get('stage')}: AUC {a.get('roc_auc')}, PR-AUC {a.get('pr_auc')}"
        for a in ablation[:4]
        if isinstance(a, dict)
    ]
    cl_lines = [
        f"- {c['label']}: {c['share_pct']}% populasi, default {c['default_rate_pct']}%, rata-rata Bill/Income {c['avg_bill_to_income']}x, kas bebas {_format_idr_py(c['avg_discretionary_cash_idr'])}"
        for c in (km.get("clusters") or [])
    ]
    fi_lines = [
        f"- {f.get('feature') or f.get('key')}: {f.get('importance_pct')}% ({f.get('domain', '-')})"
        for f in feat_imp[:8]
        if isinstance(f, dict)
    ]
    grace_days = reg_bench.get("dunning_grace_period_days", 2)
    daily_fee = reg_bench.get("dunning_daily_late_fee_idr", 5000)

    intents: list[Tuple[str, list[Tuple[str, int]], Any, List[str]]] = [
        (
            "how_to_use_guide",
            [
                ("cara pakai", 4), ("cara menggunakan", 4), ("how to use", 4), ("tutorial", 4),
                ("panduan", 4), ("web buat apa", 4), ("aplikasi buat apa", 4), ("fungsi web", 4),
                ("gratis", 4), ("berbayar", 3), ("pakai umum", 4), ("dipakai umum", 4),
                ("langkah pakai", 4), ("cek calon", 3), ("mulai dari mana", 4),
                ("bisa pakai", 2), ("what is this app", 4), ("how does this work", 3),
            ],
            lambda: (
                "Panduan singkat memakai KostKu Risk Intelligence (100% gratis untuk edukasi & simulasi):\n"
                "1) Pilih lokasi kost (17 kota UMK 2026 atau tempel link Google Maps) — panel kiri AUTO FILL · API otomatis menarik UMK, harga pangan Bapanas, CPI, FX, & cuaca real-time.\n"
                "2) Isi panel kanan FILL MANUAL · UTAMA (gaji/pendapatan, harga sewa, deposit, tipe kamar, riwayat telat, dan DPD). Kalau calon penyewa baru belum pernah ngekos, biarkan 0 histori atau aktifkan mode Cold-Start.\n"
                "3) Klik tombol Calculate untuk memproses risiko di model Hierarchy XGBoost → Soft-Voting → Meta-RF dan lihat hasil Hijau/Kuning/Merah.\n"
                "4) Atau uji cepat langsung di chat ini, contoh: \"Kalau gaji 4jt sewa 1,2jt deposit 1jt aman gak?\"."
            ),
            [
                "Apa bedanya hijau, kuning, dan merah?",
                "Kalau calon penyewa baru belum pernah ngekos gimana?",
                "Kalau gaji 4jt sewa 1,2jt deposit 1jt aman gak?",
            ],
        ),
        (
            "what_assistant_can_do",
            [
                ("bisa tanya apa", 4), ("bisa nanya apa", 4), ("tanya apa saja", 4), ("daftar pertanyaan", 4),
                ("pake model apa", 4), ("pakai model apa", 4), ("chatgpt", 4), ("gemma", 4),
                ("asisten ini", 3), ("chat ini", 3), ("llm", 3), ("bantuan", 3), ("help", 3), ("menu", 2),
                ("ai chat", 3),
            ],
            lambda: (
                "Saya Asisten Proyek KostKu yang berjalan di mode Grounded Project RAG (tanpa API key berbayar / ChatGPT) agar bebas halusinasi dan 100% akurat sesuai data proyek.\n"
                "Catatan: jika operator mengaktifkan GEMINI_API_KEY (Gemma 3) atau OLLAMA_HOST (Gemma 4), jawaban otomatis memakai LLM lokal/API dengan fakta proyek ini.\n\n"
                "Topik yang bisa Anda tanyakan:\n"
                "- Praktis: cara pakai, arti warna Hijau/Kuning/Merah, tips turunin risiko, kota tersedia, listrik token\n"
                "- Simulasi cepat What-If: \"Kalau gaji 5jt sewa 1jt deposit 1jt aman gak?\"\n"
                "- Teknis UAS: Hierarchy ML, K-Means Silhouette 0.1778, data leakage, z-score, perbandingan model, kelemahan, & sitasi"
            ),
            [
                "Cara pakai web ini gimana?",
                "Kalau gaji 5jt sewa 1jt deposit 1jt aman gak?",
                "Kenapa pakai Hierarchy ML?",
            ],
        ),
        (
            "tier_colors_meaning",
            [
                ("hijau kuning", 4), ("kuning merah", 4), ("hijau merah", 4), ("bedanya hijau", 4),
                ("arti warna", 4), ("arti tier", 4), ("3 tier", 3), ("tiga tier", 3),
                ("tier 1", 3), ("tier 2", 3), ("tier 3", 3), ("zona hijau", 3), ("zona merah", 3),
            ],
            lambda: (
                f"Arti 3 warna status risiko (3-Tier SLA KostKu):\n"
                f"- Hijau / Tier 1 Aman (< {warn_pct}%): daya beli sehat & kas bebas mencukupi. Lanjutkan kontrak standar + pengingat H-5 otomatis.\n"
                f"- Kuning / Tier 2 Waspada ({warn_pct}%–{crit_upper}%): arus kas mulai ketat atau ada gesekan kecil. Disarankan deposit minimal 1x sewa, TTD kontrak digital, dan pemantauan H-3.\n"
                f"- Merah / Tier 3 Kritis (≥ {crit_pct}%): risiko tinggi terlambat/gagal bayar (defisit kas atau riwayat telat berat). Wajib proteksi deposit ≥ 1,5x sewa, opsi cicilan/kamar lebih terjangkau, atau tinjau ulang persetujuan kontrak."
            ),
            [
                "Bagaimana cara menurunkan skor risiko saya?",
                "Berapa rekomendasi deposit yang aman?",
                "Kalau telat bayar 3 hari kena denda gimana?",
            ],
        ),
        (
            "actionable_reduce_risk",
            [
                ("menurunkan skor", 4), ("turunkan skor", 4), ("turunin skor", 4), ("turunkan risiko", 4),
                ("biar aman", 4), ("jadi hijau", 4), ("biar hijau", 4), ("solusi", 3),
                ("tips aman", 4), ("saran menurunkan", 4), ("rekomendasi deposit", 4), ("deposit aman", 4),
                ("berapa deposit", 4), ("harus bagaimana", 3),
            ],
            lambda: _build_actionable_risk_tips(sim_ctx, pm),
            [
                "Apa bedanya hijau, kuning, dan merah?",
                "Kenapa skor simulasi saya seperti ini?",
                "Kalau gaji 4jt sewa 1jt deposit 1,5jt aman gak?",
            ],
        ),
        (
            "simulation_explain",
            [
                ("kenapa tinggi", 4), ("kenapa rendah", 4), ("kenapa merah", 4), ("kenapa kuning", 4),
                ("kenapa hijau", 4), ("kenapa aman", 4), ("kenapa bahaya", 4), ("kenapa nunggak", 4),
                ("status saat ini", 4), ("prediksi aktif", 4), ("kas bebas", 3), ("simulasi aktif", 4),
                ("why is my risk", 4), ("score so high", 4), ("skor saya", 4), ("hasil saya", 4),
                ("hasil simulasi", 4), ("hasil prediksi", 4), ("hasil skor", 4),
                ("simulasi", 2), ("skor", 2), ("probabilitas", 2), ("defisit", 2), ("hitung", 1),
            ],
            lambda: _build_simulation_explanation(sim_ctx, pm, pm_m),
            [
                "Bagaimana cara menurunkan skor risiko saya?",
                "Jelaskan pakai bahasa sederhana",
                "Kenapa pakai Hierarchy ML?",
            ],
        ),
        (
            "real_ai_vs_hardcode",
            [
                ("hardcode", 5), ("if else", 5), ("bukan ai", 4), ("ai asli", 4), ("asli ai", 4),
                ("beneran ai", 5), ("manual rule", 4), ("rule based", 4), ("boongan", 4),
            ],
            lambda: (
                "Bukan hardcode if-else: keputusan dihitung dari model Machine Learning terlatih sungguhan.\n"
                f"- Backend Python menjalankan model joblib hasil pelatihan 800.000 baris (evaluasi holdout 200.000 baris): 2 pakar XGBoost + Monotonic Constraints → Meta Random Forest + kalibrasi Platt Sigmoid (ROC-AUC {pm_m.get('roc_auc', 0.9489)}).\n"
                "- Mode offline browser menjalankan Tiny-GBDT hasil distilasi pohon keputusan (85 pohon Full-DB + 30 pohon Cold-Start), bukan rumus if-else manual.\n"
                "- Aturan SLA (mis. grace period 2 hari & denda Rp 5.000/hari) hanya dipakai untuk kebijakan tindakan setelah probabilitas ML keluar."
            ),
            [
                "Bandingkan akurasi antar model",
                "Bagaimana mencegah data leakage saat stacking?",
                "Jelaskan K-Means tanpa label vs berlabel",
            ],
        ),
        (
            "calculate_loading_delay",
            [
                ("loading lama", 5), ("loadingnya lama", 5), ("calculate lama", 5), ("tombol calculate", 4),
                ("kenapa lama", 4), ("kok lama", 4), ("tunggu lama", 4), ("delay", 3), ("loading", 3),
            ],
            lambda: (
                "Tombol Calculate memang menampilkan animasi loading progresif (minimal ~5 detik dan menyesuaikan kecepatan koneksi/latensi API pengguna) agar:\n"
                "1) Pengguna dapat melihat tahapan proses pipeline secara jelas (tarik telemetri makro → preprocessing z-score → Level 1 XGBoost → Level 2 Soft-Vote → Level 3 Meta-RF).\n"
                "2) Mencegah double-submit saat request live ke server Python sedang berjalan.\n"
                "Di sisi teknis backend sendiri, inferensi `/api/predict` hanya memakan waktu sekitar 150–400 ms saat cache telemetri dikirim inline."
            ),
            [
                "Cara pakai web ini gimana?",
                "Apakah offline di browser sama dengan server Python?",
                "Kenapa pakai Hierarchy ML?",
            ],
        ),
        (
            "multi_city_coverage",
            [
                ("kota lain", 4), ("luar semarang", 4), ("jakarta", 4), ("bandung", 4), ("surabaya", 4),
                ("yogyakarta", 4), ("malang", 4), ("makassar", 4), ("medan", 4), ("denpasar", 4),
                ("depok", 4), ("bekasi", 4), ("tangerang", 4), ("solo", 4), ("surakarta", 4),
                ("kediri", 4), ("mataram", 4), ("sleman", 4), ("jatinangor", 4), ("bisa dipakai di", 4),
                ("wilayah mana", 4), ("17 kota", 4), ("kota apa", 4),
            ],
            lambda: (
                f"Ya! Sistem sudah mendukung {len(regional) or 17} kota/wilayah UMK/UMP 2026 di seluruh Indonesia plus input koordinat / link Google Maps bebas:\n"
                f"- {city_names}.\n"
                "Saat Anda mengganti lokasi, sistem otomatis memperbarui UMK/UMP 2026 wilayah tersebut, harga pangan provinsi dari Bapanas RI, serta suhu & kelembapan dari Open-Meteo."
            ),
            [
                "Dari mana sumber data real-time diambil?",
                "Kalau gaji 5jt sewa 1,8jt di Jakarta aman gak?",
                "Cara pakai web ini gimana?",
            ],
        ),
        (
            "why_food_macro_matters",
            [
                ("harga beras", 5), ("telur tepung", 5), ("pangan ikut", 5), ("kenapa pangan", 5),
                ("kenapa beras", 5), ("kenapa telur", 5), ("kenapa harga", 6), ("ikut dihitung", 6),
                ("kenapa inflasi", 5), ("kenapa cuaca", 5), ("kenapa makro", 5),
                ("hubungannya pangan", 5), ("makan sebulan", 4),
            ],
            lambda: (
                "Kenapa harga beras, telur, tepung, kedelai, & makro ikut dihitung?\n"
                "Karena penghuni kost membayar sewa dari *sisa gaji setelah biaya makan pokok (KHL)*.\n"
                "Contoh: gaji Rp 2.000.000 dan sewa Rp 1.100.000 terlihat masih sisa Rp 900.000. Tapi ketika KHL pangan (beras, telur, ayam, minyak, gula, kedelai, tepung, cabai, bawang) naik menjadi ~Rp 1.500.000/bln, kas bebas riilnya justru defisit sehingga risiko telat bayar melonjak.\n"
                "Inilah sebabnya Pakar Lingkungan/Makro (XGBoost w=20%) ikut membaca inflasi CPI, kurs USD/IDR, IHSG, dan suhu panas (beban AC/listrik)."
            ),
            [
                "Dari mana sumber data real-time diambil?",
                "Kenapa skor simulasi saya seperti ini?",
                "Bagaimana cara menurunkan skor risiko saya?",
            ],
        ),
        (
            "pln_electricity_appliances",
            [
                ("token", 4), ("prabayar", 4), ("pascabayar", 4), ("non token", 4), ("listrik token", 4),
                ("golongan pln", 4), ("tarif pln", 4), ("watt", 3), ("elektronik", 3), ("kwh", 3), ("pln", 3),
            ],
            lambda: (
                "Perbedaan skema listrik pada perhitungan tagihan kamar:\n"
                "- Token Prabayar: pemakaian kWh (berdasarkan tipe kamar AC/Non-AC + katalog elektronik custom seperti PC, kulkas mini, heater) dihitung terpisah memakai tarif resmi Permen ESDM No. 7/2024 (Rp 605–Rp 1.699,53/kWh) sebagai estimasi beban kas keluar bulanan.\n"
                "- All-In / Non-Token: biaya listrik sudah dibundel pemilik kost (risiko lonjakan kWh masuk ke tekanan operasional kamar/delta kWh bulanan).\n"
                "- Anda dapat menambah/mengubah alat elektronik custom di panel kanan (bagian Opsional) agar estimasi kWh makin realistis."
            ),
            [
                "Input apa saja yang dipakai model (42 fitur)?",
                "Bagaimana cara menurunkan skor risiko saya?",
                "Apa bedanya hijau, kuning, dan merah?",
            ],
        ),
        (
            "multi_domain_generalization",
            [
                ("iuran", 4), ("spp", 4), ("ipl", 4), ("bpjs", 4),
                ("utang", 4), ("hutang", 4), ("cicilan", 4), ("angsuran", 4),
                ("paylater", 4), ("kredit", 3), ("pinjaman", 3), ("dsr", 4), ("multi domain", 4),
            ],
            lambda: (
                "Ya! Selain sewa kost, engine AI KostKu juga mendukung **Mode Multi-Domain** untuk memprediksi risiko gagal bayar **Iuran Rutin (SPP / IPL / BPJS)** maupun **Cicilan / Utang Mikro & PayLater**:\n"
                "- **Mengapa Valid Secara Ilmiah:** Model utama memang dijangkarkan ke **30.000 data kredit riil UCI Default Credit Card Clients** (*Yeh & Lien, 2009*), sehingga struktur *Debt Service Ratio* (DSR = kewajiban/pendapatan), sisa kas bebas (*Discretionary Cash*), riwayat telat (`Late_History_Count`), dan `Days_Past_Due` identik dengan risiko gagal bayar cicilan/iuran.\n"
                "- **Cara Pakai di Dashboard:** Di panel `FILL MANUAL · UTAMA`, pilih tombol **Iuran Rutin (SPP/IPL/BPJS)** atau **Cicilan / Utang Mikro** — beban listrik & perangkat kamar otomatis dinolkan (`0`) dan indikator **DSR (ideal ≤ 35%)** aktif otomatis.\n"
                "- **Coba di Chat:** Ketik langsung `\"Berapa cicilan maksimal biar gaji 5jt aman?\"` atau `\"Kalau gaji 4jt cicilan 1,5jt tanpa agunan aman gak?\"`."
            ),
            [
                "Berapa cicilan maksimal biar gaji 5jt aman?",
                "Kalau gaji 4jt iuran 800rb aman gak?",
                "Kenapa pakai Hierarchy ML?",
            ],
        ),
        (
            "cold_start_non_kost",
            [
                ("coldstart", 4), ("cold start", 4), ("calon baru", 4), ("calon penyewa", 4),
                ("belum pernah", 4), ("0 histori", 4), ("0 riwayat", 4), ("tanpa data kost", 4),
                ("non kost", 4), ("sewa 0", 4), ("penyewa baru", 4),
            ],
            lambda: (
                "Jika calon penyewa baru belum pernah ngekos (0 histori DB KostKu), router otomatis beralih ke mode Cold-Start:\n"
                f"- Fitur invoice, dunning, dan SmartLock dinonaktifkan agar tidak bias.\n"
                f"- Model beralih ke Fallback Platt Monotonic XGBoost (ROC-AUC {cs_m.get('roc_auc', 0.8269)}, Precision {round(float(cs_m.get('precision', 0.8453))*100, 2)}%) yang hanya menilai gaji vs sewa, deposit, sumber dana, tanggungan, komuter, KHL pangan, & makro live.\n"
                "- Jika Sewa = Rp 0 (mode Non-Kost), beban listrik kamar, denda, dan kantin otomatis di-nolkan."
            ),
            [
                "Kalau gaji 4jt sewa 1,2jt deposit 1jt calon baru aman gak?",
                "Apa bedanya hijau, kuning, dan merah?",
                "Bandingkan akurasi antar model",
            ],
        ),
        (
            "why_not_dl_or_single",
            [
                ("deep learning", 5), ("neural network", 5), ("single xgboost", 5), ("model tunggal", 4),
                ("tidak pakai dl", 5), ("kenapa tidak pakai deep", 5), ("kenapa bukan deep", 5),
                ("cnn", 3), ("lstm", 3), ("transformer", 3),
            ],
            lambda: (
                "Kenapa memilih Hierarchical XGBoost → RF dibanding Deep Learning atau single XGBoost?\n"
                "1) Data tabular heterogen (42+ fitur rasio, biner, dan kategorikal): literatur Grinsztajn et al. (2022) & Shwartz-Ziv & Armon (2022) menunjukkan tree boosting (XGBoost/RF) mengungguli Neural Network pada tabular data dalam hal akurasi, kecepatan CPU, dan tahan skala outlier.\n"
                f"2) Dibanding single XGBoost (ROC-AUC 0.9443, Precision 87.42%): Hierarchical XGBoost→RF mencapai ROC-AUC {pm_m.get('roc_auc', 0.9489)} dan Precision {round(float(pm_m.get('precision', 0.9364))*100, 2)}% (mengurangi false alarm ~6% sehingga pemilik kost tidak salah menolak penyewa baik).\n"
                "3) Sinyal domain lingkungan/makro tidak tenggelam oleh fitur dunning."
            ),
            [
                "Bagaimana mencegah data leakage saat stacking?",
                "Kenapa perlu kalibrasi Platt Sigmoid?",
                "Bandingkan akurasi antar model",
            ],
        ),
        (
            "data_leakage_oof_split",
            [
                ("data leakage", 8), ("mencegah leakage", 8), ("leakage", 7), ("train test", 6), ("split", 5),
                ("cross validation", 6), ("kfold", 5), ("k fold", 5), ("oof", 5),
                ("out of fold", 5), ("rasio train", 6), ("pembagian data", 5),
            ],
            lambda: (
                f"Pembagian data & pencegahan Data Leakage:\n"
                f"- Train / Holdout Split: {ds.get('train_rows', 800000):,} baris (80%) latih & {ds.get('holdout_rows', 200000):,} baris (20%) holdout murni yang terkunci (stratified berdasarkan kelas default {ds.get('default_rate_pct', 41.07)}%).\n"
                "- Zero Leakage pada Stacking (Wolpert, 1992): Level 1 (XGBoost Env & XGBoost Fin) menghasilkan prediksi **3-Fold Out-of-Fold (OOF)** di dalam data train saja. Level 3 (Meta-RF) hanya dilatih dari skor OOF tersebut — bukan dari prediksi in-sample Level 1 — sehingga Meta-RF tidak menghafal error palsu.\n"
                "- Preprocessing (`SimpleImputer` + `StandardScaler` / z-score) di-fit hanya pada data train lalu di-transform ke holdout."
            ).replace(",", "."),
            [
                "Bagaimana tahap data cleaning & z-score normalization?",
                "Kenapa perlu kalibrasi Platt Sigmoid?",
                "Apa kelemahan atau keterbatasan model ini?",
            ],
        ),
        (
            "preprocessing_zscore_cleaning",
            [
                ("data cleaning", 5), ("missing value", 5), ("outlier", 4), ("z score", 5),
                ("zscore", 5), ("normalisasi", 5), ("normalization", 5), ("preprocessing", 5),
                ("standardscaler", 5), ("imputasi", 4), ("winsor", 4), ("bersihkan data", 4),
            ],
            lambda: (
                "Tahap Data Preparation (Cleaning, Outlier, Feature Engineering & Z-Score Normalization):\n"
                "1) Cleaning & Validation: batas nilai fisik (mis. pendapatan Rp 100rb–Rp 100jt, sewa Rp 0–Rp 25jt, DPD ≥ 0) dan deduplikasi ID.\n"
                "2) Missing Values: imputasi median untuk numerik dan kategori paling sering (`most_frequent`) untuk kategorikal (`SimpleImputer`).\n"
                "3) Feature Engineering: membangun rasio likuiditas (`Bill_to_Income_Ratio`, `Discretionary_Cash`, `Cash_Deficit_Ratio`, `Deposit_Coverage_Ratio`, `Late_Rent_Interact`, `Macro_Stress_Idx`).\n"
                "4) Scaling / Normalisasi: `StandardScaler` (z-score `(x - μ) / σ`) di-fit pada data train dan diekspor ke `normalization_stats` untuk dipakai ulang pada z-score driver di UI."
            ),
            [
                "Berapa rasio train/test split dan pencegahan leakage?",
                "Fitur apa yang bobotnya paling besar?",
                "Bandingkan akurasi antar model",
            ],
        ),
        (
            "platt_calibration_brier",
            [
                ("platt", 5), ("sigmoid", 4), ("brier", 4), ("ece", 5), ("kalibrasi", 4),
                ("calibration", 4), ("reliability", 4), ("raw tree", 4), ("probabilitas jujur", 4),
            ],
            lambda: (
                "Kenapa memakai Kalibrasi Platt Sigmoid?\n"
                "- Output mentah pohon keputusan/boosting sering terlalu percaya diri (ekstrem ke 0 atau 1). Platt Scaling (Platt, 1999) memetakan logit mentah lewat fungsi sigmoid agar probabilitas 80% benar-benar merepresentasikan peluang gagal bayar ~80%.\n"
                f"- Kualitas kalibrasi pada 200.000 holdout terukur sangat rapi: **ECE (Expected Calibration Error) = {cal_audit.get('ece', 0.0249)}**, **Brier Score = {pm_m.get('brier_score', 0.0882)}**, dan **MCE = {cal_audit.get('mce', 0.1039)}**.\n"
                "- Akurasi per zona SLA: Tier 1 Hijau (prediksi 9.14% vs aktual 10.13%), Tier 2 Kuning (59.80% vs 55.16%), Tier 3 Merah (94.17% vs 93.64%)."
            ),
            [
                "Kenapa pakai Hierarchy ML?",
                "Bandingkan akurasi antar model",
                "Apa bedanya hijau, kuning, dan merah?",
            ],
        ),
        (
            "feature_importance_weights",
            [
                ("feature importance", 5), ("fitur terbesar", 5), ("bobot terbesar", 5),
                ("pengaruh terbesar", 5), ("faktor terbesar", 5), ("paling berpengaruh", 5),
                ("paling besar", 3), ("bobot fitur", 4), ("top fitur", 4),
            ],
            lambda: (
                "Top Fitur & Komponen dengan Bobot Terbesar pada Model Utama (dari artifacts live):\n"
                + ("\n".join(fi_lines) if fi_lines else "- Level 2 Soft-Voting Composite, Late_Rent_Interact, Discretionary_Cash, Bill_to_Income_Ratio.")
                + f"\nBobot domain Level 1: Pakar Keuangan/Tagihan = {w_fin_pct}%, Pakar Lingkungan/IoT/Makro = {w_env_pct}%."
            ),
            [
                "Kenapa harga beras, telur, dan tepung ikut dihitung?",
                "Input apa saja yang dipakai model (42 fitur)?",
                "Kenapa skor simulasi saya seperti ini?",
            ],
        ),
        (
            "limitations_future_work",
            [
                ("kelemahan", 5), ("keterbatasan", 5), ("kekurangan", 5), ("limitasi", 5),
                ("limitation", 5), ("risiko proyek", 4), ("pengembangan ke depan", 4),
                ("future work", 4), ("saran perbaikan", 4),
            ],
            lambda: (
                "Keterbatasan jujur & rencana pengembangan (penting untuk sidang UAS):\n"
                "1) Label produksi nyata DB KostKu baru 5 baris (ditambah 30.000 UCI asli), sehingga pelatihan 1 juta baris memakai *Empirical-Anchored Synthesis*. Solusi jangka panjang: loop Self-Learning terverifikasi (`actual_outcome`).\n"
                f"2) Silhouette K-Means {km.get('silhouette_score', 0.1778)} tergolong overlap moderat — wajar untuk data finansial kontinu, namun bisa ditingkatkan dengan HDBSCAN/GMM.\n"
                "3) Asisten chat berjalan mode Grounded RAG (belum memakai GPU LLM lokal berbayar) agar bebas halusinasi & ringan.\n"
                "4) Belum terintegrasi otomatis ke Payment Gateway / mutasi bank real-time."
            ),
            [
                "Bagaimana mekanisme Self-Learning mencegah data poisoning?",
                "Kenapa Silhouette Score K-Means cuma 0.1778?",
                "Apa bedanya data asli dan sintetis di proyek ini?",
            ],
        ),
        (
            "kmeans_clustering",
            [
                ("tanpa label", 4), ("unsupervised", 4), ("berlabel", 4),
                ("kmeans", 5), ("silhouette", 5), ("cluster", 3), ("pca", 3), ("segmentasi", 3),
            ],
            lambda: (
                f"Visualisasi K-Means (k=4, PCA 2D, Silhouette Score {km.get('silhouette_score', 0.1778)}) memetakan data dalam 2 mode:\n"
                "1) Tanpa Label (Unsupervised): mengelompokkan penghuni murni dari kemiripan 8 fitur likuiditas & perilaku.\n"
                "2) Berlabel (Payment_Status): menimpa warna Lunas vs Nunggak untuk menguji separasi risiko alami:\n"
                + ("\n".join(cl_lines) if cl_lines else "Data cluster aktif di tab Data Input AI.")
                + "\n\nKenapa Silhouette 0.1778 wajar? Pada data perilaku keuangan manusia (kontinu & tidak terpisah tajam seperti data bunga Iris), overlap antar segmen adalah normal. Buktinya tetap sangat kuat: tingkat gagal bayar naik monoton dari C0 (7.65%) → C1 (26.54%) → C2 (51.10%) → C3 (79.26%)."
            ),
            [
                "Jelaskan K-Means pakai bahasa sederhana",
                "Kenapa pakai Hierarchy ML?",
                "Apa kelemahan atau keterbatasan model ini?",
            ],
        ),
        (
            "hierarchy_architecture",
            [
                ("hierarchy ml", 5), ("level 1", 4), ("level 2", 4), ("level 3", 4),
                ("random forest", 4), ("soft voting", 4), ("meta rf", 4),
                ("arsitektur", 3), ("xgboost", 3), ("stacking", 4),
                ("algoritma", 3), ("otak ai", 4), ("voting", 3),
                ("how does this ai work", 5), ("hierarchy", 3), ("bedanya xgboost", 4),
            ],
            lambda: (
                f"Arsitektur utama memakai Hierarchical Level Voting (3 level), bukan model tunggal:\n"
                f"1) Level 1 (2 Pakar XGBoost + Monotonic Constraints, 3-Fold OOF): Pakar Lingkungan/IoT/Makro (w={w_env_pct}%) dan Pakar Keuangan/Tagihan (w={w_fin_pct}%).\n"
                f"2) Level 2 (Dynamic Soft-Voting): menggabungkan kedua skor OOF membentuk 6 meta-fitur (termasuk interaksi `meta_env_x_fin` & gap konflik `meta_expert_gap`).\n"
                f"3) Level 3 (Meta Random Forest + Platt Sigmoid): mengkalibrasi probabilitas akhir sehingga mencapai ROC-AUC {pm_m.get('roc_auc', 0.9489)} dan Precision {round(float(pm_m.get('precision', 0.9364))*100, 2)}%.\n"
                "Alasan utamanya (Wolpert 1992): agar fitur dunning tidak menenggelamkan sinyal perilaku kamar/IoT dan tekanan makro."
            ),
            [
                "Jelaskan pakai bahasa sederhana",
                "Kenapa tidak pakai Deep Learning atau single XGBoost?",
                "Bagaimana mencegah data leakage saat stacking?",
            ],
        ),
        (
            "model_comparison_eval",
            [
                ("perbandingan model", 5), ("bandingkan model", 5), ("ablation study", 5),
                ("pr auc", 4), ("roc auc", 4), ("confusion matrix", 5), ("logistic regression", 4),
                ("lightgbm", 5), ("histgradientboosting", 5), ("hgb", 4),
                ("evaluasi", 3), ("akurasi", 4), ("accuracy", 4), ("precision", 3), ("presisi", 3),
                ("recall", 3), ("f1", 3), ("benchmark", 3), ("banding", 3), ("perbandingan", 3),
                ("cart", 3), ("ablation", 4), ("ablasi", 4), ("threshold", 3), ("ambang", 3), ("holdout", 3),
                ("roc", 2), ("auc", 2),
            ],
            lambda: (
                f"Hasil evaluasi Holdout {ds.get('holdout_rows', 200000):,} baris (dari {ds.get('total_rows', 1000000):,} data):\n"
                f"- Model Utama Hierarchical XGBoost→RF: ROC-AUC {pm_m.get('roc_auc', 0.9489)}, PR-AUC {pm_m.get('pr_auc', 0.9386)}, "
                f"Accuracy {round(float(pm_m.get('accuracy', 0.867))*100, 2)}%, Precision {round(float(pm_m.get('precision', 0.9364))*100, 2)}%, "
                f"Recall {round(float(pm_m.get('recall', 0.7254))*100, 2)}%, F1 {pm_m.get('f1_score', 0.8175)}, Brier {pm_m.get('brier_score', 0.0882)}, ECE {cal_audit.get('ece', 0.0249)}.\n"
                f"- Confusion Matrix Holdout {ds.get('holdout_rows', 200000):,}: TP {int(pm_m.get('tp', 59576)):,} | TN {int(pm_m.get('tn', 113821)):,} | FP {int(pm_m.get('fp', 4048)):,} | FN {int(pm_m.get('fn', 22555)):,}.\n"
                + ("Perbandingan 8 model:\n" + "\n".join(bm_lines) + "\n" if bm_lines else "")
                + ("Ablation 4 tahap:\n" + "\n".join(ab_lines) + "\n" if ab_lines else "")
                + "Catatan: LightGBM & HistGradientBoosting unggul tipis di ROC-AUC (~0.9518), namun Hierarchical XGBoost→RF tetap dipilih karena Precision tertinggi (93.64% vs ~87.7%) sehingga paling minim salah blokir penyewa baik."
            ).replace(",", ".").strip(),
            [
                "Kenapa tidak pakai Deep Learning atau single XGBoost?",
                "Kenapa perlu kalibrasi Platt Sigmoid?",
                "Berapa rasio train/test split dan pencegahan leakage?",
            ],
        ),
        (
            "data_sources_synthetic",
            [
                ("data sintetis", 5), ("1 juta baris", 5), ("1 juta data", 5), ("data 1 juta", 5),
                ("data asli", 4), ("data dummy", 4),
                ("empirical anchored", 5), ("overfitting", 4), ("sintetis", 3), ("dummy", 3),
                ("empiris", 3), ("dataset", 3), ("1m", 3), ("uci", 4), ("ledger", 3), ("backtest", 3),
            ],
            lambda: (
                "Transparansi Data Asli vs Sintetis (Empirical-Anchored Synthesis) & Anti-Overfitting:\n"
                "- Data Empiris Asli: 30.000 debitur UCI Default Credit (Yeh & Lien, 2009), 2.251 record ledger, dan 23 record DB KostKu (5 berlabel untuk backtest).\n"
                "- Data Latih (1.000.000 baris): disintesis secara kausal dengan menjangkarkan distribusi ke data empiris & seri makro 5 tahun karena label produksi KostKu masih sedikit.\n"
                "- Anti-Overfitting: model diuji ketat pada 200.000 holdout terpisah, monotonic constraints membatasi pola tak masuk akal, dan diuji silang pada data UCI asli serta backtest DB KostKu."
            ),
            [
                "Bagaimana tahap data cleaning & z-score normalization?",
                "Bagaimana mekanisme Self-Learning mencegah data poisoning?",
                "Apa kelemahan atau keterbatasan model ini?",
            ],
        ),
        (
            "live_api_macro",
            [
                ("sumber data", 5), ("harga pangan", 4), ("open meteo", 4), ("api live", 4), ("google maps", 4),
                ("bapanas", 4), ("pangan", 3), ("beras", 3), ("telur", 3), ("kedelai", 3), ("tepung", 3),
                ("khl", 3), ("makro", 3), ("ihsg", 3), ("dxy", 3), ("kurs", 3), ("usd", 3), ("dolar", 3),
                ("cpi", 3), ("inflasi", 3), ("cuaca", 3), ("suhu", 3), ("umk", 3), ("ump", 3), ("maps", 3),
            ],
            lambda: (
                "Seluruh telemetri eksternal (panel kiri AUTO FILL · API) ditarik real-time dari sumber resmi:\n"
                "- Pangan & KHL: Panel Harga Bapanas RI (Beras, Telur, Daging Ayam, Minyak, Gula, Bawang, Cabai, Kedelai, & Tepung).\n"
                "- Makro & FX: Yahoo Finance (^JKSE IHSG, USDIDR=X, DX-Y.NYB, JPY 20D Vol) & Frankfurter ECB.\n"
                "- Inflasi: World Bank CPI Indonesia (FP.CPI.TOTL.ZG).\n"
                "- Cuaca & Lokasi: Open-Meteo (Suhu & RH) berbasis koordinat Google Maps tanpa melacak GPS pribadi.\n"
                "- Upah & Listrik: Kepgub UMK/UMP 2026 (17 wilayah) & Tarif PLN Permen ESDM No. 7/2024."
            ),
            [
                "Kota mana saja yang didukung?",
                "Kenapa harga beras, telur, dan tepung ikut dihitung?",
                "Dari mana sitasi ilmiah proyek ini?",
            ],
        ),
        (
            "inputs_features",
            [
                ("sumber dana", 4), ("input utama", 4), ("input opsional", 4), ("42 input", 5), ("36 fitur", 5),
                ("input", 2), ("fitur", 2), ("kolom", 2), ("42", 2), ("36", 2),
                ("variabel", 2), ("smartlock", 3), ("kantin", 3), ("komuter", 3), ("tanggungan", 3),
            ],
            lambda: (
                "Model menggunakan 42 input (36 kanonik + 6 extended) yang di UI dipisah 3 kelompok:\n"
                "- AUTO FILL · API (Read-Only): KHL Bapanas, harga pangan, CPI, DXY, kurs FX, IHSG, JPY Vol, UMK 2026, dan cuaca.\n"
                "- FILL MANUAL · UTAMA (15 field inti di Full-DB): sewa, pendapatan, deposit, pekerjaan, sumber dana, tipe kamar/kontrak, skema/golongan PLN, riwayat telat, DPD, invoice lunas, kanal bayar, durasi kontrak, lama huni, tanggungan, jarak komuter.\n"
                "- OPSIONAL (11 field lanjutan + katalog elektronik custom): denda harian, kerusakan, keluhan, rating, beban kWh, SmartLock, tamu menginap, kantin, serta 3 tren delta bulanan."
            ),
            [
                "Fitur apa yang bobotnya paling besar?",
                "Bedanya listrik token prabayar vs non-token apa?",
                "Kalau calon penyewa baru belum pernah ngekos gimana?",
            ],
        ),
        (
            "self_learning_security",
            [
                ("self learning", 5), ("belajar sendiri", 4), ("data poisoning", 5), ("x admin token", 5),
                ("input asal", 4), ("outcome", 3), ("poisoning", 4), ("verifikasi", 3),
                ("firebase", 3), ("privasi", 3), ("sensor", 3), ("blur", 3), ("admin", 3), ("retrain", 3),
                ("nama penyewa", 5), ("data pribadi", 5), ("bocor", 4), ("ke publik", 4),
                ("pii", 4), ("anonim", 4), ("kerahasiaan", 4),
            ],
            lambda: (
                "Mekanisme Self-Learning memakai Human-in-the-Loop Verified Retraining (aman dari data poisoning):\n"
                "1) Setiap kalkulasi hanya dicatat sebagai log audit tersensor (tanpa PII, nama diblur) ke `ml_verification_logs.jsonl` & Firebase `/kostku_db/ml_verification_logs` bersama `input_payload`.\n"
                "2) Input simulasi tanpa label TIDAK langsung melatih ulang model — hanya rekaman yang sudah dikonfirmasi outcome nyatanya (`actual_outcome` = 0 Lunas atau 1 Nunggak) yang ditarik ke `extra_train_df`.\n"
                "3) Endpoint retrain (`/api/train/realtime` & `/api/train/csv`) diproteksi header `X-Admin-Token` (HTTP 401 jika kosong) serta rate-limiter."
            ),
            [
                "Apa kelemahan atau keterbatasan model ini?",
                "Apa bedanya data asli dan sintetis di proyek ini?",
                "Cara pakai web ini gimana?",
            ],
        ),
        (
            "deposit_contract_sla",
            [
                ("kontrak digital", 4), ("grace period", 4), ("rekomendasi sla", 4), ("denda", 4),
                ("telat bayar", 3), ("aturan denda", 5), ("deposit", 3), ("jaminan", 3),
                ("kontrak", 3), ("dunning", 3), ("sla", 3), ("grace", 3),
            ],
            lambda: (
                f"Proteksi Deposit, Kontrak & Aturan Denda KostKu:\n"
                f"- Deposit & TTD Kontrak Digital dihitung sebagai `Deposit_Coverage_Ratio` dan `Net_Deposit_IDR` untuk menekan risiko gagal bayar (ideal ≥ 1x sewa bulanan).\n"
                f"- Aturan Dunning: grace period **{grace_days} hari** pertama bebas denda; mulai hari ke-{grace_days + 1} dikenakan denda harian **{_format_idr_py(daily_fee)}/hari** (bisa diubah sesuai kebijakan masing-masing kost di bagian Opsional).\n"
                f"- Ambang 3-Tier SLA: Hijau/Aman (< {warn_pct}%), Kuning/Waspada ({warn_pct}%–{crit_upper}%), Merah/Kritis (≥ {crit_pct}%)."
            ),
            [
                "Bagaimana cara menurunkan skor risiko saya?",
                "Apa bedanya hijau, kuning, dan merah?",
                "Kalau gaji 4jt sewa 1,2jt deposit 1,5jt aman gak?",
            ],
        ),
        (
            "edge_deploy_code_parity",
            [
                ("tiny gbdt", 4), ("source code", 4), ("full code", 4), ("offline di browser", 5),
                ("parity", 5), ("sama hasilnya", 5), ("edge", 3), ("distil", 3), ("offline", 3),
                ("deploy", 3), ("github", 3), ("repo", 3), ("cloudflare", 3), ("tunnel", 3),
            ],
            lambda: (
                "Deploy Online, Edge AI & Bukti Parity Offline vs Server Python:\n"
                "- Web Live: https://riuph.me/datamining (Cloudflare Pages) · API Live: https://api-ml.riuph.me (Cloudflare Tunnel → Flask port 5050).\n"
                "- Browser Offline Fallback: Edge Tiny-GBDT hasil distilasi (85 pohon Full-DB + 30 pohon Cold-Start) yang teruji **7/7 tier parity** terhadap backend Python.\n"
                "- Repositori GitHub (Public): `renartacayle/riuph-web` (Frontend) & `renartacayle/uts_penambangan_data_kostku` (Pipeline ML, API & Generator PDF)."
            ),
            [
                "Ini beneran AI atau hardcode?",
                "Bandingkan akurasi antar model",
                "Dari mana sitasi ilmiah proyek ini?",
            ],
        ),
        (
            "citations_papers",
            [
                ("daftar pustaka", 5), ("sitasi ilmiah", 5), ("makalah ilmiah", 5),
                ("sitasi", 4), ("referensi", 4), ("makalah", 4), ("jurnal", 4), ("paper", 4),
                ("pustaka", 4), ("kutipan", 3), ("wolpert", 4), ("breiman", 4),
                ("yeh", 4), ("macqueen", 4), ("guestrin", 4),
            ],
            lambda: (
                "Sitasi ilmiah utama yang menopang proyek (total 16 referensi lengkap di laporan PDF):\n"
                "- Wolpert (1992) — Stacked Generalization (landasan Hierarchy ML OOF).\n"
                "- Chen & Guestrin (2016) — XGBoost: A Scalable Tree Boosting System (KDD).\n"
                "- Breiman (2001) — Random Forests (hakim akhir Level-3 Meta-RF).\n"
                "- Platt (1999) — Kalibrasi Probabilitas Sigmoid.\n"
                "- Yeh & Lien (2009) — Benchmark 30.000 debitur UCI Default Credit.\n"
                "- MacQueen (1967) — K-Means Clustering.\n"
                "- Berg et al. (2020, Review of Financial Studies) — Digital Footprints untuk prediksi saat histori kredit minim.\n"
                "- Lessmann et al. (2015, EJOR) — Benchmark ensemble heterogen pada credit scoring.\n"
                "- Grinsztajn et al. (2022, NeurIPS) — Tree-based models unggul atas Deep Learning pada data tabular.\n"
                "- Bussmann et al. (2021, Computational Economics) & Lundberg & Lee (2017, NIPS) — Explainable ML & SHAP.\n"
                "- Wachter et al. (2018, Harvard JLT), Guo et al. (2017, ICML ECE), Ke et al. (2017, LightGBM), & Elkan (2001, Cost-Sensitive)."
            ),
            [
                "Dari mana sumber data real-time diambil?",
                "Apa bedanya data asli dan sintetis di proyek ini?",
                "Siapa pembuat dan tujuan proyek ini?",
            ],
        ),
        (
            "project_identity_goal",
            [
                ("tujuan proyek", 5), ("latar belakang", 5), ("rumusan masalah", 5), ("siapa pembuat", 5),
                ("tujuan", 3), ("pembuat", 3), ("penulis", 3), ("oscar", 4), ("dosen", 3),
                ("junta", 4), ("udinus", 4), ("ftik", 4), ("uas", 3), ("uts", 3), ("manfaat", 3),
            ],
            lambda: (
                "Identitas & Tujuan Proyek KostKu Risk Intelligence:\n"
                "- Mahasiswa: Oscar Herdian Wijaya (A11.2025.16309) · Dosen: Junta Zeniarja, M.Kom (Penambangan Data FTIK UDINUS).\n"
                "- Tujuan: mendeteksi dini risiko keterlambatan/gagal bayar sewa kost (H-10 hingga pre-screening calon penghuni baru) "
                "dengan menggabungkan tagihan/kontrak KostKu, perilaku kamar/IoT, dan tekanan makro-pangan real-time, lalu memetakan tindakan ke 3-Tier SLA."
            ),
            [
                "Cara pakai web ini gimana?",
                "Kenapa pakai Hierarchy ML?",
                "Bandingkan akurasi antar model",
            ],
        ),
        (
            "simple_eli5_followup",
            [
                ("bahasa sederhana", 5), ("bahasa gampang", 5), ("jelaskan lagi", 4), ("jelasin lagi", 4),
                ("maksudnya", 4), ("kurang paham", 4), ("tidak paham", 4), ("bingung", 4), ("eli5", 5),
                ("analogi", 4), ("ringkas dong", 4), ("contohnya", 4), ("kasih contoh", 4), ("beri contoh", 4), ("contoh dong", 4),
            ],
            lambda: _build_eli5_followup(safe_history, sim_ctx, artifacts),
            [
                "Kalau gaji 4jt sewa 1,2jt deposit 1jt aman gak?",
                "Apa bedanya hijau, kuning, dan merah?",
                "Cara pakai web ini gimana?",
            ],
        ),
        (
            "thanks_ack",
            [
                ("terima kasih", 4), ("sama sama", 4), ("oke paham", 4), ("sip paham", 4),
                ("siap paham", 4), ("oke siap", 3), ("mantap", 2), ("oke", 1), ("paham", 2), ("siap", 1),
            ],
            lambda: (
                "Sama-sama! Senang bisa membantu. Kalau masih ada yang ingin diuji (mis. simulasi gaji/sewa lain atau pertanyaan teknis sidang UAS), langsung ketik saja."
            ),
            [
                "Kalau gaji 5jt sewa 1jt deposit 1jt aman gak?",
                "Bagaimana cara menurunkan skor risiko saya?",
                "Apa kelemahan atau keterbatasan model ini?",
            ],
        ),
        (
            "greeting_only",
            [
                ("selamat pagi", 4), ("selamat siang", 4), ("selamat sore", 4), ("selamat malam", 4),
                ("siapa kamu", 4), ("kamu siapa", 4), ("apa kabar", 4),
                ("halo", 2), ("hai", 2), ("hello", 2), ("hi", 2),
            ],
            lambda: (
                "Halo! Saya Asisten AI Proyek KostKu Risk Intelligence (Grounded RAG + Live ML, tanpa API key eksternal). "
                "Anda bisa bertanya santai atau teknis — contoh:\n"
                "- \"Cara pakai web ini gimana?\"\n"
                "- \"Kalau gaji 4jt sewa 1,2jt deposit 1jt aman gak?\"\n"
                "- \"Kenapa skor simulasi saya seperti ini?\"\n"
                "- \"Kenapa pakai Hierarchy ML?\" / \"Jelaskan K-Means\""
            ),
            [
                "Cara pakai web ini gimana?",
                "Kalau gaji 4jt sewa 1,2jt deposit 1jt aman gak?",
                "Kenapa pakai Hierarchy ML?",
            ],
        ),
    ]

    # Standalone "tes"/"test"/"p" only count as greeting when query is ultra-short (<=2 tokens)
    if len(tokens) <= 2 and any(t in ("tes", "test", "p", "ping") for t in tokens):
        greet_builder = next(b for n, _, b, _ in intents if n == "greeting_only")
        return greet_builder(), "KostKu Grounded Project Assistant", "greeting_only", [
            "Cara pakai web ini gimana?",
            "Kalau gaji 4jt sewa 1,2jt deposit 1jt aman gak?",
            "Kenapa pakai Hierarchy ML?",
        ], None

    scored: list[Tuple[int, str, Any, List[str]]] = []
    for name, terms, builder, sugg in intents:
        sc = _score_intent_phrases(q_clean, terms)
        if sc > 0:
            scored.append((sc, name, builder, sugg))

    if not scored:
        return (
            f"Maaf, pertanyaan \"{question[:120]}\" belum cocok dengan basis pengetahuan proyek KostKu "
            "(Asisten berjalan mode Grounded Project RAG agar bebas halusinasi).\n\n"
            "Coba tanyakan seperti ini:\n"
            "- \"Cara pakai web ini gimana?\"\n"
            "- \"Kalau gaji 5jt sewa 1jt deposit 1jt aman gak?\"\n"
            "- \"Berapa sewa maksimal biar gaji 3jt aman?\"\n"
            "- \"Kenapa pakai Hierarchy ML?\" atau \"Jelaskan K-Means\"",
            "KostKu Grounded Project Assistant",
            "out_of_scope",
            default_oos_sugg,
            None,
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    # Greeting / thanks must never hijack a real domain question
    domain_hits = [x for x in scored if x[1] not in ("greeting_only", "thanks_ack")]
    if domain_hits:
        scored = domain_hits

    top_sc, top_name, top_builder, top_sugg = scored[0]
    answer_parts = [top_builder()]

    if len(scored) > 1 and top_name not in ("greeting_only", "thanks_ack", "simple_eli5_followup"):
        sec_sc, sec_name, sec_builder, _ = scored[1]
        if sec_name not in ("greeting_only", "thanks_ack", "simple_eli5_followup") and sec_sc >= 4 and sec_sc >= top_sc * 0.72:
            answer_parts.append(sec_builder())

    return "\n\n".join(answer_parts), "KostKu Grounded Project Assistant", top_name, top_sugg, None


@app.route("/api/chat", methods=["POST", "OPTIONS"])
def api_chat():
    if request.method == "OPTIONS":
        return ("", 204)
    rl_err = _check_rate_limit("chat", max_hits=60, window_sec=60)
    if rl_err is not None:
        return rl_err
    if request.content_length is not None and request.content_length > MAX_CHAT_BODY_BYTES:
        return jsonify({
            "status": "error",
            "message": "Ukuran payload chat melebihi batas maksimal 32 KB.",
            "answer": "Payload terlalu besar. Mohon kirim pertanyaan singkat (maksimal 600 karakter).",
        }), 413
    t0 = time.perf_counter()
    _load_or_init_state()
    body = request.get_json(silent=True) or {}
    raw_q = body.get("question") if body.get("question") is not None else body.get("message")
    question = _sanitize_chat_text(raw_q, max_len=MAX_CHAT_QUESTION_CHARS)
    if not question:
        return jsonify({"status": "error", "message": "Pertanyaan tidak boleh kosong."}), 400
    context = body.get("context") if isinstance(body.get("context"), dict) else {}
    raw_history = body.get("history") if isinstance(body.get("history"), list) else []
    history: List[Dict[str, Any]] = []
    for m in raw_history[-6:]:
        if not isinstance(m, dict):
            continue
        item: Dict[str, Any] = {
            "role": "assistant" if str(m.get("role") or "") == "assistant" else "user",
            "text": _sanitize_chat_text(m.get("text"), max_len=400),
            "intent": _sanitize_chat_text(m.get("intent"), max_len=48),
        }
        raw_ap = m.get("apply_payload")
        if isinstance(raw_ap, dict):
            item["apply_payload"] = {
                k: raw_ap[k]
                for k in ("Income_Est", "Monthly_Rent", "Deposit_IDR", "Room_Type", "region")
                if k in raw_ap and isinstance(raw_ap[k], (int, float, str))
            }
        history.append(item)

    answer, engine_label, intent_name, suggestions, apply_payload = _grounded_project_llm_reply(
        question, context, history=history
    )
    latency_ms = (time.perf_counter() - t0) * 1000.0
    _record_chat_analytics(
        intent=intent_name,
        engine=engine_label,
        latency_ms=latency_ms,
        has_context=bool(context and context.get("prob_default_pct") is not None),
        has_history=bool(history),
        is_whatif=intent_name in ("whatif_simulation", "whatif_comparison", "whatif_counterfactual"),
    )
    resp_payload: Dict[str, Any] = {
        "status": "success",
        "answer": answer,
        "engine": engine_label,
        "intent": intent_name,
        "suggestions": suggestions,
    }
    if apply_payload is not None:
        resp_payload["apply_payload"] = apply_payload
    return jsonify(resp_payload)


@app.route("/api/chat/stats", methods=["GET", "OPTIONS"])
def api_chat_stats():
    if request.method == "OPTIONS":
        return ("", 204)
    total = 0
    lat_sum = 0.0
    oos_count = 0
    whatif_count = 0
    intent_counts: Dict[str, int] = defaultdict(int)
    engine_counts: Dict[str, int] = defaultdict(int)
    if os.path.exists(PRIVATE_CHAT_ANALYTICS_PATH):
        try:
            with _CHAT_ANALYTICS_LOCK:
                with open(PRIVATE_CHAT_ANALYTICS_PATH, "r", encoding="utf-8") as fh:
                    for line in fh:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            rec = json.loads(line)
                        except Exception:
                            continue
                        total += 1
                        lat_sum += float(rec.get("latency_ms") or 0.0)
                        intent_key = str(rec.get("intent") or "unknown")
                        intent_counts[intent_key] += 1
                        engine_counts[str(rec.get("engine") or "unknown")] += 1
                        if intent_key == "out_of_scope":
                            oos_count += 1
                        if rec.get("is_whatif"):
                            whatif_count += 1
        except Exception:
            pass
    top_intents = [
        {"intent": k, "count": v, "share_pct": round((v / max(total, 1)) * 100.0, 1)}
        for k, v in sorted(intent_counts.items(), key=lambda kv: kv[1], reverse=True)[:10]
    ]
    return jsonify({
        "status": "ok",
        "privacy_mode": "anonymous_aggregate_no_pii",
        "total_queries": total,
        "avg_latency_ms": round(lat_sum / max(total, 1), 1) if total else 0.0,
        "oos_rate_pct": round((oos_count / max(total, 1)) * 100.0, 1) if total else 0.0,
        "whatif_rate_pct": round((whatif_count / max(total, 1)) * 100.0, 1) if total else 0.0,
        "top_intents": top_intents,
        "engines": dict(engine_counts),
    })


if __name__ == "__main__":
    _load_or_init_state()
    _get_admin_token()
    port = int(os.environ.get("PORT", "5050"))
    print(f"KostKu Data Mining API running on http://127.0.0.1:{port} (threaded=True, admin-guarded)")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True, use_reloader=False)
