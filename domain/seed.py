"""Load a completed synthetic rehearsal, plus an upcoming demonstration station."""
import json
from pathlib import Path

from domain import events, manuals, program, props, samples, variants
from runtime.errors import BusinessError

HERE=Path(__file__).resolve().parents[1]/"fixtures"


def read(name):
    return json.loads((HERE/(name+".json")).read_text(encoding="utf-8"))


def field_test(conn):
    variants.issue(conn,{"station":"STATION-PAST","code":"PACK-PAST"},"operator")
    program.advance(conn,{"station":"STATION-PAST","revision":1,"state":"live",
                          "when":"2026-12-09T09:00:00Z","witness":"FLOOR-PAST"},"operator")
    for suffix,component,choice in (("A","PART-PLEAT","passed"),("B","PART-JIG","selected"),
                                    ("C","PART-TABLE","selected"),("D","PART-RESET","selected")):
        seen={"id":"SEEN-"+suffix,"pack":"PACK-PAST","excerpt":component,"board":"BOARD-PAST",
              "seen":"2026-12-09T09:04:00Z","received":"2026-12-09T09:05:00Z"}
        events.expose(conn,seen,"operator")
        use={"id":"USE-"+suffix,"sighting":seen["id"],"selected":"2026-12-09T09:06:00Z",
             "received":"2026-12-09T09:08:00Z","witness":"WIT-PAST","mark":choice}
        events.decide(conn,use,"operator")
    program.advance(conn,{"station":"STATION-PAST","revision":2,"state":"finished",
                          "when":"2026-12-09T09:22:00Z","witness":"WRAP-PAST"},"operator")


def seed(conn):
    books,parts,events_db=read("booklets"),read("fragments"),read("stations")
    for row in books:
        if not conn.execute("SELECT 1 FROM booklets WHERE code=?",(row["code"],)).fetchone():
            manuals.deposit(conn,row,"admin")
    for row in parts:
        if not conn.execute("SELECT 1 FROM excerpts WHERE code=?",(row["code"],)).fetchone():
            manuals.catalogue(conn,row,"operator")
    for row in events_db["presenters"]:
        if not conn.execute("SELECT 1 FROM presenters WHERE credential=?",(row["credential"],)).fetchone():
            program.credential(conn,row,"admin")
    for row in events_db["stations"]:
        if not conn.execute("SELECT 1 FROM stations WHERE station=?",(row["station"],)).fetchone():
            program.book(conn,row,"operator")
    props_db=read("props")
    for row in props_db["props"]:
        if not conn.execute("SELECT 1 FROM props WHERE code=?",(row["code"],)).fetchone():
            props.register(conn,row,"admin")
    for row in props_db["attachments"]:
        if not conn.execute("SELECT 1 FROM fragment_props WHERE excerpt=? AND prop=?",
                            (row["excerpt"],row["prop"])).fetchone():
            props.attach(conn,row,"operator")
    if not conn.execute("SELECT 1 FROM packs WHERE code='PACK-PAST'").fetchone():
        field_test(conn)
    return {"sources":len(books),"components":len(parts),"stations":len(events_db["stations"]),
            "props":len(props_db["props"])}


def demo(conn):
    label=variants.issue(conn,{"station":"STATION-OPEN","code":"PACK-DEMO"},"operator")
    snapshot=samples.freeze(conn,{"code":"FRAME-DEMO","craft":"CRAFT-PLEAT",
                                  "cutoff":"2026-12-12T09:00:00Z"},"admin")
    program.advance(conn,{"station":"STATION-OPEN","revision":1,"state":"live",
                          "when":"2026-12-12T09:00:00Z","witness":"FLOOR-DEMO"},"operator")
    exposure={"id":"SEEN-DEMO","pack":"PACK-DEMO","excerpt":"PART-TABLE","board":"BOARD-ONE",
              "seen":"2026-12-12T09:02:00Z","received":"2026-12-12T09:03:00Z"}
    try:
        events.expose(conn,dict(exposure,received="2026-12-12T09:20:00Z"),"operator")
    except BusinessError as error:
        rejection=error.payload()
    else:
        raise RuntimeError("Late exposure was unexpectedly accepted")
    events.expose(conn,exposure,"operator")
    return {"pack":label,"frame":snapshot,"late":rejection,
            "timeline":events.timeline(conn,{"pack":"PACK-DEMO"},"operator")}
