from domain import seed
from runtime.errors import BusinessError
from tests.workshop import BenchCase


class ProgramTests(BenchCase):
    def book(self,**fields):
        draft={**seed.read("stations")["stations"][1],"station":"STATION-NEW","credential":"BADGE-NEW"}
        return self.call("station-book",{**draft,**fields})

    def presenter(self,status="suspended",revision=1):
        return self.call("presenter-status",{"credential":"BADGE-DEMO","revision":revision,"status":status},"admin")

    def test_presenter_cannot_cover_another_craft(self):
        with self.assertRaisesRegex(BusinessError,"for this craft"):
            self.book(craft="CRAFT-WEAVE")
        with self.assertRaisesRegex(BusinessError,"audience level or date"):
            self.book(audience_level=2)
        self.assertEqual(self.book()["credential"],"BADGE-NEW")

    def test_overlapping_presenter_assignment_is_rejected(self):
        with self.assertRaisesRegex(BusinessError,"already booked"):
            self.book(credential="BADGE-DEMO")
        result=self.book(credential="BADGE-DEMO", starts="2026-12-12T09:20:00Z",ends="2026-12-12T09:40:00Z")
        self.assertEqual(result["start_at"],"2026-12-12T09:20:00Z")

    def test_opening_requires_exact_witness_time(self):
        with self.assertRaisesRegex(BusinessError,"match the station opening"):
            self.advance(when="2026-12-12T08:59:59Z")
        live=self.advance()
        self.assertEqual((live["state"],live["revision"]),("live",2))
        status=self.call("station-status",{"station":"STATION-OPEN"},"viewer")
        self.assertEqual(status["witnesses"][0]["initials"],"WIT-CHANGE")

    def test_unqualified_presenter_blocks_existing_reservation(self):
        self.issue()
        suspended=self.presenter()
        self.assertEqual(suspended["revision"],2)
        with self.assertRaisesRegex(BusinessError,"active credential"):
            self.advance()
        status=self.call("station-status",{"station":"STATION-OPEN"})
        self.assertEqual(status["station"]["state"],"booked")
        self.assertEqual(status["witnesses"],[])

    def test_finishing_cannot_precede_roll_down_time(self):
        self.advance()
        with self.assertRaisesRegex(BusinessError,"still within"):
            self.advance("finished",2,"2026-12-12T09:19:59Z")
        finished=self.advance("finished",2,"2026-12-12T09:20:00Z")
        self.assertEqual(finished["revision"],3)
        with self.assertRaisesRegex(BusinessError,"Invalid demonstration"):
            self.advance("cancelled",3,"2026-12-12T09:30:00Z")

    def test_cancelled_station_remains_outside_search(self):
        self.issue()
        cancelled=self.advance("cancelled")
        self.assertEqual(cancelled["state"],"cancelled")
        with self.assertRaisesRegex(BusinessError,"Only a booked"):
            self.issue("PACK-OTHER")
        pack=self.call("pack-inspect",{"pack":"PACK-CUR"},"viewer")
        self.assertTrue(all("eligible" in row["blocked"] for row in pack["fragments"]))

    def test_workshop_not_booked_past_badge_end(self):
        with self.assertRaisesRegex(BusinessError,"audience level or date"):
            self.book(starts="2027-02-02T08:00:00Z",ends="2027-02-02T08:20:00Z")
        with self.assertRaisesRegex(BusinessError,"single booked interval"):
            self.book(starts="2026-12-12T23:58:00Z",ends="2026-12-13T00:30:00Z")
        resolved=self.book()
        self.assertEqual(resolved["mins"],12)

    def test_free_intervals_reopen_immediately_on_cancellation(self):
        request={"credential":"BADGE-DEMO","starts":"2026-12-12T08:55:00Z",
                 "ends":"2026-12-12T09:40:00Z","minimum_minutes":8}
        initial=self.call("presenter-free",request)
        self.assertEqual(initial["free"],[{"starts":"2026-12-12T09:20:00Z","ends":"2026-12-12T09:40:00Z"}])
        self.advance("cancelled")
        reopened=self.call("presenter-free",request)
        self.assertEqual(reopened["free"],[{"starts":request["starts"],"ends":request["ends"]}])
        self.presenter()
        closed=self.call("presenter-free",request)
        self.assertEqual(closed["free"],[])
        self.assertEqual(closed["reason"],"credential inactive on this day")
