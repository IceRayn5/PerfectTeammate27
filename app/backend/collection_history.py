"""Group D: source-based collection tracking, stored alongside user profiles.

The tracked raw source, scored cache, reports and daily totals share one
SQLite commit. Project-local files are compatibility exports, not a baseline.
"""
from collections import Counter
from datetime import datetime, timedelta, date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import csv
import io
import json
import re
import uuid
import zlib

import pandas as pd
from app.backend import customization

TABLE = "collection_tracking_v1"
CATEGORIES = (
    "Newly owned", "No longer owned", "Quantity changed",
    "New catalog card (owned)", "New catalog card (unowned)", "Missing from source",
)


def _connect():
    return customization._connect()


def _ensure(conn):
    conn.execute(f"""CREATE TABLE IF NOT EXISTS {TABLE} (
        id INTEGER PRIMARY KEY CHECK(id=1), revision TEXT NOT NULL,
        raw_csv BLOB NOT NULL, scored_json BLOB NOT NULL, state_json BLOB NOT NULL
    )""")


def _pack(value):
    return zlib.compress(value.encode("utf-8"))


def _unpack(value):
    return zlib.decompress(value).decode("utf-8")


def _read_column(column):
    # Existing installations do not have this table until first successful import.
    with _connect() as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (TABLE,)).fetchone():
            return None
        row = conn.execute(f"SELECT {column} FROM {TABLE} WHERE id=1").fetchone()
    return row[0] if row else None


def read_state():
    value = _read_column("state_json")
    return json.loads(_unpack(value)) if value is not None else None


def collection_revision():
    return _read_column("revision")


def read_tracked_raw():
    value = _read_column("raw_csv")
    if value is None:
        return None
    return pd.read_csv(io.StringIO(_unpack(value)), dtype=str, keep_default_na=False, index_col=False)


def read_tracked_scored():
    value = _read_column("scored_json")
    if value is None:
        return None
    return pd.DataFrame.from_records(json.loads(_unpack(value)))


def _card_id(value):
    text = str(value).strip()
    # Match existing normalize_card_id for Excel floats without stripping
    # significant leading zeroes or coercing arbitrary identifiers.
    match = re.fullmatch(r"([0-9]+)(?:\.0+)?", text)
    if not match:
        raise ValueError(f"Invalid Card ID: {value!r}")
    return match.group(1)


def _integer(value, field, card_id):
    text = str(value).strip()
    if not re.fullmatch(r"[0-9]+(?:\.0+)?", text):
        raise ValueError(f"Card {card_id}: invalid {field} {value!r}; expected a nonnegative whole number.")
    try:
        return int(Decimal(text))
    except (ValueError, InvalidOperation, OverflowError) as exc:
        raise ValueError(f"Card {card_id}: invalid {field}.") from exc


def read_source(path):
    """Validate the actual CSV structure, including OOTP's extra blank field."""
    path = Path(path)
    if path.suffix.lower() == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.reader(handle, strict=True)
            header = next(reader, None)
            if not header:
                raise ValueError("The import file is empty.")
            rows = []
            for row in reader:
                if not row or not any(str(x).strip() for x in row):
                    continue
                if len(row) == len(header) + 1 and not row[-1].strip():
                    row = row[:-1]
                if len(row) != len(header):
                    raise ValueError(f"Malformed CSV row near line {reader.line_num}: expected {len(header)} fields.")
                rows.append(row)
        raw = pd.DataFrame(rows, columns=header, dtype=str)
    elif path.suffix.lower() in (".xlsx", ".xlsm"):
        raw = pd.read_excel(path, dtype=str, keep_default_na=False)
    else:
        raise ValueError("Select an OOTP CSV or Excel card export.")
    return normalize_source(raw)


def normalize_source(raw):
    """Return canonical raw data and one record per Card ID. No ratings are boosted."""
    raw = raw.copy().fillna("").astype(str)
    raw.columns = [str(x).replace("\u00a0", " ").strip() for x in raw.columns]
    aliases = { "card id": "Card ID", "card value": "Card Value", "owned": "owned",
                "firstname": "FirstName", "lastname": "LastName",
                "//card title": "//Card Title", "year": "Year", "position": "Position",
                "card type": "Card Type" }
    raw.columns = [aliases.get(x.casefold(), x) for x in raw.columns]
    if raw.columns.duplicated().any():
        raise ValueError("The export contains duplicate column names.")
    required = {"Card ID", "Card Value", "owned", "FirstName", "LastName", "Year", "Position", "Card Type"}
    missing = sorted(required - set(raw.columns))
    if missing:
        raise ValueError("Missing required export columns: " + ", ".join(missing))
    if raw.empty:
        raise ValueError("The import contains no cards.")
    # Reject scored files in place of the OOTP export: source values must be original.
    if any(x.startswith("Score_") or x in ("TotalScore", "Variant Ratings Applied") for x in raw.columns):
        raise ValueError("Select the original OOTP export, not a scored Perfect Teammate file.")
    cards = {}
    seen = {}
    rows = []
    for record in raw.to_dict(orient="records"):
        record = {k: v.strip() for k, v in record.items()}
        cid = _card_id(record["Card ID"])
        qty = _integer(record["owned"], "ownership count", cid)
        value = _integer(record["Card Value"], "Card Value", cid)
        if value <= 0:
            raise ValueError(f"Card {cid}: Card Value must be positive.")
        record.update({"Card ID": cid, "owned": str(qty), "Card Value": str(value)})
        if cid in seen:
            if record != seen[cid]:
                raise ValueError(f"Conflicting duplicate rows for Card ID {cid}; import was not changed.")
            continue
        seen[cid] = record
        rows.append(record)
        name = " ".join(x for x in (record["FirstName"], record["LastName"]) if x)
        cards[cid] = {
            "id": cid, "name": name or record.get("//Card Title", "") or cid,
            "title": record.get("//Card Title", ""),
            "year": record["Year"], "value": value, "qty": qty,
        }
    return pd.DataFrame(rows, columns=raw.columns), cards


def compare_cards(before, after):
    """Missing is None, never zero. Catalog arrival is not proof of acquisition."""
    changes = []
    for cid in sorted(set(before) | set(after)):
        old, new = before.get(cid), after.get(cid)
        if new is None:
            kind = "Missing from source"
        elif old is None:
            kind = "New catalog card (owned)" if new["qty"] else "New catalog card (unowned)"
        elif old["qty"] == new["qty"]:
            continue
        elif not old["qty"]:
            kind = "Newly owned"
        elif not new["qty"]:
            kind = "No longer owned"
        else:
            kind = "Quantity changed"
        item = dict(new or old)
        item.update(category=kind, before=old["qty"] if old else None,
                    after=new["qty"] if new else None)
        changes.append(item)
    return changes


def change_counts(changes):
    categories = Counter(x["category"] for x in changes)
    return {
        "added": categories["Newly owned"] + categories["New catalog card (owned)"],
        "removed": categories["No longer owned"],
        "quantity": categories["Quantity changed"],
        "missing": categories["Missing from source"],
        "catalog_new_unowned": categories["New catalog card (unowned)"],
    }


def override_notices(conn, cards, previous):
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='roster_builder_settings'").fetchone():
        return []
    notices = []
    for profile, builder, payload in conn.execute(
        "SELECT profile_name,builder,settings_json FROM roster_builder_settings ORDER BY profile_name,builder"
    ):
        try:
            settings = json.loads(payload)
            for key, mode in (("include", "Force Include"), ("exclude", "Force Exclude")):
                for cid in dict.fromkeys(settings.get(key, [])):
                    if cid is None or not str(cid).strip():
                        continue
                    cid = _card_id(cid)
                    card = cards.get(cid)
                    if card is None or not card["qty"]:
                        label = card or previous.get(cid) or {}
                        notices.append({"profile": profile, "builder": builder, "mode": mode,
                                        "id": cid, "name": label.get("name", cid),
                                        "value": label.get("value", ""),
                                        "reason": "Missing from source" if card is None else "Not owned in current import"})
        except (ValueError, TypeError, AttributeError):
            notices.append({"profile": profile, "builder": builder, "mode": "",
                            "id": "", "name": "", "value": "",
                            "reason": "Saved overrides could not be read; settings were not changed."})
    return notices


def _local_now():
    return datetime.now().astimezone()


def commit_import(raw, cards, scored, source_path, source_modified, now=None):
    """Commit authoritative source, scored data, report and day totals together."""
    now = now or _local_now()
    stamp = now.isoformat(timespec="seconds")
    day = now.date().isoformat()
    source = str(source_path)
    # A scoring error that drops, duplicates or changes source ownership must
    # not silently publish a different roster pool from the tracked catalog.
    if "Card ID" not in scored or not ("owned" in scored or "Owned" in scored):
        raise ValueError("Scored data lost the Card ID or ownership column.")
    owned_column = "owned" if "owned" in scored else "Owned"
    scored_counts = {}
    for cid, qty in zip(scored["Card ID"], scored[owned_column]):
        cid = _card_id(cid)
        if cid in scored_counts:
            raise ValueError(f"Scoring duplicated Card ID {cid}.")
        scored_counts[cid] = _integer(qty, "scored ownership count", cid)
    if scored_counts != {cid: card["qty"] for cid, card in cards.items()}:
        raise ValueError("Scored card IDs or ownership do not match the validated source.")
    raw_bytes = _pack(raw.to_csv(index=False))
    scored_bytes = _pack(json.dumps(scored.to_dict(orient="records"), ensure_ascii=False))
    with _connect() as conn:
        _ensure(conn)
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(f"SELECT state_json FROM {TABLE} WHERE id=1").fetchone()
        previous = json.loads(_unpack(row[0])) if row else None
        old_cards = previous["cards"] if previous else {}
        changes = compare_cards(old_cards, cards) if previous else []
        counts = change_counts(changes)
        report = {
            "timestamp": stamp, "source": source, "source_modified": source_modified,
            "previous_timestamp": previous["latest"]["timestamp"] if previous else None,
            "baseline": previous is None, "changes": changes, "counts": counts,
            "notices": override_notices(conn, cards, old_cards),
        }
        daily = dict(previous["daily"]) if previous else {}
        cutoff = (now.date() - timedelta(days=4)).isoformat()
        daily = {key: val for key, val in daily.items() if key >= cutoff}
        bucket = daily.setdefault(day, {"imports": 0, "baseline": False, **change_counts([])})
        bucket["imports"] += 1
        bucket["baseline"] = bucket["baseline"] or report["baseline"]
        for key, value in counts.items():
            bucket[key] += value
        # New or missing unowned catalog entries still appear in the latest
        # report, but must not erase the last useful owned-collection report.
        meaningful = any((r["before"] or 0) > 0 or (r["after"] or 0) > 0 for r in changes)
        state = {
            "cards": cards, "latest": report,
            "meaningful": report if meaningful else previous.get("meaningful") if previous else None,
            "first_day": previous["first_day"] if previous else day,
            "daily": daily, "source_modified": source_modified,
            "owned_count": sum(x["qty"] > 0 for x in cards.values()),
            "total_copies": sum(x["qty"] for x in cards.values()),
            "catalog_count": len(cards),
        }
        conn.execute(f"""INSERT INTO {TABLE} VALUES (1,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,raw_csv=excluded.raw_csv,
                scored_json=excluded.scored_json,state_json=excluded.state_json""",
            (uuid.uuid4().hex, raw_bytes, scored_bytes, _pack(json.dumps(state, ensure_ascii=False))))
    return state


def recent_days(state, today=None):
    today = today or date.today()
    result = []
    for i in range(5):
        day = today - timedelta(days=i)
        key = day.isoformat()
        bucket = state["daily"].get(key) if state else None
        if bucket:
            parts = []
            c = bucket
            if c["added"] or c["removed"]:
                parts.append(f"+{c['added']} / -{c['removed']}")
            if c["quantity"]:
                parts.append(f"{c['quantity']} qty")
            if c["missing"]:
                parts.append(f"{c['missing']} missing")
            if c["catalog_new_unowned"]:
                parts.append(f"{c['catalog_new_unowned']} catalog")
            if c["baseline"]:
                parts.append("Baseline")
            summary = " · ".join(parts) or "Imported — No changes"
        else:
            summary = "No import" if state and key >= state["first_day"] else "Not tracked"
        result.append((day, summary))
    return result


def search_cards(cards, query):
    tokens = str(query).casefold().strip().split()
    if not tokens:
        return []
    matches = []
    for card in cards.values():
        haystack = " ".join(str(card.get(k, "")) for k in ("name", "id", "title", "year", "value")).casefold()
        if all(t in haystack for t in tokens):
            matches.append(card)
    return sorted(matches, key=lambda c: (c["name"].casefold(), -c["value"], c["year"], c["id"]))


def summary_text(report):
    if report["baseline"]:
        return "First tracked import — baseline established."
    c = report["counts"]
    if not report["changes"]:
        return "Imported — No collection changes."
    parts = [f"{c['added']} {'card' if c['added'] == 1 else 'cards'} added · "
             f"{c['removed']} {'card' if c['removed'] == 1 else 'cards'} removed"]
    for key, label in (("quantity", "quantity changed"), ("missing", "missing from source"),
                       ("catalog_new_unowned", "new unowned catalog cards")):
        if c[key]:
            parts.append(f"{c[key]} {label}")
    return " · ".join(parts)
