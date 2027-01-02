"""Security regression tests for api_server.py (auth, CORS, rate limits, caps, CSV sanitization)."""

import io
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import api_server  # noqa: E402


class TestApiSecurity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        api_server._load_or_init_state()
        cls.client = api_server.app.test_client()
        cls.admin_token = api_server._get_admin_token()

    def setUp(self):
        api_server._RATE_LIMIT_BUCKETS.clear()

    def tearDown(self):
        api_server._RATE_LIMIT_BUCKETS.clear()

    def test_admin_auth_required_on_all_sensitive_routes(self):
        sensitive = [
            ("POST", "/api/train/realtime", {}),
            ("POST", "/api/train/csv", {"csv_text": "a,b\n1,2"}),
            ("POST", "/api/verification-log/outcome", {"log_id": "x", "actual_outcome": 1}),
            ("POST", "/api/verification-log/flush-firebase", {}),
            ("GET", "/api/kostku/tenants", None),
        ]
        for method, path, body in sensitive:
            with self.subTest(route=f"{method} {path}", case="missing"):
                r = (
                    self.client.get(path)
                    if method == "GET"
                    else self.client.post(path, json=body)
                )
                self.assertEqual(r.status_code, 401)
            with self.subTest(route=f"{method} {path}", case="invalid"):
                hdrs = {"X-Admin-Token": "invalid-token-00000000"}
                r = (
                    self.client.get(path, headers=hdrs)
                    if method == "GET"
                    else self.client.post(path, json=body, headers=hdrs)
                )
                self.assertEqual(r.status_code, 401)
            with self.subTest(route=f"{method} {path}", case="options_preflight"):
                r = self.client.options(path, headers={"Origin": "https://riuph.me"})
                self.assertEqual(r.status_code, 204)
                self.assertEqual(r.headers.get("Access-Control-Allow-Origin"), "https://riuph.me")

    def test_strict_cors_and_security_headers(self):
        r_ok = self.client.get("/api/health", headers={"Origin": "https://riuph.me"})
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.headers.get("Access-Control-Allow-Origin"), "https://riuph.me")
        self.assertIn("Origin", r_ok.headers.get("Vary", ""))
        self.assertEqual(r_ok.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(r_ok.headers.get("X-Frame-Options"), "DENY")
        self.assertEqual(r_ok.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")

        r_pages = self.client.get(
            "/api/health", headers={"Origin": "https://6f41022b.riuph-web.pages.dev"}
        )
        self.assertEqual(
            r_pages.headers.get("Access-Control-Allow-Origin"),
            "https://6f41022b.riuph-web.pages.dev",
        )

        r_evil = self.client.get("/api/health", headers={"Origin": "https://evil.example"})
        self.assertIsNone(r_evil.headers.get("Access-Control-Allow-Origin"))

        r_evil_spoof = self.client.get(
            "/api/health", headers={"Origin": "https://riuph-web.pages.dev.evil.example"}
        )
        self.assertIsNone(r_evil_spoof.headers.get("Access-Control-Allow-Origin"))

    def test_rate_limits_and_body_size_guards(self):
        ip_hdr = {"CF-Connecting-IP": "198.51.100.11"}

        r_big_pred = self.client.post(
            "/api/predict",
            data=json.dumps({"pad": "x" * 70_000}),
            content_type="application/json",
            headers=ip_hdr,
        )
        self.assertEqual(r_big_pred.status_code, 413)

        api_server._RATE_LIMIT_BUCKETS.clear()
        for i in range(60):
            r = self.client.post(
                "/api/predict",
                json={"Income_Est": 4_000_000, "Monthly_Rent": 1_000_000, "Deposit_IDR": 1_000_000},
                headers=ip_hdr,
            )
            self.assertNotEqual(r.status_code, 429, f"predict req {i+1} hit 429 early")
        r_pred_61 = self.client.post("/api/predict", json={"Income_Est": 4_000_000}, headers=ip_hdr)
        self.assertEqual(r_pred_61.status_code, 429)

        api_server._RATE_LIMIT_BUCKETS.clear()
        long_url = "https://maps.app.goo.gl/" + ("a" * 1100)
        r_long_maps = self.client.get(f"/api/maps/resolve?url={long_url}", headers=ip_hdr)
        self.assertEqual(r_long_maps.status_code, 400)

        api_server._RATE_LIMIT_BUCKETS.clear()
        for i in range(30):
            r = self.client.get("/api/maps/resolve?url=invalid", headers=ip_hdr)
            self.assertNotEqual(r.status_code, 429, f"maps req {i+1} hit 429 early")
        r_maps_31 = self.client.get("/api/maps/resolve?url=invalid", headers=ip_hdr)
        self.assertEqual(r_maps_31.status_code, 429)

        r_big_log = self.client.post(
            "/api/verification-log",
            data=json.dumps({"pad": "y" * 70_000}),
            content_type="application/json",
            headers=ip_hdr,
        )
        self.assertEqual(r_big_log.status_code, 413)

    def test_csv_upload_sanitization(self):
        safe_name = api_server._sanitize_csv_filename("../../etc/passwd<script>.csv")
        self.assertNotIn("..", safe_name)
        self.assertNotIn("/", safe_name)
        self.assertNotIn("<", safe_name)
        self.assertNotIn(">", safe_name)

        auth_hdr = {"X-Admin-Token": self.admin_token}

        r_null = self.client.post(
            "/api/train/csv",
            json={"csv_text": "col1,col2\n1\x00,2", "filename": "../bad.csv"},
            headers=auth_hdr,
        )
        self.assertEqual(r_null.status_code, 400)
        self.assertIn("null", r_null.get_json()["message"].lower())

        r_empty = self.client.post(
            "/api/train/csv",
            json={"csv_text": "   ", "filename": "empty.csv"},
            headers=auth_hdr,
        )
        self.assertEqual(r_empty.status_code, 400)

        r_big = self.client.post(
            "/api/train/csv",
            json={"csv_text": "a" * (api_server.MAX_CSV_BYTES + 1024)},
            headers=auth_hdr,
        )
        self.assertEqual(r_big.status_code, 413)

        r_bad_utf8 = self.client.post(
            "/api/train/csv",
            data={"file": (io.BytesIO(b"\xff\xfe\x00\x80"), "../../bad.csv")},
            content_type="multipart/form-data",
            headers=auth_hdr,
        )
        self.assertEqual(r_bad_utf8.status_code, 400)

    def test_conformal_uncertainty_interval_full_vs_cold_start(self):
        api_server._RATE_LIMIT_BUCKETS.clear()
        ip_hdr = {"CF-Connecting-IP": "198.51.100.77"}

        # 1. Full-DB safe profile (decile 0 <10% -> 1.0x empirical bin margin = 1.8)
        r_full = self.client.post(
            "/api/predict",
            json={
                "Income_Est": 8_000_000,
                "Monthly_Rent": 1_000_000,
                "Deposit_IDR": 1_000_000,
                "Paid_Invoices_Count": 12,
                "Tenure_Months": 12,
                "Late_History_Count": 0,
                "Days_Past_Due": 0,
                "scoring_mode": "full_db",
            },
            headers=ip_hdr,
        )
        self.assertEqual(r_full.status_code, 200)
        d_full = r_full.get_json()
        self.assertEqual(d_full["scoring_mode_used"], "full_db")
        ui_full = d_full["audit_metrics"]["uncertainty_interval"]
        self.assertEqual(ui_full["coverage_target_pct"], 90)
        self.assertLessEqual(ui_full["lower_pct"], d_full["prob_default_pct"])
        self.assertLessEqual(d_full["prob_default_pct"], ui_full["upper_pct"])
        self.assertGreater(ui_full["margin_pct"], 0.0)

        # 2. Cold-Start 0-history safe profile (1.35x safety factor on same decile)
        r_cold = self.client.post(
            "/api/predict",
            json={
                "Income_Est": 8_000_000,
                "Monthly_Rent": 1_000_000,
                "Deposit_IDR": 1_000_000,
                "Paid_Invoices_Count": 0,
                "Tenure_Months": 0,
                "Late_History_Count": 0,
                "Days_Past_Due": 0,
                "scoring_mode": "cold_start",
            },
            headers=ip_hdr,
        )
        self.assertEqual(r_cold.status_code, 200)
        d_cold = r_cold.get_json()
        self.assertEqual(d_cold["scoring_mode_used"], "cold_start")
        ui_cold = d_cold["audit_metrics"]["uncertainty_interval"]
        self.assertEqual(ui_cold["coverage_target_pct"], 90)
        self.assertLessEqual(ui_cold["lower_pct"], d_cold["prob_default_pct"])
        self.assertLessEqual(d_cold["prob_default_pct"], ui_cold["upper_pct"])
        self.assertGreater(ui_cold["margin_pct"], ui_full["margin_pct"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
