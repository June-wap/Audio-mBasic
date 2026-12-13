"""All amounts are integer micro-USD. Call inside the existing transaction."""

from .contracts import Fault


def balance(q, kind):
    row = q(
        """SELECT COALESCE(SUM(cost_microusd),0) AS charged,
        COALESCE(SUM(reserved),0) AS held,
        COALESCE(SUM(status LIKE 'unknown%'),0) AS unresolved,
        COALESCE(SUM(CASE WHEN status LIKE 'unknown%' THEN reserved ELSE 0 END),0) AS uncertain
        FROM usage WHERE provider=?""",
        kind,
    ).first()
    limit = q("SELECT budget FROM providers WHERE id=?", kind).first()["budget"]
    spent = row["charged"] + row["held"]
    return dict(
        row,
        spent=spent,
        overrun=max(0, row["charged"] - limit),
        exposure=max(0, spent - limit),
        available=max(0, limit - spent),
    )


def audit(q, attempt):
    row = q(
        """SELECT provider,initial_hold,cost_microusd FROM usage WHERE attempt_id=?""",
        attempt,
    ).first()
    if not row:
        raise Fault("missing", "Không tìm thấy lượt sử dụng.", 404)
    totals = balance(q, row["provider"])
    q("UPDATE usage SET budget_excess=? WHERE attempt_id=?", totals["overrun"], attempt)
    extra = None
    if row["initial_hold"] is not None and row["cost_microusd"] is not None:
        extra = max(0, row["cost_microusd"] - row["initial_hold"])
    return dict(
        initial_hold=row["initial_hold"],
        reservation_excess=extra,
        budget_excess=totals["overrun"],
        balance=totals,
    )
