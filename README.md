# MarketLens | CS443

[เปิด Dashboard บน GitHub Pages](https://ratchatapanla.github.io/MarketLens/) หรือเปิด `docs/index.html` ได้โดยตรงโดยไม่ต้องติดตั้ง Python

เวอร์ชัน HTML แสดงข้อมูลสรุปตามปีและสถานะคำสั่งซื้อ ใช้รัฐจากข้อมูลลูกค้าโดยตรง และดาวน์โหลดตารางหมวดสินค้าเป็น CSV ได้ หลังสร้างฐานข้อมูลใหม่ให้รัน `python -m dashboard.export_html` เพื่อสร้าง HTML ใหม่ก่อนเผยแพร่

## การใช้งานแบบ Streamlit และการสร้างฐานข้อมูล

ใช้ Python 3.11 บน Windows เปิด PowerShell ในโฟลเดอร์นี้ ปิด Dashboard ก่อนสร้างฐานข้อมูลใหม่

### เตรียมข้อมูลเมื่อใช้ Git

คลัง Git เก็บโค้ดและรายการข้อมูลต้นทาง โดยแยกไฟล์ข้อมูลและฐานข้อมูลออกจาก Git
ก่อนรัน ให้นำโฟลเดอร์ `data/raw` จากชุดส่งงานมาวางในโปรเจกต์ หรือดาวน์โหลดตาม [ที่มาข้อมูล](data/raw/README.md)
แล้วจัดวางตาม [รายการไฟล์](data/staging/extraction_manifest.json) ดังนี้

- CSV ของ Olist ทั้ง 9 ไฟล์อยู่ใต้ `data/raw/` โดยตรง
- JSON วันหยุดอยู่ที่ `data/raw/holidays/public_holidays_2018.json`
- JSON ประชากรอยู่ที่ `data/raw/ibge/ibge_population_2018.json`

### ติดตั้ง สร้างคลังข้อมูล และเปิด Dashboard

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python run_all.py
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m streamlit run dashboard/app.py
~~~

หากมีฐานข้อมูลจากชุดส่งงานใน database/ecommerce_intelligence.duckdb อยู่แล้ว ใช้สองคำสั่งแรกแล้วเรียกคำสั่งสุดท้ายได้เลย
run_all.py ใช้ไฟล์ใน data/raw และรายการ data/staging/extraction_manifest.json แบบออฟไลน์
สร้างตาราง stg_* พร้อม source_system แล้วส่งสำเนาจากตารางเหล่านี้ให้ขั้นแปลงข้อมูล
ตรวจ DQ และกักรายการผิดปกติ จากนั้นสร้างฐานข้อมูลชั่วคราวด้วยผลการแปลงรอบเดียวกัน
เพิ่ม SCD2, Mart, Aggregate และตรวจยอดก่อนแทนที่ database/ecommerce_intelligence.duckdb
การรันซ้ำจะสร้างโฟลเดอร์ประวัติเพิ่มใน data/processed, staging และ quarantine

- รายละเอียดแหล่งที่มาอยู่ใน data/raw/README.md
- exports มี 3 Fact และ 7 Dimension รวม dim_customer_scd2
- reports/checks.json สรุปจำนวนแถวและยอด BRL รวมค่าส่ง ทุกสถานะ รวมรายการยกเลิก จึงไม่ใช่กำไรหรือยอดรับชำระ
- sql/olap และ reports/olap จับคู่ด้วยชื่อไฟล์ ดูคำอธิบายใน documentation/olap_business_queries.md
- reports/tests.txt เป็นผลทดสอบรอบจัดชุด ใช้ pytest เพื่อทดสอบใหม่
- เอกสาร phase_* อธิบายแต่ละขั้นตามลำดับ คู่มือหลักสำหรับรันทั้งระบบคือไฟล์นี้
- ประวัติ SCD2 เริ่มเมื่อพบที่อยู่ในคำสั่งซื้อ ไม่ยืนยันวันย้ายจริง ดู documentation/phase_3_6_scd2_data_mart.md

