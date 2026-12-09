"""Auditoría V4 sobre predicciones originales archivadas y ofertas reales.

No modifica ni reentrena el modelo Poisson/Elo, ni mezcla Top 3 con las
adicionales >1,50. Sin sello de liquidación, un backtest no prueba que una
etiqueta estuviera disponible en T: se bloquea la promoción automática.
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import datetime, timezone
import json
from math import log
from pathlib import Path

VERSION = "football-decision-audit-v4.0"


def _time(value):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else None
    except (TypeError, ValueError):
        return None


def _float(value):
    try:
        num = float(value)
        return num if num == num and abs(num) != float("inf") else None
    except (ValueError, TypeError):
        return None


def _read_csv(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _summary(rows):
    if not rows:
        return {"n": 0, "games": 0, "accuracy_pct": None, "brier": None,
                "logloss": None, "mean_p_pct": None, "gap_pp": None}
    n = len(rows)
    score = sum((r["p"] - r["y"]) ** 2 for r in rows) / n
    loss = sum(-log(max(.001, r["p"] if r["y"] else 1 - r["p"])) for r in rows) / n
    actual = sum(r["y"] for r in rows) / n
    predicted = sum(r["p"] for r in rows) / n
    return {"n": n, "games": len({r["match_id"] for r in rows}),
            "accuracy_pct": round(100 * actual, 2), "brier": round(score, 6),
            "logloss": round(loss, 6), "mean_p_pct": round(100 * predicted, 2),
            "gap_pp": round(100 * (actual - predicted), 2)}


def _selection(row):
    if row.get("estado") != "FINALIZADO" or row.get("resultado") not in ("0", "1"):
        return None
    p = _float(row.get("probabilidad"))
    archived, start = _time(row.get("archivado_utc")), _time(row.get("fecha_utc"))
    if (p is None or not 0 < p < 1 or not archived or not start or
            archived >= start or not row.get("id")):
        return None
    return {"p": p, "y": int(row["resultado"]), "match_id": row["id"],
            "market": row.get("mercado") or "SIN_MERCADO",
            "league": row.get("liga") or "SIN_LIGA"}


def _prices(rows, kind):
    """Solo snapshots ofrecidos antes del evento; no cuotas justas teóricas."""
    valid = defaultdict(list)
    exclusions = defaultdict(int)
    for r in rows:
        if r.get("estado") != "FINALIZADO" or r.get("resultado") not in ("0", "1"):
            exclusions["pendiente_o_sin_resultado"] += 1
            continue
        if kind == "adicional" and r.get("tipo_cuota") != "OFRECIDA_API_REGISTRADA":
            exclusions["cuota_no_acreditada"] += 1
            continue
        price = _float(r.get("cuota_decimal"))
        archived = _time(r.get("archivado_utc"))
        start = _time(r.get("fecha_utc"))
        quoted = _time(r.get("capturado_utc") if kind == "top3" else r.get("fecha_cuota_utc"))
        if (price is None or not 1 < price <= 100 or not archived or not start or
                not quoted or archived >= start or quoted >= start or not r.get("id")):
            exclusions["sin_prueba_cuota_prepartido"] += 1
            continue
        y = int(r["resultado"])
        p = _float(r.get("probabilidad"))
        valid[r.get("mercado") or "SIN_MERCADO"].append({
            "match_id": r["id"], "price": price, "y": y, "p": p})
    summary = {}
    for market, entries in sorted(valid.items()):
        n = len(entries)
        profit = sum(r["price"] - 1 if r["y"] else -1 for r in entries)
        estimated = [r["p"] * r["price"] - 1 for r in entries
                     if r["p"] is not None and 0 < r["p"] < 1]
        summary[market] = {
            "n": n, "games": len({r["match_id"] for r in entries}),
            "hits": sum(r["y"] for r in entries),
            "net_units_simulated": round(profit, 3),
            "roi_pct_simulated": round(100 * profit / n, 2),
            "mean_model_ev_pct": round(100 * sum(estimated) / len(estimated), 2)
                                 if estimated else None,
            "basis": "CUOTA_API_ARCHIVADA; NO APUESTA REAL"
        }
    return {"valid_quoted_settled": sum(v["n"] for v in summary.values()),
            "by_market": summary, "excluded": dict(exclusions)}


def build_report(selections, top3_prices, additional_prices):
    clean = [_selection(r) for r in selections]
    settled = [r for r in clean if r is not None]
    by_market = defaultdict(list)
    by_league = defaultdict(list)
    for row in settled:
        by_market[row["market"]].append(row)
        by_league[row["league"]].append(row)
    bins = {}
    for market, rows in sorted(by_market.items()):
        bins[market] = {"metrics": _summary(rows), "bands": [
            {"band": f"{low}-{low+20}", **_summary([r for r in rows
             if low / 100 <= r["p"] < (low + 20) / 100])}
            for low in (0, 20, 40, 60, 80)]}
    return {
        "version": VERSION, "as_of_utc": datetime.now(timezone.utc).isoformat(),
        "archive_originals_unchanged": True, "auto_promote": False,
        "top3": {"archived": len(selections), "valid_settled": len(settled),
                 "excluded_or_pending": len(selections) - len(settled),
                 "overall": _summary(settled),
                 "by_market": bins,
                 "by_league": {k: _summary(v) for k, v in sorted(by_league.items())}},
        "real_price_top3": _prices(top3_prices, "top3"),
        "real_price_additional": _prices(additional_prices, "adicional"),
        "shadow_calibration": {
            "status": "BLOCKED_NO_RESULT_AVAILABILITY_TIMESTAMP",
            "reason": "La tabla de seguimiento no guarda cuándo se verificó cada resultado. "
                      "No es válido entrenar un calibrador retrospectivo suponiendo ese instante.",
            "recommendation": "Capturar fechas de verificación para nuevas liquidaciones "
                              "y comparar en modo shadow antes de promover."},
        "decisions": {
            "xgboost": "SOLO_EXPERIMENTAL_HASTA_SUPERAR_POISSON_ELO",
            "prospective_roi": "SEPARAR_CUOTAS_OFRECIDAS_Y_TEORICAS",
            "auto_retraining": "BLOCKED_PENDING_INDEPENDENT_FORWARD_TEST",
            "no_price": "ABSTAIN_FROM_VALUE_CLAIM"
        }
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Diagnóstico offline de fútbol, sin mutar el histórico")
    parser.add_argument("--selections", default="output/seguimiento_selecciones.csv")
    parser.add_argument("--top3-odds", default="output/seguimiento_cuotas_top3.csv")
    parser.add_argument("--extras", default="output/seguimiento_oportunidades_150.csv")
    parser.add_argument("--output", default="output_ml/decision_audit.json")
    args = parser.parse_args(argv)
    report = build_report(_read_csv(args.selections),
                          _read_csv(args.top3_odds), _read_csv(args.extras))
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Football V4 audit:", report["top3"]["valid_settled"], "Top3;",
          report["real_price_additional"]["valid_quoted_settled"], "adicionales con cuota.")


if __name__ == "__main__":
    main()
