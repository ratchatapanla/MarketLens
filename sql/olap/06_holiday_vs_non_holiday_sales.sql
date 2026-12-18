SELECT COALESCE(CAST(d.is_public_holiday AS VARCHAR),'Unknown') holiday_flag,SUM(f.revenue) revenue,COUNT(*) items,COUNT(DISTINCT f.order_id) orders
FROM fact_sales f
JOIN dim_date d USING(date_key)
WHERE d.year=2018
GROUP BY 1
ORDER BY 1;
