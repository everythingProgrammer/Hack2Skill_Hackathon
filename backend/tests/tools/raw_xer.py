"""A tiny XER table reader that does NOT use MPXJ.

XER is a tab-separated text format: "%T name" starts a table, "%F" lists its
field names and each "%R" line is a row. We use this independent reader to
build the expected results that the MPXJ import is checked against, since we
have no P6 installation to compare with.
"""

from pathlib import Path


def read_tables(path: str | Path, encoding: str) -> dict[str, list[dict[str, str]]]:
    tables: dict[str, list[dict[str, str]]] = {}
    current, fields = None, []
    text = Path(path).read_bytes().decode(encoding)
    for line in text.splitlines():
        parts = line.split("\t")
        if parts[0] == "%T":
            current = parts[1]
            tables[current] = []
        elif parts[0] == "%F":
            fields = parts[1:]
        elif parts[0] == "%R" and current:
            values = parts[1:] + [""] * (len(fields) - len(parts) + 1)
            tables[current].append(dict(zip(fields, values)))
    return tables


def _date(value: str):
    # "2012-05-01 08:00" -> "2012-05-01T08:00"
    return value.replace(" ", "T") if value else None


TASK_TYPES = {
    "TT_Task": "TASK_DEPENDENT",
    "TT_Rsrc": "RESOURCE_DEPENDENT",
    "TT_LOE": "LEVEL_OF_EFFORT",
    "TT_Mile": "START_MILESTONE",
    "TT_FinMile": "FINISH_MILESTONE",
    "TT_WBS": "WBS_SUMMARY",
}
STATUS = {"TK_NotStart": "NOT_STARTED", "TK_Active": "IN_PROGRESS", "TK_Complete": "COMPLETED"}
PCT_TYPE = {"CP_Drtn": "DURATION", "CP_Phys": "PHYSICAL", "CP_Units": "UNITS"}


def _percent(t: dict) -> float:
    """% complete as P6 shows it, for the activity's % complete type."""
    if t["complete_pct_type"] == "CP_Phys":
        return float(t["phys_complete_pct"] or 0)
    if t["status_code"] == "TK_Complete":
        return 100.0
    if t["status_code"] == "TK_NotStart":
        return 0.0
    target = float(t["target_drtn_hr_cnt"] or 0)
    remain = float(t["remain_drtn_hr_cnt"] or 0)
    return round((target - remain) / target * 100, 2) if target else 0.0


def expected_results(path: str | Path, encoding: str) -> dict:
    tables = read_tables(path, encoding)
    project = tables["PROJECT"][0]
    wbs_rows = tables["PROJWBS"]
    by_id = {w["wbs_id"]: w for w in wbs_rows}

    def wbs_code(wbs_id: str) -> str:
        parts, node = [], by_id.get(wbs_id)
        while node is not None:
            parts.append(node["wbs_short_name"])
            node = by_id.get(node["parent_wbs_id"]) if node["proj_node_flag"] != "Y" else None
        return ".".join(reversed(parts))

    root = next(w for w in wbs_rows if w["proj_node_flag"] == "Y")
    code_of_task = {t["task_id"]: t["task_code"] for t in tables["TASK"]}

    return {
        "file": Path(path).name,
        "encoding": encoding,
        "project": {
            "code": project["proj_short_name"],
            "name": root["wbs_name"],
            "data_date": _date(project["last_recalc_date"]),
        },
        "counts": {
            "wbs": len(wbs_rows),
            "activities": len(tables["TASK"]),
            "relationships": len(tables.get("TASKPRED", [])),
        },
        "wbs": sorted(
            [{"code": wbs_code(w["wbs_id"]), "name": w["wbs_name"]} for w in wbs_rows],
            key=lambda w: w["code"],
        ),
        "activities": sorted(
            [
                {
                    "activity_id": t["task_code"],
                    "name": t["task_name"],
                    "wbs_code": wbs_code(t["wbs_id"]),
                    "activity_type": TASK_TYPES.get(t["task_type"], t["task_type"]),
                    "status": STATUS.get(t["status_code"], t["status_code"]),
                    "percent_complete_type": PCT_TYPE.get(t["complete_pct_type"], t["complete_pct_type"]),
                    "percent_complete": _percent(t),
                    "start": _date(t["act_start_date"] or t["early_start_date"]),
                    "finish": _date(t["act_end_date"] or t["early_end_date"]),
                    "actual_start": _date(t["act_start_date"]),
                    "actual_finish": _date(t["act_end_date"]),
                }
                for t in tables["TASK"]
            ],
            key=lambda a: a["activity_id"],
        ),
        "relationships": sorted(
            [
                {
                    "predecessor": code_of_task[r["pred_task_id"]],
                    "successor": code_of_task[r["task_id"]],
                    "type": r["pred_type"].removeprefix("PR_"),
                    "lag_hours": float(r["lag_hr_cnt"] or 0),
                }
                for r in tables.get("TASKPRED", [])
            ],
            key=lambda r: (r["predecessor"], r["successor"]),
        ),
    }
