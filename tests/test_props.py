from domain import seed
from runtime.errors import BusinessError
from tests.workshop import BenchCase


class PropTests(BenchCase):
    def book(self, station, starts, ends, credential="BADGE-NEW", mins=12, level=1):
        draft={"station":station,"credential":credential,"craft":"CRAFT-PLEAT",
               "audience_level":level,"mins":mins,"starts":starts,"ends":ends}
        return self.call("station-book",draft)

    def catalogue(self, code, kind, minutes, page, booklet="BOOK-ALT", level=1,
                  caption="Extra bench excerpt"):
        return self.call("source-catalogue",
                         {"code":code,"booklet":booklet,"kind":kind,"caption":caption,
                          "minutes":minutes,"level":level,"page":page})

    def stock(self):
        return {row["prop"]["code"]: row for row in self.call("prop-stock",{}, "viewer")["props"]}

    def setup_props(self):
        self.call("prop-register",{"code":"PROP-TROLL","caption":"Rolling pin","quantity":2},"admin")
        self.call("prop-register",{"code":"PROP-TJIG","caption":"Folding jig","quantity":1},"admin")
        for excerpt,prop in (("PART-TABLE","PROP-TROLL"),("PART-PLEAT","PROP-TJIG"),
                             ("PART-JIG","PROP-TJIG"),("PART-RESET","PROP-TROLL")):
            self.call("prop-attach",{"excerpt":excerpt,"prop":prop})

    def test_one_station_holds_a_single_unit_of_each_shared_prop(self):
        self.setup_props()
        result=self.issue()
        primary=[row for row in result["fragments"] if row["variant"]=="primary"]
        self.assertEqual({row["phase"] for row in primary},{"setup","motion","cleanup"})
        jig=self.stock()["PROP-TJIG"]
        self.assertEqual(len(jig["reserved_by"]),1)
        self.assertEqual(jig["reserved_by"][0]["station"],"STATION-OPEN")

    def test_overlapping_issue_rejects_demand_beyond_stock_one_at_a_time(self):
        self.setup_props()
        self.issue()
        self.book("STATION-TWO","2026-12-12T09:10:00Z","2026-12-12T09:30:00Z")
        with self.assertRaisesRegex(BusinessError,"cannot equip every requested station"):
            self.issue(code="PACK-TWO",station="STATION-TWO")
        # Nothing was reserved by the failed pack.
        self.assertEqual(len(self.stock()["PROP-TJIG"]["reserved_by"]),1)

    def test_non_overlapping_stations_may_share_a_single_unit_prop(self):
        self.setup_props()
        self.issue()
        self.book("STATION-TWO","2026-12-12T10:00:00Z","2026-12-12T10:20:00Z")
        issued=self.issue(code="PACK-TWO",station="STATION-TWO")
        self.assertEqual(issued["pack"]["state"],"issued")
        holders={row["station"] for row in self.stock()["PROP-TJIG"]["reserved_by"]}
        self.assertEqual(holders,{"STATION-OPEN","STATION-TWO"})

    def test_group_issues_nothing_when_one_station_cannot_be_equipped(self):
        self.setup_props()
        self.book("STATION-TWO","2026-12-12T09:10:00Z","2026-12-12T09:30:00Z")
        with self.assertRaisesRegex(BusinessError,"none of the packs were issued"):
            self.call("pack-group",{"requests":[
                {"station":"STATION-OPEN","pack":"PACK-A"},
                {"station":"STATION-TWO","pack":"PACK-B"}]})
        self.assertEqual(self.call("station-status",{"station":"STATION-TWO"})["station"]["state"],"booked")
        self.assertEqual(len(self.stock()["PROP-TJIG"]["reserved_by"]),0)

    def test_group_maximises_total_score_under_stock(self):
        self.setup_props()
        # A second motion excerpt that needs no scarce jig, so both overlapping stations fit.
        self.catalogue("PART-SWEEP","motion",5,page=30)
        self.book("STATION-TWO","2026-12-12T09:10:00Z","2026-12-12T09:30:00Z")
        result=self.call("pack-group",{"requests":[
            {"station":"STATION-OPEN","pack":"PACK-A"},
            {"station":"STATION-TWO","pack":"PACK-B"}]},key="group-one")
        self.assertEqual(result["stations"],2)
        motion={}
        for pack in result["packs"]:
            station=pack["pack"]["station"]
            chosen=[row["excerpt"] for row in pack["fragments"] if row["variant"]=="primary"]
            motion[station]=next(code for code in chosen if code in ("PART-JIG","PART-PLEAT","PART-SWEEP"))
        self.assertEqual(len(set(motion.values())),2)
        self.assertIn("PART-SWEEP",motion.values())
        # Only one unit of the jig exists, so exactly one overlapping station may hold it.
        self.assertEqual(len(self.stock()["PROP-TJIG"]["reserved_by"]),1)

    def test_group_must_subtract_packs_already_issued(self):
        self.setup_props()
        self.issue()  # STATION-OPEN now holds PROP-JIG
        self.book("STATION-TWO","2026-12-12T09:10:00Z","2026-12-12T09:30:00Z")
        with self.assertRaisesRegex(BusinessError,"cannot equip every requested station"):
            self.call("pack-group",{"requests":[{"station":"STATION-TWO","pack":"PACK-B"}]})

    def test_reissue_replaces_only_this_station_reservation(self):
        self.setup_props()
        self.issue()
        self.book("STATION-TWO","2026-12-12T10:00:00Z","2026-12-12T10:20:00Z")
        self.issue(code="PACK-TWO",station="STATION-TWO")
        renewed=self.issue(code="PACK-RENEW")
        self.assertEqual(renewed["pack"]["state"],"issued")
        holders={row["pack"] for row in self.stock()["PROP-TJIG"]["reserved_by"]}
        self.assertEqual(holders,{"PACK-RENEW","PACK-TWO"})
        stale=self.call("pack-inspect",{"pack":"PACK-CUR"})
        self.assertEqual(stale["pack"]["state"],"superseded")

    def test_cancelling_a_station_returns_its_props(self):
        self.setup_props()
        self.issue()
        self.advance(state="cancelled",when="2026-12-12T08:30:00Z")
        self.assertEqual(self.stock()["PROP-TJIG"]["reserved_by"],[])
        # A later overlapping station can now take the freed unit.
        self.book("STATION-TWO","2026-12-12T09:10:00Z","2026-12-12T09:30:00Z")
        self.issue(code="PACK-TWO",station="STATION-TWO")
        holders={row["station"] for row in self.stock()["PROP-TJIG"]["reserved_by"]}
        self.assertEqual(holders,{"STATION-TWO"})

    def test_alternate_prefers_a_prop_already_held_by_this_station(self):
        self.call("prop-register",{"code":"PROP-TROLL","caption":"Rolling pin","quantity":3},"admin")
        self.call("prop-register",{"code":"PROP-TNEW","caption":"Fresh mould","quantity":1},"admin")
        self.call("prop-attach",{"excerpt":"PART-TABLE","prop":"PROP-TROLL"})
        self.call("prop-attach",{"excerpt":"PART-RESET","prop":"PROP-TROLL"})
        # Two setup alternatives: PART-ALTSET reuses the held pin, another needs a fresh mould.
        self.catalogue("PART-ALTSET","setup",3,page=22)
        self.catalogue("PART-MOULD","setup",3,page=24,booklet="BOOK-CORE")
        self.call("prop-attach",{"excerpt":"PART-ALTSET","prop":"PROP-TROLL"})
        self.call("prop-attach",{"excerpt":"PART-MOULD","prop":"PROP-TNEW"})
        proposal=self.issue()
        alternates={row["excerpt"] for row in proposal["fragments"] if row["variant"]=="alternate"}
        self.assertIn("PART-ALTSET",alternates)

    def test_same_request_retry_does_not_double_reserve(self):
        self.setup_props()
        body={"station":"STATION-OPEN","code":"PACK-CUR"}
        first=self.call("pack-issue",body,key="issue-once")
        second=self.call("pack-issue",body,key="issue-once")
        self.assertEqual(first["pack"]["code"],second["pack"]["code"])
        self.assertEqual(len(self.stock()["PROP-TJIG"]["reserved_by"]),1)
        group={"requests":[{"station":"STATION-OPEN","pack":"PACK-CUR"}]}
        with self.assertRaisesRegex(BusinessError,"already holds an issued pack"):
            self.call("pack-group",group,key="group-retry")

    def test_stock_query_is_a_replay_safe_read(self):
        self.setup_props()
        first=self.call("prop-stock",{}, "viewer",key="read-stock")
        second=self.call("prop-stock",{}, "viewer",key="read-stock")
        self.assertEqual(first,second)
