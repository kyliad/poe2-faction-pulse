import datetime
import json
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

DATA_FILE = Path(__file__).resolve().parent / "castles_data.json"
USER_AGENT = "PoE2-Faction-War-Pulse/3.0 (github-pages-castle-tracker)"

LEAGUES = [
    {"id": "Conquerors of Wraeclast", "label": "Softcore Trade"},
    {"id": "Hardcore Conquerors of Wraeclast", "label": "Hardcore Trade"},
    {"id": "SSF Conquerors of Wraeclast", "label": "SSF Softcore"},
    {"id": "HC SSF Conquerors of Wraeclast", "label": "HC SSF"},
]

FACTIONS = ("Ezomyte", "Maraketh", "Karui")
MAX_HISTORY_POINTS = 168  # 7 days of hourly snapshots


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


def normalize_flags(raw_castle: dict) -> tuple[bool, bool, list[str]]:
    blood_moon = False
    under_attack = False
    extra_flags: list[str] = []

    raw_flags = pick(raw_castle, "flags", "status_flags", "statusFlags", "state", default=None)
    if isinstance(raw_flags, list):
        for f in raw_flags:
            fs = str(f).strip()
            fl = fs.lower().replace("_", " ").replace("-", " ")
            if "blood" in fl and "moon" in fl:
                blood_moon = True
            elif "attack" in fl or "siege" in fl:
                under_attack = True
            elif fs:
                extra_flags.append(fs)
    elif isinstance(raw_flags, dict):
        for k, v in raw_flags.items():
            if not v:
                continue
            kl = str(k).lower().replace("_", " ").replace("-", " ")
            if "blood" in kl and "moon" in kl:
                blood_moon = True
            elif "attack" in kl or "siege" in kl:
                under_attack = True
            else:
                extra_flags.append(str(k))
    elif isinstance(raw_flags, str) and raw_flags.strip():
        fl = raw_flags.lower()
        if "blood" in fl:
            blood_moon = True
        if "attack" in fl or "siege" in fl:
            under_attack = True

    if bool(pick(raw_castle, "blood_moon", "bloodMoon", "is_blood_moon", "isBloodMoon", default=False)):
        blood_moon = True
    if bool(pick(raw_castle, "under_attack", "underAttack", "is_under_attack", "isUnderAttack", "currently_under_attack", default=False)):
        under_attack = True

    return blood_moon, under_attack, extra_flags


def extract_raw_castle_list(payload: Any) -> list[dict]:
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)]
    if isinstance(payload, dict):
        for key in ("castles", "data", "entries", "nodes", "strongholds"):
            if isinstance(payload.get(key), list):
                return [x for x in payload[key] if isinstance(x, dict)]
        # Handle dict keyed by castle index {"0": {...}, "1": {...}}
        dict_vals = []
        for k, v in payload.items():
            if isinstance(v, dict):
                item = dict(v)
                item.setdefault("_key_index", k)
                dict_vals.append(item)
        if dict_vals:
            return dict_vals
    return []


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

        block = pick(item, "block", "castle_block", "castleBlock", "atlas_block", "atlasBlock", "region", default="")
        if isinstance(block, dict):
            block = json.dumps(block, separators=(",", ":"))
        else:
            block = str(block) if block is not None else ""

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
        owner = normalize_owner(item)
        blood_moon, under_attack, extra_flags = normalize_flags(item)

        parsed.append(
            {
                "index": idx,
                "name": str(pick(item, "name", "castle_name", "castleName", default=f"Castle #{idx}")),
                "faction": faction,
                "castle_type": castle_type,
                "block": block,
                "owner": owner,
                "captured_at": captured_at,
                "strength_raw": strength_val,
                "commanders": commanders,
                "adjacent": sorted(set(adjacent)),
                "blood_moon": blood_moon,
                "under_attack": under_attack,
                "extra_flags": extra_flags,
            }
        )

    # Normalize relative strength to 0-100 scale whether GGG sends 0..1 or 0..100
    max_s = max(raw_strengths) if raw_strengths else 0.0
    is_ratio = 0.0 < max_s <= 1.0
    for c in parsed:
        val = c.pop("strength_raw")
        c["strength_pct"] = round(val * 100.0, 1) if is_ratio else round(val, 1)

    # Enrich every castle with border / hostile-neighbor attrition math
    by_idx = {c["index"]: c for c in parsed}
    for c in parsed:
        hostile_neighbors = []
        allied_neighbors = []
        enemy_neighbor_cmds = 0

        for nid in c["adjacent"]:
            nb = by_idx.get(nid)
            if not nb:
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

        c["hostile_neighbors"] = hostile_neighbors
        c["allied_neighbors"] = allied_neighbors
        c["hostile_count"] = len(hostile_neighbors)
        c["enemy_neighbor_commanders"] = enemy_neighbor_cmds
        c["net_extra_commanders"] = net_extra_cmds
        c["hourly_rate_pp"] = hourly_rate
        c["is_border"] = is_border
        c["status"] = status

    parsed.sort(key=lambda x: x["index"])
    return parsed, detected_fields


def summarize_league(castles: list[dict]) -> dict:
    total_castles = len(castles)
    total_commanders = sum(c["commanders"] for c in castles)

    faction_stats: dict[str, dict] = {}
    for f in FACTIONS:
        fc = [c for c in castles if c["faction"] == f]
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

    # Account / owner leaderboard
    account_agg: dict[str, dict] = {}
    for c in castles:
        owner = c["owner"]
        if not owner or owner == "Unclaimed":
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

    # Top garrisoned castles by stationed commanders
    top_garrisons = sorted(
        castles,
        key=lambda c: (c["commanders"], c["hostile_count"]),
        reverse=True,
    )[:20]

    # Active flashpoints (Blood Moons, Under Attack, fastest bleeding border castles)
    flashpoints = sorted(
        [c for c in castles if c["blood_moon"] or c["under_attack"] or c["status"] == "Bleeding"],
        key=lambda c: (
            0 if c["blood_moon"] else (1 if c["under_attack"] else 2),
            c["hourly_rate_pp"],
            c["strength_pct"],
        ),
    )[:20]

    return {
        "total_castles": total_castles,
        "total_commanders": total_commanders,
        "unique_owners": len(account_agg),
        "total_blood_moons": sum(1 for c in castles if c["blood_moon"]),
        "total_under_attack": sum(1 for c in castles if c["under_attack"]),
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


def load_existing() -> dict:
    if DATA_FILE.exists():
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"leagues": {}}


def main() -> None:
    existing = load_existing()
    existing_leagues = existing.get("leagues", {})
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    label_utc = now_utc.strftime("%b %d %H:%M")

    output_leagues: dict[str, dict] = {}
    status_parts: list[str] = []

    for lg in LEAGUES:
        lid = lg["id"]
        encoded = urllib.parse.quote(lid, safe="")
        url = f"https://web.poecdn.com/api/endgame-castles/{encoded}"
        code, payload = http_get_json(url)

        if code != 200 or payload is None:
            status_parts.append(f"{lg['label']}: HTTP {code}")
            # Preserve prior league snapshot if temporarily unreachable
            if lid in existing_leagues:
                output_leagues[lid] = existing_leagues[lid]
            continue

        castles, detected_fields = normalize_castles(payload)
        if not castles:
            status_parts.append(f"{lg['label']}: 0 castles")
            continue

        summary = summarize_league(castles)
        prev_history = existing_leagues.get(lid, {}).get("history", [])

        point = {
            "ts": now_iso,
            "label": label_utc,
            "Ezomyte": summary["factions"]["Ezomyte"]["castles"],
            "Maraketh": summary["factions"]["Maraketh"]["castles"],
            "Karui": summary["factions"]["Karui"]["castles"],
            "cmd_Ezomyte": summary["factions"]["Ezomyte"]["commanders"],
            "cmd_Maraketh": summary["factions"]["Maraketh"]["commanders"],
            "cmd_Karui": summary["factions"]["Karui"]["commanders"],
        }

        # Avoid duplicate timestamps within 15 minutes
        history = list(prev_history)
        if history and history[-1].get("ts", "")[:13] == now_iso[:13]:
            history[-1] = point
        else:
            history.append(point)
        history = history[-MAX_HISTORY_POINTS:]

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
        status_parts.append(
            f"{lg['label']}: {summary['total_castles']} castles "
            f"(EZ {summary['factions']['Ezomyte']['castles']} / "
            f"MK {summary['factions']['Maraketh']['castles']} / "
            f"KA {summary['factions']['Karui']['castles']})"
        )

    result = {
        "meta": {
            "title": "PoE 2 1.0 Live Castle War Telemetry",
            "last_updated_utc": now_iso,
            "next_update_note": "Auto-synced hourly from GGG Endgame Castles API",
            "default_league": "Conquerors of Wraeclast"
            if "Conquerors of Wraeclast" in output_leagues
            else (next(iter(output_leagues.keys()), "Conquerors of Wraeclast")),
            "status": " | ".join(status_parts),
        },
        "leagues": output_leagues,
    }

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    print("Castle sync complete:", result["meta"]["status"])


if __name__ == "__main__":
    main()
