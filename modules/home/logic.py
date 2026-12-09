"""UI-free helpers for the home page."""


def engine_rows(ctx) -> list[dict]:
    rows = []
    for name in ctx.available_engines:
        eng = ctx.engine(name)
        row = {"engine": name, "version": eng.version()}
        if not hasattr(eng, "verify_database"):
            row["database lock"] = "n/a (uses the SQLite table)"
        else:
            try:
                eng.verify_database()
                row["database lock"] = "ok"
            except Exception as exc:  # display only
                row["database lock"] = f"ERROR: {exc}"
        rows.append(row)
    return rows
