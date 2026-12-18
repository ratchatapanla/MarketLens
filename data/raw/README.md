# ที่มาของข้อมูล

- Olist — ไฟล์ olist_*_dataset.csv ทั้ง 8 ไฟล์และ product_category_name_translation.csv จาก [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) ภายใต้ [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) เครดิต Olist เก็บไฟล์ดิบตามต้นฉบับ ผลแปลงในโครงการมีการจัดชนิดข้อมูล ทำความสะอาด และรวมยอด
- holidays/public_holidays_2018.json จาก [Nager.Date วันหยุดบราซิล](https://date.nager.at/api/v3/PublicHolidays/2018/BR) ใช้คู่กับวันที่สั่งซื้อปี 2018
- ibge/ibge_population_2018.json จาก [IBGE SIDRA ตาราง 6579](https://apisidra.ibge.gov.br/values/t/6579/n3/all/v/9324/p/2018) ใช้ประชากรประมาณการปี 2018 ตามรัฐใน SQL 12 โดยข้ามแถวหัวตาราง

หลักฐานใน ../staging/extraction_manifest.json ระบุการอ่าน CSV และตรวจ JSON ที่มีอยู่เมื่อ 15 ธันวาคม 2569 ไม่ยืนยันวันดาวน์โหลดครั้งแรก ต้องเติมจากประวัติของผู้ดาวน์โหลดทั้งสามแหล่ง และยืนยันเงื่อนไขใช้ข้อมูลของ IBGE และ Nager.Date ก่อนส่ง

