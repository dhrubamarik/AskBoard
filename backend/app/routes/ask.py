import json
import re
import time

import duckdb
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.user import User
from ..models.dataset import Dataset
from ..models.conversation import Conversation, Message, QueryLog
from ..schemas.ask import AskRequest
from ..core.deps import get_current_user
from ..services import planner, sql_guard, executor, insights, anomalies, forecast
from app.services.explain import build_explainer
from app.services.recommend import build_recommendations

router = APIRouter(prefix="/api/conversations", tags=["ask"])

NUMERIC_SAMPLE = 12
FORECAST_MIN = 12
MAX_GROUP_VALUES = 12

def _humanize(name):
    return str(name).replace("_", " ").strip().capitalize()

_DB_ERROR_HINTS = (
    (
        "invalid timestamp field format",
        "The date column in this file is stored as text the database cannot read "
        "directly. Run the date repair script, then ask again.",
    ),
    ("no such column", "That column does not exist in this dataset."),
    ("binder error", "That question needs a column this dataset does not have."),
)


def _friendly_error(exc: Exception) -> str:
    text = str(exc).lower()
    for needle, message in _DB_ERROR_HINTS:
        if needle in text:
            return message
    return "I could not run that query against this data."

def _fmt(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (int, float)):
        if float(value).is_integer():
            return f"{int(value):,}"
        return f"{value:,.2f}"
    return str(value)


def _fmt_period(value):
    if value is None:
        return ""
    text = str(value)
    try:
        stamp = pd.to_datetime(text, format="mixed")
    except Exception:
        return text

    if stamp.hour != 0 or stamp.minute != 0 or stamp.second != 0:
        return stamp.strftime("%d %b %Y %H:%M")
    if stamp.day == 1:
        return stamp.strftime("%b %Y")
    return stamp.strftime("%d %b %Y")


def _is_numeric_series(values):
    count = 0
    for value in values:
        if value is None:
            continue
        if isinstance(value, bool):
            return False
        if not isinstance(value, (int, float)):
            return False
        count += 1
        if count >= NUMERIC_SAMPLE:
            break
    return count > 0


def _is_date_series(values):
    sample = [v for v in values if v is not None][:NUMERIC_SAMPLE]
    if len(sample) < 2:
        return False
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in sample):
        return False
    try:
        parsed = pd.to_datetime(pd.Series(sample), format="mixed", errors="raise")
        return bool(parsed.notna().all())
    except Exception:
        return False


def _column_values(result, index):
    return [row[index] for row in result["rows"]]


def _choose_chart(result, plan):
    columns = result["columns"]
    rows = result["rows"]

    if not columns or not rows:
        return {"type": "table", "x": None, "y": None}

    if len(columns) == 1:
        values = _column_values(result, 0)
        if len(rows) == 1 and _is_numeric_series(values):
            return {"type": "kpi", "x": None, "y": columns[0]}
        return {"type": "table", "x": columns[0], "y": None}

    date_idx = []
    numeric_idx = []
    other_idx = []

    for index in range(len(columns)):
        values = _column_values(result, index)
        if _is_date_series(values):
            date_idx.append(index)
        elif _is_numeric_series(values):
            numeric_idx.append(index)
        else:
            other_idx.append(index)

    hint = str(plan.get("chart_hint") or "").lower()
    intent = str(plan.get("intent") or "").lower()

    if date_idx and numeric_idx:
        spec = {
            "type": "line",
            "x": columns[date_idx[0]],
            "y": columns[numeric_idx[0]],
        }
        if other_idx:
            groups = {
                str(value)
                for value in _column_values(result, other_idx[0])
                if value is not None
            }
            if 1 < len(groups) <= MAX_GROUP_VALUES:
                spec["group"] = columns[other_idx[0]]
        return spec

    if numeric_idx and other_idx:
        x_index = other_idx[0]
        y_index = numeric_idx[0]
        distinct = len({str(v) for v in _column_values(result, x_index) if v is not None})

        wants_share = any(token in hint for token in ("donut", "pie", "share")) or any(
            token in intent for token in ("share", "percent", "donut")
        )

        if wants_share and 1 < distinct <= 6:
            return {"type": "donut", "x": columns[x_index], "y": columns[y_index]}

        return {"type": "bar", "x": columns[x_index], "y": columns[y_index]}

    if len(numeric_idx) >= 2:
        return {"type": "scatter", "x": columns[numeric_idx[0]], "y": columns[numeric_idx[1]]}

    return {"type": "table", "x": columns[0], "y": None}

def _plural(word):
    if word.endswith("y") and len(word) > 1 and word[-2] not in "aeiou":
        return word[:-1] + "ies"
    return word + "s"

def _series(result, chart_spec):
    """Return [(label, value), ...] with one point per x value.

    When the result carries a category column as well as a period and a
    metric, rows are summed per period. Without this a result ordered by
    category then period draws one line that jumps between groups, and any
    anomaly or forecast built from it describes a series that does not exist.
    """
    columns = result["columns"]
    x_name = chart_spec.get("x")
    y_name = chart_spec.get("y")
    if x_name not in columns or y_name not in columns:
        return []

    x_index = columns.index(x_name)
    y_index = columns.index(y_name)

    totals = {}
    labels = {}
    for row in result["rows"]:
        value = row[y_index]
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            continue
        label = row[x_index]
        if label is None:
            continue
        key = str(label)
        totals[key] = totals.get(key, 0.0) + float(value)
        labels.setdefault(key, label)

    try:
        ordered = sorted(
            labels, key=lambda key: pd.to_datetime(labels[key], format="mixed")
        )
    except Exception:
        ordered = list(labels)

    return [(labels[key], totals[key]) for key in ordered]

def _chart_copy(chart_spec, result):
    kind = chart_spec.get("type")
    x_name = chart_spec.get("x")
    y_name = chart_spec.get("y")
    columns = result["columns"]

    if kind == "kpi" and y_name in columns:
        index = columns.index(y_name)
        value = result["rows"][0][index]
        return _humanize(y_name), f"{_humanize(y_name)} is {_fmt(value)}."

    if kind == "table":
        return "Result", f"{result['row_count']} row(s) returned."

    if x_name not in columns or y_name not in columns:
        return "Result", None

    x_index = columns.index(x_name)
    y_index = columns.index(y_name)
    pairs = [
        (row[x_index], row[y_index])
        for row in result["rows"]
        if isinstance(row[y_index], (int, float)) and not isinstance(row[y_index], bool)
    ]

    title = f"{_humanize(y_name)} by {_humanize(x_name)}"
    group_name = chart_spec.get("group")
    if group_name:
        title += f", all {_plural(_humanize(group_name).lower())} combined"

    if kind == "line":
        pairs = _series(result, chart_spec)
    else:
        pairs = [
            (row[x_index], row[y_index])
            for row in result["rows"]
            if isinstance(row[y_index], (int, float))
            and not isinstance(row[y_index], bool)
        ]

    if not pairs:
        return title, None

    if kind == "line":
        peak = max(pairs, key=lambda pair: pair[1])
        low = min(pairs, key=lambda pair: pair[1])
        takeaway = (
            f"Highest at {_fmt_period(peak[0])} with {_fmt(peak[1])}. "
            f"Lowest at {_fmt_period(low[0])} with {_fmt(low[1])}."
        )
        if group_name:
            takeaway = (
                f"Totals across all {_plural(_humanize(group_name).lower())}. "
                + takeaway
            )
        return title, takeaway

    if kind in ("bar", "donut"):
        peak = max(pairs, key=lambda pair: pair[1])
        takeaway = (
            f"Largest: {peak[0]} at {_fmt(peak[1])} across {len(pairs)} group(s)."
        )
        return title, takeaway

    if kind == "scatter":
        return title, f"{len(pairs)} point(s) plotted."

    return title, None


def _no_match_message(dataset, plan):
    filters = plan.get("filters") or []
    if not filters:
        return "The query returned no rows. Try a wider date range or a different grouping."

    parts = []

    for entry in filters:
        text = str(entry).strip()
        match = re.match(
            r"^LOWER\(([A-Za-z_][A-Za-z0-9_]*)\)\s*=\s*LOWER\(['\"]([^'\"]*)['\"]\)$",
            text,
        )
        if not match:
            match = re.match(
                r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*['\"]([^'\"]*)['\"]$",
                text,
            )
        if not match:
            parts.append(f"No rows matching {text}.")
            continue

        column, value = match.group(1), match.group(2)

        try:
            conn = duckdb.connect(dataset.duckdb_path, read_only=True)
            try:
                rows = conn.execute(
                    f'SELECT DISTINCT "{column}" FROM data '
                    f'WHERE "{column}" IS NOT NULL LIMIT 10'
                ).fetchall()
            finally:
                conn.close()
            choices = [str(row[0]) for row in rows]
        except Exception:
            choices = []

        if choices:
            parts.append(
                f"No rows where {column} = {value}. "
                f"Values in the data: {', '.join(choices)}."
            )
        else:
            parts.append(f"No rows where {column} = {value}.")

    return " ".join(parts) if parts else (
        "The query returned no rows. Try a wider date range or a different grouping."
    )


@router.post("")
def create_conversation(dataset_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    dataset = db.scalar(select(Dataset).where(Dataset.id == dataset_id, Dataset.user_id == current_user.id))
    if not dataset:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Dataset not found."})

    conv = Conversation(user_id=current_user.id, dataset_id=dataset_id, title=f"Chat with {dataset.name}")
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return {"id": conv.id}

@router.get("")
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = db.execute(
        select(Conversation, Dataset.name)
        .join(Dataset, Dataset.id == Conversation.dataset_id)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.created_at.desc())
    ).all()
    return [
        {
            "id": conv.id,
            "title": conv.title,
            "dataset_id": conv.dataset_id,
            "dataset_name": name,
            "created_at": conv.created_at.isoformat() if conv.created_at else None,
        }
        for conv, name in rows
    ]


@router.patch("/{conversation_id}")
def rename_conversation(
    conversation_id: int,
    body: dict,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
    )
    if not conv:
        raise HTTPException(
            status_code=404,
            detail={"code": "not_found", "message": "Conversation not found."},
        )

    title = str(body.get("title") or "").strip()
    if not title:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid", "message": "A title is required."},
        )

    conv.title = title[:120]
    db.commit()
    return {"id": conv.id, "title": conv.title}


@router.delete("/{conversation_id}")
def delete_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
        )
    )
    if not conv:
        raise HTTPException(
            status_code=404,
            detail={"code": "not_found", "message": "Conversation not found."},
        )

    db.query(Message).filter(
        Message.conversation_id == conv.id
    ).delete(synchronize_session=False)
    db.delete(conv)
    db.commit()
    return {"ok": True}

@router.get("/{conversation_id}")
def get_conversation(conversation_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    conv = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == current_user.id))
    if not conv:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Conversation not found."})

    messages = []
    for m in conv.messages:
        messages.append({
            "id": m.id,
            "role": m.role,
            "text": m.text,
            "plan": json.loads(m.plan_json) if m.plan_json else None,
            "sql": m.sql_text,
            "dashboard": json.loads(m.dashboard_json) if m.dashboard_json else None,
        })
    return {"id": conv.id, "dataset_id": conv.dataset_id, "messages": messages}


@router.post("/{conversation_id}/ask")
def ask(conversation_id: int, payload: AskRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    conv = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == current_user.id))
    if not conv:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Conversation not found."})

    dataset = db.scalar(select(Dataset).where(Dataset.id == conv.dataset_id, Dataset.user_id == current_user.id))
    if not dataset:
        raise HTTPException(status_code=404, detail={"code": "not_found", "message": "Dataset not found."})

    columns = [{"name": c.name, "type": c.type} for c in dataset.columns]

    db.add(Message(conversation_id=conv.id, role="user", text=payload.question))
    db.commit()

    def event_stream():
        start_time = time.time()

        def emit(obj):
            return json.dumps(obj, default=str) + "\n"

        def record(status, message_text):
            db.add(Message(conversation_id=conv.id, role="assistant", text=message_text))
            db.add(QueryLog(
                user_id=current_user.id,
                dataset_id=dataset.id,
                question=payload.question,
                status=status,
                duration_ms=int((time.time() - start_time) * 1000),
            ))
            db.commit()

        yield emit({"step": "understanding"})
        time.sleep(0.2)

        last_msg = db.scalar(
            select(Message)
            .where(
                Message.conversation_id == conv.id,
                Message.role == "assistant",
                Message.plan_json.isnot(None),
            )
            .order_by(Message.id.desc())
            .limit(1)
        )
        last_plan = json.loads(last_msg.plan_json) if last_msg and last_msg.plan_json else None

        plan = planner.create_plan(dataset.id, payload.question, columns, last_plan=last_plan)
        if not plan or "error" in plan:
            msg = plan.get("error", "Could not understand the question.") if plan else "Could not understand the question."
            record("refused", msg)
            yield emit({"status": "refused", "message": msg})
            return

        yield emit({"step": "finding_columns"})
        time.sleep(0.2)

        yield emit({"step": "running_query"})
        sql = planner.generate_sql(dataset.id, plan, columns)

        if not sql or sql == "REFUSED":
            msg = "I cannot answer that from the data."
            record("refused", msg)
            yield emit({"status": "refused", "message": msg})
            return

        if sql.startswith("REFUSED:"):
            reason = sql.replace("REFUSED:", "").strip()
            record("refused", reason)
            yield emit({"status": "refused", "message": reason})
            return

        valid, checked_sql = sql_guard.validate_sql(sql)
        if not valid:
            msg = f"Query blocked: {checked_sql}"
            record("error", msg)
            yield emit({"status": "error", "message": msg})
            return

        try:
            result = executor.execute_query(dataset.duckdb_path, checked_sql)
        except Exception as exc:
            retry_sql = planner.generate_sql(dataset.id, plan, columns, retry_error=str(exc))
            if not retry_sql:
                msg = "The query failed and a retry could not be built."
                record("error", msg)
                yield emit({"status": "error", "message": msg})
                return

            valid, retry_checked = sql_guard.validate_sql(retry_sql)
            if not valid:
                msg = f"Retry blocked: {retry_checked}"
                record("error", msg)
                yield emit({"status": "error", "message": msg})
                return

            try:
                result = executor.execute_query(dataset.duckdb_path, retry_checked)
                checked_sql = retry_checked
            except Exception as second:
                msg = f"Query failed: {str(second)}"
                record("error", msg)
                yield emit({"status": "error", "message": msg})
                return

        if result["row_count"] == 0:
            msg = _no_match_message(dataset, plan)
            record("refused", msg)
            yield emit({"status": "refused", "message": msg})
            return

        yield emit({"step": "building_charts"})
        time.sleep(0.2)

        chart_spec = _choose_chart(result, plan)
        title, takeaway = _chart_copy(chart_spec, result)
        summary_text = insights.generate_summary(payload.question, result["columns"], result["rows"])

        anomaly_cards = []
        forecast_data = None
        forecast_note = None

        x_name = chart_spec.get("x")
        y_name = chart_spec.get("y")

        if chart_spec.get("type") == "line":
            series = _series(result, chart_spec)
            dates = [pair[0] for pair in series]
            values = [pair[1] for pair in series]

            if len(dates) < FORECAST_MIN:
                forecast_note = (
                    f"A forecast needs at least {FORECAST_MIN} time points. "
                    f"This result has {len(dates)}."
                )
            else:
                try:
                    anomaly_cards = anomalies.detect_anomalies(dates, values) or []
                except Exception:
                    anomaly_cards = []

                try:
                    forecast_data = forecast.forecast_next_periods(
                        dates, values, metric_label=_humanize(y_name)
                    )
                except Exception:
                    forecast_data = None

                if not forecast_data:
                    forecast_note = (
                        "A forecast could not be built for this series. "
                        "It may be too short or too irregular."
                    )

        chart_columns = result["columns"]
        chart_rows = result["rows"]
        if chart_spec.get("type") == "line" and chart_spec.get("group"):
            chart_columns = [chart_spec["x"], chart_spec["y"]]
            chart_rows = [
                [label, round(value, 2)]
                for label, value in _series(result, chart_spec)
            ]

        chart_columns = result["columns"]
        chart_rows = result["rows"]
        if chart_spec.get("type") == "line" and chart_spec.get("group"):
            x_index = result["columns"].index(chart_spec["x"])
            y_index = result["columns"].index(chart_spec["y"])
            totals = {}
            for row in result["rows"]:
                value = row[y_index]
                if not isinstance(value, (int, float)) or isinstance(value, bool):
                    continue
                key = row[x_index]
                if key is None:
                    continue
                totals[key] = totals.get(key, 0.0) + float(value)
            chart_columns = [chart_spec["x"], chart_spec["y"]]
            chart_rows = [[key, round(total, 2)] for key, total in totals.items()]
            try:
                chart_rows.sort(key=lambda pair: pd.to_datetime(pair[0], format="mixed"))
            except Exception:
                chart_rows.sort(key=lambda pair: str(pair[0]))
             
        dashboard_data = {
            "title": title,
            "summary": summary_text,
            "kpis": [],
            "charts": [{
                "id": "chart-1",
                "type": chart_spec.get("type"),
                "title": title,
                "takeaway": takeaway,
                "x": chart_spec.get("x"),
                "y": chart_spec.get("y"),
                "y_label": _humanize(y_name) if y_name else None,
                "columns": chart_columns,
                "rows": chart_rows,
            }],
            "anomalies": anomaly_cards,
            "forecast": forecast_data,
            "forecast_note": forecast_note,
            "meta": {
                "plan": plan,
                "sql": checked_sql,
                "row_count": result["row_count"],
                "duration_ms": result["duration_ms"],
            },
        }
        insight_payload = {
            "columns": result["columns"],
            "rows": result["rows"],
            "charts": dashboard_data["charts"],
            "anomalies": dashboard_data["anomalies"],
            "forecast": dashboard_data["forecast"],
        }
        explainer = build_explainer(insight_payload)
        if explainer is not None:
            dashboard_data["explainer"] = explainer
            insight_payload["explainer"] = explainer

        recommendations = build_recommendations(insight_payload)
        if recommendations:
            dashboard_data["recommendations"] = recommendations

        db.add(Message(
            conversation_id=conv.id,
            role="assistant",
            text=f"Showing results for: {payload.question}",
            plan_json=json.dumps(plan),
            sql_text=checked_sql,
            dashboard_json=json.dumps(dashboard_data, default=str),
        ))
        db.add(QueryLog(
            user_id=current_user.id,
            dataset_id=dataset.id,
            question=payload.question,
            status="ok",
            duration_ms=int((time.time() - start_time) * 1000),
        ))
        db.commit()

        yield emit({"status": "ok", "dashboard": dashboard_data})

    return StreamingResponse(event_stream(), media_type="application/x-ndjson")