-- Delivered sales across two states and two quarters
SELECT state_code, quarter, category_name, sum(revenue) AS gross
FROM fact_sales JOIN dim_customer USING(customer_key)
JOIN dim_date USING(date_key) JOIN dim_order_status USING(status_key)
JOIN dim_product USING(product_key)
WHERE year=2018 AND quarter IN (1,2) AND state_code IN ('RJ','SP')
AND status_code='delivered'
GROUP BY ALL ORDER BY 1,2,4 DESC;
