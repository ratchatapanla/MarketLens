from pathlib import Path
import json


def publish(db, counts, stats):
    out = Path('exports')
    out.mkdir(exist_ok=True)
    olap = Path('reports/olap')
    olap.mkdir(exist_ok=True, parents=True)
    totals = {}
    for table, expr in [('stg_order_items', 'price::decimal(16,2)+freight_value::decimal(16,2)'),
                        ('fact_sales', 'revenue'), ('mart_sales_detail','gross_revenue'),
                        ('agg_monthly_category_sales','gross_revenue')]:
        totals[table] = db.execute(f'SELECT sum({expr}) FROM {table}').fetchone()[0]
    if len(set(totals.values())) != 1:
        raise ValueError(totals)
    results = {}
    for sql in sorted(Path('sql/olap').glob('*.sql')):
        query = sql.read_text('utf-8-sig').strip().rstrip(';')
        db.execute(f"COPY ({query}) TO '{olap}/{sql.stem}.csv' (HEADER)")
        results[sql.stem] = db.execute(f'SELECT count(*) FROM ({query})').fetchone()[0]
    if len(results) < 8 or not all(results.values()) or results['12_population'] != 27:
        raise ValueError(results)
    tables = db.execute("""SELECT table_name FROM information_schema.tables
        WHERE table_type='BASE TABLE' AND regexp_matches(table_name,'^(dim|fact)_')""").fetchall()
    if len(tables) != 10:
        raise ValueError(tables)
    for table, in tables:
        db.execute(f"COPY {table} TO '{out}/{table}.csv' (HEADER)")
    Path('reports/checks.json').write_text(json.dumps(dict(staging=counts, scd_mart=stats,
        gross_brl=totals, olap_rows=results), indent=2, default=str), 'utf8')

