"""Expose point-in-time outcome samples and craft-level shrinkage for ranking."""
from hashlib import sha256
import json

from domain import parse
from runtime.errors import BusinessError


def observations(conn,craft,cutoff):
    parse.stamp(cutoff)
    return conn.execute(
        """SELECT s.id,s.excerpt,p.station,s.first_seen,u.received AS sealed,
                   CASE WHEN u.mark='selected' THEN 1 ELSE 0 END AS label
           FROM sightings s JOIN uses u ON u.sighting=s.id
           JOIN packs p ON p.code=s.pack JOIN stations t ON t.station=p.station
           WHERE t.craft=? AND t.state='finished' AND t.wrap_at<?
             AND s.first_seen<? AND s.received<? AND u.selected<? AND u.received<?
             AND EXISTS(SELECT 1 FROM station_witness w
                         WHERE w.station=t.station AND w.state='finished' AND w.recorded<?)
           ORDER BY s.id""",
        (craft,cutoff,cutoff,cutoff,cutoff,cutoff,cutoff),
    ).fetchall()


def scores(conn,craft,cutoff):
    by_excerpt={}
    total=selected=0
    for event in observations(conn,craft,cutoff):
        positive,n=by_excerpt.get(event["excerpt"],(0,0))
        by_excerpt[event["excerpt"]]=(positive+event["label"],n+1)
        total+=1
        selected+=event["label"]
    baseline=(selected+1)/(total+2)
    probabilities={key:(good+4*baseline)/(count+4) for key,(good,count) in by_excerpt.items()}
    return baseline,probabilities


def frame(conn,key):
    return parse.lookup(conn.execute("SELECT * FROM frozen_sets WHERE code=?",(key,)),"frozen teaching samples")


def freeze(conn,body,_role):
    key=parse.code(body["code"],"sample set")
    craft=parse.code(body["craft"],"craft")
    cutoff=body["cutoff"]
    rows=observations(conn,craft,cutoff)
    encoded=json.dumps([tuple(item) for item in rows],ensure_ascii=False,separators=(",",":")).encode()
    digest=sha256(encoded).hexdigest()
    conn.execute("INSERT INTO frozen_sets VALUES(?,?,?,?,?)",(key,craft,cutoff,digest,len(rows)))
    conn.executemany("INSERT INTO evidence_rows VALUES(?,?,?,?,?,?,?)",
                     [(key,r["id"],r["excerpt"],r["station"],r["first_seen"],r["label"],r["sealed"]) for r in rows])
    return summary(conn,{"frame":key},"admin")


def summary(conn,body,_role):
    record=frame(conn,body["frame"])
    counts=conn.execute(
        "SELECT excerpt,count(*) AS received,sum(label) AS selected FROM evidence_rows "
        "WHERE frame=? GROUP BY excerpt ORDER BY excerpt", (record["code"],),
    ).fetchall()
    positive=sum(i["selected"] for i in counts)
    return {"frame":record,"groups":counts,"positive":positive,"negative":record["row_count"]-positive}


def page(conn,body,_role):
    record=frame(conn,body["frame"])
    after=body.get("after")
    if after is not None:
        after=parse.code(after,"after sighting")
    limit=parse.integer(body.get("limit",25),"sample page size",1,100)
    rows=conn.execute(
        "SELECT sighting,excerpt,station,shown,label,sealed FROM evidence_rows "
        "WHERE frame=? AND (? IS NULL OR sighting>?) ORDER BY sighting LIMIT ?",
        (record["code"],after,after,limit+1),
    ).fetchall()
    return {"frame":record["code"],"rows":rows[:limit],"after":rows[limit-1]["sighting"] if len(rows)>limit else None}


def compare(conn,body,_role):
    older,newer=frame(conn,body["old"]),frame(conn,body["new"])
    if older["craft"]!=newer["craft"] or older["cutoff"]>newer["cutoff"]:
        raise BusinessError("Sample comparison requires one craft and ascending cutoff")
    changes=conn.execute(
        "SELECT new.sighting,new.label,new.excerpt FROM evidence_rows new "
        "LEFT JOIN evidence_rows old ON old.frame=? AND old.sighting=new.sighting "
        "WHERE new.frame=? AND old.sighting IS NULL ORDER BY new.sighting",
        (older["code"],newer["code"]),
    ).fetchall()
    return {"prior":older["code"],"current":newer["code"],"newly_observed":changes,
            "delta_count":len(changes)}


def historical_holdout(conn,body,_role):
    record=frame(conn,body["frame"])
    split=body["split"]
    parse.stamp(split)
    if split>=record["cutoff"]:
        raise BusinessError("Holdout boundary must precede the frozen cutoff",400)
    rows=conn.execute(
        "SELECT excerpt,label,shown,sealed FROM evidence_rows WHERE frame=? ORDER BY shown,sighting",
        (record["code"],),
    ).fetchall()
    learning=[row for row in rows if row["shown"]<split and row["sealed"]<split]
    evaluation=[row for row in rows if row["shown"]>=split]
    prior=(sum(row["label"] for row in learning)+1)/(len(learning)+2)
    tally={}
    for row in learning:
        count,hit=tally.get(row["excerpt"],(0,0))
        tally[row["excerpt"]]=(count+1,hit+row["label"])
    predictions=[]
    for row in evaluation:
        count,hit=tally.get(row["excerpt"],(0,0))
        rate=(hit+4*prior)/(count+4)
        predictions.append({"excerpt":row["excerpt"],"prediction":round(rate,7),
                            "label":row["label"],"shown":row["shown"]})
    errors=[(row["prediction"]-row["label"])**2 for row in predictions]
    brier=round(sum(errors)/len(errors),7) if errors else None
    return {"frame":record["code"],"prior":prior,"split":split,"brier":brier,
            "training_rows":len(learning),"test_rows":len(evaluation),
            "crossing_rows":len(rows)-len(learning)-len(evaluation),"scored":predictions}
