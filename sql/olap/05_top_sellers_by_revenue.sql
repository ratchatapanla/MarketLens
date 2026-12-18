SELECT s.seller_id,s.city AS seller_city,s.state_code AS seller_state,SUM(f.revenue) revenue,COUNT(*) items
FROM fact_sales f
JOIN dim_seller s USING(seller_key)
GROUP BY 1,2,3
ORDER BY revenue DESC
LIMIT 10;
