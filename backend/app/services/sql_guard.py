import sqlglot
from sqlglot import exp

FORBIDDEN_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "read_json", "glob",
    "attach", "copy", "install", "load", "pragma"
}

def validate_sql(sql: str) -> tuple[bool, str]:
    try:
        expressions = sqlglot.parse(sql, read="duckdb")
    except Exception as e:
        return False, f"Could not parse SQL: {str(e)}"

    if len(expressions) != 1:
        return False, "Exactly one statement is allowed."
    
    expr = expressions[0]

    if not isinstance(expr, exp.Select):
        return False, "Only SELECT statements are allowed."

    for table in expr.find_all(exp.Table):
        if table.name.lower() != "data":
            return False, f"Table '{table.name}' is not allowed. Only 'data' is permitted."

    for func in expr.find_all(exp.Func):
        if func.sql_name().lower() in FORBIDDEN_FUNCTIONS:
            return False, f"Function '{func.sql_name()}' is blocked for security reasons."

    # Force a limit if missing
    if not expr.args.get("limit"):
        expr = expr.limit(5000)
        sql = expr.sql(dialect="duckdb")

    return True, sql