-- Jan-Jun 2018 only. Map IBGE federation codes to postal abbreviations.
WITH states(code,uf) AS (VALUES ('11','RO'),
('12','AC'),
('13','AM'),
('14','RR'),
('15','PA'),
('16','AP'),
('17','TO'),
('21','MA'),
('22','PI'),
('23','CE'),
('24','RN'),
('25','PB'),
('26','PE'),
('27','AL'),
('28','SE'),
('29','BA'),
('31','MG'),
('32','ES'),
('33','RJ'),
('35','SP'),
('41','PR'),
('42','SC'),
('43','RS'),
('50','MS'),
('51','MT'),
('52','GO'),
('53','DF')),
sales AS (SELECT state_code, sum(revenue) AS gross FROM fact_sales
JOIN dim_customer USING(customer_key) JOIN dim_date USING(date_key)
WHERE year=2018 AND month BETWEEN 1 AND 6 GROUP BY state_code)
SELECT uf, D1N AS state_name, V::BIGINT AS population, gross,
round(gross*100000/V::BIGINT,2) AS brl_per_100k
FROM stg_ibge_population_2018 JOIN states ON D1C=code
JOIN sales ON state_code=uf ORDER BY brl_per_100k DESC;
