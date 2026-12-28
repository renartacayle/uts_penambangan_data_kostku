"""Regression tests for regional UMK/Bapanas presets (Kediri & Mataram) and Google Maps share-link resolution."""

import unittest
from unittest import mock

import api_server
from ml_pipeline import resolve_google_maps_short_url, resolve_location_profile


class _FakeHttpResponse:
    def __init__(self, final_url: str, body: str = "") -> None:
        self._final_url = final_url
        self._body = body.encode("utf-8")

    def geturl(self) -> str:
        return self._final_url

    def read(self, n: int = -1) -> bytes:
        return self._body[:n] if n > 0 else self._body

    def __enter__(self) -> "_FakeHttpResponse":
        return self

    def __exit__(self, *args) -> None:
        return None


class MapsAndRegionsRegressionTests(unittest.TestCase):
    def test_location_profiles_for_kediri_and_mataram(self) -> None:
        kediri = resolve_location_profile(lat=-7.81806, lng=111.99944)
        self.assertEqual(kediri["key"], "kediri")
        self.assertEqual(kediri["province_id"], 15)
        self.assertEqual(kediri["city_id"], 255)
        self.assertEqual(kediri["city_name"], "Kota Kediri")
        self.assertEqual(kediri["umk_2026"], 2742806)

        mataram = resolve_location_profile(lat=-8.61742, lng=116.09744)
        self.assertEqual(mataram["key"], "mataram")
        self.assertEqual(mataram["province_id"], 18)
        self.assertEqual(mataram["city_id"], 289)
        self.assertEqual(mataram["city_name"], "Kota Mataram")
        self.assertEqual(mataram["umk_2026"], 3019015)

        sleman = resolve_location_profile(lat=-7.7714, lng=110.3775)
        self.assertEqual(sleman["key"], "sleman")
        self.assertEqual(sleman["city_id"], 224)
        self.assertEqual(sleman["umk_2026"], 2624387)

        depok = resolve_location_profile(lat=-6.3606, lng=106.8272)
        self.assertEqual(depok["key"], "depok")
        self.assertEqual(depok["city_id"], 182)
        self.assertEqual(depok["umk_2026"], 5522662)

        sumedang = resolve_location_profile(lat=-6.9261, lng=107.7747)
        self.assertEqual(sumedang["key"], "sumedang")
        self.assertEqual(sumedang["city_id"], 169)
        self.assertEqual(sumedang["umk_2026"], 3949856)

    def test_consent_redirect_html_center_and_ssrf_guards(self) -> None:
        consent_url = (
            "https://consent.google.com/m?continue="
            "https%3A%2F%2Fwww.google.com%2Fmaps%2Fplace%2FMonas%2F%40-6.17539%2C106.82715%2C17z"
        )
        with mock.patch("urllib.request.urlopen", return_value=_FakeHttpResponse(consent_url)):
            res = resolve_google_maps_short_url("https://maps.app.goo.gl/mockConsent")
        self.assertIsNotNone(res)
        self.assertEqual((res["lat"], res["lng"]), (-6.17539, 106.82715))

        html_body = (
            '<meta property="og:image" '
            'content="https://maps.google.com/maps/api/staticmap?center=-7.84802%2C112.01783&zoom=15">'
        )
        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHttpResponse("https://www.google.com/maps/place/Test", html_body),
        ):
            res_html = resolve_google_maps_short_url("https://maps.app.goo.gl/mockHtml")
        self.assertIsNotNone(res_html)
        self.assertEqual((res_html["lat"], res_html["lng"]), (-7.84802, 112.01783))

        with mock.patch(
            "urllib.request.urlopen",
            return_value=_FakeHttpResponse("https://evil.example.com/@-6.9,110.4"),
        ):
            self.assertIsNone(resolve_google_maps_short_url("https://maps.app.goo.gl/mockEvil"))

        self.assertIsNone(resolve_google_maps_short_url("http://127.0.0.1:5050/api/health"))
        self.assertIsNone(resolve_google_maps_short_url("https://evil.example.com/maps/@-6.9,110.4"))

    def test_flask_api_maps_resolve_endpoint(self) -> None:
        client = api_server.app.test_client()

        kediri_redirect = (
            "https://www.google.com/maps/place/UDINUS+Kediri/@-7.8180625,111.9994375,17z"
        )
        with mock.patch("urllib.request.urlopen", return_value=_FakeHttpResponse(kediri_redirect)):
            resp_k = client.get("/api/maps/resolve?url=https://maps.app.goo.gl/3Hi72uS1ogAdJSXU6")
        self.assertEqual(resp_k.status_code, 200)
        data_k = resp_k.get_json()
        self.assertEqual(data_k["status"], "success")
        self.assertEqual(data_k["location"]["key"], "kediri")
        self.assertEqual(data_k["location"]["umk_2026"], 2742806)

        mataram_redirect = (
            "https://www.google.com/maps/place/UDINUS+Lombok/@-8.6174175,116.0974437,17z"
        )
        with mock.patch("urllib.request.urlopen", return_value=_FakeHttpResponse(mataram_redirect)):
            resp_m = client.get("/api/maps/resolve?url=https://maps.app.goo.gl/aehgmXPXgUgWDFUb6")
        self.assertEqual(resp_m.status_code, 200)
        data_m = resp_m.get_json()
        self.assertEqual(data_m["status"], "success")
        self.assertEqual(data_m["location"]["key"], "mataram")
        self.assertEqual(data_m["location"]["umk_2026"], 3019015)

        resp_ssrf = client.get("/api/maps/resolve?url=https://evil.example.com/maps/@-6.9,110.4")
        self.assertEqual(resp_ssrf.status_code, 400)

    def test_admin_auth_and_verification_outcome_loop(self) -> None:
        import json, os, tempfile
        client = api_server.app.test_client()

        # Sensitive endpoints must fail closed (HTTP 401) without valid X-Admin-Token
        self.assertEqual(client.post("/api/train/realtime").status_code, 401)
        self.assertEqual(client.post("/api/train/csv", json={"csv_text": "a,b\n1,2"}).status_code, 401)
        self.assertEqual(client.post("/api/verification-log/flush-firebase").status_code, 401)

        # Ground-truth outcome feedback loop
        orig_log_path = api_server.PRIVATE_VERIFICATION_LOG_PATH
        with tempfile.NamedTemporaryFile("w+", delete=False) as tf:
            temp_path = tf.name
        try:
            api_server.PRIVATE_VERIFICATION_LOG_PATH = temp_path
            with mock.patch("api_server._post_record_to_kostku_firebase", return_value=(False, "test_skip", None)):
                res_log = client.post(
                    "/api/verification-log",
                    json={
                        "log_id": "test-log-001",
                        "tester_masked": "Tester A",
                        "subject_masked": "Penghuni Test",
                        "monthly_rent_idr": 1500000,
                        "deposit_idr": 500000,
                        "days_past_due": 10,
                        "prob_default_pct": 88.5,
                        "tier_badge": "danger",
                        "tier_title": "Tier 3: Merah",
                    },
                )
            self.assertEqual(res_log.status_code, 200)
            self.assertEqual(res_log.get_json()["log_id"], "test-log-001")

            self.assertEqual(
                client.post(
                    "/api/verification-log/outcome",
                    json={"log_id": "test-log-001", "actual_outcome": 1},
                ).status_code,
                401,
            )
            res_out = client.post(
                "/api/verification-log/outcome",
                json={"log_id": "test-log-001", "actual_outcome": 1},
                headers={"X-Admin-Token": api_server._get_admin_token()},
            )
            self.assertEqual(res_out.status_code, 200)
            self.assertEqual(res_out.get_json()["actual_outcome"], 1)

            stats = client.get("/api/verification-stats").get_json()
            self.assertEqual(stats["labeled_outcomes_count"], 1)
            self.assertEqual(stats["actual_default_count"], 1)
            self.assertEqual(stats["real_world_accuracy_pct"], 100.0)
        finally:
            api_server.PRIVATE_VERIFICATION_LOG_PATH = orig_log_path
            if os.path.exists(temp_path):
                os.remove(temp_path)


if __name__ == "__main__":
    unittest.main()
