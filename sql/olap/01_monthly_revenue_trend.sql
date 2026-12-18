SELECT d.year,d.month,d.month_name,SUM(f.revenue) gross_item_freight_revenue,COUNT(*) order_items,COUNT(DISTINCT f.order_id) orders
FROM fact_sales f
JOIN dim_date d USING(date_key)
GROUP BY 1,2,3
ORDER BY 1,2;
