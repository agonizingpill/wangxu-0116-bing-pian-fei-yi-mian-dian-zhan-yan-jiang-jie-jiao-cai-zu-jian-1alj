"""Maintain reproducible teaching fragments with signed source permissions."""
from dataclasses import dataclass

from domain import parse
from runtime.errors import BusinessError

PARTS = ("setup","motion","cleanup")


@dataclass(frozen=True)
class Fragment:
    code: str
    source: str
    kind: str
    caption: str
    minutes: int
    level: int
    page: int

    @classmethod
    def from_body(cls, body):
        kind=body["kind"]
        if kind not in PARTS:
            raise BusinessError("Invalid excerpt teaching phase",400)
        return cls(parse.code(body["code"],"excerpt"),parse.code(body["booklet"],"booklet"),
                   kind,parse.text(body["caption"],"component caption"),
                   parse.integer(body["minutes"],"duration",1,99),
                   parse.integer(body["level"],"minimum audience level",1,3),
                   parse.integer(body["page"],"booklet page",1,1000))


def booklet(conn,key):
    return parse.lookup(conn.execute("SELECT * FROM booklets WHERE code=?",(key,)),"source booklet")


def fragment(conn,key):
    return parse.lookup(conn.execute(
        "SELECT e.*,b.craft,b.state,b.epoch,b.licence_until,b.holder "
        "FROM excerpts e JOIN booklets b ON e.booklet=b.code WHERE e.code=?", (key,),
    ),"teaching excerpt")


def log(conn,key,reason):
    active=booklet(conn,key)
    conn.execute("INSERT INTO source_history(booklet,epoch,change,reason) VALUES(?,?,?,?)",
                 (key,active["epoch"],active["state"],reason))


def deposit(conn,body,_role):
    key=parse.code(body["code"],"source booklet")
    craft=parse.code(body["craft"],"craft identifier")
    holder=parse.text(body["holder"],"source rightsholder",65)
    expires=parse.day(body["licence_until"])
    conn.execute("INSERT INTO booklets VALUES(?,?,?,?,'open',1)",(key,craft,holder,expires))
    log(conn,key,"Initial use consent")
    return booklet(conn,key)


def catalogue(conn,body,_role):
    item=Fragment.from_body(body)
    source=booklet(conn,item.source)
    if source["state"]!="open":
        raise BusinessError("Withdrawn booklet cannot supply excerpts")
    conn.execute("INSERT INTO excerpts VALUES(?,?,?,?,?,?,?)",
                 (item.code,item.source,item.kind,item.caption,item.minutes,item.level,item.page))
    return fragment(conn,item.code)


def authorise(conn,body,_role):
    old=booklet(conn,body["booklet"])
    epoch=parse.integer(body["epoch"],"source permission version",1,10**6)
    if old["epoch"]!=epoch:
        raise BusinessError("Source permission changed")
    state=body["state"]
    if state not in ("open","withdrawn"):
        raise BusinessError("Invalid source permission state",400)
    until=parse.day(body["licence_until"])
    if state==old["state"] and until==old["licence_until"]:
        raise BusinessError("Source permission did not change")
    reason=parse.text(body["reason"],"permission change reason")
    proof=parse.text(body["holder"],"source rightsholder",65)
    if proof.casefold()!=old["holder"].casefold():
        raise BusinessError("Source rightsholder disagrees with the original booklet")
    conn.execute("UPDATE booklets SET state=?,licence_until=?,epoch=epoch+1 WHERE code=?",(state,until,old["code"]))
    log(conn,old["code"],reason)
    return booklet(conn,old["code"])


def current_for(row,craft,day,level):
    return (row["craft"]==craft and row["state"]=="open"
            and row["licence_until"]>=day and row["min_level"]<=level)


def list_sources(conn,body,_role):
    source=booklet(conn,body["booklet"])
    return {"source":source,"excerpts":conn.execute(
        "SELECT code,kind,caption,source_page FROM excerpts WHERE booklet=? ORDER BY source_page,kind",
        (source["code"],),
    ).fetchall(),"original_permissions":conn.execute(
        "SELECT epoch,change,reason FROM source_history WHERE booklet=? ORDER BY id",
        (source["code"],),
    ).fetchall()}


def phase_coverage(conn,body,_role):
    craft=parse.code(body["craft"],"craft")
    day=parse.day(body["day"])
    level=parse.integer(body["level"],"audience level",1,3)
    rows=conn.execute(
        "SELECT e.*,b.craft,b.epoch,b.state,b.licence_until FROM excerpts e "
        "JOIN booklets b ON e.booklet=b.code WHERE b.craft=? ORDER BY e.source_page,e.code",
        (craft,),
    ).fetchall()
    phases={name:{"eligible":[],"blocked":[]} for name in PARTS}
    for row in rows:
        info={"excerpt":row["code"],"source":row["booklet"],"page":row["source_page"],"epoch":row["epoch"]}
        if current_for(row,craft,day,level):
            phases[row["kind"]]["eligible"].append(info)
        else:
            reason="licence unavailable" if row["state"]!="open" or row["licence_until"]<day else "audience level too low"
            phases[row["kind"]]["blocked"].append({**info,"reason":reason})
    return {"craft":craft,"day":day,"level":level,"phase_coverage":phases,
            "uncovered":[name for name,value in phases.items() if not value["eligible"]]}
