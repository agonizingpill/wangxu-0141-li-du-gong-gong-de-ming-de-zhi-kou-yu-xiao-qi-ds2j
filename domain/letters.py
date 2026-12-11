"""方言词证来信登记 · 采音员收件与待访户去重。"""
from datetime import date

from domain.contract import require_text
from runtime.errors import BusinessError


def require_day(value, field):
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise BusinessError(f"{field} requires a calendar day", code="domain_rejection") from None


def current(conn, reference):
    return conn.execute(
        "SELECT * FROM letters WHERE letter_ref=? ORDER BY copy_no DESC LIMIT 1",
        (reference,),
    ).fetchone()


def households(conn, street=None):
    """逐户返回来信户；同一户同一封信抄多少遍都只占一户。"""
    if street is None:
        rows = conn.execute(
            "SELECT street, household, MIN(available_on) AS available_on, "
            "MIN(letter_ref) AS letter_ref, COUNT(*) AS copies "
            "FROM letters GROUP BY street, household ORDER BY street, household"
        )
    else:
        rows = conn.execute(
            "SELECT street, household, MIN(available_on) AS available_on, "
            "MIN(letter_ref) AS letter_ref, COUNT(*) AS copies "
            "FROM letters WHERE street=? GROUP BY street, household ORDER BY household",
            (street,),
        )
    return [dict(row) for row in rows]


def pending_households(conn, visit_on, street):
    """该街在当天可受访、且还没有被任何回访单约走的来信户。"""
    rows = conn.execute(
        "SELECT l.street AS street, l.household AS household, "
        "MIN(l.letter_ref) AS letter_ref, MIN(l.available_on) AS available_on "
        "FROM letters AS l "
        "WHERE l.street=? AND l.available_on<=? "
        "AND NOT EXISTS (SELECT 1 FROM visit_appointments AS v WHERE v.household=l.household) "
        "GROUP BY l.street, l.household ORDER BY l.household",
        (street, visit_on),
    )
    return [dict(row) for row in rows]


def register(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    source = require_text(body, "source", limit=80, default=role)
    street = require_text(body, "street", limit=80)
    household = require_text(body, "household", limit=80)
    signature = require_text(body, "signature", limit=80)
    available_on = require_day(require_text(body, "available_on", limit=10), "available_on")
    if conn.execute("SELECT 1 FROM letters WHERE letter_ref=?", (reference,)).fetchone():
        prior = current(conn, reference)
        if (prior["street"], prior["household"], prior["signature"]) != (street, household, signature):
            raise BusinessError("Letter reference already belongs to another household", code="constraint")
        copy_no = prior["copy_no"] + 1
    else:
        copy_no = 1
    conn.execute(
        "INSERT INTO letters (letter_ref, street, household, signature, copy_no, available_on, source) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (reference, street, household, signature, copy_no, available_on, source),
    )
    return dict(current(conn, reference))


def list_letters(conn, body, role):
    street = require_text(body, "street", limit=80, default="", allow_empty=True)
    rows = households(conn, street or None)
    return {"households": rows, "household_count": len(rows)}
