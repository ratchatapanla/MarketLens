SELECT c.customer_unique_id,c.city AS customer_city,c.state_code AS customer_state,COUNT(DISTINCT f.order_id) orders,COUNT(*) items,SUM(f.revenue) gross_spend
FROM fact_sales f
JOIN dim_customer c USING(customer_key)
GROUP BY 1,2,3
ORDER BY gross_spend DESC
LIMIT 20;
