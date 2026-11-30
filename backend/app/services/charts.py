def determine_chart(columns: list[str], plan: dict) -> dict:
    chart_type = "table"
    x = columns[0] if columns else None
    y = columns[1] if len(columns) > 1 else None
    
    lower_cols = [c.lower() for c in columns]
    intent = plan.get("intent", "").lower()

    has_date = any("date" in c or "time" in c for c in lower_cols)
    num_count = sum(1 for c in lower_cols if any(n in c for n in ["revenue", "cost", "units", "discount", "total", "sum", "count", "avg"]))
    
    if "list" in intent or "distinct" in intent:
        return {"type": "table", "x": x, "y": y}

    if len(columns) == 1:
        chart_type = "kpi"
    elif has_date and num_count >= 1:
        chart_type = "line"
        if "date" not in x.lower():
            x, y = y, x
    elif "share" in intent or "percent" in intent or "donut" in intent:
        chart_type = "donut"
    elif num_count >= 1 and len(columns) >= 2:
        chart_type = "bar"
    elif num_count >= 2:
        chart_type = "scatter"

    return {
        "type": chart_type,
        "x": x,
        "y": y
    }