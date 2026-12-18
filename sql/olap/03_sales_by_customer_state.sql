SELECT g.state_code,SUM(f.revenue) revenue,COUNT(DISTINCT f.order_id) orders
FROM fact_sales f
JOIN dim_geography g USING(geography_key)
WHERE g.state_code IS NOT NULL AND g.state_code <> 'Unknown'
GROUP BY 1
ORDER BY revenue DESC;
