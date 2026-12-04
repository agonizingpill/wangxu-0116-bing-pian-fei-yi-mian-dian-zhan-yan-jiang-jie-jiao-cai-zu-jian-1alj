from runtime.errors import BusinessError
from tests.workshop import BenchCase


class SampleTests(BenchCase):
    def test_historical_samples_require_finished_witness_visible_before_cutoff(self):
        early=self.freeze("SAMPLE-EARLY","2026-12-09T09:22:00Z")
        later=self.freeze("SAMPLE-LATER","2026-12-09T09:22:01Z")
        self.assertEqual(early["frame"]["row_count"],0)
        self.assertEqual(later["frame"]["row_count"],4)
        self.assertEqual((later["positive"],later["negative"]),(3,1))

    def test_cutoff_uses_receipt_instead_of_event_time(self):
        self.issue()
        self.advance()
        self.sight()
        self.advance("finished",2,"2026-12-12T09:20:00Z")
        self.mark(selected="2026-12-12T09:18:00Z",received="2026-12-12T09:33:00Z")
        before=self.freeze("SAMPLE-BEFORE","2026-12-12T09:32:59Z")
        fits=self.freeze("SAMPLE-FITS","2026-12-12T09:33:01Z")
        self.assertEqual(before["frame"]["row_count"],4)
        self.assertEqual(fits["frame"]["row_count"],5)
        self.assertEqual(fits["positive"],4)

    def test_unwitnessed_exposure_is_not_a_negative_label(self):
        self.issue()
        self.advance()
        self.sight()
        self.advance("finished",2,"2026-12-12T09:20:00Z")
        after=self.freeze(cutoff="2026-12-13T00:00:00Z")
        self.assertEqual(after["frame"]["row_count"],4)
        self.assertEqual(after["negative"],1)

    def test_craft_bucket_does_not_transfer_observations(self):
        unrelated=self.freeze("SAMPLE-OTHER",craft="CRAFT-WEAVE")
        related=self.freeze("SAMPLE-LOCAL")
        self.assertEqual(unrelated["groups"],[])
        self.assertEqual(len(related["groups"]),4)
        self.assertNotEqual(unrelated["frame"]["digest"],related["frame"]["digest"])

    def test_once_frozen_sample_stays_immutable_after_late_witness(self):
        self.issue()
        self.advance()
        self.sight()
        self.advance("finished",2,"2026-12-12T09:20:00Z")
        first=self.freeze("SAMPLE-REAL","2026-12-13T00:00:00Z")
        self.mark()
        readback=self.call("sample-summary",{"frame":"SAMPLE-REAL"})
        self.assertEqual(readback,first)
        newer=self.freeze("SAMPLE-LATER","2026-12-13T00:00:00Z")
        self.assertNotEqual(newer["frame"]["digest"],readback["frame"]["digest"])
        difference=self.call("sample-compare",{"old":"SAMPLE-REAL","new":"SAMPLE-LATER"})
        self.assertEqual(difference["newly_observed"],[{"excerpt":"PART-JIG","label":1,"sighting":"SEEN-ONE"}])

    def test_export_pages_are_stable_with_numeric_labels(self):
        version=self.freeze()
        ref={"frame":version["frame"]["code"],"limit":2}
        first=self.call("sample-page",ref)
        self.assertEqual(first["after"],"SEEN-B")
        self.assertEqual([event["label"] for event in first["rows"]],[0,1])
        last=self.call("sample-page",dict(ref,after=first["after"]))
        self.assertIsNone(last["after"])
        self.assertEqual([event["sighting"] for event in last["rows"]],["SEEN-C","SEEN-D"])

    def test_cross_craft_or_reverse_cutoff_diff_fails(self):
        self.freeze("SAMPLE-ALPHA","2026-12-09T09:00:00Z")
        self.freeze("SAMPLE-BETA","2026-12-10T00:00:00Z")
        self.freeze("SAMPLE-OTHER",craft="CRAFT-WEAVE")
        for comparison in ({"old":"SAMPLE-BETA","new":"SAMPLE-ALPHA"},{"old":"SAMPLE-ALPHA","new":"SAMPLE-OTHER"}):
            with self.subTest(comparison=comparison),self.assertRaisesRegex(BusinessError,"one craft"):
                self.call("sample-compare",comparison)

    def test_holdout_excludes_labels_received_after_the_boundary(self):
        self.issue()
        self.advance()
        self.sight()
        self.mark(received="2026-12-12T09:10:00Z")
        self.sight("LIVE-B",excerpt="PART-TABLE",seen="2026-12-12T09:12:00Z",received="2026-12-12T09:12:50Z")
        self.mark("LIVE-B",selected="2026-12-12T09:13:00Z",received="2026-12-12T09:14:00Z")
        self.advance("finished",2,"2026-12-12T09:20:00Z")
        saved=self.freeze("SAMPLE-ALL","2026-12-12T09:25:00Z")
        self.assertEqual(saved["frame"]["row_count"],6)
        report=self.call("sample-holdout",{"frame":"SAMPLE-ALL","split":"2026-12-12T09:09:00Z"})
        self.assertEqual((report["training_rows"],report["crossing_rows"],report["test_rows"]),(4,1,1))
        self.assertEqual(report["scored"][0]["excerpt"],"PART-TABLE")
        self.assertGreater(report["brier"],0)
        with self.assertRaisesRegex(BusinessError,"must precede"):
            self.call("sample-holdout",{"frame":"SAMPLE-ALL","split":"2026-12-12T09:25:00Z"})
