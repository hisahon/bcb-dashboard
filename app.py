import re
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go

st.set_page_config(page_title="Executive Finance Dashboard", layout="wide")

# --------- Helpers de parsing (PT-BR / Excel sample) ---------
def parse_ptbr_number(x):
    """
    Converte strings tipo:
      "1618,5" -> 1618.5
      "$32.370,00" -> 32370.0
      "$-" ou "-" ou "" -> 0.0 (ou NaN se preferir)
    """
    if x is None:
        return 0.0
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip()

    # placeholders de vazio
    if s in {"", "-", "—", "–", "$-", "R$-", "R$ -", "$ -"}:
        return 0.0

    # remove símbolos e espaços
    s = s.replace("R$", "").replace("$", "").strip()

    # mantém só dígitos, '.' ',' e '-'
    s = re.sub(r"[^0-9\-,\.]", "", s)

    # formato PT-BR: '.' milhar e ',' decimal
    # ex: 32.370,00 -> 32370.00
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    # caso venha "32370.00" já ok

    try:
        return float(s)
    except ValueError:
        return 0.0


@st.cache_data(show_spinner=False)
def load_financial_sample(path: str) -> pd.DataFrame:
    # Lê a primeira aba por padrão (no Financial Sample costuma funcionar)
    xls = pd.ExcelFile(path)
    df = pd.read_excel(path, sheet_name=xls.sheet_names[0])

    # normaliza nomes de colunas (remove espaços extras)
    df.columns = [c.strip() for c in df.columns]

    # renomeia colunas para padrões consistentes (se necessário)
    rename_map = {
        "Product": "Product",
        "Discount Band": "Discount Band",
        "Units Sold": "Units Sold",
        "Manufacturing Price": "Manufacturing Price",
        "Sale Price": "Sale Price",
        "Gross Sales": "Gross Sales",
        "Discounts": "Discounts",
        "Sales": "Sales",
        "COGS": "COGS",
        "Profit": "Profit",
        "Month Number": "Month Number",
        "Month Name": "Month Name",
    }
    # aplica só as que existirem
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

    # parse de data (dd/mm/yyyy)
    if "Date" in df.columns:
        df["Date"] = pd.to_datetime(df["Date"], dayfirst=True, errors="coerce")

    # colunas numéricas típicas
    num_cols = [
        "Units Sold", "Manufacturing Price", "Sale Price",
        "Gross Sales", "Discounts", "Sales", "COGS", "Profit"
    ]
    for c in num_cols:
        if c in df.columns:
            df[c] = df[c].apply(parse_ptbr_number)

    # métricas derivadas
    if "Sales" in df.columns and "Profit" in df.columns:
        df["Margin"] = df["Profit"] / df["Sales"].replace({0: pd.NA})
    if "Gross Sales" in df.columns and "Discounts" in df.columns:
        df["Discount Rate"] = df["Discounts"] / df["Gross Sales"].replace({0: pd.NA})

    return df


# ---------------- UI ----------------
st.title("📊 Executive Finance Dashboard (Portfólio)")
st.caption("Dashboard para decisão executiva: Receita, Lucro, Margem, COGS, Descontos e Mix por Segmento/País/Produto.")

df = load_financial_sample("data/financial_sample.xlsx")

# Sidebar filtros
st.sidebar.header("Filtros")

def multiselect_filter(label, col):
    if col not in df.columns:
        return None
    vals = sorted(df[col].dropna().unique().tolist())
    default = vals if len(vals) <= 8 else vals[:8]
    return st.sidebar.multiselect(label, vals, default=default)

seg_sel = multiselect_filter("Segment", "Segment")
cty_sel = multiselect_filter("Country", "Country")
prd_sel = multiselect_filter("Product", "Product")
dsc_sel = multiselect_filter("Discount Band", "Discount Band")

# filtro por ano/mês
year_sel = None
if "Year" in df.columns:
    years = sorted(df["Year"].dropna().unique().tolist())
    year_sel = st.sidebar.multiselect("Year", years, default=years)

date_range = None
if "Date" in df.columns and df["Date"].notna().any():
    dmin = df["Date"].min().date()
    dmax = df["Date"].max().date()
    date_range = st.sidebar.date_input("Período (Date)", value=(dmin, dmax), min_value=dmin, max_value=dmax)

# Aplica filtros
df_f = df.copy()
if seg_sel: df_f = df_f[df_f["Segment"].isin(seg_sel)]
if cty_sel: df_f = df_f[df_f["Country"].isin(cty_sel)]
if prd_sel: df_f = df_f[df_f["Product"].isin(prd_sel)]
if dsc_sel: df_f = df_f[df_f["Discount Band"].isin(dsc_sel)]
if year_sel is not None and "Year" in df_f.columns:
    df_f = df_f[df_f["Year"].isin(year_sel)]
if date_range and "Date" in df_f.columns:
    start, end = pd.to_datetime(date_range[0]), pd.to_datetime(date_range[1])
    df_f = df_f[df_f["Date"].between(start, end)]

# KPIs
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Registros", f"{len(df_f):,}".replace(",", "."))
sales_sum = float(df_f["Sales"].sum()) if "Sales" in df_f.columns else 0.0
profit_sum = float(df_f["Profit"].sum()) if "Profit" in df_f.columns else 0.0
cogs_sum = float(df_f["COGS"].sum()) if "COGS" in df_f.columns else 0.0
disc_sum = float(df_f["Discounts"].sum()) if "Discounts" in df_f.columns else 0.0

k2.metric("Receita (Sales)", f"{sales_sum:,.0f}".replace(",", "."))
k3.metric("Lucro (Profit)", f"{profit_sum:,.0f}".replace(",", "."))
k4.metric("COGS", f"{cogs_sum:,.0f}".replace(",", "."))
if sales_sum != 0:
    k5.metric("Margem", f"{(profit_sum / sales_sum):.1%}")
else:
    k5.metric("Margem", "—")

st.divider()

tab1, tab2, tab3, tab4 = st.tabs(["Visão geral", "Mix & Drilldown", "Descontos", "Tabela & Export"])

# --------- Tab 1: Visão geral ----------
with tab1:
    c1, c2 = st.columns(2)

    with c1:
        if "Date" in df_f.columns and "Sales" in df_f.columns:
            g = df_f.dropna(subset=["Date"]).groupby(pd.Grouper(key="Date", freq="MS"))["Sales"].sum().reset_index()
            fig = px.line(g, x="Date", y="Sales", title="Receita (Sales) por mês")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Sem colunas Date/Sales para a série temporal.")

    with c2:
        if "Date" in df_f.columns and "Profit" in df_f.columns:
            g = df_f.dropna(subset=["Date"]).groupby(pd.Grouper(key="Date", freq="MS"))["Profit"].sum().reset_index()
            fig = px.line(g, x="Date", y="Profit", title="Lucro (Profit) por mês")
            st.plotly_chart(fig, use_container_width=True)

    # Waterfall simples: Sales -> -COGS -> Profit (aproximação)
    if {"Sales", "COGS", "Profit"}.issubset(df_f.columns):
        wf = go.Figure(go.Waterfall(
            name="P&L",
            orientation="v",
            measure=["relative", "relative", "total"],
            x=["Sales", "COGS", "Profit"],
            y=[sales_sum, -cogs_sum, profit_sum],
        ))
        wf.update_layout(title="Waterfall (Sales → COGS → Profit)", showlegend=False)
        st.plotly_chart(wf, use_container_width=True)

# --------- Tab 2: Mix & Drilldown ----------
with tab2:
    left, right = st.columns(2)

    with left:
        if {"Segment", "Sales"}.issubset(df_f.columns):
            g = df_f.groupby("Segment")["Sales"].sum().sort_values(ascending=False).reset_index()
            st.plotly_chart(px.bar(g, x="Sales", y="Segment", orientation="h", title="Sales por Segment"),
                            use_container_width=True)

        if {"Country", "Sales"}.issubset(df_f.columns):
            g = df_f.groupby("Country")["Sales"].sum().sort_values(ascending=False).reset_index()
            st.plotly_chart(px.bar(g, x="Sales", y="Country", orientation="h", title="Sales por Country"),
                            use_container_width=True)

    with right:
        if {"Product", "Sales"}.issubset(df_f.columns):
            g = df_f.groupby("Product")["Sales"].sum().sort_values(ascending=False).head(12).reset_index()
            st.plotly_chart(px.bar(g, x="Sales", y="Product", orientation="h", title="Top 12 Produtos por Sales"),
                            use_container_width=True)

        if {"Product", "Margin"}.issubset(df_f.columns):
            g = (
                df_f.groupby("Product")
                .agg(Sales=("Sales", "sum"), Margin=("Margin", "mean"))
                .dropna()
                .reset_index()
            )
            # bolhas: tamanho ~ Sales, cor ~ Margin
            fig = px.scatter(g, x="Sales", y="Margin", hover_name="Product", size="Sales",
                             title="Matriz: Produtos (Sales vs Margem)")
            st.plotly_chart(fig, use_container_width=True)

# --------- Tab 3: Descontos ----------
with tab3:
    c1, c2 = st.columns(2)

    with c1:
        if {"Discount Band", "Discounts"}.issubset(df_f.columns):
            g = df_f.groupby("Discount Band")["Discounts"].sum().sort_values(ascending=False).reset_index()
            st.plotly_chart(px.bar(g, x="Discounts", y="Discount Band", orientation="h",
                                   title="Descontos (valor) por Discount Band"),
                            use_container_width=True)

    with c2:
        if {"Date", "Discount Rate"}.issubset(df_f.columns) and df_f["Date"].notna().any():
            g = (
                df_f.dropna(subset=["Date"])
                .groupby(pd.Grouper(key="Date", freq="MS"))["Discount Rate"]
                .mean()
                .reset_index()
            )
            st.plotly_chart(px.line(g, x="Date", y="Discount Rate", title="Taxa média de desconto por mês"),
                            use_container_width=True)

    if "Discount Rate" in df_f.columns:
        st.write("**Indicador executivo**: taxa média de desconto no recorte selecionado")
        if df_f["Discount Rate"].dropna().shape[0] > 0:
            st.metric("Discount Rate (média)", f"{df_f['Discount Rate'].mean():.2%}")
        else:
            st.metric("Discount Rate (média)", "—")

# --------- Tab 4: Tabela & Export ----------
with tab4:
    st.subheader("Tabela filtrada")
    st.dataframe(df_f, use_container_width=True, height=420)

    csv = df_f.to_csv(index=False).encode("utf-8")
    st.download_button("⬇️ Baixar CSV do recorte", data=csv, file_name="financial_sample_filtered.csv", mime="text/csv")

st.divider()
st.caption("Portfólio: dashboard executivo (P&L, mix, descontos).")
