"""Publish only aggregate values. Run with python -m dashboard.export_html."""
import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]


def collect(con):
    con.execute("""
        CREATE TEMP VIEW items AS
        SELECT d.year AS yr, d.month AS mo, st.status_code AS status, f.order_id,
               f.revenue, f.geography_key, c.customer_unique_id, c.state_code AS state,
               s.seller_key, s.state_code AS seller_state,
               coalesce(nullif(p.category_name_english,''), p.category_name, 'Unknown') AS category
        FROM fact_sales f JOIN dim_date d USING(date_key)
        JOIN dim_customer c USING(customer_key) JOIN dim_product p USING(product_key)
        JOIN dim_seller s USING(seller_key) JOIN dim_order_status st USING(status_key)
    """)
    con.execute("""
        CREATE TEMP VIEW reviews AS
        SELECT d.year AS yr, st.status_code AS status, r.review_score AS score,
               coalesce(r.review_comment_message,'')='' AS missing
        FROM fact_review r JOIN dim_date d ON d.date_key=r.review_date_key
        JOIN dim_order_status st USING(status_key)
    """)
    con.execute("""
        CREATE TEMP VIEW payments AS
        SELECT d.year AS yr, st.status_code AS status, p.payment_type AS method, p.payment_value AS amount
        FROM fact_payment p JOIN dim_date d USING(date_key) JOIN dim_order_status st USING(status_key)
    """)
    results = {}
    years = [row[0] for row in con.execute('SELECT DISTINCT yr FROM items ORDER BY yr').fetchall()]
    states = [row[0] for row in con.execute('SELECT DISTINCT status FROM items ORDER BY status').fetchall()]
    for year in [None] + years:
        for status in [None] + states:
            key = f"{year or '*'}:{status or '*'}"
            where = 'WHERE (? IS NULL OR yr=?) AND (? IS NULL OR status=?)'
            args = [year, year, status, status]
            def query(sql):
                return con.execute(sql.replace('@filter', where), args).fetchall()

            result = {}
            results[key] = result
            result['kpi'] = query("""
                SELECT count(DISTINCT order_id), coalesce(sum(revenue),0), count(*),
                       count(*) FILTER(WHERE geography_key=0), count(DISTINCT customer_unique_id)
                FROM items @filter""")[0]
            result['rating'] = query('SELECT avg(score),count(*),count(*) FILTER(WHERE missing) FROM reviews @filter')[0]
            result['months'] = query('SELECT yr,mo,sum(revenue),count(DISTINCT order_id) FROM items @filter GROUP BY 1,2 ORDER BY 1,2')
            for name, field in [('categories','category'),('states','state'),('statuses','status')]:
                result[name] = query(f'SELECT {field},sum(revenue),count(DISTINCT order_id) FROM items @filter GROUP BY 1 ORDER BY 2 DESC,1')
            result['freq'] = query("""
                SELECT CASE WHEN n=1 THEN '1 ครั้ง' WHEN n=2 THEN '2 ครั้ง'
                       WHEN n<=5 THEN '3–5 ครั้ง' ELSE '6 ครั้งขึ้นไป' END, count(*)
                FROM (SELECT count(DISTINCT order_id) n FROM items @filter GROUP BY customer_unique_id)
                GROUP BY 1 ORDER BY min(n)""")
            result['sellers'] = query("""
                SELECT seller_state,sum(revenue) FROM items @filter
                GROUP BY seller_key,seller_state ORDER BY 2 DESC,seller_key LIMIT 8""")
            result['reviews'] = query('SELECT score,count(*) FROM reviews @filter GROUP BY 1 ORDER BY 1 DESC')
            result['payments'] = query('SELECT method,sum(amount) FROM payments @filter GROUP BY 1 ORDER BY 2 DESC')
            for field in ['categories','states','statuses']:
                if sum(row[1] for row in result[field]) != result['kpi'][1]:
                    raise ValueError((key, field))
            if sum(row[2] for row in result['months']) != result['kpi'][1]:
                raise ValueError(key)
    return dict(years=years, statuses=states, results=results)


if __name__ == '__main__':
    with duckdb.connect(str(ROOT/'database/ecommerce_intelligence.duckdb'),read_only=True) as con:
        data = collect(con)
    template = Path(__file__).with_name('static.html').read_text('utf-8')
    encoded = json.dumps(data, default=float, ensure_ascii=False, allow_nan=False, separators=(',', ':')).replace('<', r'\u003c')
    out = ROOT/'docs/index.html'
    out.parent.mkdir(exist_ok=True)
    out.write_text(template.replace('__MARKETLENS__', encoded), encoding='utf-8')
    print(out, len(data['results']), data['results']['*:*']['kpi'])
