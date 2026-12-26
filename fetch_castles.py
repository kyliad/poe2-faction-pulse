import datetime
import json
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
DATA_FILE = ROOT_DIR / "castles_data.json"
HISTORY_FILE = ROOT_DIR / "castles_history.json"
USER_AGENT = "PoE2-Faction-War-Pulse/4.0 (github-pages-castle-tracker)"

LEAGUES = [
    {"id": "Conquerors of Wraeclast", "label": "Softcore Trade"},
    {"id": "HC Conquerors of Wraeclast", "label": "Hardcore Trade"},
    {"id": "SSF Conquerors of Wraeclast", "label": "SSF Softcore"},
    {"id": "HC SSF Conquerors of Wraeclast", "label": "HC SSF"},
]

FACTIONS = ("Ezomyte", "Maraketh", "Karui")
MAX_DATA_HISTORY_POINTS = 168     # 7 days in castles_data.json
MAX_FULL_HISTORY_POINTS = 2500    # ~104 days in castles_history.json
MAX_EVENTS_PER_LEAGUE = 3000

# Community-calibrated 100% Full Power anchors by faction castle count (N)
POWER_ANCHORS = [
    (10, 8_285_714),
    (20, 4_000_000),
    (30, 1_000_000),
    (40, 700_000),
    (50, 400_000),
    (60, 300_000),
]
SIEGE_REQ_RATIO = 2.0 / 3.0


def http_get_json(url: str, timeout: int = 15) -> tuple[int, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return resp.getcode(), json.loads(raw)
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception:
        return 0, None


def pick(obj: dict, *keys: str, default: Any = None) -> Any:
    """Case-insensitive / alias-tolerant field lookup."""
    if not isinstance(obj, dict):
        return default
    lower_map = {k.lower(): v for k, v in obj.items()}
    for key in keys:
        if key in obj and obj[key] is not None:
            return obj[key]
        lk = key.lower()
        if lk in lower_map and lower_map[lk] is not None:
            return lower_map[lk]
    return default


def normalize_faction(val: Any) -> str:
    if isinstance(val, dict):
        val = pick(val, "name", "id", "faction", default="")
    s = str(val or "").strip().lower()
    if "ezom" in s:
        return "Ezomyte"
    if "mara" in s:
        return "Maraketh"
    if "karu" in s:
        return "Karui"
    if "destroy" in s or "ruin" in s or "nuke" in s:
        return "Destroyed"
    return "Unclaimed"


def normalize_owner(raw_castle: dict) -> str:
    val = pick(
        raw_castle,
        "account",
        "account_name",
        "accountName",
        "owner",
        "owner_account",
        "ownerAccount",
        "holder",
        default="",
    )
    if isinstance(val, dict):
        name = pick(val, "name", "accountName", "account_name", "id", default="")
        disc = pick(val, "discriminator", "tag", default="")
        if name and disc and "#" not in str(name):
            return f"{name}#{disc}"
        return str(name or "Unclaimed").strip()
    s = str(val or "").strip()
    return s if s else "Unclaimed"


def normalize_timestamp(val: Any) -> str:
    if val is None or val == "":
        return ""
    if isinstance(val, (int, float)):
        ts = val / 1000.0 if val > 10_000_000_000 else val
        try:
            return datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            return ""
    s = str(val).strip()
    if s.isdigit():
        return normalize_timestamp(int(s))
    return s


def parse_iso_utc(val: str) -> datetime.datetime | None:
    if not val:
        return None
    try:
        return datetime.datetime.fromisoformat(val.replace("Z", "+00:00"))
    except Exception:
        return None


def normalize_flags(raw_castle: dict) -> tuple[bool, bool, bool, list[str]]:
    blood_moon = False
    under_attack = False
    destroyed = False
    extra_flags: list[str] = []

    raw_flags = pick(raw_castle, "flags", "status_flags", "statusFlags", "state", default=None)
    if isinstance(raw_flags, list):
        for f in raw_flags:
            fs = str(f).strip()
            fl = fs.lower().replace("_", " ").replace("-", " ")
            if "destroy" in fl or "ruin" in fl or "nuked" in fl:
                destroyed = True
            elif "blood" in fl and "moon" in fl:
                blood_moon = True
            elif "attack" in fl or "siege" in fl:
                under_attack = True
            elif fs:
                extra_flags.append(fs)
    elif isinstance(raw_flags, dict):
        for k, v in raw_flags.items():
            if not v:
                continue
            ks = str(k).strip()
            kl = ks.lower().replace("_", " ").replace("-", " ")
            if "destroy" in kl or "ruin" in kl or "nuked" in kl:
                destroyed = True
            elif "blood" in kl and "moon" in kl:
                blood_moon = True
            elif "attack" in kl or "siege" in kl:
                under_attack = True
            elif ks:
                extra_flags.append(ks)
    elif isinstance(raw_flags, str) and raw_flags.strip():
        fl = raw_flags.lower()
        if "destroy" in fl or "ruin" in fl or "nuked" in fl:
            destroyed = True
        if "blood" in fl:
            blood_moon = True
        if "attack" in fl or "siege" in fl:
            under_attack = True

    if bool(pick(raw_castle, "destroyed", "is_destroyed", "isDestroyed", default=False)):
        destroyed = True
    if bool(pick(raw_castle, "blood_moon", "bloodMoon", "is_blood_moon", "isBloodMoon", default=False)):
        blood_moon = True
    if bool(pick(raw_castle, "under_attack", "underAttack", "is_under_attack", "isUnderAttack", "currently_under_attack", default=False)):
        under_attack = True

    return blood_moon, under_attack, destroyed, sorted(set(extra_flags))


def extract_raw_castle_list(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in ("castles", "data", "entries", "nodes", "strongholds"):
            if isinstance(payload.get(key), list):
                return [x for x in payload[key] if isinstance(x, dict)]
        dict_vals = []
        for k, v in payload.items():
            if isinstance(v, dict):
                item = dict(v)
                item.setdefault("_key_index", k)
                dict_vals.append(item)
        if dict_vals:
            return dict_vals
    return []


def estimate_full_power(castle_count: int) -> float:
    n = max(1, int(castle_count))
    if n <= POWER_ANCHORS[0][0]:
        n0, p0 = POWER_ANCHORS[0]
        n1, p1 = POWER_ANCHORS[1]
        slope = (p1 - p0) / (n1 - n0)
        return max(p0, p0 + slope * (n - n0))
    for i in range(len(POWER_ANCHORS) - 1):
        n0, p0 = POWER_ANCHORS[i]
        n1, p1 = POWER_ANCHORS[i + 1]
        if n0 <= n <= n1:
            t = (n - n0) / (n1 - n0)
            return p0 + t * (p1 - p0)
    # Above 60 castles, continue gentle linear tail with a sensible floor
    n_prev, p_prev = POWER_ANCHORS[-2]
    n_last, p_last = POWER_ANCHORS[-1]
    slope = (p_last - p_prev) / (n_last - n_prev)
    return max(100_000.0, p_last + slope * (n - n_last))


def normalize_castles(payload: Any) -> tuple[list[dict], list[str]]:
    raw_list = extract_raw_castle_list(payload)
    detected_fields = sorted(list(raw_list[0].keys())) if raw_list else []

    parsed: list[dict] = []
    raw_strengths: list[float] = []

    for pos, item in enumerate(raw_list):
        idx_raw = pick(item, "index", "castle_index", "castleIndex", "id", "_key_index", default=pos)
        try:
            idx = int(idx_raw)
        except Exception:
            idx = pos

        faction = normalize_faction(
            pick(item, "faction", "owner_faction", "ownerFaction", "current_faction", "currentFaction", default="")
        )
        castle_type = pick(item, "castle_type", "castleType", "type", "tier", "kind", default="Standard")
        if isinstance(castle_type, dict):
            castle_type = pick(castle_type, "name", "id", default="Standard")
        castle_type = str(castle_type or "Standard").strip()

        bx_raw = pick(item, "block_x", "blockX", "x", default=None)
        by_raw = pick(item, "block_y", "blockY", "y", default=None)
        block_x = None
        block_y = None
        try:
            if bx_raw is not None and by_raw is not None:
                block_x = float(bx_raw)
                block_y = float(by_raw)
                if block_x.is_integer():
                    block_x = int(block_x)
                if block_y.is_integer():
                    block_y = int(block_y)
        except Exception:
            block_x, block_y = None, None

        block = pick(item, "block", "castle_block", "castleBlock", "atlas_block", "atlasBlock", "region", default="")
        if isinstance(block, dict):
            block = json.dumps(block, separators=(",", ":"))
        else:
            block = str(block) if block is not None else ""
        if not block and block_x is not None and block_y is not None:
            block = f"{block_x}, {block_y}"

        strength_raw = pick(
            item,
            "relative_strength",
            "relativeStrength",
            "strength",
            "power_percent",
            "powerPercent",
            "power",
            default=0.0,
        )
        try:
            strength_val = float(strength_raw)
        except Exception:
            strength_val = 0.0
        raw_strengths.append(strength_val)

        cmd_raw = pick(
            item,
            "commanders",
            "stationed_commanders",
            "stationedCommanders",
            "commander_count",
            "commanderCount",
            default=0,
        )
        if isinstance(cmd_raw, list):
            commanders = len(cmd_raw)
        else:
            try:
                commanders = int(cmd_raw)
            except Exception:
                commanders = 0

        adj_raw = pick(
            item,
            "adjacent_castle_indices",
            "adjacentCastleIndices",
            "adjacent",
            "adjacent_castles",
            "adjacentCastles",
            "neighbours",
            "neighbors",
            "connections",
            default=[],
        )
        adjacent: list[int] = []
        if isinstance(adj_raw, list):
            for a in adj_raw:
                try:
                    adjacent.append(int(a["index"] if isinstance(a, dict) else a))
                except Exception:
                    pass

        captured_at = normalize_timestamp(
            pick(item, "captured_at", "capturedAt", "captured", "capture_time", "captureTime", "timestamp", default="")
        )
        weapon_ready_at = normalize_timestamp(
            pick(item, "weapon_ready_at", "weaponReadyAt", default="")
        )
        owner = normalize_owner(item)
        blood_moon, under_attack, destroyed, extra_flags = normalize_flags(item)

        if faction == "Destroyed":
            destroyed = True

        record = {
            "index": idx,
            "name": str(pick(item, "name", "castle_name", "castleName", default=f"Castle #{idx}")),
            "faction": "Destroyed" if destroyed else faction,
            "castle_type": castle_type,
            "block": block,
            "owner": "Destroyed" if destroyed else owner,
            "captured_at": captured_at,
            "strength_raw": 0.0 if destroyed else strength_val,
            "commanders": 0 if destroyed else commanders,
            "adjacent": [] if destroyed else sorted(set(adjacent)),
            "blood_moon": False if destroyed else blood_moon,
            "under_attack": False if destroyed else under_attack,
            "destroyed": destroyed,
            "extra_flags": extra_flags,
        }
        if block_x is not None and block_y is not None:
            record["block_x"] = block_x
            record["block_y"] = block_y
        if weapon_ready_at:
            record["weapon_ready_at"] = weapon_ready_at

        parsed.append(record)

    # Normalize relative strength to 0-100 scale whether GGG sends 0..1 or 0..100
    active_strengths = [c["strength_raw"] for c in parsed if not c["destroyed"]]
    max_s = max(active_strengths) if active_strengths else 0.0
    is_ratio = 0.0 < max_s <= 1.0
    for c in parsed:
        val = c.pop("strength_raw")
        if c["destroyed"]:
            c["strength_pct"] = 0.0
        else:
            c["strength_pct"] = round(val * 100.0, 1) if is_ratio else round(val, 1)

    # Bidirectionally sever all connections to and from any destroyed castle
    destroyed_ids = {c["index"] for c in parsed if c["destroyed"]}
    for c in parsed:
        if c["index"] in destroyed_ids:
            c["adjacent"] = []
        else:
            c["adjacent"] = [nid for nid in c["adjacent"] if nid not in destroyed_ids and nid != c["index"]]

    # Count active castles per faction for enemy power estimation
    faction_counts = Counter(c["faction"] for c in parsed if not c["destroyed"] and c["faction"] in FACTIONS)

    # Enrich every castle with border / attrition / power math
    by_idx = {c["index"]: c for c in parsed}
    for c in parsed:
        if c["destroyed"]:
            c["hostile_neighbors"] = []
            c["allied_neighbors"] = []
            c["hostile_count"] = 0
            c["enemy_neighbor_commanders"] = 0
            c["net_extra_commanders"] = 0
            c["hourly_rate_pp"] = 0.0
            c["is_border"] = False
            c["status"] = "Destroyed"
            c["est_enemy_power"] = 0
            c["est_required_power"] = 0
            continue

        hostile_neighbors = []
        allied_neighbors = []
        enemy_neighbor_cmds = 0

        for nid in c["adjacent"]:
            nb = by_idx.get(nid)
            if not nb or nb["destroyed"]:
                continue
            if nb["faction"] == c["faction"]:
                allied_neighbors.append(nid)
            elif nb["faction"] in FACTIONS:
                hostile_neighbors.append(nid)
                enemy_neighbor_cmds += nb["commanders"]

        is_border = len(hostile_neighbors) > 0
        net_extra_cmds = max(0, c["commanders"] - enemy_neighbor_cmds) if is_border else 0
        hourly_rate = round(
            0.5 - (1.0 * len(hostile_neighbors)) + (0.05 * net_extra_cmds), 2
        )

        if c["blood_moon"]:
            status = "Blood Moon"
        elif c["under_attack"]:
            status = "Under Attack"
        elif not is_border:
            status = "Safe Interior"
        elif hourly_rate < 0:
            status = "Bleeding"
        elif hourly_rate > 0:
            status = "Fortifying"
        else:
            status = "Holding"

        f_count = faction_counts.get(c["faction"], 0)
        if f_count > 0:
            rel_s = max(0.0, min(1.0, c["strength_pct"] / 100.0))
            full_pwr = estimate_full_power(f_count)
            est_enemy = int(round(full_pwr * (0.10 + 0.90 * rel_s)))
            est_req = int(round(est_enemy * SIEGE_REQ_RATIO))
        else:
            est_enemy = 0
            est_req = 0

        c["hostile_neighbors"] = hostile_neighbors
        c["allied_neighbors"] = allied_neighbors
        c["hostile_count"] = len(hostile_neighbors)
        c["enemy_neighbor_commanders"] = enemy_neighbor_cmds
        c["net_extra_commanders"] = net_extra_cmds
        c["hourly_rate_pp"] = hourly_rate
        c["is_border"] = is_border
        c["status"] = status
        c["est_enemy_power"] = est_enemy
        c["est_required_power"] = est_req

    parsed.sort(key=lambda x: x["index"])
    return parsed, detected_fields


def summarize_league(castles: list[dict]) -> dict:
    active_castles = [c for c in castles if not c.get("destroyed")]
    destroyed_castles = [c for c in castles if c.get("destroyed")]

    total_castles = len(active_castles)
    total_commanders = sum(c["commanders"] for c in active_castles)

    faction_stats: dict[str, dict] = {}
    for f in FACTIONS:
        fc = [c for c in active_castles if c["faction"] == f]
        cmd_total = sum(c["commanders"] for c in fc)
        border_fc = [c for c in fc if c["is_border"]]
        interior_fc = [c for c in fc if not c["is_border"]]
        border_cmds = sum(c["commanders"] for c in border_fc)
        interior_cmds = sum(c["commanders"] for c in interior_fc)
        avg_str = round(sum(c["strength_pct"] for c in fc) / len(fc), 1) if fc else 0.0
        types_counter = Counter(c["castle_type"] for c in fc)

        faction_stats[f] = {
            "castles": len(fc),
            "castle_share_pct": round((len(fc) / total_castles) * 100.0, 1) if total_castles else 0.0,
            "iir_bonus_pct": len(fc),
            "commanders": cmd_total,
            "commander_share_pct": round((cmd_total / total_commanders) * 100.0, 1) if total_commanders else 0.0,
            "border_castles": len(border_fc),
            "interior_castles": len(interior_fc),
            "border_commanders": border_cmds,
            "interior_commanders": interior_cmds,
            "avg_strength_pct": avg_str,
            "blood_moons": sum(1 for c in fc if c["blood_moon"]),
            "under_attack": sum(1 for c in fc if c["under_attack"]),
            "bleeding_castles": sum(1 for c in fc if c["status"] == "Bleeding"),
            "castle_types": dict(sorted(types_counter.items())),
        }

    # Account / owner leaderboard (active castles only)
    account_agg: dict[str, dict] = {}
    for c in active_castles:
        owner = c["owner"]
        if not owner or owner in ("Unclaimed", "Destroyed"):
            continue
        rec = account_agg.setdefault(
            owner,
            {
                "account": owner,
                "faction": c["faction"],
                "castles_held": 0,
                "castle_indexes": [],
                "total_commanders": 0,
                "blood_moon_castles": 0,
                "under_attack_castles": 0,
                "latest_capture": "",
            },
        )
        rec["castles_held"] += 1
        rec["castle_indexes"].append(c["index"])
        rec["total_commanders"] += c["commanders"]
        if c["blood_moon"]:
            rec["blood_moon_castles"] += 1
        if c["under_attack"]:
            rec["under_attack_castles"] += 1
        if c["captured_at"] and c["captured_at"] > rec["latest_capture"]:
            rec["latest_capture"] = c["captured_at"]
            rec["faction"] = c["faction"]

    top_accounts = sorted(
        account_agg.values(),
        key=lambda a: (a["castles_held"], a["total_commanders"], a["account"].lower()),
        reverse=True,
    )

    top_garrisons = sorted(
        active_castles,
        key=lambda c: (c["commanders"], c["hostile_count"]),
        reverse=True,
    )[:20]

    flashpoints = sorted(
        [c for c in active_castles if c["blood_moon"] or c["under_attack"] or c["status"] == "Bleeding"],
        key=lambda c: (
            0 if c["blood_moon"] else (1 if c["under_attack"] else 2),
            c["hourly_rate_pp"],
            c["strength_pct"],
        ),
    )[:20]

    return {
        "total_castles": total_castles,
        "destroyed_castles": len(destroyed_castles),
        "destroyed_indices": [c["index"] for c in destroyed_castles],
        "total_commanders": total_commanders,
        "unique_owners": len(account_agg),
        "total_blood_moons": sum(1 for c in active_castles if c["blood_moon"]),
        "total_under_attack": sum(1 for c in active_castles if c["under_attack"]),
        "factions": faction_stats,
        "top_accounts": top_accounts[:40],
        "top_garrisons": [
            {
                "index": c["index"],
                "name": c["name"],
                "faction": c["faction"],
                "owner": c["owner"],
                "commanders": c["commanders"],
                "strength_pct": c["strength_pct"],
                "is_border": c["is_border"],
                "hostile_count": c["hostile_count"],
                "hourly_rate_pp": c["hourly_rate_pp"],
                "status": c["status"],
            }
            for c in top_garrisons
        ],
        "flashpoints": [
            {
                "index": c["index"],
                "name": c["name"],
                "faction": c["faction"],
                "owner": c["owner"],
                "castle_type": c["castle_type"],
                "strength_pct": c["strength_pct"],
                "commanders": c["commanders"],
                "hostile_count": c["hostile_count"],
                "hourly_rate_pp": c["hourly_rate_pp"],
                "blood_moon": c["blood_moon"],
                "under_attack": c["under_attack"],
                "status": c["status"],
            }
            for c in flashpoints
        ],
    }


def load_json_file(path: Path, default: dict) -> dict:
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return default


def diff_and_update_history(
    hist_league: dict,
    prev_castles: list[dict],
    curr_castles: list[dict],
    point: dict,
    now_iso: str,
    now_dt: datetime.datetime,
) -> dict:
    hist_league.setdefault("tracking_since_utc", now_iso)
    timeline = list(hist_league.get("timeline", []))
    events = list(hist_league.get("events", []))
    castle_stats = dict(hist_league.get("castle_stats", {}))
    active_flags = dict(hist_league.get("active_flags", {}))
    conquerors = dict(hist_league.get("conquerors", {}))

    if timeline and timeline[-1].get("ts", "")[:13] == now_iso[:13]:
        timeline[-1] = point
    else:
        timeline.append(point)
    timeline = timeline[-MAX_FULL_HISTORY_POINTS:]

    prev_map = {c["index"]: c for c in prev_castles}
    new_events: list[dict] = []

    for curr in curr_castles:
        idx = curr["index"]
        s_idx = str(idx)
        st = castle_stats.setdefault(
            s_idx,
            {"flips": 0, "betrayals": 0, "owner_changes": 0, "blood_moons": 0, "sieges": 0},
        )
        af = active_flags.setdefault(s_idx, {})
        prev = prev_map.get(idx)

        curr_destroyed = bool(curr.get("destroyed"))
        prev_destroyed = bool(prev.get("destroyed")) if prev else False

        if prev and not prev_destroyed and curr_destroyed:
            af.pop("blood_moon_since", None)
            af.pop("under_attack_since", None)
            new_events.append(
                {
                    "ts": now_iso,
                    "type": "castle_destroyed",
                    "castle_index": idx,
                    "from_faction": prev.get("faction", "Unclaimed"),
                    "to_faction": "Destroyed",
                    "from_owner": prev.get("owner", "Unclaimed"),
                    "to_owner": "Obliterated",
                }
            )
            continue

        if curr_destroyed:
            af.pop("blood_moon_since", None)
            af.pop("under_attack_since", None)
            continue

        if prev and not prev_destroyed:
            pf, cf = prev.get("faction", "Unclaimed"), curr.get("faction", "Unclaimed")
            po, co = prev.get("owner", "Unclaimed"), curr.get("owner", "Unclaimed")

            if pf != cf:
                if po == co and po not in ("", "Unclaimed"):
                    st["betrayals"] = st.get("betrayals", 0) + 1
                    ev_type = "betrayal"
                else:
                    st["flips"] = st.get("flips", 0) + 1
                    ev_type = "faction_flip"
                new_events.append(
                    {
                        "ts": now_iso,
                        "type": ev_type,
                        "castle_index": idx,
                        "from_faction": pf,
                        "to_faction": cf,
                        "from_owner": po,
                        "to_owner": co,
                    }
                )
                if co not in ("", "Unclaimed"):
                    conquerors[co] = conquerors.get(co, 0) + 1
            elif po != co and co not in ("", "Unclaimed"):
                st["owner_changes"] = st.get("owner_changes", 0) + 1
                new_events.append(
                    {
                        "ts": now_iso,
                        "type": "owner_change",
                        "castle_index": idx,
                        "from_faction": pf,
                        "to_faction": cf,
                        "from_owner": po,
                        "to_owner": co,
                    }
                )
                conquerors[co] = conquerors.get(co, 0) + 1

            # Blood Moon transitions
            p_bm, c_bm = bool(prev.get("blood_moon")), bool(curr.get("blood_moon"))
            if not p_bm and c_bm:
                st["blood_moons"] = st.get("blood_moons", 0) + 1
                af["blood_moon_since"] = now_iso
                new_events.append(
                    {
                        "ts": now_iso,
                        "type": "blood_moon_start",
                        "castle_index": idx,
                        "from_faction": pf,
                        "to_faction": cf,
                        "from_owner": po,
                        "to_owner": co,
                    }
                )
            elif p_bm and not c_bm:
                started = parse_iso_utc(af.pop("blood_moon_since", ""))
                dur = max(1, int(round((now_dt - started).total_seconds() / 60))) if started else None
                new_events.append(
                    {
                        "ts": now_iso,
                        "type": "blood_moon_end",
                        "castle_index": idx,
                        "from_faction": pf,
                        "to_faction": cf,
                        "from_owner": po,
                        "to_owner": co,
                        "duration_mins": dur,
                    }
                )

            # Under Attack transitions
            p_ua, c_ua = bool(prev.get("under_attack")), bool(curr.get("under_attack"))
            if not p_ua and c_ua:
                st["sieges"] = st.get("sieges", 0) + 1
                af["under_attack_since"] = now_iso
                new_events.append(
                    {
                        "ts": now_iso,
                        "type": "attack_start",
                        "castle_index": idx,
                        "from_faction": pf,
                        "to_faction": cf,
                        "from_owner": po,
                        "to_owner": co,
                    }
                )
            elif p_ua and not c_ua:
                started = parse_iso_utc(af.pop("under_attack_since", ""))
                dur = max(1, int(round((now_dt - started).total_seconds() / 60))) if started else None
                new_events.append(
                    {
                        "ts": now_iso,
                        "type": "attack_end",
                        "castle_index": idx,
                        "from_faction": pf,
                        "to_faction": cf,
                        "from_owner": po,
                        "to_owner": co,
                        "duration_mins": dur,
                    }
                )
        else:
            # First observation: seed active_flags timers if already lit
            if curr.get("blood_moon") and "blood_moon_since" not in af:
                af["blood_moon_since"] = now_iso
            if curr.get("under_attack") and "under_attack_since" not in af:
                af["under_attack_since"] = now_iso

        if not af:
            active_flags.pop(s_idx, None)

    if new_events:
        events = new_events + events
    events = events[:MAX_EVENTS_PER_LEAGUE]

    hist_league["updated_utc"] = now_iso
    hist_league["timeline"] = timeline
    hist_league["events"] = events
    hist_league["castle_stats"] = castle_stats
    hist_league["active_flags"] = active_flags
    hist_league["conquerors"] = conquerors
    return hist_league


def main() -> None:
    existing = load_json_file(DATA_FILE, {"leagues": {}})
    existing_leagues = existing.get("leagues", {})
    hist_store = load_json_file(HISTORY_FILE, {"meta": {}, "leagues": {}})
    hist_leagues = hist_store.get("leagues", {})

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    label_utc = now_utc.strftime("%b %d %H:%M")

    output_leagues: dict[str, dict] = {}
    output_hist_leagues: dict[str, dict] = dict(hist_leagues)
    status_parts: list[str] = []

    for lg in LEAGUES:
        lid = lg["id"]
        encoded = urllib.parse.quote(lid, safe="")
        url = f"https://web.poecdn.com/api/endgame-castles/{encoded}"
        code, payload = http_get_json(url)

        if code != 200 or payload is None:
            status_parts.append(f"{lg['label']}: HTTP {code}")
            if lid in existing_leagues:
                output_leagues[lid] = existing_leagues[lid]
            continue

        castles, detected_fields = normalize_castles(payload)
        if not castles:
            status_parts.append(f"{lg['label']}: 0 castles")
            continue

        summary = summarize_league(castles)
        prev_league = existing_leagues.get(lid, {})
        prev_history = prev_league.get("history", [])
        prev_castles = prev_league.get("castles", [])

        point = {
            "ts": now_iso,
            "label": label_utc,
            "Ezomyte": summary["factions"]["Ezomyte"]["castles"],
            "Maraketh": summary["factions"]["Maraketh"]["castles"],
            "Karui": summary["factions"]["Karui"]["castles"],
            "Destroyed": summary["destroyed_castles"],
            "cmd_Ezomyte": summary["factions"]["Ezomyte"]["commanders"],
            "cmd_Maraketh": summary["factions"]["Maraketh"]["commanders"],
            "cmd_Karui": summary["factions"]["Karui"]["commanders"],
        }

        history = list(prev_history)
        if history and history[-1].get("ts", "")[:13] == now_iso[:13]:
            history[-1] = point
        else:
            history.append(point)
        history = history[-MAX_DATA_HISTORY_POINTS:]

        output_leagues[lid] = {
            "id": lid,
            "label": lg["label"],
            "source_url": url,
            "updated_utc": now_iso,
            "detected_fields": detected_fields,
            "summary": summary,
            "history": history,
            "castles": castles,
        }

        # Update persistent full-league war history
        hl = dict(output_hist_leagues.get(lid, {"id": lid, "label": lg["label"]}))
        hl["id"] = lid
        hl["label"] = lg["label"]
        if not hl.get("timeline") and prev_history:
            hl["timeline"] = list(prev_history)
        output_hist_leagues[lid] = diff_and_update_history(hl, prev_castles, castles, point, now_iso, now_utc)

        dest_note = f" / ☢ {summary['destroyed_castles']}" if summary["destroyed_castles"] else ""
        status_parts.append(
            f"{lg['label']}: {summary['total_castles']} active "
            f"(EZ {summary['factions']['Ezomyte']['castles']} / "
            f"MK {summary['factions']['Maraketh']['castles']} / "
            f"KA {summary['factions']['Karui']['castles']}{dest_note})"
        )

    result = {
        "meta": {
            "title": "PoE 2 1.0 Live Castle War Telemetry",
            "last_updated_utc": now_iso,
            "next_update_note": "Auto-synced from GGG Endgame Castles API",
            "default_league": "Conquerors of Wraeclast"
            if "Conquerors of Wraeclast" in output_leagues
            else (next(iter(output_leagues.keys()), "Conquerors of Wraeclast")),
            "status": " | ".join(status_parts),
        },
        "leagues": output_leagues,
    }

    hist_result = {
        "meta": {
            "title": "PoE 2 1.0 Castle War History Archive",
            "last_updated_utc": now_iso,
            "default_league": result["meta"]["default_league"],
        },
        "leagues": output_hist_leagues,
    }

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(hist_result, f, indent=2, ensure_ascii=False)

    print("Castle sync complete:", result["meta"]["status"])


if __name__ == "__main__":
    main()
