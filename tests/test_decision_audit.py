"""Auditoría V4: fuentes separadas, fechas prepartido y no mutación."""
import copy
import unittest

from football_ai_lab.decision_audit import _selection, _prices, build_report


def selection():
    return {
        "id": "match-1", "liga": "LaLiga", "mercado": "Total goles",
        "probabilidad": "0.65", "estado": "FINALIZADO", "resultado": "1",
        "archivado_utc": "2026-11-01T10:00:00+00:00",
        "fecha_utc": "2026-11-02T18:00:00+00:00",
    }


def quoted():
    return {
        **selection(), "cuota_decimal": "1.80",
        "capturado_utc": "2026-11-02T12:00:00+00:00",
        "fecha_cuota_utc": "2026-11-02T12:00:00+00:00",
        "tipo_cuota": "OFRECIDA_API_REGISTRADA"
    }


class DecisionAuditTests(unittest.TestCase):
    def test_strict_archived_before_kickoff(self):
        row = selection()
        self.assertIsNotNone(_selection(row))
        self.assertIsNone(_selection({**row, "archivado_utc": row["fecha_utc"]}))
        self.assertIsNone(_selection({**row, "resultado": ""}))
        self.assertIsNone(_selection({**row, "probabilidad": "nan"}))

    def test_only_api_pre_event_prices_count(self):
        rows = [quoted(), {**quoted(), "id": "match-2",
                           "fecha_cuota_utc": "2026-11-03T00:00:00+00:00"}]
        report = _prices(rows, "adicional")
        self.assertEqual(report["valid_quoted_settled"], 1)
        self.assertEqual(report["by_market"]["Total goles"]["roi_pct_simulated"], 80.0)
        self.assertEqual(report["excluded"]["sin_prueba_cuota_prepartido"], 1)
        indicative = {**quoted(), "tipo_cuota": "INDICATIVA_NO_VERIFICADA"}
        self.assertEqual(_prices([indicative], "adicional")["valid_quoted_settled"], 0)

    def test_top3_and_additional_are_not_combined(self):
        picks = [selection()]
        odds = [quoted()]
        extras = [{**quoted(), "id": "match-3", "resultado": "0"}]
        inputs = copy.deepcopy((picks, odds, extras))
        report = build_report(picks, odds, extras)
        self.assertEqual((picks, odds, extras), inputs)
        self.assertEqual(report["top3"]["valid_settled"], 1)
        self.assertEqual(report["real_price_top3"]["valid_quoted_settled"], 1)
        self.assertEqual(report["real_price_additional"]["valid_quoted_settled"], 1)
        self.assertEqual(report["real_price_additional"]["by_market"]["Total goles"]["roi_pct_simulated"], -100.0)
        self.assertFalse(report["auto_promote"])
        self.assertIn("BLOCKED", report["shadow_calibration"]["status"])


if __name__ == "__main__":
    unittest.main()
