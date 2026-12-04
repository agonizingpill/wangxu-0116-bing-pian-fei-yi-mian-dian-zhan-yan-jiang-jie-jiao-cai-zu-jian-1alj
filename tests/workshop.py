"""Create a reusable SQLite bench with dated, independent event witnesses."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from domain import seed
from runtime import dispatch,storage


class BenchCase(TestCase):
    def setUp(self):
        folder=self.enterContext(TemporaryDirectory(prefix="bench-"))
        self.db=Path(folder)/"bench.db"
        with storage.transaction(self.db) as conn:
            seed.seed(conn)

    def call(self,cmd,body=None,role="operator",key=None):
        return dispatch.invoke(cmd,body or {},role,self.db,key)

    def issue(self,code="PACK-CUR",station="STATION-OPEN"):
        return self.call("pack-issue",{"station":station,"code":code})

    def change_source(self,**fields):
        changes={"booklet":"BOOK-CORE","holder":"Golden grain association","epoch":1,"state":"withdrawn",
                 "licence_until":"2027-04-30","reason":"Rights desk update"}
        return self.call("source-permission",{**changes,**fields},"admin")

    def advance(self,state="live",revision=1,when="2026-12-12T09:00:00Z",**fields):
        draft={"station":"STATION-OPEN","state":state,"revision":revision,"when":when,"witness":"WIT-CHANGE"}
        return self.call("station-advance",{**draft,**fields})

    def sight(self,suffix="ONE",**fields):
        draft={"id":"SEEN-"+suffix,"pack":"PACK-CUR","excerpt":"PART-JIG","board":"BOARD-MAIN",
               "seen":"2026-12-12T09:04:00Z","received":"2026-12-12T09:05:00Z"}
        return self.call("exposure",{**draft,**fields})

    def mark(self,suffix="ONE",**fields):
        draft={"id":"USE-"+suffix,"sighting":"SEEN-"+suffix,"mark":"selected","witness":"WIT-FLOOR",
               "selected":"2026-12-12T09:06:00Z","received":"2026-12-12T09:07:00Z"}
        return self.call("decision",{**draft,**fields})

    def freeze(self,code="SAMPLE-DAY",cutoff="2026-12-10T00:00:00Z",craft="CRAFT-PLEAT"):
        return self.call("sample-freeze",{"code":code,"craft":craft,"cutoff":cutoff},"admin")
