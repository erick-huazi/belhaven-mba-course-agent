"""Combine the feasible point intervals of aligned, evidenced rating choices."""
from decimal import Decimal, localcontext


def possible_total(criteria):
    # Public inputs are finite binary64 values <= 1,000,000, with <= 100 rows.
    # Decimal string sums keep even a tiny open endpoint distinct from a large one.
    with localcontext() as context:
        context.prec = 350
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
                value = Decimal(str(row["earned_points"]))
                lower += value
                upper += value
            else:
                raise ValueError("a total interval requires a known level or points for every row")
    return {"lower": format(lower.normalize(context), "f"),
            "upper": format(upper.normalize(context), "f"),
            "lower_inclusive": lower_closed, "upper_inclusive": upper_closed,
            "maximum": format(maximum.normalize(context), "f")}
