import numpy as np
import pandas as pd
from dateutil.relativedelta import relativedelta
from datetime import date
import streamlit as st
import plotly.express as px

st.set_page_config(page_title="IT-budsjett dashboard (demo)", page_icon="📊", layout="wide")
st.title("📊 IT-budsjett – demo med dummydata")

@st.cache_data
def make_dummy(year: int = date.today().year, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    months = pd.period_range(f"{year}-01", f"{year}-12", freq="M").to_timestamp()
    categories = [("Sky", "OPEX"), ("Lisenser", "OPEX"), ("Konsulenter", "OPEX"), ("Maskinvare", "CAPEX"), ("Support & drift", "OPEX")]
    suppliers_by_cat = {
        "Sky": ["Azure", "AWS", "GCP"],
        "Lisenser": ["Microsoft", "Atlassian", "Adobe"],
        "Konsulenter": ["Accenture", "Tietoevry", "Bouvet"],
        "Maskinvare": ["Dell", "Lenovo", "HP"],
        "Support & drift": ["MSP Nord", "MSP Sør", "MSP Vest"],
    }
    rows = []
    for m in months:
        for cat, capexopex in categories:
            base = {"Sky": 280_000, "Lisenser": 210_000, "Konsulenter": 350_000, "Maskinvare": 120_000, "Support & drift": 150_000}[cat]
            if cat == "Maskinvare" and m.month in [3, 6, 9, 11]:
                base = 450_000
            budget = int(base * rng.uniform(0.9, 1.1))
            drift = (m.month - 6) * 0.01
            actual = int(budget * rng.uniform(0.88, 1.15) * (1 + drift))
            suppliers = suppliers_by_cat[cat]
            shares = rng.dirichlet(np.ones(len(suppliers)))
            for sup, share in zip(suppliers, shares):
                rows.append(
                    {"År": year, "Måned": m, "Kategori": cat, "OPEX/CAPEX": capexopex, "Leverandør": sup,
                     "Budsjett": round(budget * share), "Faktisk": round(actual * share)}
                )
    df = pd.DataFrame(rows)
    df["Avvik"] = df["Faktisk"] - df["Budsjett"]
    return df

df = make_dummy()

st.sidebar.header("🔎 Filtre")
year_opts = sorted(df["År"].unique())
year = st.sidebar.selectbox("År", options=year_opts, index=len(year_opts)-1)
df_year = df[df["År"] == year].copy()

months_all = pd.period_range(f"{year}-01", f"{year}-12", freq="M").to_timestamp()
month_labels = [m.strftime("%b") for m in months_all]
selected_months = st.sidebar.multiselect(
    "Måneder (YTD/utvalg)", options=list(range(1, 13)),
    default=list(range(1, min(date.today().month, 12) + 1)),
    format_func=lambda i: month_labels[i - 1],
)
selected_months = sorted(selected_months) or [1]

cats = st.sidebar.multiselect("Kategorier", options=sorted(df_year["Kategori"].unique()))
oc = st.sidebar.multiselect("OPEX/CAPEX", options=sorted(df_year["OPEX/CAPEX"].unique()))
sups = st.sidebar.multiselect("Leverandør", options=sorted(df_year["Leverandør"].unique()))

def apply_filters(frame: pd.DataFrame) -> pd.DataFrame:
    f = frame.copy()
    f = f[f["Måned"].dt.month.isin(selected_months)]
    if cats: f = f[f["Kategori"].isin(cats)]
    if oc: f = f[f["OPEX/CAPEX"].isin(oc)]
    if sups: f = f[f["Leverandør"].isin(sups)]
    return f

df_filt = apply_filters(df_year)

def kpi_numbers(frame: pd.DataFrame) -> dict:
    ytd_budget = frame["Budsjett"].sum()
    ytd_actual = frame["Faktisk"].sum()
    variance = ytd_actual - ytd_budget
    variance_pct = (variance / ytd_budget * 100) if ytd_budget else 0
    months_selected = sorted(set(frame["Måned"].dt.month))
    if not months_selected:
        forecast = 0
    else:
        monthly = df_year.groupby(df_year["Måned"].dt.month)[["Faktisk", "Budsjett"]].sum().reindex(range(1, 13), fill_value=0)
        remaining = [m for m in range(1, 13) if m not in months_selected]
        last3 = monthly.loc[months_selected[-3:] if len(months_selected) >= 3 else months_selected, "Faktisk"]
        runrate = last3.mean() if len(last3) else 0
        forecast = monthly.loc[months_selected, "Faktisk"].sum() + runrate * len(remaining)
    return dict(ytd_budget=int(ytd_budget), ytd_actual=int(ytd_actual), variance=int(variance),
                variance_pct=float(variance_pct), forecast=int(forecast))

kpis = kpi_numbers(df_filt)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Budsjett (YTD)", f"kr {kpis['ytd_budget']:,}".replace(",", " "))
c2.metric("Forbruk (YTD)", f"kr {kpis['ytd_actual']:,}".replace(",", " "))
delta_txt = f"{kpis['variance']:+,} ({kpis['variance_pct']:+.1f}%)".replace(",", " ")
c3.metric("Avvik (YTD)", f"kr {kpis['variance']:,}".replace(",", " "), delta=delta_txt)
c4.metric("Prognose (EOY)", f"kr {kpis['forecast']:,}".replace(",", " "))

st.divider()

monthly_view = (
    df_year.groupby(df_year["Måned"].dt.month)[["Budsjett", "Faktisk"]].sum().reset_index().rename(columns={"Måned": "MånedNr"})
)
monthly_view["Måned"] = monthly_view["MånedNr"].apply(lambda i: date(2000, i, 1).strftime("%b"))
fig1 = px.line(monthly_view, x="Måned", y=["Budsjett", "Faktisk"], title="Budsjett vs. faktisk (årlig)", markers=True)
fig1.update_layout(legend_title_text="Serie", hovermode="x unified")

cat_view = df_filt.groupby("Kategori")[["Budsjett", "Faktisk"]].sum().reset_index()
fig2 = px.bar(cat_view.sort_values("Faktisk", ascending=False), x="Kategori", y=["Budsjett", "Faktisk"], barmode="group",
              title="Kost per kategori (valgt periode)")

oc_view = df_filt.groupby("OPEX/CAPEX")["Faktisk"].sum().reset_index()
fig3 = px.pie(oc_view, values="Faktisk", names="OPEX/CAPEX", hole=0.5, title="Fordeling OPEX/CAPEX")

sup_view = df_filt.groupby("Leverandør")["Faktisk"].sum().reset_index().sort_values("Faktisk", ascending=False).head(8)
fig4 = px.bar(sup_view, x="Leverandør", y="Faktisk", title="Topp leverandører – faktisk kost")

g1, g2 = st.columns((2, 1))
g1.plotly_chart(fig1, use_container_width=True)
g2.plotly_chart(fig3, use_container_width=True)
g3, g4 = st.columns(2)
g3.plotly_chart(fig2, use_container_width=True)
g4.plotly_chart(fig4, use_container_width=True)

st.divider()
st.subheader("Detaljer – kategori og leverandør")
agg = df_filt.groupby(["Kategori", "Leverandør", "OPEX/CAPEX"]).agg(Budsjett=("Budsjett","sum"), Faktisk=("Faktisk","sum")).reset_index()
agg["Avvik"] = agg["Faktisk"] - agg["Budsjett"]
agg["Avvik %"] = np.where(agg["Budsjett"]>0, (agg["Avvik"]/agg["Budsjett"])*100, 0.0)
st.dataframe(agg.sort_values(["Kategori","Avvik"], ascending=[True, False]).style.format(
    {"Budsjett":"kr {:,.0f}","Faktisk":"kr {:,.0f}","Avvik":"kr {:+,.0f}","Avvik %":"{:+.1f}%"}),
    use_container_width=True, hide_index=True,
)
st.download_button("⬇️ Last ned data (CSV)", data=df_filt.to_csv(index=False).encode("utf-8"),
                   file_name=f"it_budsjett_{year}_utvalg.csv", mime="text/csv")
st.caption("Demo-data er tilfeldig generert. Prognosen bruker snitt av de siste 3 månedene.")
