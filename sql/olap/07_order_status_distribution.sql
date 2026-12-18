SELECT st.status_code,COUNT(DISTINCT f.order_id) orders,SUM(f.revenue) associated_item_revenue
FROM fact_sales f
JOIN dim_order_status st USING(status_key)
GROUP BY 1
ORDER BY orders DESC;
