"""当天回访单 · 一街一单，逐户约访与待访去向。"""
from domain.contract import require_text
from domain import letters as letters_module
from runtime.errors import BusinessError


def find_slip(conn, visit_on, street=None):
    if street is None:
        return conn.execute(
            "SELECT * FROM visit_slips WHERE visit_on=? ORDER BY street LIMIT 1",
            (visit_on,),
        ).fetchone()
    return conn.execute(
        "SELECT * FROM visit_slips WHERE visit_on=? AND street=?",
        (visit_on, street),
    ).fetchone()


def appointments(conn, slip_ref):
    rows = conn.execute(
        "SELECT household, street, letter_ref FROM visit_appointments WHERE slip_ref=? ORDER BY household",
        (slip_ref,),
    )
    return [dict(row) for row in rows]


def open_slip(conn, body, role):
    reference = require_text(body, "ref", limit=80)
    source = require_text(body, "source", limit=80, default=role)
    visit_on = letters_module.require_day(require_text(body, "visit_on", limit=10), "visit_on")
    street = require_text(body, "street", limit=80)
    # 开单后重试（如回执中断恢复）：原单原样返回，不重复约访。
    existing = find_slip(conn, visit_on, street)
    if existing is not None:
        if existing["slip_ref"] != reference:
            raise BusinessError("A visit slip already exists for this street on this day", code="constraint")
        return {**dict(existing), "households": appointments(conn, reference), "status": "current"}
    pending = letters_module.pending_households(conn, visit_on, street)
    if not pending:
        raise BusinessError("No pending letter household is available on this street", code="domain_rejection")
    conn.execute(
        "INSERT INTO visit_slips (slip_ref, visit_on, street, source) VALUES (?, ?, ?, ?)",
        (reference, visit_on, street, source),
    )
    for household in pending:
        conn.execute(
            "INSERT INTO visit_appointments (slip_ref, household, street, letter_ref) VALUES (?, ?, ?, ?)",
            (reference, household["household"], household["street"], household["letter_ref"]),
        )
    return {**dict(find_slip(conn, visit_on, street)), "households": appointments(conn, reference), "status": "current"}


def inspect(conn, body, role):
    visit_on = letters_module.require_day(require_text(body, "visit_on", limit=10), "visit_on")
    street = require_text(body, "street", limit=80, default="", allow_empty=True) or None
    slip = find_slip(conn, visit_on, street)
    if slip is None:
        raise BusinessError("No visit slip was opened on this day", 404, code="not_found")
    # 逐户去向：每条来信户只出现一次，约在本单为 scheduled，未被任何单约走为 pending。
    directions = []
    for household in letters_module.households(conn):
        booked = conn.execute(
            "SELECT slip_ref FROM visit_appointments WHERE household=?",
            (household["household"],),
        ).fetchone()
        if booked is not None:
            status = "scheduled" if booked["slip_ref"] == slip["slip_ref"] else "scheduled_elsewhere"
        else:
            status = "pending"
        directions.append({
            "street": household["street"],
            "household": household["household"],
            "letter_ref": household["letter_ref"],
            "copies": household["copies"],
            "status": status,
            "slip_ref": booked["slip_ref"] if booked is not None else None,
        })
    return {
        "ref": slip["slip_ref"],
        "visit_on": slip["visit_on"],
        "street": slip["street"],
        "households": appointments(conn, slip["slip_ref"]),
        "directions": directions,
    }
