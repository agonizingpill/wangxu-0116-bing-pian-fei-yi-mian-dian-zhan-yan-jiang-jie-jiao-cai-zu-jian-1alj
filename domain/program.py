"""Tie each demonstration station to a craft badge and witnessed live interval."""
from domain import parse
from runtime.errors import BusinessError

TRANSITIONS = {("booked","live"),("booked","cancelled"),("live","finished"),("live","cancelled")}


def presenter(conn,credential):
    return parse.lookup(conn.execute("SELECT * FROM presenters WHERE credential=?",(credential,)),"presenter")


def station(conn,key):
    return parse.lookup(conn.execute("SELECT * FROM stations WHERE station=?",(key,)),"demonstration station")


def credential(conn,body,_role):
    badge=parse.code(body["credential"],"craft credential")
    craft=parse.code(body["craft"],"workshop craft")
    level=parse.integer(body["max_level"],"qualified audience level",1,3)
    expiry=parse.day(body["valid_until"])
    conn.execute("INSERT INTO presenters VALUES(?,?,?,?,'current',1)",(badge,craft,level,expiry))
    return presenter(conn,badge)


def suspend(conn,body,_role):
    badge=presenter(conn,body["credential"])
    rev=parse.integer(body["revision"],"presenter revision",1,10**6)
    if rev!=badge["revision"]:
        raise BusinessError("Presenter credential revision changed")
    wanted=body["status"]
    if wanted not in ("current","suspended") or wanted==badge["status"]:
        raise BusinessError("Invalid credential state change")
    conn.execute("UPDATE presenters SET status=?,revision=revision+1 WHERE credential=?", (wanted,badge["credential"]))
    return presenter(conn,badge["credential"])


def qualified(conn,event):
    badge=presenter(conn,event["credential"])
    if badge["status"]!="current" or badge["craft"]!=event["craft"]:
        raise BusinessError("Presenter lacks an active credential for this craft",403)
    if badge["valid_until"]<event["start_at"][:10] or badge["max_level"]<event["audience_level"]:
        raise BusinessError("Presenter qualification misses this audience level or date",403)
    return badge


def book(conn,body,_role):
    code=parse.code(body["station"],"demonstration station")
    start,end=parse.stamp(body["starts"]),parse.stamp(body["ends"])
    length=int((end-start).total_seconds()//60)
    duration=parse.integer(body["mins"],"instruction capacity",3,120)
    if not duration <= length <= 180 or start.date()!=end.date():
        raise BusinessError("Station minutes must fit a single booked interval")
    row={"credential":parse.code(body["credential"],"presenter credential"),
         "craft":parse.code(body["craft"],"workshop craft"),
         "audience_level":parse.integer(body["audience_level"],"audience level",1,3),
         "start_at":body["starts"]}
    qualified(conn,row)
    clash=conn.execute(
        "SELECT 1 FROM stations WHERE credential=? AND start_at<? AND wrap_at>? AND state!='cancelled'",
        (row["credential"],body["ends"],body["starts"]),
    ).fetchone()
    if clash:
        raise BusinessError("Presenter is already booked within this interval")
    conn.execute("INSERT INTO stations VALUES(?,?,?,?,?,?,?,'booked',1)",
                 (code,row["credential"],row["craft"],row["audience_level"],duration,body["starts"],body["ends"]))
    return station(conn,code)


def advance(conn,body,_role):
    old=station(conn,body["station"])
    revision=parse.integer(body["revision"],"station revision",1,10**6)
    if old["revision"]!=revision:
        raise BusinessError("Station revision changed")
    target=body["state"]
    if (old["state"],target) not in TRANSITIONS:
        raise BusinessError("Invalid demonstration state change")
    if target=="live":
        qualified(conn,old)
    stamp=body["when"]
    parse.stamp(stamp)
    if target=="live" and stamp!=old["start_at"]:
        raise BusinessError("Live witness must match the station opening")
    if target=="finished" and stamp<old["wrap_at"]:
        raise BusinessError("Station is still within the booked demonstration interval")
    witness=parse.code(body["witness"],"floor witness")
    conn.execute("UPDATE stations SET state=?,revision=revision+1 WHERE station=?",(target,old["station"]))
    conn.execute("INSERT INTO station_witness VALUES(?,?,?,?)",(old["station"],target,witness,stamp))
    if target=="cancelled":
        from domain import props
        props.release_station(conn,old["station"])
    return station(conn,old["station"])


def status(conn,body,_role):
    row=station(conn,body["station"])
    return {"station":row,"presenter_revision":presenter(conn,row["credential"])["revision"],
            "witnesses":conn.execute(
                "SELECT state,initials,recorded FROM station_witness WHERE station=? ORDER BY recorded",
                (row["station"],),
            ).fetchall()}


def free_intervals(conn,body,_role):
    badge=presenter(conn,body["credential"])
    starts,ends=body["starts"],body["ends"]
    lower,upper=parse.stamp(starts),parse.stamp(ends)
    if lower>=upper or lower.date()!=upper.date():
        raise BusinessError("Availability must be one ordered workshop day",400)
    nominal=parse.integer(body.get("minimum_minutes",3),"minimum available minutes",3,120)
    if badge["status"]!="current" or badge["valid_until"]<starts[:10]:
        return {"credential":badge["credential"],"free":[],"reason":"credential inactive on this day"}
    occupied=conn.execute(
        "SELECT start_at,wrap_at FROM stations WHERE credential=? AND start_at<? AND wrap_at>? "
        "AND state!='cancelled' ORDER BY start_at", (badge["credential"],ends,starts),
    ).fetchall()
    free=[]
    cursor=starts
    for job in occupied:
        stop=job["start_at"]
        if (parse.stamp(stop)-parse.stamp(cursor)).total_seconds()>=nominal*60:
            free.append({"starts":cursor,"ends":stop})
        cursor=max(cursor,job["wrap_at"])
    if (upper-parse.stamp(cursor)).total_seconds()>=nominal*60:
        free.append({"starts":cursor,"ends":ends})
    return {"credential":badge["credential"],"free":free,"min_minutes":nominal}
