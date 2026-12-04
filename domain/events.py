"""Accept witnessed exposures and decisions with separate occurrence and receipt clocks."""
from domain import parse, program, variants
from runtime.errors import BusinessError

EXPOSURE_DEADLINE = 300
SIGNATURE_DEADLINE = 900


def sighting(conn,key):
    return parse.lookup(conn.execute("SELECT * FROM sightings WHERE id=?",(key,)),"floor exposure")


def validate_receipt(occurred,received,limit):
    span=(parse.stamp(received)-parse.stamp(occurred)).total_seconds()
    if not 0 <= span <= limit:
        raise BusinessError("Receipt is outside its nonnegative delay window")


def within(station,stamp):
    return station["start_at"] <= stamp < station["wrap_at"]


def expose(conn,body,role):
    code=parse.code(body["id"],"exposure identifier")
    record=variants.pack(conn,body["pack"])
    station,item=variants.usable(conn,record,body["excerpt"])
    if record["state"]!="issued" or station["state"] not in ("live","finished"):
        raise BusinessError("Exposure requires a physically opened demonstration")
    occurs,arrived=body["seen"],body["received"]
    validate_receipt(occurs,arrived,EXPOSURE_DEADLINE)
    if not within(station,occurs):
        raise BusinessError("Exposure occurred outside the witnessed station window")
    witness=parse.code(body["board"],"floor board")
    conn.execute("INSERT INTO sightings VALUES(?,?,?,?,?,?,?)",
                 (code,record["code"],item["code"],witness,occurs,arrived,role))
    return sighting(conn,code)


def decide(conn,body,_role):
    code=parse.code(body["id"],"selection record")
    view=sighting(conn,body["sighting"])
    record=variants.pack(conn,view["pack"])
    event,excerpt=variants.usable(conn,record,view["excerpt"])
    if record["state"]!="issued" or event["state"] not in ("live","finished"):
        raise BusinessError("Selection received after pack closure")
    decision,arrived=body["selected"],body["received"]
    validate_receipt(decision,arrived,SIGNATURE_DEADLINE)
    if not within(event,decision) or decision<view["first_seen"] or arrived<view["received"]:
        raise BusinessError("Selection cannot precede exposure or fall outside the live interval")
    witness=parse.code(body["witness"],"independent floor witness")
    if witness==view["board"]:
        raise BusinessError("Exposure board cannot witness its own teaching selection")
    label=body["mark"]
    if label not in ("selected","passed"):
        raise BusinessError("Expected selected or passed outcome",400)
    if label=="selected" and conn.execute(
        "SELECT 1 FROM uses u JOIN sightings s ON s.id=u.sighting JOIN excerpts e ON e.code=s.excerpt "
        "WHERE s.pack=? AND e.kind=? AND u.mark='selected'", (record["code"],excerpt["kind"]),
    ).fetchone():
        raise BusinessError("A second teaching selection would repeat this phase")
    conn.execute("INSERT INTO uses VALUES(?,?,?,?,?,?)",(code,view["id"],decision,arrived,witness,label))
    return outcome(conn,{"sighting":view["id"]},_role)


def outcome(conn,body,_role):
    row=sighting(conn,body["sighting"])
    record=conn.execute("SELECT * FROM uses WHERE sighting=?",(row["id"],)).fetchone()
    return {"exposure":row,"use":record,"state":record["mark"] if record else "awaiting witness"}


def timeline(conn,body,_role):
    template=variants.pack(conn,body["pack"])
    rows=conn.execute(
        "SELECT c.position,c.excerpt,e.kind,s.first_seen,s.received AS exposure_received,"
        "u.mark,u.witness,u.received AS closure_received FROM candidates c JOIN excerpts e ON e.code=c.excerpt "
        "LEFT JOIN sightings s ON s.pack=c.pack AND s.excerpt=c.excerpt LEFT JOIN uses u ON u.sighting=s.id "
        "WHERE c.pack=? ORDER BY c.position", (template["code"],),
    ).fetchall()
    waiting=sum(row["first_seen"] is not None and row["mark"] is None for row in rows)
    return {"pack":template["code"],"awaiting_witness":waiting,"rows":rows}


def receipts(conn,body,_role):
    event=program.station(conn,body["station"])
    count=parse.integer(body.get("limit",20),"receipt limit",1,100)
    return {"station":event["station"],"latest_receipts":conn.execute(
        "SELECT s.id,s.excerpt,s.board,u.witness,s.received AS seen_received,u.received AS decided_received "
        "FROM sightings s JOIN packs p ON p.code=s.pack LEFT JOIN uses u ON u.sighting=s.id "
        "WHERE p.station=? ORDER BY COALESCE(u.received,s.received) DESC,s.id LIMIT ?",
        (event["station"],count),
    ).fetchall()}


def audit_station(conn,body,_role):
    event=program.station(conn,body["station"])
    cutoff=body["through"]
    parse.stamp(cutoff)
    rows=conn.execute(
        "SELECT s.id,s.first_seen,s.received,e.kind,u.mark,u.selected,u.received AS use_received "
        "FROM sightings s JOIN packs p ON p.code=s.pack JOIN excerpts e ON e.code=s.excerpt "
        "LEFT JOIN uses u ON s.id=u.sighting "
        "WHERE p.station=? AND s.received<=? ORDER BY s.first_seen,s.id",(event["station"],cutoff),
    ).fetchall()
    counts={}
    waiting=[]
    last_delay=None
    for row in rows:
        bucket=counts.setdefault(row["kind"],{"seen":0,"selected":0,"passed":0,"unwitnessed":0})
        bucket["seen"]+=1
        if row["use_received"] is None or row["use_received"]>cutoff:
            waiting.append(row["id"])
            bucket["unwitnessed"]+=1
        else:
            bucket[row["mark"]]+=1
            delay=int((parse.stamp(row["use_received"])-parse.stamp(row["selected"])).total_seconds())
            last_delay=delay if last_delay is None else max(last_delay,delay)
    return {"station":event["station"],"through":cutoff,"phases":counts,"waiting":waiting,
            "maximum_witness_delay_seconds":last_delay}
