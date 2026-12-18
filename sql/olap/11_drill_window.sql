-- Drill down from annual total to quarter and month
SELECT year, quarter, month, sum(revenue) AS gross,
sum(sum(revenue)) OVER (PARTITION BY year ORDER BY quarter, month) AS ytd
FROM fact_sales JOIN dim_date USING(date_key)
GROUP BY year,quarter,month ORDER BY 1,2,3;
