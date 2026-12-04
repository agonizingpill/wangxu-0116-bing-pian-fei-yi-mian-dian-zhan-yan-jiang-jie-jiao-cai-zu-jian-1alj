from runtime.errors import BusinessError
from tests.workshop import BenchCase


class EventTests(BenchCase):
    def start(self):
        self.issue()
        self.advance()

    def test_future_receipt_does_not_invent_whole_interval(self):
        self.start()
        with self.assertRaisesRegex(BusinessError,"nonnegative delay window"):
            self.sight(received="2026-12-12T09:20:00Z")
        with self.assertRaisesRegex(BusinessError,"nonnegative delay window"):
            self.sight(received="2026-12-12T09:02:00Z")
        event=self.sight(received="2026-12-12T09:09:00Z")
        self.assertEqual(event["board"],"BOARD-MAIN")

    def test_unopened_station_cannot_report_exposure(self):
        self.issue()
        with self.assertRaisesRegex(BusinessError,"physically opened"):
            self.sight()
        self.advance()
        with self.assertRaisesRegex(BusinessError,"outside the witnessed"):
            self.sight(seen="2026-12-12T09:20:00Z",received="2026-12-12T09:20:00Z")
        self.assertEqual(self.sight()["recorded_role"],"operator")

    def test_unknown_or_unissued_fragment_cannot_add_sighting(self):
        self.start()
        with self.assertRaisesRegex(BusinessError,"not issued"):
            self.sight(excerpt="PART-OLD")
        timeline=self.call("pack-timeline",{"pack":"PACK-CUR"})
        self.assertEqual(timeline["awaiting_witness"],0)
        self.assertTrue(all(row["first_seen"] is None for row in timeline["rows"]))

    def test_decision_requires_causal_and_independent_receipt(self):
        self.start()
        self.sight()
        with self.assertRaisesRegex(BusinessError,"cannot precede"):
            self.mark(selected="2026-12-12T09:03:00Z")
        with self.assertRaisesRegex(BusinessError,"cannot witness"):
            self.mark(witness="BOARD-MAIN")
        valid=self.mark()
        self.assertEqual(valid["use"]["witness"],"WIT-FLOOR")

    def test_only_one_selection_per_teaching_phase(self):
        self.start()
        self.sight()
        self.sight("ALT",excerpt="PART-PLEAT")
        self.mark()
        with self.assertRaisesRegex(BusinessError,"repeat this phase"):
            self.mark("ALT")
        no_use=self.mark("ALT",mark="passed")
        self.assertEqual(no_use["state"],"passed")
        timeline=self.call("pack-timeline",{"pack":"PACK-CUR"})
        self.assertEqual(sum(row["mark"]=="selected" for row in timeline["rows"]),1)

    def test_delayed_decision_can_arrive_after_wrap_within_receipt_grace(self):
        self.start()
        self.sight()
        self.advance("finished",2,"2026-12-12T09:20:00Z")
        with self.assertRaisesRegex(BusinessError,"nonnegative delay window"):
            self.mark(selected="2026-12-12T09:18:00Z",received="2026-12-12T09:34:00Z")
        self.mark(selected="2026-12-12T09:18:00Z",received="2026-12-12T09:33:00Z")
        receipt=self.call("station-receipts",{"station":"STATION-OPEN","limit":1})
        self.assertEqual(receipt["latest_receipts"][0]["decided_received"],"2026-12-12T09:33:00Z")

    def test_current_source_rights_reject_ingestion_of_old_exposure(self):
        self.start()
        self.sight(excerpt="PART-TABLE")
        self.change_source()
        with self.assertRaisesRegex(BusinessError,"Source permission or epoch"):
            self.mark()
        result=self.call("exposure-status",{"sighting":"SEEN-ONE"})
        self.assertEqual(result["state"],"awaiting witness")
        self.assertIsNone(result["use"])

    def test_station_audit_shows_waiting_until_the_recv_timestamp(self):
        self.start()
        self.sight()
        self.mark(received="2026-12-12T09:16:00Z")
        keys={"station":"STATION-OPEN","through":"2026-12-12T09:15:59Z"}
        earlier=self.call("station-audit",keys)
        self.assertEqual(earlier["waiting"],["SEEN-ONE"])
        self.assertIsNone(earlier["maximum_witness_delay_seconds"])
        checked=self.call("station-audit",dict(keys,through="2026-12-12T09:16:00Z"))
        self.assertEqual(checked["phases"]["motion"],{"seen":1,"selected":1,"passed":0,"unwitnessed":0})
        self.assertEqual(checked["maximum_witness_delay_seconds"],600)
