from domain import seed
from runtime import storage
from runtime.errors import BusinessError
from tests.workshop import BenchCase


class ManualsTests(BenchCase):
    def excerpt(self,**fields):
        ready={**seed.read("fragments")[0],"code":"PART-LIST","page":15}
        return self.call("source-catalogue",{**ready,**fields})

    def test_retained_rightsholder_must_approve_change(self):
        with self.assertRaisesRegex(BusinessError,"rightsholder disagrees"):
            self.change_source(holder="Volunteer floor staff")
        source=self.call("source-ledger",{"booklet":"BOOK-CORE"})
        self.assertEqual(source["source"]["epoch"],1)
        self.assertEqual(source["original_permissions"][0]["reason"],"Initial use consent")

    def test_withdrawal_stops_excerpts_from_entering_catalogue(self):
        self.change_source()
        with self.assertRaisesRegex(BusinessError,"Withdrawn booklet"):
            self.excerpt()
        ledger=self.call("source-ledger",{"booklet":"BOOK-CORE"})
        self.assertEqual(len(ledger["excerpts"]),3)
        self.assertEqual(ledger["original_permissions"][-1]["change"],"withdrawn")

    def test_existingpack_renders_no_revoked_caption_or_page(self):
        issued=self.issue()
        previous=self.call("pack-inspect",{"pack":"PACK-CUR"},"viewer",key="show-pack")
        prior=next(row for row in previous["fragments"] if row["excerpt"]=="PART-TABLE")
        self.assertEqual(prior["page"],2)
        self.change_source()
        current=self.call("pack-inspect",{"pack":"PACK-CUR"},"viewer",key="show-pack")
        blocked=next(row for row in current["fragments"] if row["excerpt"]=="PART-TABLE")
        self.assertNotIn("caption",blocked)
        self.assertNotIn("page",blocked)
        self.assertIn("epoch revoked",blocked["blocked"])
        self.assertEqual(current["pack"]["code"],issued["pack"]["code"])

    def test_current_rights_update_requires_exact_epoch(self):
        self.change_source()
        with self.assertRaisesRegex(BusinessError,"permission changed"):
            self.change_source(state="open",reason="Stale email")
        authorised=self.change_source(state="open",epoch=2,reason="Licence returned by holder")
        self.assertEqual(authorised["epoch"],3)
        self.assertEqual(self.excerpt()["booklet"],"BOOK-CORE")

    def test_inforce_licence_is_required_on_station_day(self):
        result=self.issue()
        self.assertNotIn("PART-OLD",[row["excerpt"] for row in result["fragments"]])
        self.change_source(state="open",licence_until="2026-12-11")
        with self.assertRaisesRegex(BusinessError,"No complete teaching pack"):
            self.issue(code="PACK-EXPIRED")

    def test_excerpt_phase_and_page_constraints(self):
        with self.assertRaisesRegex(BusinessError,"Invalid excerpt teaching phase"):
            self.excerpt(kind="introduction")
        with self.assertRaisesRegex(BusinessError,"Invalid booklet page"):
            self.excerpt(page=0)
        good=self.excerpt()
        self.assertEqual((good["kind"],good["source_page"]),("setup",15))

    def test_seed_keeps_withdrawal_and_records_one_entry(self):
        self.change_source()
        with storage.transaction(self.db) as conn:
            self.assertEqual(seed.seed(conn)["sources"],3)
        ledger=self.call("source-ledger",{"booklet":"BOOK-CORE"})
        self.assertEqual(ledger["source"]["state"],"withdrawn")
        self.assertEqual([x["epoch"] for x in ledger["original_permissions"]],[1,2])

    def test_coverage_distinguishes_licence_and_audience_regressions(self):
        req={"craft":"CRAFT-PLEAT","day":"2026-12-12","level":1}
        ready=self.call("source-coverage",req,key="coverage")
        self.assertEqual(ready["uncovered"],[])
        self.assertEqual(ready["phase_coverage"]["setup"]["blocked"][0]["reason"],"audience level too low")
        self.assertEqual(ready["phase_coverage"]["cleanup"]["blocked"][0]["reason"],"licence unavailable")
        self.change_source()
        stale=self.call("source-coverage",req,key="coverage")
        self.assertCountEqual(stale["uncovered"],["setup","cleanup"])
        self.assertEqual([r["excerpt"] for r in stale["phase_coverage"]["motion"]["eligible"]],["PART-JIG"])
