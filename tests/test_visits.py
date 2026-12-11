"""来信登记与当天回访单：去重、逐户去向、性能、晚到信与幂等重试。"""
import time
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from domain import letters, visits
from domain.seed import seed
from runtime import dispatch, storage
from runtime.errors import BusinessError
from tests.support import BusinessCase

TODAY = "2026-12-11"
MARKET = "集市街"
FERRY = "渡口街"


def load_story_letters(conn):
    """三封信：集市街两户各一封，渡口街船家一封并抄 237 遍（共 238 条副本）。"""
    conn.execute(
        "INSERT INTO letters (letter_ref, street, household, signature, copy_no, available_on, source) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("letter-market-1", MARKET, "集市街一号陈家", "陈", 1, TODAY, "operator"),
    )
    conn.execute(
        "INSERT INTO letters (letter_ref, street, household, signature, copy_no, available_on, source) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("letter-market-2", MARKET, "集市街二号林家", "林", 1, TODAY, "operator"),
    )
    for copy_no in range(1, 239):
        conn.execute(
            "INSERT INTO letters (letter_ref, street, household, signature, copy_no, available_on, source) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("letter-ferry", FERRY, "渡口船家周伯", "周", copy_no, TODAY, "operator"),
        )


class LetterIntakeTests(BusinessCase):
    kind = "aliases"

    def test_recopied_letter_grows_copies_but_not_households(self):
        first = letters.register(self.conn, {
            "ref": "letter-ferry", "street": FERRY, "household": "渡口船家周伯",
            "signature": "周", "available_on": TODAY,
        }, "operator")
        self.assertEqual(first["copy_no"], 1)
        for expected in range(2, 239):
            copied = letters.register(self.conn, {
                "ref": "letter-ferry", "street": FERRY, "household": "渡口船家周伯",
                "signature": "周", "available_on": TODAY,
            }, "operator")
            self.assertEqual(copied["copy_no"], expected)
        summary = letters.list_letters(self.conn, {}, "viewer")
        self.assertEqual(summary["household_count"], 1)
        self.assertEqual(summary["households"][0]["copies"], 238)

    def test_same_ref_other_household_is_rejected(self):
        letters.register(self.conn, {
            "ref": "letter-x", "street": FERRY, "household": "甲户",
            "signature": "甲", "available_on": TODAY,
        }, "operator")
        with self.assertRaises(BusinessError) as failure:
            letters.register(self.conn, {
                "ref": "letter-x", "street": FERRY, "household": "乙户",
                "signature": "乙", "available_on": TODAY,
            }, "operator")
        self.assertEqual(failure.exception.code, "constraint")

    def test_bad_calendar_day_is_domain_rejection(self):
        with self.assertRaises(BusinessError) as failure:
            letters.register(self.conn, {
                "ref": "letter-bad", "street": FERRY, "household": "甲户",
                "signature": "甲", "available_on": "明早",
            }, "operator")
        self.assertEqual(failure.exception.code, "domain_rejection")
        self.assertIsNone(letters.current(self.conn, "letter-bad"))


class VisitSlipTests(BusinessCase):
    kind = "aliases"

    def setUp(self):
        super().setUp()
        load_story_letters(self.conn)

    def test_three_letters_register_as_three_households_despite_237_copies(self):
        summary = letters.list_letters(self.conn, {}, "viewer")
        self.assertEqual(summary["household_count"], 3)
        self.assertEqual(
            {(row["street"], row["household"]) for row in summary["households"]},
            {(MARKET, "集市街一号陈家"), (MARKET, "集市街二号林家"), (FERRY, "渡口船家周伯")},
        )
        ferry = next(row for row in summary["households"] if row["street"] == FERRY)
        self.assertEqual(ferry["copies"], 238)

    def test_open_slip_books_one_street_and_leaves_other_pending(self):
        slip = visits.open_slip(self.conn, {
            "ref": "slip-today", "visit_on": TODAY, "street": FERRY,
        }, "operator")
        self.assertEqual(slip["street"], FERRY)
        self.assertEqual([row["household"] for row in slip["households"]], ["渡口船家周伯"])
        board = visits.inspect(self.conn, {"visit_on": TODAY}, "viewer")
        by_household = {row["household"]: row["status"] for row in board["directions"]}
        self.assertEqual(by_household, {
            "渡口船家周伯": "scheduled",
            "集市街一号陈家": "pending",
            "集市街二号林家": "pending",
        })
        self.assertEqual(len(board["directions"]), 3)
        # 另一条街留待下次：给集市街开单时，船家不能被重复约访。
        next_day = "2026-12-12"
        market_slip = visits.open_slip(self.conn, {
            "ref": "slip-next", "visit_on": next_day, "street": MARKET,
        }, "operator")
        self.assertEqual(
            sorted(row["household"] for row in market_slip["households"]),
            ["集市街一号陈家", "集市街二号林家"],
        )

    def test_one_slip_per_street_per_day_even_with_another_ref(self):
        visits.open_slip(self.conn, {"ref": "slip-a", "visit_on": TODAY, "street": FERRY}, "operator")
        with self.assertRaises(BusinessError) as failure:
            visits.open_slip(self.conn, {"ref": "slip-b", "visit_on": TODAY, "street": FERRY}, "operator")
        self.assertEqual(failure.exception.code, "constraint")

    def test_open_slip_without_pending_household_is_rejected(self):
        with self.assertRaises(BusinessError) as failure:
            visits.open_slip(self.conn, {
                "ref": "slip-empty", "visit_on": "2026-12-10", "street": "没有信的街",
            }, "operator")
        self.assertEqual(failure.exception.code, "domain_rejection")

    def test_late_letter_joins_pending_without_changing_booked_slip(self):
        slip = visits.open_slip(self.conn, {"ref": "slip-today", "visit_on": TODAY, "street": MARKET}, "operator")
        booked_before = [row["household"] for row in slip["households"]]
        letters.register(self.conn, {
            "ref": "letter-late", "street": MARKET, "household": "集市街三号何家",
            "signature": "何", "available_on": TODAY,
        }, "operator")
        board = visits.inspect(self.conn, {"visit_on": TODAY}, "viewer")
        by_household = {row["household"]: row["status"] for row in board["directions"]}
        self.assertEqual(by_household["集市街三号何家"], "pending")
        # 已经约好的行程照旧：原单仍只含开单时的两户，可按当天日期找回。
        found = visits.find_slip(self.conn, TODAY)
        self.assertEqual(found["slip_ref"], "slip-today")
        self.assertEqual(
            [row["household"] for row in visits.appointments(self.conn, found["slip_ref"])],
            booked_before,
        )

    def test_forty_readbacks_with_two_slow_allowed_others_under_four_ms(self):
        visits.open_slip(self.conn, {"ref": "slip-today", "visit_on": TODAY, "street": FERRY}, "operator")
        slow = 0
        for _ in range(40):
            start = time.perf_counter()
            board = visits.inspect(self.conn, {"visit_on": TODAY}, "viewer")
            elapsed_ms = (time.perf_counter() - start) * 1000
            self.assertEqual(len(board["directions"]), 3)
            if elapsed_ms > 4:
                slow += 1
        self.assertLessEqual(slow, 2)

    def test_find_original_slip_by_day_after_retry(self):
        visits.open_slip(self.conn, {"ref": "slip-today", "visit_on": TODAY, "street": FERRY}, "operator")
        # 同样的请求再发一次（模拟恢复后重试），返回原单且不重复约访。
        retried = visits.open_slip(self.conn, {"ref": "slip-today", "visit_on": TODAY, "street": FERRY}, "operator")
        self.assertEqual(retried["status"], "current")
        self.assertEqual([row["household"] for row in retried["households"]], ["渡口船家周伯"])
        self.assertEqual(
            self.conn.execute("SELECT count(*) FROM visit_appointments").fetchone()[0], 1,
        )
        with self.assertRaises(BusinessError) as failure:
            visits.inspect(self.conn, {"visit_on": "2026-12-10"}, "viewer")
        self.assertEqual(failure.exception.code, "not_found")


class DispatchIdempotencyTests(unittest.TestCase):
    def setUp(self):
        self.directory = self.enterContext(TemporaryDirectory())
        self.path = Path(self.directory) / "dispatch.sqlite3"
        with storage.transaction(self.path) as conn:
            seed(conn)
            load_story_letters(conn)
        self.body = {"ref": "slip-today", "visit_on": TODAY, "street": FERRY}

    def test_interrupted_receipt_retry_does_not_double_book(self):
        first = dispatch.invoke("open-visit-slip", self.body, "operator", self.path, request_key="rcpt-1")
        second = dispatch.invoke("open-visit-slip", self.body, "operator", self.path, request_key="rcpt-1")
        self.assertEqual(first, second)
        with storage.transaction(self.path, write=False) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM visit_slips").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT count(*) FROM visit_appointments").fetchone()[0], 1)
            self.assertEqual(
                conn.execute("SELECT count(*) FROM service_replies WHERE request_key='rcpt-1'").fetchone()[0], 1,
            )

    def test_same_key_different_body_is_conflict(self):
        dispatch.invoke("open-visit-slip", self.body, "operator", self.path, request_key="rcpt-2")
        with self.assertRaises(BusinessError) as failure:
            dispatch.invoke(
                "open-visit-slip", {**self.body, "street": MARKET}, "operator", self.path, request_key="rcpt-2",
            )
        self.assertEqual(failure.exception.code, "business_rule")
