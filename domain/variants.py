"""Resolve balanced teaching evidence packs under budget and source permissions."""
from itertools import product

from domain import manuals, parse, program, samples
from runtime.errors import BusinessError


def pack(conn,key):
    return parse.lookup(conn.execute("SELECT * FROM packs WHERE code=?",(key,)),"evidence pack")


def ranked_fragments(conn,station):
    score_default,scores=samples.scores(conn,station["craft"],station["start_at"])
    return conn.execute(
        "SELECT e.*,b.epoch,COALESCE(b.licence_until,'') licence_until FROM excerpts e "
        "JOIN booklets b ON b.code=e.booklet WHERE b.craft=? AND b.state='open' "
        "AND b.licence_until>=? AND e.min_level<=? ORDER BY e.code",
        (station["craft"],station["start_at"][:10],station["audience_level"]),
    ).fetchall(),score_default,scores


def choose(station, rows, default, probabilities):
    groups={kind:[] for kind in manuals.PARTS}
    for row in rows:
        score=probabilities.get(row["code"],default)
        groups[row["kind"]].append((row,score))
    # Keep the shortest best-scoring excerpt at each minute length. This preserves the optimum feasible bundle.
    options=[]
    for kind in manuals.PARTS:
        explicit={}
        for row,score in sorted(groups[kind],key=lambda item:(-item[1],item[0]["code"])):
            explicit.setdefault(row["minutes"],(row,score))
        options.append(list(explicit.values()))
    fits=(pick for pick in product(*options) if sum(r["minutes"] for r,_ in pick)<=station["mins"])
    try:
        best=min(fits,key=lambda pick:(-sum(f for _,f in pick),sum(r["minutes"] for r,_ in pick),
                                       tuple(r["code"] for r,_ in pick)))
    except ValueError as error:
        raise BusinessError("No complete teaching pack fits the station time and current permissions") from error
    used=sum(row["minutes"] for row,_ in best)
    ordered=[(row,score,"primary") for row,score in best]
    for row,_ in best:
        alternate=[(r,p) for r,p in groups[row["kind"]]
                   if r["code"]!=row["code"] and used-row["minutes"]+r["minutes"]<=station["mins"]]
        if alternate:
            change,score=min(alternate,key=lambda item:(-item[1],item[0]["minutes"],item[0]["code"]))
            ordered.append((change,score,"alternate"))
    return used,ordered


def issue(conn,body,_role):
    key=parse.code(body["code"],"evidence pack")
    event=program.station(conn,body["station"])
    if event["state"]!="booked":
        raise BusinessError("Only a booked demonstration may issue a new evidence pack")
    badge=program.qualified(conn,event)
    duration,fragments=choose(event,*ranked_fragments(conn,event))
    conn.execute("UPDATE packs SET state='superseded' WHERE station=? AND state='issued'", (event["station"],))
    conn.execute("INSERT INTO packs VALUES(?,?,?,?,?,?,'issued')",
                 (key,event["station"],event["revision"],badge["revision"],duration,len(fragments)))
    conn.executemany("INSERT INTO candidates VALUES(?,?,?,?,?,?)",
                     [(key,index,row["code"],row["epoch"],score,status)
                      for index,(row,score,status) in enumerate(fragments,1)])
    return inspect(conn,{"pack":key},"operator")


def usable(conn,record,excerpt):
    if record["state"]=="superseded":
        raise BusinessError("Evidence pack has been superseded")
    station=program.station(conn,record["station"])
    badge=program.qualified(conn,station)
    if station["state"]=="cancelled" or station["revision"] not in (
        record["station_revision"],record["station_revision"]+1,record["station_revision"]+2,
    ):
        raise BusinessError("Station is no longer eligible for the issued evidence")
    if badge["revision"]!=record["badge_revision"]:
        raise BusinessError("Presenter qualification was revised; issue fresh evidence")
    candidate=conn.execute("SELECT * FROM candidates WHERE pack=? AND excerpt=?",(record["code"],excerpt)).fetchone()
    if candidate is None:
        raise BusinessError("Excerpt was not issued in this pack")
    item=manuals.fragment(conn,excerpt)
    if item["epoch"]!=candidate["epoch"] or not manuals.current_for(
        item,station["craft"],station["start_at"][:10],station["audience_level"],
    ):
        raise BusinessError("Source permission or epoch revoked this excerpt")
    return station,item


def inspect(conn,body,_role):
    record=pack(conn,body["pack"])
    out=[]
    loaded=conn.execute("SELECT * FROM candidates WHERE pack=? ORDER BY position",(record["code"],)).fetchall()
    for item in loaded:
        try:
            _,fragment=usable(conn,record,item["excerpt"])
        except BusinessError as error:
            out.append({"excerpt":item["excerpt"],"position":item["position"],"blocked":str(error)})
        else:
            out.append({"excerpt":item["excerpt"],"caption":fragment["caption"],"source":fragment["booklet"],
                        "page":fragment["source_page"],"phase":fragment["kind"],"minutes":fragment["minutes"],
                        "position":item["position"],"variant":item["status"],"posterior":item["probability"]})
    return {"pack":record,"fragments":out}


def collect(conn,body,_role):
    record=pack(conn,body["pack"])
    if record["state"]!="issued" or program.station(conn,record["station"])["state"]!="finished":
        raise BusinessError("Collection requires a completed floor demonstration")
    selected=conn.execute(
        "SELECT s.excerpt FROM sightings s JOIN uses u ON u.sighting=s.id "
        "WHERE s.pack=? AND u.mark='selected' ORDER BY s.first_seen,s.excerpt", (record["code"],),
    ).fetchall()
    excerpts=[usable(conn,record,row["excerpt"])[1] for row in selected]
    expected=sorted(manuals.PARTS)
    if sorted(row["kind"] for row in excerpts)!=expected:
        raise BusinessError("Completed evidence requires one witnessed selection per phase")
    event=program.station(conn,record["station"])
    if sum(row["minutes"] for row in excerpts)>event["mins"]:
        raise BusinessError("Witnessed alternates exceed the teaching time")
    conn.execute("UPDATE packs SET state='collected' WHERE code=?",(record["code"],))
    return {"pack":pack(conn,record["code"]),"selected":[
        {"excerpt":row["code"],"caption":row["caption"],"phase":row["kind"],
         "booklet":row["booklet"],"page":row["source_page"]} for row in excerpts
    ]}
