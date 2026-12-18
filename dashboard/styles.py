"""Accessible organic marketplace typography and color system."""

CSS = """
<style>
  :root {
    --primary-text:#183D32;
    --secondary-text:#52665D;
    --body-text:#263B33;
    --sidebar-bg:#F0F7F1;
    --card-bg:#FFFFFF;
    --border:#D5E3D9;
    --leaf:#276749;
    --active-bg:#DCEFE2;
    --active-border:#70A985;
  }
  html, body, [class*="css"], .stApp { color:var(--body-text); font-family:Inter,"Noto Sans Thai","Segoe UI",sans-serif; }
  .stApp { background:linear-gradient(180deg,#F7FAF7 0%,#FFFFFF 32%); }
  h1,h2,h3,h4,h5,h6 { color:var(--primary-text) !important; letter-spacing:-.02em; }
  p, li, label, small, [data-testid="stMarkdownContainer"] { color:var(--body-text); }
  [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] * { color:var(--secondary-text) !important; font-size:.9rem; line-height:1.5; overflow-wrap:anywhere; }

  /* Sidebar text, navigation, filters and BaseWeb select/date controls. */
  [data-testid="stSidebar"] { background:var(--sidebar-bg); border-right:1px solid var(--border); }
  [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
  [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
  [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] span,
  [data-testid="stSidebar"] label,
  [data-testid="stSidebar"] [data-testid="stCaptionContainer"],
  [data-testid="stSidebar"] [data-testid="stWidgetLabel"],
  [data-testid="stSidebar"] [data-testid="stWidgetLabel"] p { color:var(--body-text) !important; }
  [data-testid="stSidebar"] [data-testid="stWidgetLabel"],
  [data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
  [data-testid="stSidebar"] [role="radiogroup"] label { font-size:.95rem; font-weight:600; line-height:1.4; }
  [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h1,
  [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
  [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3 { color:var(--primary-text) !important; }
  [data-testid="stSidebar"] [role="radiogroup"] label {
    color:var(--body-text) !important; border:1px solid transparent; border-radius:10px;
    padding:.35rem .5rem; transition:background-color .15s ease,border-color .15s ease;
  }
  [data-testid="stSidebar"] [role="radiogroup"] label:hover { background:#E5F1E7; border-color:#C8DCCB; }
  [data-testid="stSidebar"] [role="radio"][aria-checked="true"] { background:var(--active-bg); border:1px solid var(--active-border); border-radius:10px; }
  [data-testid="stSidebar"] [role="radio"][aria-checked="true"] * { color:var(--primary-text) !important; font-weight:650; }
  [data-testid="stSidebar"] [role="option"]:hover,
  [data-testid="stSidebar"] [role="option"][aria-selected="true"] { background:#DCEFE2 !important; color:var(--primary-text) !important; }
  [data-testid="stSidebar"] input,
  [data-testid="stSidebar"] [data-baseweb="select"] *,
  [data-testid="stSidebar"] [data-baseweb="input"] *,
  [data-testid="stSidebar"] [data-baseweb="popover"] *,
  [data-testid="stSidebar"] [role="listbox"] *,
  [data-testid="stSidebar"] [role="option"] { color:var(--body-text) !important; }
  [data-testid="stSidebar"] [data-baseweb="select"] > div,
  [data-testid="stSidebar"] [data-baseweb="input"] > div { background:var(--card-bg); border-color:#AABFB0; }
  [data-testid="stSidebar"] input::placeholder { color:var(--secondary-text) !important; opacity:1; }
  [data-testid="stSidebar"] [data-baseweb="tag"] { background:#DCEFE2; color:var(--primary-text) !important; }
  [data-testid="stSidebar"] [data-baseweb="tag"] span { color:var(--primary-text) !important; }
  [data-testid="stSidebar"] [data-testid="stDateInput"] svg,
  [data-testid="stSidebar"] [data-baseweb="select"] svg { fill:var(--secondary-text); color:var(--secondary-text); }

  /* Main titles, KPI cards, alerts, captions and tables. */
  .hero { padding:1.05rem 1.3rem; background:linear-gradient(110deg,#E8F5EC,#F8FCF8); border:1px solid var(--border); border-radius:18px; margin-bottom:1rem; }
  .hero h1 { color:var(--primary-text) !important; }
  .hero p { color:var(--secondary-text) !important; margin-bottom:0; }
  [data-testid="stMetric"] { background:var(--card-bg); border:1px solid var(--border); border-radius:16px; padding:1rem 1.1rem; box-shadow:0 4px 16px rgba(24,61,50,.05); }
  [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] *, [data-testid="stMetricDelta"] { color:var(--secondary-text) !important; }
  [data-testid="stMetricValue"], [data-testid="stMetricValue"] * { color:var(--primary-text) !important; }
  [data-testid="stAlert"] { color:var(--body-text) !important; }
  [data-testid="stAlert"] *, [data-testid="stAlert"] p { color:var(--body-text) !important; }
  .notice { background:#F0F7F1; border:1px solid var(--border); border-left:4px solid #276749; border-radius:12px; padding:.8rem 1rem; color:var(--body-text); line-height:1.55; overflow-wrap:anywhere; margin:.4rem 0 1rem; }
  .notice * { color:var(--body-text) !important; }
  .warning { background:#FFF9E9; border:1px solid #E5D7A8; border-left:4px solid #946B12; border-radius:12px; padding:.8rem 1rem; color:#49390F; line-height:1.55; overflow-wrap:anywhere; margin:.4rem 0 1rem; }
  .warning * { color:#49390F !important; }
  [data-testid="stDataFrame"] { --gdg-text-dark:#263B33; --gdg-text-medium:#52665D; --gdg-bg-cell:#FFFFFF; --gdg-bg-cell-medium:#F5F8F5; --gdg-border-color:#D5E3D9; font-size:13px; }
  [data-testid="stDataFrame"] [role="grid"] { color:var(--body-text) !important; }
  [data-testid="stDataFrame"] canvas { color:var(--body-text); }
  div[data-testid="stPlotlyChart"] { background:var(--card-bg); border:1px solid var(--border); border-radius:16px; padding:.25rem; }
  footer { visibility:hidden; }
</style>
"""
