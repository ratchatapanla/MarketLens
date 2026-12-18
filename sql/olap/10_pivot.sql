PIVOT (SELECT state_code, quarter, revenue FROM fact_sales
JOIN dim_customer USING(customer_key) JOIN dim_date USING(date_key)
WHERE year=2017)
ON quarter IN (1,2,3,4) USING sum(revenue) GROUP BY state_code ORDER BY state_code;
