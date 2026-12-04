from domain import seed
from runtime.errors import BusinessError
from tests.workshop import BenchCase


class VariantTests(BenchCase):
    def test_qualified_posteriors_choose_one_fragment_per_phase(self):
        result=self.issue()
        relevant=[r for r in result["fragments"] if r["variant"]=="primary"]
        self.assertEqual([r["phase"] for r in relevant],["setup","motion","cleanup"])
        self.assertEqual([r["excerpt"] for r in relevant],["PART-TABLE","PART-JIG","PART-RESET"])
        self.assertEqual(result["pack"]["min_total"],11)
        self.assertLess(result["fragments"][-1]["posterior"],relevant[1]["posterior"])

    def test_replacement_pack_removes_obsolete_paper_before_floor(self):
        self.issue()
        fresh=self.issue(code="PACK-RENEW")
        self.assertEqual(fresh["pack"]["state"],"issued")
        stale=self.call("pack-inspect",{"pack":"PACK-CUR"})
        self.assertEqual(stale["pack"]["state"],"superseded")
        self.assertTrue(all("superseded" in row["blocked"] for row in stale["fragments"]))
        self.advance()
        with self.assertRaisesRegex(BusinessError,"superseded"):
            self.sight()

    def test_fit_takes_narrow_budget_instead_of_higher_historical_rate(self):
        shorter={**seed.read("stations")["stations"][1],"credential":"BADGE-NEW","station":"STATION-SMALL","mins":10}
        self.call("station-book",shorter)
        pack=self.issue(code="PACK-SMALL",station="STATION-SMALL")
        self.assertEqual(pack["pack"]["min_total"],10)
        self.assertIn("PART-PLEAT",[r["excerpt"] for r in pack["fragments"]])
        self.assertNotIn("PART-JIG",[r["excerpt"] for r in pack["fragments"]])

    def test_pack_needs_new_badge_revision_even_after_reinstatement(self):
        self.issue()
        for revision,status in enumerate(("suspended","current"),1):
            self.call("presenter-status",{"credential":"BADGE-DEMO","revision":revision,"status":status},"admin")
        existing=self.call("pack-inspect",{"pack":"PACK-CUR"},"viewer")
        self.assertTrue(all("qualification was revised" in row["blocked"] for row in existing["fragments"]))
        new=self.issue("PACK-NEW")
        self.assertEqual(new["pack"]["badge_revision"],3)

    def test_student_level_filters_advanced_fragment(self):
        result=self.issue()
        self.assertNotIn("PART-ADVANCED",[r["excerpt"] for r in result["fragments"]])
        for row in result["fragments"]:
            self.assertTrue(row["source"].startswith("BOOK-"))
            self.assertGreater(row["page"],0)

    def test_collect_does_not_treat_unwitnessed_fragment_as_selected(self):
        self.issue()
        self.advance()
        self.sight()
        self.advance("finished",2,"2026-12-12T09:20:00Z")
        with self.assertRaisesRegex(BusinessError,"one witnessed"):
            self.call("pack-collect",{"pack":"PACK-CUR"})
        state=self.call("pack-inspect",{"pack":"PACK-CUR"})
        self.assertEqual(state["pack"]["state"],"issued")

    def test_successful_collection_keeps_each_source_page(self):
        self.issue()
        self.advance()
        for suffix,item in (("MOV","PART-JIG"),("SET","PART-TABLE"),("END","PART-RESET")):
            self.sight(suffix,excerpt=item)
            self.mark(suffix)
        self.advance("finished",2,"2026-12-12T09:20:00Z")
        confirmed=self.call("pack-collect",{"pack":"PACK-CUR"})
        self.assertEqual(confirmed["pack"]["state"],"collected")
        self.assertEqual({x["phase"]:x["page"] for x in confirmed["selected"]},{"motion":4,"setup":2,"cleanup":9})
        with self.assertRaisesRegex(BusinessError,"completed floor demonstration"):
            self.call("pack-collect",{"pack":"PACK-CUR"})

    def test_joint_alternates_cannot_exceed_teaching_budget(self):
        edits=(
            {"code":"PART-ALTSET","kind":"setup","minutes":4,"page":22,
             "caption":"Extended bench setup"},
            {"code":"PART-ALTEND","kind":"cleanup","minutes":3,"page":23,
             "caption":"Extended reset check"},
        )
        for change in edits:
            self.call("source-catalogue",dict(change,booklet="BOOK-ALT",level=1))
        proposal=self.issue()
        self.assertEqual(proposal["pack"]["min_total"],11)
        alternate={r["excerpt"] for r in proposal["fragments"] if r["variant"]=="alternate"}
        self.assertTrue({"PART-ALTSET","PART-ALTEND"} <= alternate)
        self.advance()
        for suffix,part in (("LONG-SET","PART-ALTSET"),("LONG-MOV","PART-JIG"),("LONG-END","PART-ALTEND")):
            self.sight(suffix,excerpt=part)
            self.mark(suffix)
        self.advance("finished",2,"2026-12-12T09:20:00Z")
        with self.assertRaisesRegex(BusinessError,"exceed the teaching time"):
            self.call("pack-collect",{"pack":"PACK-CUR"})
        previous=self.call("pack-inspect",{"pack":"PACK-CUR"},"viewer")
        self.assertEqual(previous["pack"]["state"],"issued")
