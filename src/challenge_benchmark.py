"""Build a targeted, synthetic multi-evidence suite without model requests.

The suite is exploratory. Its records test explicit joins, dated changes,
status overrides and source precedence. No answer is selected using a model
response, and no method is promised to win. Only context/question are task input.
"""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import random
import re

from src.persistence import atomic_write_json
from src.task_scoring import SCORING_VERSION, score_task

ROOT = Path(__file__).resolve().parents[1]
VERSION = "targeted-multievidence-v1"
SEED = 20261120
MIN_WORDS = 450
MAX_WORDS = 650
MAX_CONTEXT_BYTES = 5000
FAMILIES = (
    "temporal_updates", "multi_hop", "conditional_aggregation",
    "source_precedence", "ordered_constraints",
)
_ABBREVIATIONS = dict(zip(FAMILIES, ("TU", "MH", "CA", "SP", "OC")))
_ANSWER_TYPES = dict(zip(FAMILIES, ("identifier", "identifier", "integer", "identifier", "ordered_identifiers")))
_OFFICE_NOTES = (
    "The office keeps the weekly room booking sheet beside the reception desk. This sheet records meetings and does not change operational registers.",
    "The building caretaker checked the lamps in the east corridor during the morning round. Replacement bulbs are stored in a separate maintenance cupboard.",
    "Staff enter visitor appointments in the front desk calendar before the end of each working day. Calendar entries do not grant access permissions.",
    "The monthly stationery order lists paper, folders, envelopes and pens for the office. This order is handled separately from shipment and equipment records.",
    "A delivery driver left empty storage crates beside the loading door after lunch. The facilities team will collect these crates during the evening round.",
    "The training room notice lists the next fire drill and the assembly point. Attendance at the drill does not change any item in a register.",
    "The cleaning team signed the daily room checklist after checking windows, tables and floor space. This checklist contains no changes to operational assignments.",
    "The finance clerk files utility receipts in month order after checking the invoice number. Utility receipts are separate from the records used for these questions.",
)

# Fixed, explicit semantics for the source grammar below. Keeping each rule in
# one place makes a changed rule an intentional generator change. The strings
# are identical to the original frozen v1 construction.
_RULES = {
    "temporal_updates": (
        "Permit rule. At an as-of date, use the station update with the latest effective date on or before that date. "
        "Ignore the order in which records appear. A cancellation removes the named update only when its filing date is on or before the as-of date. "
        "A later cancellation has no effect on an earlier lookup. Different stations have separate permits."
    ),
    "multi_hop": (
        "Assignment rule. Follow the recorded dispatch-to-route, route-to-team, team-to-cabinet and cabinet-to-seal links. "
        "Each left-hand identifier has exactly one assignment of its stated kind. Similar identifier endings have no meaning. "
        "Record order does not change an assignment."
    ),
    "conditional_aggregation": (
        "Shipment rule. Include only west-zone medical shipments whose final status is released. "
        "For each shipment, the signed status notice with the largest sequence number replaces its row status. "
        "Unsigned notices never replace a status, even if their sequence is larger. Without a signed notice, keep the row status. "
        "Count shipments or add units only as the question requests."
    ),
    "source_precedence": (
        "Authority rule. For the site and register named in the question, start with its signed register. "
        "A signed correction for that same site and register replaces the register value. If several such corrections exist, use the largest sequence number. "
        "Unsigned corrections, other sites and other register numbers do not apply. A draft never replaces a signed register or a signed correction, regardless of sequence."
    ),
    "ordered_constraints": (
        "Certificate rule. On the query date, a certificate is eligible only if its status is active and its valid-from and valid-until dates include that date. "
        "Both boundary dates are included. A revoked certificate is never eligible. For each asset, choose the eligible certificate with the latest issue date. "
        "Report certificates in the asset order stated in the question, not in document order."
    ),
}


def _digest(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _rng(seed: int, family: str, split: str, index: int) -> random.Random:
    token = _digest(f"{seed}:{family}:{split}:{index}".encode("ascii"))
    return random.Random(int(token, 16))


def _code(rng: random.Random, prefix: str, number: int) -> str:
    # The opaque value deliberately does not encode its record/variant index.
    # Otherwise development examples could reveal a shortcut such as *-01-*.
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return prefix + "-" + "".join(rng.choice(alphabet) for _ in range(8))


def _assemble(rng: random.Random, entries: list[tuple[str, bool]], prefix: str):
    """Disperse needed records among complete unrelated administrative notes.

    Boolean support annotations never enter text. Placement is a construction
    device, not a controlled depth variable. No context is trimmed to fit.
    """
    supports = [text for text, needed in entries if needed]
    others = [text for text, needed in entries if not needed]
    rng.shuffle(supports)
    rng.shuffle(others)
    number = 0
    total_words = sum(len(text.split()) for text in supports + others)
    while total_words < 480:
        note = f"Office note {prefix}-N{number:02d}. " + _OFFICE_NOTES[number % len(_OFFICE_NOTES)]
        others.append(note)
        total_words += len(note.split())
        number += 1
    rng.shuffle(others)
    # Distribute all required pieces, with at least one unrelated entry between
    # them when the available non-support entries permit it.
    blocks: list[str] = []
    needed_indices: list[int] = []
    cursor = 0
    for index, text in enumerate(supports):
        stop = round((index + 0.5) * len(others) / len(supports))
        blocks.extend(others[cursor:stop])
        cursor = stop
        needed_indices.append(len(blocks))
        blocks.append(text)
    blocks.extend(others[cursor:])
    context = "\n\n".join(blocks)
    starts = []
    consumed = 0
    for index, text in enumerate(blocks):
        if index in needed_indices:
            starts.append(consumed / len(context.split()))
        consumed += len(text.split())
    return context, needed_indices, starts, [blocks[i] for i in needed_indices]


def _temporal(rng: random.Random, prefix: str, index: int):
    cutoff = f"2026-06-{18 + index % 6:02d}"
    station, other = prefix + "-StationA", prefix + "-StationB"
    days = rng.sample((3, 8, 12, 26), 4)
    updates = [
        {"record": prefix + f"-U{i}", "station": station,
         "effective": f"2026-06-{day:02d}", "permit": _code(rng, prefix + "-Permit", i)}
        for i, day in enumerate(days)
    ]
    updates.append({"record": prefix + "-U4", "station": other,
                    "effective": "2026-06-16", "permit": _code(rng, prefix + "-Permit", 4)})
    cancelled_day = rng.choice((8, 12))
    cancelled = next(item for item in updates if item["station"] == station
                     and item["effective"] == f"2026-06-{cancelled_day:02d}")
    remaining = [item for item in updates if item["station"] == station
                 and item["effective"] <= cutoff and item != cancelled]
    winning = max(remaining, key=lambda item: item["effective"])
    revocations = [{"record": cancelled["record"], "filed": "2026-06-14"},
                   {"record": winning["record"], "filed": "2026-06-27"}]
    rule = _RULES["temporal_updates"]
    entries = [(rule, True)]
    for update in updates:
        entries.append((f"Update {update['record']}: station {update['station']}; effective {update['effective']}; permit {update['permit']}. "
                        "The dated assignment remains subject to the cancellation register.", update["station"] == station))
    for cancellation in revocations:
        entries.append((f"Cancellation filed {cancellation['filed']}: update {cancellation['record']} is cancelled. "
                        "The filing date determines when this cancellation may be applied.", True))
    question = (f"At the close of {cutoff}, which permit applies to {station}? "
                "Return only the permit identifier, with its original case and punctuation.")
    return entries, question, "identifier", {"station": station, "cutoff": cutoff, "updates": updates, "revocations": revocations}


def _multi_hop(rng: random.Random, prefix: str, index: int):
    dispatches = [prefix + f"-Dispatch{i}" for i in range(4)]
    routes = [prefix + f"-Route{i}" for i in range(4)]
    teams = [prefix + f"-Team{i}" for i in range(4)]
    cabinets = [prefix + f"-Cabinet{i}" for i in range(4)]
    seals = [_code(rng, prefix + "-Seal", i) for i in range(4)]
    # Permutations make repeated numeric suffixes an unreliable shortcut.
    rng.shuffle(routes)
    rng.shuffle(teams)
    rng.shuffle(cabinets)
    rng.shuffle(seals)
    links = {
        "dispatch_route": dict(zip(dispatches, routes)),
        "route_team": dict(zip(routes, teams)),
        "team_cabinet": dict(zip(teams, cabinets)),
        "cabinet_seal": dict(zip(cabinets, seals)),
    }
    target = dispatches[index % 4]
    route = links["dispatch_route"][target]
    team = links["route_team"][route]
    cabinet = links["team_cabinet"][team]
    needed_left = {target, route, team, cabinet}
    entries = [(_RULES["multi_hop"], True)]
    labels = {"dispatch_route": ("Dispatch", "uses route"), "route_team": ("Route", "is handled by team"),
              "team_cabinet": ("Team", "uses cabinet"), "cabinet_seal": ("Cabinet", "has seal")}
    for kind, mapping in links.items():
        label, relation = labels[kind]
        for left, right in mapping.items():
            entries.append((f"{label} {left} {relation} {right}. This is a static assignment in the current operations register.", left in needed_left))
    question = f"Which seal is reached from dispatch {target} by following all four recorded links? Return only the seal identifier."
    return entries, question, "identifier", {"start": target, "links": links}


def _aggregation(rng: random.Random, prefix: str, index: int):
    records = []
    for number in range(10):
        records.append({"shipment": prefix + f"-S{number}", "zone": rng.choice(("west", "west", "east")),
                        "category": rng.choice(("medical", "medical", "general")),
                        "status": rng.choice(("released", "held")), "units": rng.randint(3, 37)})
    # Guarantee an override exclusion, an override inclusion and a retained
    # eligible row; random remaining rows still vary the final count.
    for item in records[:3]:
        item.update(zone="west", category="medical")
    records[0]["status"] = "released"
    records[1]["status"] = "held"
    records[2]["status"] = "released"
    records[3].update(zone="east", category="medical", status="released")
    notices = [
        {"shipment": records[0]["shipment"], "sequence": 4, "signed": True, "status": "released"},
        {"shipment": records[0]["shipment"], "sequence": 9, "signed": True, "status": "held"},
        {"shipment": records[0]["shipment"], "sequence": 15, "signed": False, "status": "released"},
        {"shipment": records[1]["shipment"], "sequence": 7, "signed": True, "status": "released"},
    ]
    operation = "sum" if index % 2 == 0 else "count"
    rule = _RULES["conditional_aggregation"]
    entries = [(rule, True)]
    for record in records:
        entries.append((f"Shipment {record['shipment']}: zone {record['zone']}; class {record['category']}; "
                        f"row status {record['status']}; units {record['units']}. The units belong to this shipment only.", True))
    for notice in notices:
        entries.append((f"Status notice for {notice['shipment']}: sequence {notice['sequence']}; "
                        f"{'signed' if notice['signed'] else 'unsigned'}; status {notice['status']}. "
                        "This notice concerns status only and does not change recorded units.", True))
    wording = "What is the total number of units" if operation == "sum" else "How many shipments are there"
    question = f"{wording} in west-zone medical shipments with final status released under the shipment rule? Return only one integer."
    return entries, question, "integer", {"records": records, "notices": notices, "operation": operation,
                                            "zone": "west", "category": "medical", "status": "released"}


def _precedence(rng: random.Random, prefix: str, index: int):
    site = prefix + "-SiteA"
    register = prefix + "-Register1"
    correction_sequences = rng.sample(range(2, 17), 2)
    documents = [
        {"kind": "draft", "site": site, "register": register, "sequence": 18, "signed": False, "permit": _code(rng, prefix + "-Permit", 0)},
        {"kind": "register", "site": site, "register": register, "sequence": 1, "signed": True, "permit": _code(rng, prefix + "-Permit", 1)},
        {"kind": "correction", "site": site, "register": register, "sequence": correction_sequences[0], "signed": True, "permit": _code(rng, prefix + "-Permit", 2)},
        {"kind": "correction", "site": site, "register": register, "sequence": correction_sequences[1], "signed": True, "permit": _code(rng, prefix + "-Permit", 3)},
        {"kind": "correction", "site": site, "register": register, "sequence": 20, "signed": False, "permit": _code(rng, prefix + "-Permit", 4)},
        {"kind": "correction", "site": site, "register": prefix + "-Register9", "sequence": 23, "signed": True, "permit": _code(rng, prefix + "-Permit", 5)},
        {"kind": "correction", "site": prefix + "-SiteB", "register": register, "sequence": 25, "signed": True, "permit": _code(rng, prefix + "-Permit", 6)},
    ]
    rule = _RULES["source_precedence"]
    entries = [(rule, True)]
    for document in documents:
        entries.append((f"Document type {document['kind']}: site {document['site']}; register {document['register']}; "
                        f"sequence {document['sequence']}; {'signed' if document['signed'] else 'unsigned'}; permit {document['permit']}. "
                        "The document applies only to its stated site and register.", True))
    question = f"Under the authority rule, what permit is authoritative for site {site}, register {register}? Return only the permit identifier."
    return entries, question, "identifier", {"site": site, "register": register, "documents": documents}


def _ordered(rng: random.Random, prefix: str, index: int):
    assets = [prefix + f"-Asset{i}" for i in range(4)]
    query = assets[:3]
    rng.shuffle(query)
    records = []
    for number, asset in enumerate(assets):
        issue_days = rng.sample((2, 7, 12), 3)
        invalid_variant = rng.randrange(3)
        for variant in range(3):
            record = {"asset": asset, "certificate": _code(rng, prefix + f"-Cert{number}", variant),
                      "issued": f"2026-07-{issue_days[variant]:02d}", "valid_from": "2026-07-01",
                      "valid_until": "2026-07-31", "status": "active"}
            if variant == invalid_variant:
                if number % 3 == 0:
                    record["status"] = "revoked"
                elif number % 3 == 1:
                    record["valid_from"] = "2026-07-20"
                else:
                    record["valid_until"] = "2026-07-13"
            records.append(record)
    rule = _RULES["ordered_constraints"]
    entries = [(rule, True)]
    for record in records:
        entries.append((f"Certificate {record['certificate']}: asset {record['asset']}; issued {record['issued']}; "
                        f"valid from {record['valid_from']} until {record['valid_until']}; status {record['status']}.", record["asset"] in query))
    question = (f"On 2026-07-15, which certificates apply to assets {', '.join(query)}, in exactly that order? "
                "Return only the three certificate identifiers separated by ASCII commas. Preserve their case and punctuation.")
    return entries, question, "ordered_identifiers", {"assets": query, "date": "2026-07-15", "records": records}


_BUILDERS = dict(zip(FAMILIES, (_temporal, _multi_hop, _aggregation, _precedence, _ordered)))


def solve_item(row: dict) -> str:
    """Compute gold from structured facts, independently of any prediction."""
    oracle = row["oracle"]
    family = row["dataset_family"]
    if family == "temporal_updates":
        cancelled = {item["record"] for item in oracle["revocations"] if item["filed"] <= oracle["cutoff"]}
        eligible = [item for item in oracle["updates"] if item["station"] == oracle["station"]
                    and item["effective"] <= oracle["cutoff"] and item["record"] not in cancelled]
        return max(eligible, key=lambda item: item["effective"])["permit"]
    if family == "multi_hop":
        current = oracle["start"]
        for kind in ("dispatch_route", "route_team", "team_cabinet", "cabinet_seal"):
            current = oracle["links"][kind][current]
        return current
    if family == "conditional_aggregation":
        selected = []
        for item in oracle["records"]:
            notices = [notice for notice in oracle["notices"] if notice["shipment"] == item["shipment"] and notice["signed"]]
            status = max(notices, key=lambda notice: notice["sequence"])["status"] if notices else item["status"]
            if item["zone"] == oracle["zone"] and item["category"] == oracle["category"] and status == oracle["status"]:
                selected.append(item)
        return str(sum(item["units"] for item in selected) if oracle["operation"] == "sum" else len(selected))
    if family == "source_precedence":
        documents = [item for item in oracle["documents"] if item["site"] == oracle["site"]
                     and item["register"] == oracle["register"] and item["signed"]]
        corrections = [item for item in documents if item["kind"] == "correction"]
        if corrections:
            return max(corrections, key=lambda item: item["sequence"])["permit"]
        return next(item["permit"] for item in documents if item["kind"] == "register")
    if family == "ordered_constraints":
        chosen = []
        for asset in oracle["assets"]:
            eligible = [item for item in oracle["records"] if item["asset"] == asset and item["status"] == "active"
                        and item["valid_from"] <= oracle["date"] <= item["valid_until"]]
            chosen.append(max(eligible, key=lambda item: item["issued"])["certificate"])
        return ", ".join(chosen)
    raise ValueError(f"Unknown challenge family: {family}")


def _source_records(context: str, family: str, patterns: dict[str, str]) -> dict[str, list[tuple[str, ...]]]:
    """Parse every visible paragraph; silently skipping damaged facts is unsafe."""
    blocks = context.split("\n\n")
    if blocks.count(_RULES[family]) != 1 or len(blocks) != len(set(blocks)):
        raise ValueError("Source must contain one unchanged rule and unique paragraphs")
    records = {kind: [] for kind in patterns}
    office = r"Office note [A-Za-z0-9.-]+\. (?:" + "|".join(map(re.escape, _OFFICE_NOTES)) + ")"
    for block in blocks:
        if block == _RULES[family] or re.fullmatch(office, block):
            continue
        for kind, pattern in patterns.items():
            match = re.fullmatch(pattern, block)
            if match:
                for field in match.groups():
                    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", field):
                        date.fromisoformat(field)
                records[kind].append(match.groups())
                break
        else:
            raise ValueError("Unrecognised or malformed source paragraph")
    return records


def _query(pattern: str, question: str) -> tuple[str, ...]:
    match = re.fullmatch(pattern, question)
    if not match:
        raise ValueError("Question does not conform to the declared challenge family")
    for field in match.groups():
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", field):
            date.fromisoformat(field)
    return match.groups()


def _source_latest(records: list[tuple], key_index: int) -> tuple:
    if not records:
        raise ValueError("No eligible source record")
    latest = max(record[key_index] for record in records)
    winners = [record for record in records if record[key_index] == latest]
    if len(winners) != 1:
        raise ValueError("Source rule leaves an unresolved tie")
    return winners[0]


def solve_source(context: str, question: str, family: str) -> str:
    """Recompute a reference using only the exact task input, never oracle fields.

    This deliberately narrow parser audits the generator's documented source
    grammar. It is offline validation, never a task-model answer route. Explicit
    rules and all paragraphs must parse; contradictions and ambiguous ties fail.
    Its decisions are implemented separately from the structured-fact oracle.
    """
    if family not in FAMILIES:
        raise ValueError(f"Unknown challenge family: {family}")
    token = r"([A-Za-z0-9_.-]+)"
    day = r"([0-9]{4}-[0-9]{2}-[0-9]{2})"
    if family == "temporal_updates":
        cutoff, station = _query(
            rf"At the close of {day}, which permit applies to {token}\? "
            r"Return only the permit identifier, with its original case and punctuation\.", question)
        records = _source_records(context, family, {
            "updates": rf"Update {token}: station {token}; effective {day}; permit {token}\. "
                       r"The dated assignment remains subject to the cancellation register\.",
            "cancellations": rf"Cancellation filed {day}: update {token} is cancelled\. "
                             r"The filing date determines when this cancellation may be applied\.",
        })
        updates = records["updates"]
        if len({record[0] for record in updates}) != len(updates):
            raise ValueError("Duplicate source update identifier")
        if any(record not in {item[0] for item in updates} for _, record in records["cancellations"]):
            raise ValueError("Cancellation names an unknown update")
        removed = {record for filed, record in records["cancellations"] if filed <= cutoff}
        candidates = [record for record in updates if record[1] == station
                      and record[2] <= cutoff and record[0] not in removed]
        return _source_latest(candidates, 2)[3]
    if family == "multi_hop":
        (start,) = _query(rf"Which seal is reached from dispatch {token} by following all four recorded links\? "
                          r"Return only the seal identifier\.", question)
        labels = (("Dispatch", "uses route"), ("Route", "is handled by team"),
                  ("Team", "uses cabinet"), ("Cabinet", "has seal"))
        records = _source_records(context, family, {
            label: rf"{label} {token} {relation} {token}\. "
                   r"This is a static assignment in the current operations register\."
            for label, relation in labels
        })
        current = start
        for label, _ in labels:
            assignments = records[label]
            if len({left for left, _ in assignments}) != len(assignments):
                raise ValueError("Source link has multiple assignments")
            matches = [right for left, right in assignments if left == current]
            if len(matches) != 1:
                raise ValueError("Source chain is incomplete")
            current = matches[0]
        return current
    if family == "conditional_aggregation":
        (operation,) = _query(
            r"(What is the total number of units|How many shipments are there) in west-zone medical shipments "
            r"with final status released under the shipment rule\? Return only one integer\.", question)
        records = _source_records(context, family, {
            "shipments": rf"Shipment {token}: zone (west|east); class (medical|general); "
                         r"row status (released|held); units ([0-9]+)\. The units belong to this shipment only\.",
            "notices": rf"Status notice for {token}: sequence ([0-9]+); (signed|unsigned); status (released|held)\. "
                       r"This notice concerns status only and does not change recorded units\.",
        })
        shipments = records["shipments"]
        ids = {record[0] for record in shipments}
        if len(ids) != len(shipments) or any(record[0] not in ids for record in records["notices"]):
            raise ValueError("Duplicate shipment or notice for unknown shipment")
        selected_units = []
        for shipment, zone, category, status, units in shipments:
            notices = [(int(sequence), replacement) for target, sequence, signed, replacement
                       in records["notices"] if target == shipment and signed == "signed"]
            if notices:
                status = _source_latest(notices, 0)[1]
            if (zone, category, status) == ("west", "medical", "released"):
                selected_units.append(int(units))
        return str(sum(selected_units) if operation.startswith("What") else len(selected_units))
    if family == "source_precedence":
        site, register = _query(rf"Under the authority rule, what permit is authoritative for site {token}, "
                                rf"register {token}\? Return only the permit identifier\.", question)
        records = _source_records(context, family, {
            "documents": rf"Document type (draft|register|correction): site {token}; register {token}; "
                         rf"sequence ([0-9]+); (signed|unsigned); permit {token}\. "
                         r"The document applies only to its stated site and register\.",
        })["documents"]
        applicable = [(kind, int(sequence), permit) for kind, target_site, target_register, sequence, signed, permit
                      in records if target_site == site and target_register == register and signed == "signed"]
        registers = [record for record in applicable if record[0] == "register"]
        if len(registers) != 1:
            raise ValueError("Source must identify one signed register for the query")
        corrections = [record for record in applicable if record[0] == "correction"]
        return _source_latest(corrections, 1)[2] if corrections else registers[0][2]
    query_day, first, second, third = _query(
        rf"On {day}, which certificates apply to assets {token}, {token}, {token}, in exactly that order\? "
        r"Return only the three certificate identifiers separated by ASCII commas\. Preserve their case and punctuation\.", question)
    records = _source_records(context, family, {
        "certificates": rf"Certificate {token}: asset {token}; issued {day}; "
                        rf"valid from {day} until {day}; status (active|revoked)\.",
    })["certificates"]
    if len({record[0] for record in records}) != len(records) or len({first, second, third}) != 3:
        raise ValueError("Duplicate certificate or query asset")
    answers = []
    for asset in (first, second, third):
        eligible = [record for record in records if record[1] == asset and record[5] == "active"
                    and record[3] <= query_day <= record[4]]
        answers.append(_source_latest(eligible, 2)[0])
    return ", ".join(answers)


def generate_item(family: str, split: str, index: int, seed: int = SEED) -> dict:
    if family not in FAMILIES or split not in {"dev", "eval"} or index < 0:
        raise ValueError("Invalid family, split or index")
    split_seed = seed + (1009 if split == "dev" else 1000003)
    rng = _rng(split_seed, family, split, index)
    prefix = f"{'D' if split == 'dev' else 'E'}-{_ABBREVIATIONS[family]}{index:02d}"
    entries, question, answer_type, oracle = _BUILDERS[family](rng, prefix, index)
    context, support_indices, support_depths, support_text = _assemble(rng, entries, prefix)
    row = {
        "id": f"{family}_{split}_{index:02d}", "task_type": "long_context",
        "dataset_family": family, "split": split, "context": context, "question": question,
        "answer_type": answer_type, "benchmark_version": VERSION,
        "generation_seed": split_seed, "master_seed": seed,
        "context_words": len(context.split()), "context_utf8_bytes": len(context.encode("utf-8")),
        "context_sha256": _digest(context.encode("utf-8")),
        "depth_fraction": None, "actual_depth_fraction": min(support_depths),
        "support_depth_fractions": support_depths, "support_record_indices": support_indices,
        "support_statements": support_text,
        "depth_definition": "Measured word starts of required rule/record blocks; no nominal depth manipulation or causal depth comparison.",
        "difficulty": "explicit multi-evidence rules", "oracle": oracle,
        "source": "Locally generated synthetic records; no human or model-generated answers.",
    }
    row["answer"] = solve_item(row)
    row["answer_aliases"] = [row["answer"]]
    return row


def validate_suite(development: list[dict], evaluation: list[dict]) -> None:
    ids, contexts = set(), set()
    for expected_split, rows in (("dev", development), ("eval", evaluation)):
        if not rows:
            raise ValueError(f"Empty challenge {expected_split} split")
        for row in rows:
            if row["id"] in ids or row["context_sha256"] in contexts:
                raise ValueError("Duplicate challenge item or context")
            ids.add(row["id"])
            contexts.add(row["context_sha256"])
            if row["split"] != expected_split:
                raise ValueError("Incorrect split")
            if row["answer_type"] != _ANSWER_TYPES.get(row["dataset_family"]):
                raise ValueError("Incorrect answer type for challenge family")
            if (row["context_words"] != len(row["context"].split())
                    or row["context_utf8_bytes"] != len(row["context"].encode("utf-8"))
                    or row["context_sha256"] != _digest(row["context"].encode("utf-8"))):
                raise ValueError("Context metadata mismatch")
            if not MIN_WORDS <= len(row["context"].split()) <= MAX_WORDS:
                raise ValueError(f"Context word budget violated: {row['id']}")
            if len(row["context"].encode("utf-8")) > MAX_CONTEXT_BYTES:
                raise ValueError(f"Context byte budget violated: {row['id']}")
            if solve_item(row) != row["answer"]:
                raise ValueError("Oracle/reference mismatch")
            if solve_source(row["context"], row["question"], row["dataset_family"]) != row["answer"]:
                raise ValueError("Visible source/reference mismatch")
            if row["answer_aliases"] != [row["answer"]]:
                raise ValueError("Synthetic tasks must have only their unique reference alias")
            if not score_task(row["answer"], row["answer_aliases"], row["answer_type"])["strict_correct"]:
                raise ValueError("Invalid reference syntax")
            if len(row["support_statements"]) < 3 or any(text not in row["context"] for text in row["support_statements"]):
                raise ValueError("Required evidence missing")
            blocks = row["context"].split("\n\n")
            indices = row["support_record_indices"]
            if (not indices or any(type(index) is not int or not 0 <= index < len(blocks) for index in indices)
                    or indices != sorted(set(indices))
                    or [blocks[index] for index in indices] != row["support_statements"]):
                raise ValueError("Support indices do not identify complete source paragraphs")
            starts = [sum(len(block.split()) for block in blocks[:index]) / row["context_words"] for index in indices]
            if row["support_depth_fractions"] != starts or row["actual_depth_fraction"] != min(starts):
                raise ValueError("Support depth metadata mismatch")


def generate_suite(seed: int = SEED) -> tuple[list[dict], list[dict], dict]:
    development = [generate_item(family, "dev", index, seed) for family in FAMILIES for index in range(2)]
    evaluation = [generate_item(family, "eval", index, seed) for family in FAMILIES for index in range(6)]
    validate_suite(development, evaluation)
    manifest = {
        "version": VERSION, "seed": seed, "dev_seed": seed + 1009, "eval_seed": seed + 1000003,
        "family_counts": {family: {"dev": 2, "eval": 6} for family in FAMILIES},
        "primary_scoring": "task_specific_exact", "scoring_version": SCORING_VERSION,
        "scoring_policy": "Freeze answer types and task-specific-exact-v1 before inference. Invalid output or any execution failure is incorrect. Retain every item in denominators. QA-style historical scores may be secondary only.",
        "selection_policy": "All deterministically constructed items are retained. No model responses, desired method ranking, output-based filtering, repeated evaluation selection or favorable stopping determine inclusion. Run smoke for execution/budget validation only, never to select a winning score.",
        "hypothesis": "Explicit multi-evidence joins and rule conflicts may reveal benefits or costs of population verification. No method is promised to win.",
        "scope": "Targeted exploratory synthetic challenge, not random real-world sampling or an official benchmark. The design cannot establish long-context decomposition or secure worker isolation.",
        "input_policy": "Only context and question are task input. Oracle, references and support fields are evaluation metadata. No source-support markers appear in task text.",
        "length_policy": "Complete record paragraphs; 450-650 words and <=5000 UTF-8 bytes. No evidence truncation. Actual full model requests require their own budget check.",
        "max_context_utf8_bytes": max(row["context_utf8_bytes"] for row in development + evaluation),
        "minimum_context_words": min(row["context_words"] for row in development + evaluation),
        "maximum_context_words": max(row["context_words"] for row in development + evaluation),
        "planned_minimum_calls_evaluation": 330,
        "generator_sha256": _digest(Path(__file__).read_bytes()),
        "scoring_code_sha256": _digest((ROOT / "src/task_scoring.py").read_bytes()),
    }
    return development, evaluation, manifest


def audit_saved_suite(directory: Path) -> dict:
    """Validate frozen inputs read-only, retaining their original provenance."""
    manifest_path = directory / "challenge_qa_manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    if (manifest.get("version") != VERSION
            or manifest.get("primary_scoring") != "task_specific_exact"
            or manifest.get("scoring_version") != SCORING_VERSION
            or manifest.get("scoring_code_sha256") != _digest((ROOT / "src/task_scoring.py").read_bytes())):
        raise ValueError("Frozen construction/scoring policy differs from this audit")
    datasets = {}
    for split in ("dev", "eval", "smoke"):
        payload = (directory / f"challenge_qa_{split}.json").read_bytes()
        if _digest(payload) != manifest.get(f"{split}_sha256"):
            raise ValueError(f"Frozen {split} dataset hash mismatch")
        datasets[split] = json.loads(payload)
    validate_suite(datasets["dev"], datasets["eval"])
    for split in ("dev", "eval"):
        counts = Counter(row["dataset_family"] for row in datasets[split])
        expected = {family: counts_by_split[split] for family, counts_by_split in manifest["family_counts"].items()}
        if counts != expected:
            raise ValueError(f"Frozen {split} family counts mismatch")
    smoke = [next(row for row in datasets["dev"] if row["dataset_family"] == family) for family in FAMILIES]
    if datasets["smoke"] != smoke:
        raise ValueError("Frozen smoke must be the declared development subset")
    return {
        "status": "passed", "unique_items": len(datasets["dev"]) + len(datasets["eval"]),
        "dev_items": len(datasets["dev"]), "eval_items": len(datasets["eval"]),
        "smoke_items": len(smoke), "source_only_references_checked": len(datasets["dev"]) + len(datasets["eval"]),
        "construction_manifest_sha256": _digest(manifest_path.read_bytes()),
        "frozen_generator_sha256": manifest["generator_sha256"],
        "audit_source_sha256": _digest(Path(__file__).read_bytes()),
        "dataset_sha256": {split: manifest[f"{split}_sha256"] for split in datasets},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--audit-only", action="store_true",
                        help="Validate existing frozen files under --output-dir without rewriting them")
    args = parser.parse_args()
    if args.audit_only:
        print(json.dumps(audit_saved_suite(args.output_dir), indent=2))
        return
    dev, evaluation, manifest = generate_suite(args.seed)
    smoke = [next(row for row in dev if row["dataset_family"] == family) for family in FAMILIES]
    for split, rows in (("dev", dev), ("eval", evaluation), ("smoke", smoke)):
        path = args.output_dir / f"challenge_qa_{split}.json"
        atomic_write_json(path, rows)
        manifest[f"{split}_sha256"] = _digest(path.read_bytes())
    atomic_write_json(args.output_dir / "challenge_qa_manifest.json", manifest)
    print(json.dumps({"dev": len(dev), "eval": len(evaluation), "smoke": len(smoke),
                      "families": dict(Counter(row["dataset_family"] for row in evaluation)),
                      "max_bytes": manifest["max_context_utf8_bytes"],
                      "word_range": [manifest["minimum_context_words"], manifest["maximum_context_words"]]}, indent=2))


if __name__ == "__main__":
    main()
