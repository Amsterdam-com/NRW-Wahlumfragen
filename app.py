import json
import urllib.request
from datetime import date

import altair as alt
import pandas as pd
import streamlit as st

ELECTION_DATE = date(2027, 4, 25)
LAST_ELECTION = date(2022, 5, 15)  # Letzte Landtagswahl: nur Umfragen danach werden gezeigt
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
PARTEI_REIHENFOLGE = list(FARBEN.keys())
DATUMSFORMAT_CHART = "%d/%m/%Y"  # TT/MM/JJJJ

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
for sid, s in api.get("Surveys", {}).items():
    if str(s.get("Parliament_ID")) != "10":
        continue
    zeile = {"ID": str(sid), "Datum": s.get("Date", "")}
    zeile["Institut"] = api.get("Institutes", {}).get(str(s.get("Institute_ID")), {}).get("Name", "?")
    for pid, wert in (s.get("Results") or {}).items():
        name = api.get("Parties", {}).get(str(pid), {}).get("Shortcut", f"ID {pid}")
        zeile[name] = float(wert)
    reihen.append(zeile)

if not reihen:
    st.warning("Noch keine NRW-Umfragen gefunden.")
    st.stop()

df = pd.DataFrame(reihen)

# Datum als echtes Datum; nur Umfragen NACH der Landtagswahl 2022
df["Datum"] = pd.to_datetime(df["Datum"], errors="coerce")
df = df.dropna(subset=["Datum"])
df = df[df["Datum"] > pd.Timestamp(LAST_ELECTION)].sort_values("Datum")

if df.empty:
    st.warning("Noch keine NRW-Umfragen seit der Landtagswahl 2022 gefunden.")
    st.stop()

df["Umfrage"] = df["Datum"].dt.strftime(DATUMSFORMAT_CHART) + " · " + df["Institut"]

# Parteien, für die eine Farbe definiert ist (in fester Reihenfolge)
partien = [p for p in PARTEI_REIHENFOLGE if p in df.columns]

# --- Daten ins Langformat bringen (für Altair) ---
lang = df.melt(
    id_vars=["ID", "Datum", "Institut", "Umfrage"],
    value_vars=partien,
    var_name="Partei",
    value_name="Prozent",
).dropna(subset=["Prozent"])

farb_skala = alt.Scale(domain=PARTEI_REIHENFOLGE, range=list(FARBEN.values()))
partei_farbe = alt.Color("Partei:N", scale=farb_skala, sort=PARTEI_REIHENFOLGE)

tab_land, tab_wahlkreis = st.tabs(["Landestrend NRW", "Wahlkreis Wuppertal II"])

# =====================================================================
# Seite 1: Landestrend
# =====================================================================
with tab_land:
    st.subheader("Sonntagsfragen im Zeitverlauf")
    st.caption(
        f"Umfragen seit der Landtagswahl am {LAST_ELECTION.strftime('%d/%m/%Y')}. "
        "Klicke auf eine Stelle im Diagramm, um alle Werte der nächstgelegenen Umfrage "
        "unterhalb des Diagramms zu sehen. Doppelklick hebt die Auswahl auf."
    )

    # Klick-Auswahl: wählt die zeitlich nächstgelegene Umfrage (alle Parteien gleichzeitig)
    auswahl = alt.selection_point(
        name="auswahl", fields=["ID"], nearest=True, on="click", empty=False
    )

    # Hilfsspalten für die Detailanzeige am rechten Rand (Pixel-Positionen der Zeilen)
    ZEILE_START, ZEILE_ABSTAND = 62, 22
    lang["Zeile"] = lang["Partei"].map(PARTEI_REIHENFOLGE.index) * ZEILE_ABSTAND + ZEILE_START
    lang["Wert"] = lang["Prozent"].map(lambda v: f"{v:.1f} %")
    lang["Label"] = lang["Partei"] + "  " + lang["Wert"]

    tooltip = [
        alt.Tooltip("Datum:T", title="Datum", format=DATUMSFORMAT_CHART),
        alt.Tooltip("Partei:N"),
        alt.Tooltip("Prozent:Q", format=".1f"),
        alt.Tooltip("Institut:N"),
    ]
    x_zeit = alt.X("Datum:T", title=None)
    y_prozent = alt.Y("Prozent:Q", title="Prozent")
    farbe_oben = alt.Color(
        "Partei:N", scale=farb_skala, sort=PARTEI_REIHENFOLGE,
        legend=alt.Legend(orient="top", title=None, columns=len(partien)),
    )

    linien = alt.Chart(lang).mark_line().encode(x=x_zeit, y=y_prozent, color=farbe_oben)
    punkte = alt.Chart(lang).mark_circle(size=40).encode(
        x=x_zeit, y=y_prozent, color=farbe_oben, tooltip=tooltip
    )

    # eine Zeile pro Umfrage (für Klick-Fläche, senkrechte Linie und Überschrift)
    umfragen = lang.drop_duplicates("ID")[["ID", "Datum", "Institut"]].copy()
    umfragen["Datum_Text"] = umfragen["Datum"].dt.strftime(DATUMSFORMAT_CHART)

    markiert = alt.Chart(lang).mark_circle(size=150, stroke="white", strokeWidth=1.5).encode(
        x=x_zeit, y=y_prozent, color=partei_farbe
    ).transform_filter(auswahl)
    senkrechte = alt.Chart(umfragen).mark_rule(color="#888888", strokeDash=[4, 4]).encode(
        x="Datum:T"
    ).transform_filter(auswahl)

    # Detailanzeige rechts neben dem Diagramm: alle Parteien der angeklickten Umfrage
    rand_x = alt.value(alt.expr("width + 12"))
    rand_x_text = alt.value(alt.expr("width + 26"))
    kopf_datum = alt.Chart(umfragen).mark_text(
        align="left", baseline="middle", fontSize=14, fontWeight="bold", clip=False
    ).encode(text="Datum_Text:N", x=rand_x, y=alt.value(14)).transform_filter(auswahl)
    kopf_institut = alt.Chart(umfragen).mark_text(
        align="left", baseline="middle", fontSize=12, clip=False
    ).encode(text="Institut:N", x=rand_x, y=alt.value(32)).transform_filter(auswahl)
    detail_punkte = alt.Chart(lang).mark_circle(size=90, clip=False).encode(
        x=rand_x, y=alt.Y("Zeile:Q", scale=None), color=partei_farbe
    ).transform_filter(auswahl)
    detail_text = alt.Chart(lang).mark_text(
        align="left", baseline="middle", fontSize=13, clip=False
    ).encode(text="Label:N", x=rand_x_text, y=alt.Y("Zeile:Q", scale=None)).transform_filter(auswahl)

    # unsichtbare Klickfläche (ganz oben, damit Klicks überall im Diagramm ankommen)
    klickflaeche = alt.Chart(umfragen).mark_point(opacity=0).encode(
        x="Datum:T"
    ).add_params(auswahl)

    chart = (
        alt.layer(
            linien, punkte, markiert, senkrechte,
            kopf_datum, kopf_institut, detail_punkte, detail_text,
            klickflaeche,
        )
        .properties(height=400, padding={"left": 5, "top": 5, "right": 150, "bottom": 5})
        .interactive()
    )
    st.altair_chart(chart, use_container_width=True)

    # Tabelle: neueste zuerst, Datum als TT/MM/JJJJ
    sonst_spalten = [c for c in df.columns if c not in ("ID", "Datum", "Institut", "Umfrage", *partien)]
    tabelle = df[["Datum", "Institut", *partien, *sonst_spalten]].iloc[::-1]
    st.dataframe(
        tabelle,
        use_container_width=True,
        hide_index=True,
        column_config={"Datum": st.column_config.DateColumn("Datum", format="DD/MM/YYYY")},
    )

# =====================================================================
# Seite 2: Wahlkreis Wuppertal II
# =====================================================================
with tab_wahlkreis:
    st.subheader(WAHLKREIS)
    st.info(
        "Hinweis: Für einzelne Wahlkreise gibt es keine Sonntagsfragen. "
        "Die Zahlen unten sind das Ergebnis von 2022 bzw. Modellprognosen, "
        "keine direkten Umfragen im Wahlkreis."
    )

    WK_PARTEIEN = ["CDU", "SPD", "Grüne", "AfD", "FDP", "Linke"]
    SERIE_2022 = "Ergebnis 2022"
    SERIE_2027 = "Modellprognose 2027"

    # Amtliches Endergebnis der Landtagswahl 2022 im Wahlkreis 33 (Anteile in %)
    # Quelle: Landeswahlleiter NRW / IT.NRW, wahlergebnisse.nrw (Endgültiges Ergebnis)
    ERGEBNIS_2022 = {
        "Erststimme": {"CDU": 29.1, "SPD": 31.2, "Grüne": 20.9, "AfD": 5.0, "FDP": 4.8, "Linke": 3.7},
        "Zweitstimme": {"CDU": 29.0, "SPD": 27.5, "Grüne": 21.8, "AfD": 5.0, "FDP": 5.8, "Linke": 3.8},
    }
    # WahlForecast.de, Modell WFM-1.2, Stand Landestrend 15.11.2026
    PROGNOSE_2027 = {
        # erwartete Erststimmenanteile aus der Monte-Carlo-Simulation
        "Erststimme": {"CDU": 23.3, "SPD": 21.0, "Grüne": 19.8, "AfD": 17.7, "FDP": 2.3, "Linke": 11.6},
        # auf den Wahlkreis übertragener Landestrend (Zweitstimme); keine Simulation
        "Zweitstimme": {"CDU": 23.3, "SPD": 17.4, "Grüne": 20.8, "AfD": 17.8, "FDP": 3.2, "Linke": 11.7},
    }

    def wahlkreis_ansicht(stimmart: str):
        ergebnis = ERGEBNIS_2022[stimmart]
        prognose = PROGNOSE_2027[stimmart]

        wk = pd.DataFrame(
            [{"Partei": p, "Serie": SERIE_2022, "Prozent": ergebnis[p]} for p in WK_PARTEIEN]
            + [{"Partei": p, "Serie": SERIE_2027, "Prozent": prognose[p]} for p in WK_PARTEIEN]
        )

        basis = alt.Chart(wk).encode(
            x=alt.X("Partei:N", sort=WK_PARTEIEN, title=None, axis=alt.Axis(labelAngle=0)),
            xOffset=alt.XOffset("Serie:N", sort=[SERIE_2022, SERIE_2027]),
            y=alt.Y("Prozent:Q", title=f"{stimmart}n in %"),
        )
        balken = basis.mark_bar().encode(
            color=alt.Color("Partei:N", scale=farb_skala, legend=None),
            opacity=alt.Opacity(
                "Serie:N",
                title=None,
                scale=alt.Scale(domain=[SERIE_2022, SERIE_2027], range=[1.0, 0.55]),
            ),
            tooltip=["Partei", "Serie", alt.Tooltip("Prozent:Q", format=".1f")],
        )
        # genaue Werte direkt über den Balken
        zahlen = basis.mark_text(baseline="bottom", dy=-3, fontSize=12).encode(
            text=alt.Text("Prozent:Q", format=".1f")
        )
        st.altair_chart((balken + zahlen).properties(height=400), use_container_width=True)

        tabelle_wk = pd.DataFrame(
            {
                "Partei": WK_PARTEIEN,
                f"{SERIE_2022} (%)": [ergebnis[p] for p in WK_PARTEIEN],
                f"{SERIE_2027} (%)": [prognose[p] for p in WK_PARTEIEN],
            }
        ).set_index("Partei")
        st.dataframe(tabelle_wk.style.format("{:.1f}"), use_container_width=True)

    tab_erst, tab_zweit = st.tabs(["Erststimme", "Zweitstimme"])

    with tab_erst:
        wahlkreis_ansicht("Erststimme")
        st.caption(
            "Ergebnis 2022: amtliches Endergebnis (Landeswahlleiter NRW / IT.NRW). "
            "Prognose: WahlForecast.de-Modell WFM-1.2, Monte-Carlo-Simulation, erwartete Erststimmenanteile "
            "(Stand Landestrend 15.11.2026). Der helle Balken ist jeweils die Modellprognose."
        )

    with tab_zweit:
        wahlkreis_ansicht("Zweitstimme")
        st.caption(
            "Ergebnis 2022: amtliches Endergebnis (Landeswahlleiter NRW / IT.NRW). "
            "Prognose: der von WahlForecast.de auf den Wahlkreis übertragene Landestrend "
            "(Stand 15.11.2026). Anders als bei der Erststimme ist das kein Simulationsergebnis, "
            "sondern eine direkte Übertragung des Landestrends. Der helle Balken ist jeweils die Prognose."
        )
