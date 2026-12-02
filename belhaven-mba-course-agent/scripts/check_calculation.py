"""Recompute a course exercise from its givens and compare a separately recorded answer."""
import argparse
import json
import re
from decimal import Decimal
from fractions import Fraction
from pathlib import Path


MODELS = {
    "operating_profit": ("(unit_price - unit_variable_cost) * volume - fixed_cost",
                         {"unit_price", "unit_variable_cost", "volume", "fixed_cost"}),
    "break_even_units": ("fixed_cost / (unit_price - unit_variable_cost)",
                         {"unit_price", "unit_variable_cost", "fixed_cost"}),
    "contribution_margin_rate": ("(unit_price - unit_variable_cost) / unit_price",
                                 {"unit_price", "unit_variable_cost"}),
    "relative_change": ("(new - old) / old", {"old", "new"}),
    "percentage_point_change": ("new_rate - old_rate", {"old_rate", "new_rate"}),
}

UNITS = {"unit": ("unit", 1), "kunit": ("unit", 1000), "ratio": ("rate", 1),
         "%": ("rate", Fraction(1, 100)), "pp": ("rate_change", Fraction(1, 100)),
         "bp": ("rate_change", Fraction(1, 10000))}
for currency in ("USD", "CNY", "EUR", "GBP"):
    for prefix, multiplier in (("", 1), ("k", 1000), ("M", 1000000)):
        UNITS[prefix + currency] = (currency, multiplier)
        UNITS[prefix + currency + "/unit"] = (currency + "/unit", multiplier)


def fields(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise ValueError("expected an object")
    missing, extra = set(required) - obj.keys(), obj.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f"missing fields {sorted(missing)}, unexpected fields {sorted(extra)}")


def amount(value):
    if not isinstance(value, (str, int)) or not re.fullmatch(r"[+-]?(?:[0-9]{1,30}(?:\.[0-9]{0,30})?|\.[0-9]{1,30})", str(value)):
        raise ValueError("supply finite decimal values with up to 30 digits on each side of the decimal point")
    return Fraction(Decimal(str(value)))


def unit_info(unit):
    if not isinstance(unit, str) or unit not in UNITS:
        raise ValueError(f"unsupported unit: {unit!r}")
    return UNITS[unit]


def quantity(row):
    fields(row, ("value", "unit"))
    dimension, scale = unit_info(row["unit"])
    return amount(row["value"]) * scale, dimension


class UndefinedMetric(ValueError):
    """Valid inputs for which the requested economic measure has no defined result."""


def solve(metric, data):
    fields(data, MODELS[metric][1])
    inputs = {key: quantity(row) for key, row in data.items()}
    if metric == "relative_change":
        old, dimension = inputs["old"]
        new, new_dimension = inputs["new"]
        if dimension != new_dimension:
            raise ValueError("old and new must describe the same quantity in compatible units")
        if old <= 0:
            raise UndefinedMetric("relative change here requires a positive baseline")
        return (new - old) / old, "rate"
    if metric == "percentage_point_change":
        if any(dim != "rate" for _, dim in inputs.values()):
            raise ValueError("old_rate and new_rate must be percentages or proportions")
        return inputs["new_rate"][0] - inputs["old_rate"][0], "rate_change"

    price, price_unit = inputs["unit_price"]
    cost, cost_unit = inputs["unit_variable_cost"]
    if not price_unit.endswith("/unit") or cost_unit != price_unit:
        raise ValueError("unit_price and unit_variable_cost require the same currency per unit")
    if price < 0 or cost < 0:
        raise ValueError("unit price and variable cost must be nonnegative for this model")
    contribution = price - cost
    if metric == "contribution_margin_rate":
        if price == 0:
            raise UndefinedMetric("unit price is zero")
        return contribution / price, "rate"
    currency = price_unit.split("/")[0]
    fixed, fixed_unit = inputs["fixed_cost"]
    if fixed_unit != currency or fixed < 0:
        raise ValueError("fixed cost must be nonnegative and use the price currency")
    if metric == "break_even_units":
        if contribution == 0:
            raise UndefinedMetric("zero contribution per unit gives no unique break-even volume")
        if contribution < 0 and fixed > 0:
            raise UndefinedMetric("no nonnegative break-even volume at a negative contribution and positive fixed cost")
        return fixed / contribution, "unit"
    volume, volume_unit = inputs["volume"]
    if volume_unit != "unit" or volume < 0:
        raise ValueError("volume must be a nonnegative quantity of units")
    return contribution * volume - fixed, currency


def rounded(value, places, mode):
    """Round an exact rational at the reporting scale, including decimal ties."""
    scale = 10 ** places
    lo, remainder = divmod(value.numerator * scale, value.denominator)
    if mode == "ceiling":
        up = remainder > 0
    elif mode == "floor":
        up = False
    else:
        tie_up = value >= 0 if mode == "half_up" else bool(lo % 2)
        up = 2 * remainder > value.denominator or (2 * remainder == value.denominator and tie_up)
    return Fraction(lo + int(up), scale)


def fixed_string(value, places):
    digits = str(abs(int(value * 10 ** places))).zfill(places + 1)
    body = digits if not places else digits[:-places] + "." + digits[-places:]
    return ("-" if value < 0 else "") + body


def assess(problem, answer):
    fields(problem, ("source", "metric", "inputs", "report"))
    if not isinstance(problem["source"], str) or not problem["source"].strip():
        raise ValueError("source must identify the assignment, page or data table")
    metric = problem["metric"]
    if not isinstance(metric, str) or metric not in MODELS:
        raise ValueError("unsupported metric")
    policy = problem["report"]
    fields(policy, ("unit", "places", "rounding"), ("absolute_tolerance",))
    unit = policy["unit"]
    required_dim, scale = unit_info(unit)
    metric_dims = {"relative_change": "rate", "contribution_margin_rate": "rate",
                   "percentage_point_change": "rate_change", "break_even_units": "unit"}
    if metric in metric_dims and required_dim != metric_dims[metric]:
        raise ValueError("report unit incompatible with the requested metric")
    places, mode = policy["places"], policy["rounding"]
    if type(places) is not int or not 0 <= places <= 12:
        raise ValueError("places must be an integer from 0 to 12")
    if mode not in ("floor", "ceiling", "half_even", "half_up"):
        raise ValueError("unknown rounding mode")
    tolerance = amount(policy.get("absolute_tolerance", 0))
    if tolerance < 0:
        raise ValueError("absolute_tolerance must be nonnegative")
    actual, actual_dim = quantity(answer)
    result = {"metric": metric, "formula": MODELS[metric][0], "source": problem["source"],
              "inputs": problem["inputs"], "report": policy, "answer": answer}
    try:
        expected, dimension = solve(metric, problem["inputs"])
    except UndefinedMetric as exc:
        return {**result, "status": "undefined", "reason": str(exc)}
    if dimension != required_dim:
        raise ValueError("report unit incompatible with the requested metric")
    in_report_unit = expected / scale
    target = rounded(in_report_unit, places, mode)
    result.update(exact_in_report_unit=str(in_report_unit), expected=fixed_string(target, places))
    if actual_dim != dimension:
        return {**result, "status": "unit_mismatch", "reason": "answer measures a different quantity"}
    difference = abs(actual / scale - target)
    result["absolute_difference_in_report_unit"] = str(difference)
    result["within_tolerance"] = difference <= tolerance
    if difference > tolerance:
        return {**result, "status": "numeric_mismatch"}
    if answer["unit"] != unit:
        return {**result, "status": "format_mismatch", "reason": "equivalent value uses a different reporting unit"}
    return {**result, "status": "match"}


def read(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate field: {key}")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique, parse_float=str)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("problem", type=Path, help="Independent givens, model and reporting rule")
    parser.add_argument("answer", type=Path, help="Reported number and unit")
    args = parser.parse_args()
    try:
        result = assess(read(args.problem), read(args.answer))
    except (ValueError, OSError, RecursionError) as err:
        parser.exit(2, f"{err}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "match" else 1


if __name__ == "__main__":
    raise SystemExit(main())
