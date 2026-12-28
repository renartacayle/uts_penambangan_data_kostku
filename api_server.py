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
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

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
    origin = request.headers.get("Origin", "*")
    allowed_origins = {
        "https://riuph.me",
        "https://www.riuph.me",
        "https://kostku.riuph.me",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    }
    response.headers["Access-Control-Allow-Origin"] = origin if origin in allowed_origins else "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Admin-Token"
    return response


MAX_CSV_BYTES = 5 * 1024 * 1024
_ADMIN_TOKEN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".admin_token")
_RATE_LIMIT_BUCKETS: Dict[str, deque] = defaultdict(deque)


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
    client_ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "local").split(",")[0].strip()
    key = f"{bucket}:{client_ip}"
    now = time.monotonic()
    q = _RATE_LIMIT_BUCKETS[key]
    while q and now - q[0] > window_sec:
        q.popleft()
    if len(q) >= max_hits:
        return (
            jsonify(
                {
                    "status": "error",
                    "message": f"Terlalu banyak permintaan pada {bucket}. Coba lagi dalam {window_sec} detik.",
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


@app.route("/api/kostku/tenants", methods=["GET"])
def api_kostku_tenants():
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
    raw_url = request.args.get("url", "").strip()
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
            source_name = f.filename or source_name
            raw_bytes = f.read(MAX_CSV_BYTES + 1)
            if len(raw_bytes) > MAX_CSV_BYTES:
                return jsonify({"status": "error", "message": "Ukuran file CSV melebihi batas maksimal 5 MB."}), 413
            raw_text = raw_bytes.decode("utf-8-sig")
        else:
            body = request.get_json(silent=True) or {}
            raw_text = body.get("csv_text", "")
            if len(raw_text.encode("utf-8", errors="ignore")) > MAX_CSV_BYTES:
                return jsonify({"status": "error", "message": "Ukuran teks CSV melebihi batas maksimal 5 MB."}), 413
            source_name = body.get("filename", source_name)

        if not raw_text.strip():
            return jsonify({"status": "error", "message": "File CSV kosong."}), 400

        df = pd.read_csv(io.StringIO(raw_text))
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


def _grounded_project_llm_reply(question: str, context: Dict[str, Any]) -> Tuple[str, str]:
    """
    Answer user/lecturer questions about KostKu AI using optional Gemma/Gemini API
    (if GEMINI_API_KEY or OLLAMA_HOST is configured) with a strict 14-intent weighted
    Grounded RAG router fallback (no colliding generic words, honest out-of-scope handling).
    """
    artifacts = _STATE.get("artifacts") or {}
    pm = artifacts.get("primary_model") or {}
    pm_m = pm.get("metrics") or {}
    cs = artifacts.get("cold_start_model") or {}
    cs_m = cs.get("metrics") or {}
    km = artifacts.get("kmeans_clusters") or {}
    benchmarks = artifacts.get("benchmarks") or []
    ablation = artifacts.get("ablation") or []
    sim_ctx = context or {}

    system_fact_sheet = (
        f"Proyek KostKu Risk Intelligence (Penambangan Data FTIK UDINUS, Oscar Herdian Wijaya A11.2025.16309). "
        f"Arsitektur: Hierarchical Level Voting (XGBoost Env w={pm.get('w_env', 0.2)} + XGBoost Fin w={pm.get('w_fin', 0.8)} -> Soft-Voting -> Meta Random Forest + Platt Sigmoid). "
        f"Metrik holdout 200k (dari 1M baris): ROC-AUC={pm_m.get('roc_auc', 0.9489)}, PR-AUC={pm_m.get('pr_auc', 0.9386)}, "
        f"Precision={round(float(pm_m.get('precision', 0.9364))*100, 2)}%, Recall={round(float(pm_m.get('recall', 0.7254))*100, 2)}%, F1={pm_m.get('f1_score', 0.8175)}, Brier={pm_m.get('brier_score', 0.0882)}. "
        f"Cold-Start ROC-AUC={cs_m.get('roc_auc', 0.8269)}. "
        f"K-Means k=4 Silhouette={km.get('silhouette_score', 'N/A')}. "
        f"Input: 42 fitur (Utama, Auto API live: Yahoo FX/IHSG/DXY, Bapanas RI pangan, World Bank CPI, Open-Meteo cuaca, Kepgub UMK 2026, Permen ESDM 7/2024, dan Opsional). "
        f"Simulasi aktif saat ini: {json.dumps(sim_ctx, ensure_ascii=False)[:1000]}."
    )

    gemini_key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if gemini_key:
        try:
            g_url = f"https://generativelanguage.googleapis.com/v1beta/models/gemma-3-27b-it:generateContent?key={urllib.parse.quote(gemini_key)}"
            g_body = json.dumps({
                "contents": [{
                    "role": "user",
                    "parts": [{"text": f"Konteks Proyek Resmi:\n{system_fact_sheet}\n\nPertanyaan: {question}\nJawab ringkas, akurat, dan berbahasa Indonesia berdasarkan fakta di atas."}],
                }]
            }).encode("utf-8")
            req = urllib.request.Request(g_url, data=g_body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            if txt:
                return txt, "Gemma 3 (Gemini API)"
        except Exception:
            pass

    ollama_host = (os.environ.get("OLLAMA_HOST") or "").strip()
    if ollama_host:
        try:
            o_model = os.environ.get("OLLAMA_MODEL", "gemma4")
            o_body = json.dumps({
                "model": o_model,
                "prompt": f"Konteks Proyek Resmi:\n{system_fact_sheet}\n\nPertanyaan: {question}\nJawab ringkas dan akurat dalam bahasa Indonesia.",
                "stream": False,
            }).encode("utf-8")
            req = urllib.request.Request(f"{ollama_host.rstrip('/')}/api/generate", data=o_body, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = str(data.get("response") or "").strip()
            if txt:
                return txt, f"Ollama ({o_model})"
        except Exception:
            pass

    q_norm = re.sub(r"\s+", " ", question.lower().strip())
    q_norm_clean = re.sub(r"[^\w\s-]", " ", q_norm)

    bm_lines = [
        f"- {b.get('name')}: ROC-AUC {b.get('roc_auc')}, PR-AUC {b.get('pr_auc')}, P {round(float(b.get('precision', 0))*100, 1)}%, R {round(float(b.get('recall', 0))*100, 1)}%"
        for b in benchmarks[:6]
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

    intents = [
        (
            "greeting",
            [
                ("selamat pagi", 3), ("selamat siang", 3), ("selamat sore", 3), ("selamat malam", 3),
                ("terima kasih", 3), ("siapa kamu", 3), ("kamu siapa", 3), ("apa kabar", 3),
                ("halo", 2), ("hai", 2), ("hello", 2), ("hi", 2), ("makasih", 2), ("tes", 2), ("test", 2), ("p", 1),
            ],
            lambda: (
                "Halo! Saya Asisten Proyek KostKu Risk Intelligence (Grounded Project RAG, tanpa API key eksternal). "
                "Anda bisa menanyakan:\n"
                "- Kenapa skor simulasi aktif tinggi/rendah?\n"
                "- Arsitektur Hierarchy ML (XGBoost → Soft-Voting → Meta-RF)\n"
                "- Visualisasi K-Means tanpa label vs berlabel\n"
                "- Perbandingan akurasi antar model & ablation study\n"
                "- Sumber data asli, sintetis, API live, Self-Learning, atau sitasi ilmiah"
            ),
        ),
        (
            "simulation_explain",
            [
                ("kenapa tinggi", 3), ("kenapa rendah", 3), ("kenapa merah", 3), ("kenapa kuning", 3),
                ("kenapa hijau", 3), ("kenapa aman", 3), ("kenapa bahaya", 3), ("kenapa nunggak", 3),
                ("status saat ini", 3), ("prediksi aktif", 3), ("kas bebas", 3), ("simulasi aktif", 3),
                ("simulasi", 2), ("hasil", 2), ("skor", 2), ("probabilitas", 2), ("defisit", 2),
                ("gaji", 2), ("sewa", 2), ("calculate", 2), ("hitung", 2), ("prediksi", 1),
            ],
            lambda: _build_simulation_explanation(sim_ctx, pm, pm_m),
        ),
        (
            "hierarchy_architecture",
            [
                ("hierarchy ml", 3), ("level 1", 3), ("level 2", 3), ("level 3", 3),
                ("random forest", 3), ("soft-voting", 3), ("soft voting", 3), ("meta-rf", 3),
                ("modelnya apa", 3), ("pakai hierarchy", 3), ("otak ai", 3),
                ("hierar", 2), ("arsitektur", 2), ("xgboost", 2), ("stacking", 2),
                ("monoton", 2), ("platt", 2), ("kalibrasi", 2), ("algoritma", 2), ("otak", 2), ("voting", 2), ("ml", 1),
            ],
            lambda: (
                f"Arsitektur utama memakai Hierarchical Level Voting (3 level), bukan model tunggal:\n"
                f"1) Level 1 (2 Pakar XGBoost + Monotonic Constraints, 3-Fold OOF): Pakar Lingkungan/IoT/Makro (w={round(float(pm.get('w_env', 0.2))*100)}%) dan Pakar Keuangan/Tagihan (w={round(float(pm.get('w_fin', 0.8))*100)}%).\n"
                f"2) Level 2 (Dynamic Soft-Voting): menggabungkan kedua skor OOF membentuk 6 meta-fitur (termasuk interaksi meta_env_x_fin & gap konflik meta_expert_gap).\n"
                f"3) Level 3 (Meta Random Forest + Platt Sigmoid): mengkalibrasi probabilitas akhir sehingga mencapai ROC-AUC {pm_m.get('roc_auc', 0.9489)} dan Precision {round(float(pm_m.get('precision', 0.9364))*100, 2)}%.\n"
                "Alasan utamanya (Wolpert 1992): agar fitur dunning tidak menenggelamkan sinyal perilaku kamar/IoT dan tekanan makro."
            ),
        ),
        (
            "kmeans_clustering",
            [
                ("tanpa label", 3), ("unsupervised", 3), ("berlabel", 3),
                ("k-means", 3), ("kmeans", 3), ("silhouette", 3),
                ("cluster", 2), ("klaster", 2), ("pca", 2), ("segmentasi", 2),
            ],
            lambda: (
                f"Visualisasi K-Means (k=4, PCA 2D, Silhouette Score {km.get('silhouette_score', 0.1778)}) memetakan data dalam 2 mode:\n"
                "1) Tanpa Label: mengelompokkan penghuni murni dari kemiripan 8 fitur likuiditas & perilaku.\n"
                "2) Berlabel (Payment_Status): menimpa warna kelas Lunas vs Nunggak untuk menguji separasi risiko alami:\n"
                + ("\n".join(cl_lines) if cl_lines else "Data cluster aktif di tab Data Input AI.")
            ),
        ),
        (
            "model_comparison_eval",
            [
                ("perbandingan model", 3), ("bandingkan model", 3), ("ablation study", 3),
                ("pr-auc", 3), ("roc-auc", 3), ("confusion matrix", 3), ("logistic regression", 3),
                ("evaluasi", 2), ("akurasi", 2), ("roc", 2), ("auc", 2), ("precision", 2),
                ("presisi", 2), ("recall", 2), ("f1", 2), ("brier", 2), ("benchmark", 2),
                ("banding", 2), ("perbandingan", 2), ("cart", 2), ("logistic", 2),
                ("ablation", 2), ("ablasi", 2), ("threshold", 2), ("ambang", 2), ("confusion", 2), ("holdout", 2),
            ],
            lambda: (
                f"Hasil evaluasi Holdout 200.000 baris (dari 1.000.000 data):\n"
                f"- Model Utama Hierarchical XGBoost→RF: ROC-AUC {pm_m.get('roc_auc', 0.9489)}, PR-AUC {pm_m.get('pr_auc', 0.9386)}, "
                f"Precision {round(float(pm_m.get('precision', 0.9364))*100, 2)}%, Recall {round(float(pm_m.get('recall', 0.7254))*100, 2)}%, F1 {pm_m.get('f1_score', 0.8175)}, Brier {pm_m.get('brier_score', 0.0882)}.\n"
                + ("Perbandingan antar model:\n" + "\n".join(bm_lines) + "\n" if bm_lines else "")
                + ("Ablation 4 tahap:\n" + "\n".join(ab_lines) if ab_lines else "")
            ).strip(),
        ),
        (
            "data_sources_synthetic",
            [
                ("data sintetis", 3), ("1 juta", 3), ("data asli", 3), ("data dummy", 3), ("empirical anchored", 3),
                ("sintetis", 2), ("synthe", 2), ("dummy", 2), ("asli", 2), ("empiris", 2),
                ("dataset", 2), ("1m", 2), ("uci", 2), ("ledger", 2), ("valid", 2), ("anchored", 2), ("backtest", 2),
            ],
            lambda: (
                "Transparansi Data Asli vs Sintetis (Empirical-Anchored Synthesis):\n"
                "- Data Empiris Asli: 30.000 debitur UCI Default Credit (Yeh & Lien, 2009), 2.251 record ledger, dan 23 record DB KostKu (5 berlabel untuk backtest).\n"
                "- Data Latih (1.000.000 baris): disintesis secara kausal dengan menjangkarkan distribusi ke data empiris & seri makro 5 tahun karena label produksi KostKu masih sedikit.\n"
                "- Validasi Out-of-Sample: model diuji terpisah pada data UCI asli dan backtest DB KostKu, ditambah loop Self-Learning agar makin banyak data nyata masuk."
            ),
        ),
        (
            "live_api_macro",
            [
                ("sumber data", 3), ("harga pangan", 3), ("open-meteo", 3), ("api live", 3), ("google maps", 3),
                ("bapanas", 2), ("pangan", 2), ("beras", 2), ("telur", 2), ("kedelai", 2), ("tepung", 2),
                ("khl", 2), ("makro", 2), ("ihsg", 2), ("dxy", 2), ("kurs", 2), ("usd", 2), ("dolar", 2),
                ("cpi", 2), ("inflasi", 2), ("cuaca", 2), ("suhu", 2), ("umk", 2), ("ump", 2),
                ("gmaps", 2), ("maps", 2), ("gps", 2), ("lokasi", 2), ("wilayah", 2), ("sumber", 1), ("api", 1),
            ],
            lambda: (
                "Seluruh telemetri eksternal (panel kiri AUTO FILL · API) ditarik real-time dari sumber resmi:\n"
                "- Pangan & KHL: Panel Harga Bapanas RI (Beras, Telur, Daging Ayam, Minyak, Gula, Bawang, Cabai, Kedelai, & Tepung).\n"
                "- Makro & FX: Yahoo Finance (^JKSE IHSG, USDIDR=X, DX-Y.NYB, JPY 20D Vol) & Frankfurter ECB.\n"
                "- Inflasi: World Bank CPI Indonesia (FP.CPI.TOTL.ZG).\n"
                "- Cuaca & Lokasi: Open-Meteo (Suhu & RH) berbasis koordinat Google Maps tanpa melacak GPS pribadi.\n"
                "- Upah & Listrik: Kepgub UMK/UMP 2026 (17 wilayah) & Tarif PLN Permen ESDM No. 7/2024."
            ),
        ),
        (
            "inputs_features",
            [
                ("sumber dana", 3), ("input utama", 3), ("input opsional", 3), ("42 input", 3), ("36 fitur", 3),
                ("input", 2), ("fitur", 2), ("kolom", 2), ("42", 2), ("36", 2), ("utama", 1), ("opsional", 1),
                ("variabel", 2), ("elektronik", 2), ("pln", 2), ("kwh", 2), ("smartlock", 2),
                ("kantin", 2), ("komuter", 2), ("tanggungan", 2),
            ],
            lambda: (
                "Model menggunakan 42 input (36 kanonik + 6 extended) yang di UI dipisah 3 kelompok:\n"
                "- AUTO FILL · API (Read-Only): KHL Bapanas, harga pangan, CPI, DXY, kurs FX, IHSG, JPY Vol, UMK 2026, dan cuaca.\n"
                "- FILL MANUAL · UTAMA (15 field inti di Full-DB): sewa, pendapatan, deposit, pekerjaan, sumber dana, tipe kamar/kontrak, skema/golongan PLN, riwayat telat, DPD, invoice lunas, kanal bayar, durasi kontrak, lama huni, tanggungan, jarak komuter.\n"
                "- OPSIONAL (11 field lanjutan + katalog elektronik custom): denda harian, kerusakan, keluhan, rating, beban kWh, SmartLock, tamu menginap, kantin, serta 3 tren delta bulanan."
            ),
        ),
        (
            "cold_start_non_kost",
            [
                ("cold-start", 3), ("cold start", 3), ("calon baru", 3), ("0 histori", 3),
                ("tanpa data kost", 3), ("non-kost", 3), ("non kost", 3), ("sewa 0", 3),
            ],
            lambda: (
                f"Router otomatis menangani kasus tanpa riwayat DB KostKu:\n"
                f"- Cold-Start (calon penghuni baru / 0 histori): fitur invoice, dunning, dan SmartLock dimatikan; model beralih ke Platt Monotonic XGBoost (ROC-AUC {cs_m.get('roc_auc', 0.8269)}, Precision {round(float(cs_m.get('precision', 0.8453))*100, 2)}%) berbasis gaji vs sewa, deposit, sumber dana, tanggungan, komuter, KHL, dan makro.\n"
                "- Non-Kost (Sewa = Rp 0): seluruh biaya listrik kamar, denda, dan kantin otomatis di-nolkan agar tidak menimbulkan beban fiktif."
            ),
        ),
        (
            "self_learning_security",
            [
                ("self-learning", 3), ("self learning", 3), ("belajar sendiri", 3), ("data poisoning", 3),
                ("x-admin-token", 3), ("input asal", 3), ("outcome", 2), ("poisoning", 2),
                ("iseng", 2), ("verifikasi", 2), ("firebase", 2), ("privasi", 2),
                ("sensor", 2), ("blur", 2), ("admin", 2), ("retrain", 2),
            ],
            lambda: (
                "Mekanisme Self-Learning memakai Human-in-the-Loop Verified Retraining (aman dari data poisoning):\n"
                "1) Setiap kalkulasi hanya dicatat sebagai log audit tersensor (tanpa PII, nama diblur) ke ml_verification_logs.jsonl & Firebase /kostku_db/ml_verification_logs bersama input_payload.\n"
                "2) Input simulasi tanpa label TIDAK langsung melatih ulang model — hanya rekaman yang sudah dikonfirmasi outcome nyatanya (actual_outcome = 0 Lunas atau 1 Nunggak) yang ditarik ke extra_train_df.\n"
                "3) Endpoint retrain (/api/train/realtime & /api/train/csv) diproteksi header X-Admin-Token (HTTP 401 jika kosong) serta rate-limiter."
            ),
        ),
        (
            "deposit_contract_sla",
            [
                ("kontrak digital", 3), ("grace period", 3), ("rekomendasi sla", 3),
                ("deposit", 2), ("jaminan", 2), ("kontrak", 2), ("ttd", 2), ("denda", 2),
                ("dunning", 2), ("grace", 2), ("sla", 2), ("tier", 2), ("rekomendasi", 2), ("tindakan", 2),
            ],
            lambda: (
                f"Proteksi Deposit, Kontrak & 3-Tier SLA KostKu:\n"
                f"- Deposit & TTD Kontrak Digital dihitung sebagai Deposit_Coverage_Ratio dan Net_Deposit_IDR untuk menekan risiko skip/gagal bayar (perbandingan head-to-head tersedia di tab Data Input AI).\n"
                f"- Dunning memakai grace period 2 hari, lalu denda harian sesuai kebijakan KostKu.\n"
                f"- Ambang 3-Tier SLA: Hijau/Aman (< {round(float(pm.get('warning_threshold', 0.38))*100, 1)}%), Kuning/Waspada ({round(float(pm.get('warning_threshold', 0.38))*100, 1)}%–{round(float(pm.get('calibrated_threshold', 0.805))*100, 1) - 0.1:.1f}%), Merah/Kritis (≥ {round(float(pm.get('calibrated_threshold', 0.805))*100, 1)}%)."
            ),
        ),
        (
            "edge_deploy_code",
            [
                ("tiny-gbdt", 3), ("source code", 3), ("full code", 3),
                ("edge", 2), ("distil", 2), ("offline", 2), ("browser", 2), ("deploy", 2),
                ("github", 2), ("code", 2), ("kode", 2), ("repo", 2), ("cloudflare", 2),
                ("tunnel", 2), ("api-ml", 2),
            ],
            lambda: (
                "Deploy Online, Edge AI & Full Source Code:\n"
                "- Web Live: https://riuph.me/datamining (Cloudflare Pages) · API Live: https://api-ml.riuph.me (Cloudflare Tunnel → Flask port 5050).\n"
                "- Browser Offline Fallback: Edge Tiny-GBDT hasil distilasi (85 pohon Full-DB + 30 pohon Cold-Start) dengan 7/7 tier parity terhadap backend Python.\n"
                "- Repositori GitHub (Public): renartacayle/riuph-web (Frontend) & renartacayle/uts_penambangan_data_kostku (Pipeline ML, API & Generator PDF)."
            ),
        ),
        (
            "citations_papers",
            [
                ("daftar pustaka", 3), ("sitasi ilmiah", 3), ("makalah ilmiah", 3),
                ("sitasi", 2), ("referensi", 2), ("makalah", 2), ("jurnal", 2), ("paper", 2),
                ("pustaka", 2), ("kutipan", 2), ("teori", 2), ("wolpert", 2), ("breiman", 2),
                ("chen", 2), ("yeh", 2), ("macqueen", 2), ("guestrin", 2),
            ],
            lambda: (
                "Sitasi ilmiah utama yang menopang proyek (total 16 referensi di PDF):\n"
                "- Wolpert (1992) — Stacked Generalization (landasan Hierarchy ML OOF).\n"
                "- Chen & Guestrin (2016) — XGBoost: A Scalable Tree Boosting System (KDD).\n"
                "- Breiman (2001) — Random Forests (hakim akhir Level-3 Meta-RF).\n"
                "- Platt (1999) — Kalibrasi Probabilitas Sigmoid.\n"
                "- Yeh & Lien (2009) — Benchmark 30.000 debitur UCI Default Credit.\n"
                "- MacQueen (1967) — K-Means Clustering."
            ),
        ),
        (
            "project_identity_goal",
            [
                ("tujuan proyek", 3), ("latar belakang", 3), ("rumusan masalah", 3), ("siapa pembuat", 3),
                ("tujuan", 2), ("pembuat", 2), ("penulis", 2), ("oscar", 2), ("dosen", 2),
                ("junta", 2), ("udinus", 2), ("ftik", 2), ("uas", 2), ("uts", 2), ("manfaat", 2),
            ],
            lambda: (
                "Identitas & Tujuan Proyek KostKu Risk Intelligence:\n"
                "- Mahasiswa: Oscar Herdian Wijaya (A11.2025.16309) · Dosen: Junta Zeniarja, M.Kom (Penambangan Data FTIK UDINUS).\n"
                "- Tujuan: mendeteksi dini risiko keterlambatan/gagal bayar sewa kost (H-10 hingga pre-screening calon penghuni baru) "
                "dengan menggabungkan tagihan/kontrak KostKu, perilaku kamar/IoT, dan tekanan makro-pangan real-time, lalu memetakan tindakan ke 3-Tier SLA."
            ),
        ),
    ]

    scored = []
    for name, terms, builder in intents:
        sc = _score_intent_phrases(q_norm_clean, terms)
        if sc > 0:
            scored.append((sc, name, builder))

    if not scored:
        return (
            f"Maaf, pertanyaan \"{question[:120]}\" berada di luar cakupan basis pengetahuan proyek KostKu "
            "(Asisten ini berjalan mode Grounded Project RAG tanpa API LLM eksternal agar bebas halusinasi).\n\n"
            "Topik yang bisa saya jawab akurat:\n"
            "- Diagnosa hasil simulasi aktif (contoh: \"Kenapa skor simulasi saya tinggi?\")\n"
            "- Arsitektur Hierarchy ML (XGBoost → Soft-Voting → Meta-RF)\n"
            "- K-Means clustering (tanpa label vs berlabel)\n"
            "- Perbandingan akurasi model & ablation study\n"
            "- Data asli vs sintetis, API live Bapanas/Makro, 42 input\n"
            "- Cold-Start, Self-Learning anti-poisoning, deposit/SLA, deploy/GitHub, & sitasi makalah",
            "KostKu Grounded Project Assistant",
        )

    scored.sort(key=lambda x: x[0], reverse=True)
    top_sc, top_name, top_builder = scored[0]
    answer_parts = [top_builder()]

    # Append a concise secondary answer if a compound question strongly matches 2 distinct intents
    if len(scored) > 1 and top_name != "greeting":
        sec_sc, sec_name, sec_builder = scored[1]
        if sec_name != "greeting" and sec_sc >= 3 and sec_sc >= top_sc * 0.6:
            answer_parts.append(sec_builder())

    return "\n\n".join(answer_parts), "KostKu Grounded Project Assistant"


@app.route("/api/chat", methods=["POST", "OPTIONS"])
def api_chat():
    if request.method == "OPTIONS":
        return ("", 204)
    rl_err = _check_rate_limit("chat", max_hits=30, window_sec=60)
    if rl_err is not None:
        return rl_err
    _load_or_init_state()
    body = request.get_json(silent=True) or {}
    question = str(body.get("question") or body.get("message") or "").strip()
    if not question:
        return jsonify({"status": "error", "message": "Pertanyaan tidak boleh kosong."}), 400
    context = body.get("context") if isinstance(body.get("context"), dict) else {}
    answer, engine_label = _grounded_project_llm_reply(question, context)
    return jsonify({"status": "success", "answer": answer, "engine": engine_label})


if __name__ == "__main__":
    _load_or_init_state()
    _get_admin_token()
    port = int(os.environ.get("PORT", "5050"))
    print(f"KostKu Data Mining API running on http://127.0.0.1:{port} (threaded=True, admin-guarded)")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True, use_reloader=False)
