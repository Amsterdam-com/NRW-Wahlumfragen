import json
import urllib.request
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

ELECTION_DATE = date(2027, 4, 25)
WAHLKREIS = "Wahlkreis 33: Wuppertal II"

# Klassische Parteifarben
FARBEN = {
    "CDU": "#000000",
    "SPD": "#E3000F",
    "Grüne": "#46962B",
    "AfD": "#009EE3",
    "FDP": "#FFED00",
    "Linke": "#BE3075",
    "BSW": "#F57C00",
    "Sonstige": "#999999",
}

st.set_page_config(page_title="NRW Wahlumfragen 2027", layout="wide")
st.title("📊 Landtagswahl NRW · 25. April 2027")
tage = (ELECTION_DATE - date.today()).days
st.caption(f"Noch {tage} Tage bis zur Wahl · Quelle: dawum.de (Lizenz ODC-ODbL)")


@st.cache_data(ttl=3600)
def lade_daten():
    req = urllib.request.Request(
        "https://api.dawum.de/",
        headers={"User-Agent": "nrw-poll-tracker/1.0"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


try:
    api = lade_daten()
except Exception:
    st.error("Umfragedaten konnten nicht geladen werden. Bitte später erneut versuchen.")
    st.stop()

# --- Alle NRW-Umfragen filtern (Parlament-ID 10) ---
reihen = []
for s in api.get("Surveys", {}).values():
    if str(s.get("Parliament_ID")) != "10":
        continue
    zeile = {"Datum": s.get("Date", "")}
    zeile["Institut"] = api.get("Institutes", {}).get(str(s.get("Institute_ID")), {}).get("Name", "?")
    for pid, wert in (s.get("Results") or {}).items():
        name = api.get("Parties", {}).get(str(pid), {}).get("Shortcut", f"ID {pid}")
        zeile[name] = float(wert)
    reihen.append(zeile)

if not reihen:
    st.warning("Noch keine NRW-Umfragen gefunden.")
    st.stop()

df = pd.DataFrame(reihen).sort_values("Datum")
partien = [c for c in df.columns if c not in ("Datum", "Institut")]

# --- Daten ins Langformat bringen (für Altair) ---
lang = df.melt(id_vars=["Datum", "Institut"], value_vars=partien,
               var_name="Partei", value_name="Prozent").dropna(subset=["Prozent"])

farb_skala = alt.Scale(domain=list(FARBEN.keys()), range=list(FARBEN.values()))

tab_land, tab_wahlkreis = st.tabs(["Landestrend NRW", "Wahlkreis Wuppertal II"])

with tab_land:
    st.subheader("Sonntagsfragen im Zeitverlauf")
    linien = alt.Chart(lang).mark_line().encode(
        x="Datum:T",
        y=alt.Y("Prozent:Q", title="Prozent"),
        color=alt.Color("Partei:N", scale=farb_skala, sort=list(FARBEN.keys())),
        tooltip=["Datum:T", "Partei", "Prozent", "Institut"],
    ).properties(height=400)
    punkte = alt.Chart(lang).mark_circle(size=40).encode(
        x="Datum:T", y="Prozent:Q",
        color=alt.Color("Partei:N", scale=farb_skala, sort=list(FARBEN.keys())),
        tooltip=["Datum:T", "Partei", "Prozent", "Institut"],
    )
    st.altair_chart((linien + punkte).interactive(), use_container_width=True)
    st.dataframe(df.iloc[::-1], use_container_width=True, hide_index=True)

with tab_wahlkreis:
    st.subheader(WAHLKREIS)
    st.info(
        "Hinweis: Für einzelne Wahlkreise gibt es keine Sonntagsfragen. "
        "Die Zahlen unten sind das Ergebnis von 2022 bzw. Modellprognosen, "
        "keine direkten Umfragen im Wahlkreis."
    )

    # IST-Ergebnis der Landtagswahl 2022 (Erststimmen) – hier die echten Werte eintragen!
    basis_2022 = {
        "SPD": 31.2,       # Dilek Engin (SPD) gewann den Wahlkreis
        "CDU": None,       # TODO: Wert ergänzen
        "Grüne": None,     # TODO
        "AfD": None,       # TODO
        "FDP": None,       # TODO
        "Linke": None,     # TODO
    }
    # Modellprognose WahlForecast.de (Stand 15.11.2026, erwartet Erststimmen)
    prognose = {"CDU": 23.3, "SPD": 21.0, "Grüne": 19.8, "AfD": 17.7}

    vergl_lang = pd.DataFrame(
        [{"Partei": p, "Serie": "Ergebnis 2022", "Prozent": v} for p, v in basis_2022.items() if v is not None]
        + [{"Partei": p, "Serie": "Modellprognose 2027", "Prozent": v} for p, v in prognose.items()]
    )
    vergl_lang["Partei"] = pd.Categorical(vergl_lang["Partei"], list(basis_2022.keys()), ordered=True)

    balken = alt.Chart(vergl_lang).mark_bar().encode(
        x=alt.X("Partei:N", sort=list(basis_2022.keys()), title=None),
        xOffset=alt.XOffset("Serie:N"),
        y=alt.Y("Prozent:Q", title="Erststimmen in %"),
        color=alt.Color("Partei:N", scale=farb_skala, legend=None),
        opacity=alt.Opacity("Serie:N", title=None,
                            scale=alt.Scale(domain=["Ergebnis 2022", "Modellprognose 2027"],
                                            range=[1.0, 0.55])),
        tooltip=["Partei", "Serie", "Prozent"],
    ).properties(height=400)
    st.altair_chart(balken, use_container_width=True)
    st.dataframe(vergl_lang.pivot(index="Partei", columns="Serie", values="Prozent"),
                 use_container_width=True)
    st.caption("Prognose: WahlForecast.de-Modell WFM-1.2, Monte-Carlo-Simulation. "
               "Der helle Balken ist jeweils die Modellprognose.")
