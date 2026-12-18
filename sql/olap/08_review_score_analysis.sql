SELECT d.year,d.month,r.review_score,COUNT(*) review_rows,COUNT(DISTINCT r.order_id) reviewed_orders
FROM fact_review r
JOIN dim_date d ON r.review_date_key=d.date_key
GROUP BY 1,2,3
ORDER BY 1,2,3;
