"""Interactive Streamlit BI dashboard backed by the existing read-only DuckDB."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard import charts, data_access
from dashboard.styles import CSS


PROJECT_NAME = "MarketLens"
DASHBOARD_SUBTITLE = "E-Commerce Analytics & Intelligence Platform"

st.set_page_config(page_title=PROJECT_NAME, page_icon="🌿", layout="wide", initial_sidebar_state="expanded")
st.markdown(CSS, unsafe_allow_html=True)


@st.cache_data(ttl=300, show_spinner=False)
def load_filter_metadata():
    return data_access.date_bounds(), data_access.filter_options()


def show_error(exc: Exception) -> None:
    st.error(f"ไม่สามารถอ่านข้อมูลจาก DuckDB ได้: {exc}")
    st.info("ตรวจว่าไฟล์ `database/ecommerce_intelligence.duckdb` มีอยู่และ schema เป็น Phase 3.4 จากนั้นลองรีเฟรชหน้า")


def fetch(label, function, *args):
    try:
        with st.spinner(label):
            return function(*args)
    except Exception as exc:  # Render a friendly state while preserving the exception detail.
        st.error(f"โหลดส่วนนี้ไม่สำเร็จ: {exc}")
        return None


def money(value) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"R$ {float(value):,.2f}"


def as_int(value) -> int:
    return int(value or 0) if not pd.isna(value) else 0


def chart_or_empty(frame, builder, title: str) -> None:
    if frame is None:
        return
    if frame.empty:
        st.info("ไม่มีข้อมูลสำหรับตัวกรองที่เลือก")
    st.plotly_chart(builder(frame), width="stretch", theme=None, key=title)


def page_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"<div class='hero'><h1>{PROJECT_NAME}</h1><p>{DASHBOARD_SUBTITLE}</p>"
        f"<h2>{title}</h2><p>{subtitle}</p></div>",
        unsafe_allow_html=True,
    )


try:
    data_access.check_schema()
    (min_date, max_date), options = load_filter_metadata()
except Exception as exc:
    st.title(PROJECT_NAME)
    show_error(exc)
    st.stop()


with st.sidebar:
    st.markdown(f"## 🌿 {PROJECT_NAME}")
    st.caption(DASHBOARD_SUBTITLE)
    page = st.radio("Dashboard", ["Executive Overview", "Sales & Product Analytics", "Customer & Seller Analytics", "Geography & Data Quality"], label_visibility="collapsed")
    st.markdown("### ตัวกรอง")
    selected_dates = st.date_input("ช่วงวันที่", value=(pd.Timestamp(min_date).date(), pd.Timestamp(max_date).date()), min_value=pd.Timestamp(min_date).date(), max_value=pd.Timestamp(max_date).date())
    if isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 2:
        start_date, end_date = selected_dates
    elif isinstance(selected_dates, (tuple, list)) and len(selected_dates) == 1:
        start_date = end_date = selected_dates[0]
    else:
        start_date = end_date = selected_dates
    selected_categories = st.multiselect("หมวดหมู่สินค้า", options["categories"], help="ไม่เลือกเพื่อแสดงทุกหมวดหมู่")
    selected_statuses = st.multiselect("สถานะคำสั่งซื้อ", options["statuses"], help="ไม่เลือกเพื่อแสดงทุกสถานะ")
    selected_states = st.multiselect("รัฐของลูกค้า", options["states"], help="Unknown แสดงรายการที่ระบุรัฐไม่ได้อย่างโปร่งใส")
    st.caption("เชื่อมต่อ DuckDB แบบ read-only · Sales/Payment ใช้วันซื้อ; Review ใช้วันสร้างรีวิว · ไม่ JOIN facts ตรงกัน")

filters = {"start_date": start_date, "end_date": end_date, "categories": selected_categories, "statuses": selected_statuses, "states": selected_states}
st.caption(f"วันที่ข้อมูลใน Warehouse: {pd.Timestamp(min_date).date():%d %b %Y} – {pd.Timestamp(max_date).date():%d %b %Y}")
st.markdown("<div class='notice'>Gross Revenue = price + freight_value (รายได้รวมสินค้าและค่าขนส่ง ไม่ใช่กำไร) · quantity = 1 ต่อ order item row ตาม source grain ไม่ใช่จำนวนสินค้าจริง</div>", unsafe_allow_html=True)


if page == "Executive Overview":
    page_header("Executive Overview", "ภาพรวมยอดขาย ลูกค้า และแนวโน้มรายเดือน")
    kpis = fetch("กำลังคำนวณ KPI…", data_access.sales_kpis, filters)
    if kpis is not None:
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Total Orders", f"{as_int(kpis['total_orders']):,}")
        k2.metric("Gross Revenue", money(kpis["gross_revenue"]))
        k3.metric("Average Order Value", money(kpis["average_order_value"]))
        score = kpis["average_review_score"]
        k4.metric("Average Review Score", f"{float(score):.2f} / 5" if score is not None and not pd.isna(score) else "—")
        st.caption(f"ยอดขายในตัวกรองนี้มี {as_int(kpis['sales_rows']):,} order item rows; AOV คำนวณจาก Gross Revenue ÷ orders ที่มีรายการสินค้า")
    monthly = fetch("กำลังโหลดแนวโน้มรายเดือน…", data_access.monthly_sales, filters)
    chart_or_empty(monthly, charts.monthly_trend, "overview_monthly_sales")

elif page == "Sales & Product Analytics":
    page_header("Sales & Product Analytics", "สำรวจรายได้รวมตามหมวดสินค้า เดือน และสถานะคำสั่งซื้อ")
    left, right = st.columns((1.35, 1))
    with left:
        categories = fetch("กำลังจัดอันดับหมวดสินค้า…", data_access.revenue_by_category, filters, 12)
        chart_or_empty(categories, lambda df: charts.category_revenue(df, "Top product categories by gross revenue"), "sales_categories")
    with right:
        statuses = fetch("กำลังสรุปสถานะ…", data_access.status_distribution, filters)
        chart_or_empty(statuses, charts.status_donut, "sales_status")
    monthly = fetch("กำลังโหลดรายเดือน…", data_access.monthly_sales, filters)
    chart_or_empty(monthly, charts.monthly_trend, "sales_monthly")
    all_categories = fetch("กำลังโหลดตารางหมวดสินค้า…", data_access.revenue_by_category, filters)
    if all_categories is not None and not all_categories.empty:
        st.subheader("Category detail")
        st.dataframe(all_categories.rename(columns={"category": "Category", "gross_revenue": "Gross Revenue (BRL)", "order_items": "Order item rows"}), width="stretch", hide_index=True)

elif page == "Customer & Seller Analytics":
    page_header("Customer & Seller Analytics", "พฤติกรรมการซื้อ ประสิทธิภาพผู้ขาย รีวิว และวิธีชำระเงิน")
    left, right = st.columns(2)
    customers = fetch("กำลังวิเคราะห์รูปแบบการซื้อ…", data_access.customer_insights, filters)
    with left:
        chart_or_empty(customers, charts.customer_frequency, "customer_frequency")
    sellers = fetch("กำลังจัดอันดับผู้ขาย…", data_access.seller_performance, filters)
    with right:
        chart_or_empty(sellers, charts.seller_revenue, "seller_performance")
    left, right = st.columns(2)
    reviews = fetch("กำลังสรุปคะแนนรีวิว…", data_access.review_distribution, filters)
    with left:
        chart_or_empty(reviews, charts.review_distribution, "review_distribution")
    payments = fetch("กำลังสรุปวิธีชำระเงิน…", data_access.payment_methods, filters)
    with right:
        chart_or_empty(payments, charts.payment_methods, "payment_methods")
    st.caption("Payment และ Review คง grain แยกจาก Sales; ใช้ EXISTS กับรายการ order ที่ผ่านตัวกรอง จึงไม่ทำให้ measures ของ fact_sales ถูกคูณ")

else:
    page_header("Geography & Data Quality", "แสดงความครอบคลุมของภูมิศาสตร์และข้อจำกัดของแหล่งข้อมูลอย่างชัดเจน")
    quality = fetch("กำลังตรวจสอบคุณภาพข้อมูล…", data_access.quality_indicators, filters)
    if quality is not None:
        st.markdown(f"<div class='warning'><b>Geography coverage:</b> จากทั้งหมด {as_int(quality['sales_rows']):,} sales rows ระบุ geography ได้ {quality['geography_coverage_percent']:.4f}% และมี Unknown {as_int(quality['unknown_geo_rows']):,} rows ({100-quality['geography_coverage_percent']:.4f}%). ค่าฐานทั้ง Warehouse คือ 112,372 จาก 112,650 rows หรือ 99.7532% Unknown. กราฟรัฐด้านล่างแสดงเฉพาะยอดขายที่ระบุรัฐได้ จึงไม่แทนยอดขายทั้งหมด</div>", unsafe_allow_html=True)
        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Unknown Geography", f"{as_int(quality['unknown_geo_rows']):,}", f"{100-quality['geography_coverage_percent']:.4f}% of filtered sales rows")
        q2.metric("Resolved Geography Coverage", f"{quality['geography_coverage_percent']:.4f}%")
        q3.metric("Holiday Flag Known", f"{quality['holiday_known_percent']:.1f}%", help="Nager.Date มี coverage ปี 2018 เท่านั้น; วันที่นอกปีนั้นเป็น Unknown")
        q4.metric("Reviews without comment text", f"{as_int(quality['missing_review_text_rows']):,}", f"{quality['review_missing_text_percent']:.1f}% of scoped review records")
        st.caption(f"Products without English translation: {as_int(quality['unmatched_product_translation_rows']):,} / {as_int(quality['products']):,}; source category text remains available. Holiday flag is Unknown for {as_int(quality['holiday_unknown_rows']):,} filtered sales rows.")
    states = fetch("กำลังสรุปยอดขายตามรัฐ…", data_access.geography_sales, filters)
    if states is not None:
        known = states[states.sales_state != "Unknown"]
        unknown = states[states.sales_state == "Unknown"]
        left, right = st.columns((1.4, 1))
        with left:
            chart_or_empty(known, charts.state_revenue, "sales_by_state")
            st.caption("ยอดในกราฟนี้รวมเฉพาะ resolved customer states; Unknown Geography แสดงแยก ไม่ได้กระจายหรือประมาณยอดให้รัฐใด")
        with right:
            chart_or_empty(states, charts.geography_coverage, "geography_coverage")
        if not unknown.empty:
            row = unknown.iloc[0]
            st.metric("Unknown geography gross revenue", money(row.gross_revenue), f"{as_int(row.sales_rows):,} sales rows")
        if states.empty:
            st.info("ไม่มีข้อมูลภูมิศาสตร์สำหรับตัวกรองที่เลือก")

st.divider()
st.caption("MarketLens · DuckDB Star Schema · order-item grain for sales")
