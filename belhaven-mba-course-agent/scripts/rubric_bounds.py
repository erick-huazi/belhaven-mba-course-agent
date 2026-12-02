"""Combine the feasible point intervals of aligned, evidenced rating choices."""
from decimal import Decimal, localcontext


def awarded_decimal(row):
    if "rating_id" not in row and "fraction" in row:
        # A legacy percentage scale supplies two operands, not an awarded point value.
        return Decimal(str(row["weight"])) * Decimal(str(row["fraction"]))
    return Decimal(str(row["earned_points"]))


def possible_total(criteria):
    # Public inputs are finite binary64 values <= 1,000,000, with <= 100 rows.
    # Decimal string sums keep even a tiny open endpoint distinct from a large one.
    with localcontext() as context:
        # Products of two normalized binary64 input strings may reach exponent -648.
        context.prec = 700
        lower = upper = maximum = Decimal(0)
        lower_closed = upper_closed = True
        for row in criteria:
            maximum += Decimal(str(row["weight"]))
            if row["status"] == "level_only":
                bounds = row["score_interval"]
                lower += Decimal(str(bounds["lower"]))
                upper += Decimal(str(bounds["upper"]))
                lower_closed &= bounds["lower_inclusive"]
                upper_closed &= bounds["upper_inclusive"]
            elif row["status"] == "assessed":
                value = awarded_decimal(row)
                lower += value
                upper += value
            else:
                raise ValueError("a total interval requires a known level or points for every row")
    return {"lower": format(lower.normalize(context), "f"),
            "upper": format(upper.normalize(context), "f"),
            "lower_inclusive": lower_closed, "upper_inclusive": upper_closed,
            "maximum": format(maximum.normalize(context), "f")}
