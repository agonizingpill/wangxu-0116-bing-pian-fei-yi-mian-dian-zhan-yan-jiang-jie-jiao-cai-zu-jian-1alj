"""Shared demonstration props and stock-aware teaching pack allocation.

Several demonstration stations may share the same physical props. A fragment
registers the props it needs; one station never holds more than one unit of the
same prop. Stations whose booked intervals overlap cannot together reserve more
units than the prop's stock, whether packs are issued one at a time or together
as a group. A group is atomic: every station must receive a complete bundle and
the chosen allocation maximises the total recommendation score.
"""
from itertools import product

from domain import manuals, parse, program, variants
from runtime.errors import BusinessError

MAX_GROUP = 8
MAX_PHASE_OPTIONS = 12
MAX_BUNDLES = 60
SEARCH_BUDGET = 200_000


def prop(conn, key):
    return parse.lookup(conn.execute("SELECT * FROM props WHERE code=?", (key,)), "demonstration prop")


def register(conn, body, _role):
    key = parse.code(body["code"], "prop")
    caption = parse.text(body["caption"], "prop caption", 65)
    quantity = parse.integer(body["quantity"], "prop stock", 1, 9999)
    conn.execute("INSERT INTO props VALUES(?,?,?,1)", (key, caption, quantity))
    return prop(conn, key)


def attach(conn, body, _role):
    excerpt = parse.lookup(
        conn.execute("SELECT code FROM excerpts WHERE code=?", (parse.code(body["excerpt"], "excerpt"),)),
        "teaching excerpt",
    )
    item = prop(conn, parse.code(body["prop"], "prop"))
    conn.execute("INSERT INTO fragment_props VALUES(?,?)", (excerpt["code"], item["code"]))
    return {"excerpt": excerpt["code"], "prop": item["code"]}


def required_props(conn, excerpt):
    return [row["prop"] for row in conn.execute(
        "SELECT prop FROM fragment_props WHERE excerpt=? ORDER BY prop", (excerpt,))]


def stock(conn, body, _role):
    items = conn.execute("SELECT * FROM props ORDER BY code").fetchall()
    out = []
    for item in items:
        reservations = conn.execute(
            "SELECT DISTINCT r.station,r.pack,s.start_at,s.wrap_at FROM pack_reservations r "
            "JOIN stations s ON s.station=r.station JOIN packs p ON p.code=r.pack "
            "WHERE r.prop=? AND p.state!='superseded' AND s.state!='cancelled' "
            "ORDER BY s.start_at,r.station", (item["code"],)).fetchall()
        out.append({"prop": item, "quantity": item["quantity"],
                    "reserved_by": [dict(row) for row in reservations]})
    return {"props": out}


def overlaps(left, right):
    return left["start_at"] < right["wrap_at"] and right["start_at"] < left["wrap_at"]


def baseline_occupancy(conn, stations):
    """Reservations held by active packs outside the stations being (re)issued."""
    skip = tuple(station["station"] for station in stations)
    query = (
        "SELECT r.prop,s.start_at,s.wrap_at FROM pack_reservations r "
        "JOIN stations s ON s.station=r.station JOIN packs p ON p.code=r.pack "
        "WHERE p.state!='superseded' AND s.state!='cancelled'")
    if skip:
        placeholders = ",".join("?" for _ in skip)
        rows = conn.execute(query + f" AND s.station NOT IN ({placeholders})", skip).fetchall()
    else:
        rows = conn.execute(query).fetchall()
    return [dict(row) for row in rows]


def phase_options(conn, station):
    rows, default, probabilities = variants.ranked_fragments(conn, station)
    groups = {kind: [] for kind in manuals.PARTS}
    for row in rows:
        score = probabilities.get(row["code"], default)
        groups[row["kind"]].append((row, score, frozenset(required_props(conn, row["code"]))))
    options = []
    for kind in manuals.PARTS:
        distinct = {}
        for row, score, props in sorted(groups[kind], key=lambda triple: (-triple[1], triple[0]["code"])):
            distinct.setdefault((row["minutes"], props), (row, score, props))
        picks = list(distinct.values())
        if len(picks) > MAX_PHASE_OPTIONS:
            raise BusinessError("Too many eligible excerpts to allocate deterministically; narrow the catalogue", 400)
        options.append(picks)
    return options


def bundles(conn, station):
    """Every complete, time-feasible primary bundle for one station."""
    options = phase_options(conn, station)
    if any(not picks for picks in options):
        raise BusinessError("No complete teaching pack fits the station time and current permissions")
    found = []
    for pick in product(*options):
        minutes = sum(row["minutes"] for row, _, _ in pick)
        if minutes > station["mins"]:
            continue
        rows = [row for row, _, _ in pick]
        score = sum(item[1] for item in pick)
        props = frozenset(prop for _, _, item_props in pick for prop in item_props)
        found.append({"rows": rows, "minutes": minutes, "score": score, "props": props,
                      "key": tuple(row["code"] for row in rows)})
    if not found:
        raise BusinessError("No complete teaching pack fits the station time and current permissions")
    found.sort(key=lambda bundle: (-bundle["score"], bundle["minutes"], bundle["key"]))
    if len(found) > MAX_BUNDLES:
        raise BusinessError("Too many feasible teaching bundles; narrow the station time budget", 400)
    return found


def quantities(conn):
    return {row["code"]: row["quantity"] for row in conn.execute("SELECT code,quantity FROM props")}


def fit(baseline, chosen, station, bundle_props, stock_levels):
    """True when reserving these props keeps every overlapping demand in stock."""
    for item in bundle_props:
        cap = stock_levels.get(item, 0)
        demand = 1
        for held in baseline:
            if held["prop"] == item and overlaps(station, held):
                demand += 1
        for other_station, bundle in chosen:
            if item in bundle["props"] and overlaps(station, other_station):
                demand += 1
        if demand > cap:
            return False
    return True


def allocate(conn, stations):
    """Branch-and-bound assignment maximising total score under shared stock."""
    plans = [(station, bundles(conn, station)) for station in stations]
    plans.sort(key=lambda plan: (len(plan[1]), plan[0]["start_at"], plan[0]["station"]))
    upper = {station["station"]: options[0]["score"] for station, options in plans}
    stock_levels = quantities(conn)
    baseline = baseline_occupancy(conn, stations)
    best = None
    explored = 0

    def search(index, chosen, total):
        nonlocal best, explored
        if best is not None:
            ceiling = total + sum(upper[plans[i][0]["station"]] for i in range(index, len(plans)))
            if ceiling + 1e-12 < best["score"]:
                return
        if index == len(plans):
            minutes = sum(bundle["minutes"] for _, bundle in chosen)
            codes = tuple(code for _, bundle in chosen for code in bundle["key"])
            if best is None or total > best["score"] or (
                total == best["score"] and (minutes, codes) < (best["minutes"], best["codes"])
            ):
                best = {"score": total, "minutes": minutes, "codes": codes,
                        "assignment": [(station, bundle) for station, bundle in chosen]}
            return
        station, options = plans[index]
        for bundle in options:
            explored += 1
            if explored > SEARCH_BUDGET:
                raise BusinessError("Pack allocation search budget exceeded; issue fewer stations at once", 400)
            if not fit(baseline, chosen, station, bundle["props"], stock_levels):
                continue
            search(index + 1, chosen + [(station, bundle)], total + bundle["score"])

    search(0, [], 0.0)
    if best is None:
        raise BusinessError("Shared prop stock cannot equip every requested station; none of the packs were issued")
    return sorted(best["assignment"], key=lambda item: item[0]["station"])


def alternates(conn, station, primary):
    """Replacements per phase, preferring props already held by this station's primaries."""
    rows, default, probabilities = variants.ranked_fragments(conn, station)
    groups = {kind: [] for kind in manuals.PARTS}
    for row in rows:
        groups[row["kind"]].append((row, probabilities.get(row["code"], default),
                                    frozenset(required_props(conn, row["code"]))))
    held = frozenset(prop for row in primary for prop in required_props(conn, row["code"]))
    used = sum(row["minutes"] for row in primary)
    ordered = [(row, probabilities.get(row["code"], default), "primary") for row in primary]
    for row in primary:
        options = [(candidate, score, props) for candidate, score, props in groups[row["kind"]]
                   if candidate["code"] != row["code"]
                   and used - row["minutes"] + candidate["minutes"] <= station["mins"]]
        if not options:
            continue
        candidate, score, _ = min(
            options,
            key=lambda item: (0 if item[2] and item[2] <= held else 1,
                              -item[1], item[0]["minutes"], item[0]["code"]),
        )
        ordered.append((candidate, score, "alternate"))
    return used, ordered


def release_station(conn, station_key):
    conn.execute("DELETE FROM pack_reservations WHERE station=?", (station_key,))


def persist(conn, station, pack_code, bundle, badge):
    old = conn.execute(
        "SELECT code FROM packs WHERE station=? AND state='issued'", (station["station"],)).fetchone()
    if old is not None:
        conn.execute("UPDATE packs SET state='superseded' WHERE code=?", (old["code"],))
        release_station(conn, station["station"])
    _, candidates = alternates(conn, station, bundle["rows"])
    conn.execute("INSERT INTO packs VALUES(?,?,?,?,?,?,'issued')",
                 (pack_code, station["station"], station["revision"], badge["revision"],
                  bundle["minutes"], len(candidates)))
    conn.executemany("INSERT INTO candidates VALUES(?,?,?,?,?,?)",
                     [(pack_code, index, row["code"], row["epoch"], score, status)
                      for index, (row, score, status) in enumerate(candidates, 1)])
    conn.executemany("INSERT INTO pack_reservations VALUES(?,?,?)",
                     [(pack_code, station["station"], item) for item in sorted(bundle["props"])])


def booked_station(conn, key):
    station = program.station(conn, parse.code(key, "demonstration station"))
    if station["state"] != "booked":
        raise BusinessError("Only a booked demonstration may issue a new evidence pack")
    return station


def issue_one(conn, body, role):
    station = booked_station(conn, body["station"])
    pack_code = parse.code(body["code"], "evidence pack")
    if conn.execute("SELECT 1 FROM packs WHERE code=?", (pack_code,)).fetchone():
        raise BusinessError("Evidence pack code is already in use")
    badge = program.qualified(conn, station)
    _, bundle = allocate(conn, [station])[0]
    persist(conn, station, pack_code, bundle, badge)
    return variants.inspect(conn, {"pack": pack_code}, role)


def issue_group(conn, body, role):
    requests = body.get("requests")
    if not isinstance(requests, list) or not 1 <= len(requests) <= MAX_GROUP:
        raise BusinessError("Requests must list between one and eight station pack orders", 400)
    stations, pack_codes = [], []
    for item in requests:
        if not isinstance(item, dict):
            raise BusinessError("Each group request names a station and a pack code", 400)
        station = booked_station(conn, item["station"])
        pack_code = parse.code(item["pack"], "evidence pack")
        if station["station"] in stations or pack_code in pack_codes:
            raise BusinessError("Stations and pack codes must not repeat within a group request", 400)
        if conn.execute("SELECT 1 FROM packs WHERE station=? AND state='issued'",
                        (station["station"],)).fetchone():
            raise BusinessError("Station already holds an issued pack; reissue it one station at a time")
        if conn.execute("SELECT 1 FROM packs WHERE code=?", (pack_code,)).fetchone():
            raise BusinessError("Evidence pack code is already in use")
        stations.append(station)
        pack_codes.append(pack_code)
    badges = {station["station"]: program.qualified(conn, station) for station in stations}
    assignment = allocate(conn, stations)
    packs, total = [], 0.0
    for station, bundle in assignment:
        index = stations.index(station)
        persist(conn, station, pack_codes[index], bundle, badges[station["station"]])
        total += bundle["score"]
        packs.append(variants.inspect(conn, {"pack": pack_codes[index]}, role))
    return {"stations": len(packs), "total_score": total, "packs": packs}
