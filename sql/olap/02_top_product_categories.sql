SELECT p.category_name,p.category_name_english,SUM(f.revenue) revenue,COUNT(*) order_items
FROM fact_sales f
JOIN dim_product p USING(product_key)
GROUP BY 1,2
ORDER BY revenue DESC
LIMIT 10;
