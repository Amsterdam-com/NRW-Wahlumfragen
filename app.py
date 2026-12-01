import json
import urllib.request
from datetime import date

import pandas as pd
import streamlit as st

ELECTION_DATE = date(2027, 4, 25)
WAHLKREIS = "Wahlkreis 33: Wuppertal II"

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
except Exception as e:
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

tab_land, tab_wahlkreis = st.tabs(["Landestrend NRW", "Wahlkreis Wuppertal II"])

with tab_land:
    st.subheader("Sonntagsfragen im Zeitverlauf")
    plot = df.set_index("Datum")[partien].fillna(0)
    st.line_chart(plot)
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

    vergl = pd.DataFrame({
        "Ergebnis 2022": basis_2022,
        "Modellprognose 2027": prognose,
    })
    st.bar_chart(vergl)
    st.dataframe(vergl, use_container_width=True)
    st.caption("Prognose: WahlForecast.de-Modell WFM-1.2, Monte-Carlo-Simulation.")
