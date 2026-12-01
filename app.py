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

def hell(chart):
    """Weißer Hintergrund und dunkle Schrift, unabhängig vom Streamlit-Theme."""
    return (
        chart.configure(background="white")
        .configure_axis(labelColor="#222222", titleColor="#222222", gridColor="#e6e6e6",
                        domainColor="#888888", tickColor="#888888")
        .configure_legend(labelColor="#222222", titleColor="#222222")
        .configure_view(stroke="#cccccc")
    )


tab_land, tab_wahlkreis = st.tabs(["Landestrend NRW", "Wahlkreis Wuppertal II"])

# =====================================================================
# Seite 1: Landestrend
# =====================================================================
with tab_land:
    st.subheader("Sonntagsfragen im Zeitverlauf")
    st.caption(
        f"Umfragen seit der Landtagswahl am {LAST_ELECTION.strftime('%d/%m/%Y')}. "
        "Klicke auf eine Stelle im Diagramm: Es öffnet sich ein Feld mit den Werten aller Parteien "
        "der nächstgelegenen Umfrage. Doppelklick schließt es wieder."
    )

    # Klick-Auswahl: wählt die zeitlich nächstgelegene Umfrage (alle Parteien gleichzeitig)
    auswahl = alt.selection_point(
        name="auswahl", fields=["ID"], nearest=True, on="click", empty=False
    )

    # Layout des aufklappenden Feldes (in Pixeln)
    BOX_B, BOX_Y, ZEILE_ABSTAND = 190, 12, 20
    BOX_H = 58 + ZEILE_ABSTAND * len(partien)

    # Position der Zeilen im Feld: pro Umfrage nur die vorhandenen Parteien, in fester Reihenfolge
    rang = lang.groupby("ID")["Partei"].transform(
        lambda sr: sr.map(PARTEI_REIHENFOLGE.index).rank(method="first") - 1
    )
    lang["Zeile"] = BOX_Y + 58 + rang * ZEILE_ABSTAND
    lang["Label"] = lang["Partei"] + "   " + lang["Prozent"].map(lambda v: f"{v:.1f} %")

    # eine Zeile pro Umfrage; Feld rechts der Linie, in der rechten Diagrammhälfte links davon
    umfragen = lang.drop_duplicates("ID")[["ID", "Datum", "Institut"]].copy()
    umfragen["Datum_Text"] = umfragen["Datum"].dt.strftime(DATUMSFORMAT_CHART)
    mitte = lang["Datum"].min() + (lang["Datum"].max() - lang["Datum"].min()) / 2
    umfragen["Seite"] = umfragen["Datum"].map(lambda d: "links" if d > mitte else "rechts")
    lang["Seite"] = lang["ID"].map(umfragen.set_index("ID")["Seite"])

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
    markiert = alt.Chart(lang).mark_circle(size=150, stroke="white", strokeWidth=1.5).encode(
        x=x_zeit, y=y_prozent, color=partei_farbe
    ).transform_filter(auswahl)
    senkrechte = alt.Chart(umfragen).mark_rule(color="#888888", strokeDash=[4, 4]).encode(
        x="Datum:T"
    ).transform_filter(auswahl)

    def info_feld(seite):
        """Aufklappendes Feld mit allen Parteien der angeklickten Umfrage."""
        x0 = 12 if seite == "rechts" else -(12 + BOX_B)  # Abstand zur senkrechten Linie
        nur_seite = f"datum.Seite == '{seite}'"

        def filtern(ch):
            return ch.transform_filter(auswahl).transform_filter(nur_seite)

        rahmen = filtern(
            alt.Chart(umfragen).mark_rect(
                fill="white", stroke="#999999", strokeWidth=1, cornerRadius=4,
                xOffset=x0, x2Offset=x0 + BOX_B,
            ).encode(
                x="Datum:T", x2="Datum:T",
                y=alt.value(BOX_Y), y2=alt.value(BOX_Y + BOX_H),
            )
        )
        datum = filtern(
            alt.Chart(umfragen).mark_text(
                align="left", baseline="middle", fontSize=14, fontWeight="bold",
                color="#111111", dx=x0 + 12,
            ).encode(text="Datum_Text:N", x="Datum:T", y=alt.value(BOX_Y + 16))
        )
        institut = filtern(
            alt.Chart(umfragen).mark_text(
                align="left", baseline="middle", fontSize=12, color="#555555", dx=x0 + 12,
            ).encode(text="Institut:N", x="Datum:T", y=alt.value(BOX_Y + 34))
        )
        kreise = filtern(
            alt.Chart(lang).mark_circle(size=90, xOffset=x0 + 18).encode(
                x="Datum:T", y=alt.Y("Zeile:Q", scale=None), color=partei_farbe
            )
        )
        werte = filtern(
            alt.Chart(lang).mark_text(
                align="left", baseline="middle", fontSize=13, color="#111111", dx=x0 + 32,
            ).encode(text="Label:N", x="Datum:T", y=alt.Y("Zeile:Q", scale=None))
        )
        return [rahmen, datum, institut, kreise, werte]

    # unsichtbare Klickfläche (ganz oben, damit Klicks überall im Diagramm ankommen)
    klickflaeche = alt.Chart(umfragen).mark_point(opacity=0).encode(
        x="Datum:T"
    ).add_params(auswahl)

    chart = (
        alt.layer(
            linien, punkte, markiert, senkrechte,
            *info_feld("rechts"), *info_feld("links"),
            klickflaeche,
        )
        .properties(height=400)
        .interactive()
    )
    st.altair_chart(hell(chart), use_container_width=True, theme=None)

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

    # Direktkandidierende im Wahlkreis 33
    # 2022: Kreiswahlvorschläge (Bekanntmachung des Kreiswahlleiters, Stadtbote Wuppertal Nr. 11/2022)
    KANDIDATEN_2022 = {
        "CDU": "Hans-Jörg Herhausen", "SPD": "Dilek Engin", "Grüne": "Marc Schulz",
        "AfD": "Martin Liedtke-Bentlage", "FDP": "Alexandra Trachte", "Linke": "Kai Merkel",
    }
    # 2027: nominierte Kandidierende laut WahlForecast.de (Recherchestand 28.10.2026, vorläufig;
    # die Kreiswahlvorschläge werden erst ab Februar 2027 eingereicht)
    KANDIDATEN_2027 = {
        "CDU": "Anja Vesper", "SPD": "Dilek Engin", "Grüne": "Theresa Schnepp",
        "AfD": "Leon Bergen", "FDP": "Henrik Dahlmann", "Linke": "Natalia Windau",
    }

    def wahlkreis_ansicht(stimmart: str):
        ergebnis = ERGEBNIS_2022[stimmart]
        prognose = PROGNOSE_2027[stimmart]

        wk = pd.DataFrame(
            [{"Partei": p, "Serie": SERIE_2022, "Prozent": ergebnis[p],
              "Direktkandidat": KANDIDATEN_2022[p]} for p in WK_PARTEIEN]
            + [{"Partei": p, "Serie": SERIE_2027, "Prozent": prognose[p],
                "Direktkandidat": KANDIDATEN_2027[p]} for p in WK_PARTEIEN]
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
                scale=alt.Scale(domain=[SERIE_2022, SERIE_2027], range=[0.45, 1.0]),
            ),
            tooltip=[
                alt.Tooltip("Partei:N"),
                alt.Tooltip("Serie:N", title="Ergebnis/Prognose"),
                alt.Tooltip("Prozent:Q", format=".1f"),
                alt.Tooltip("Direktkandidat:N", title="Direktkandidat/in"),
            ],
        )
        # genaue Werte direkt über den Balken
        zahlen = basis.mark_text(baseline="bottom", dy=-3, fontSize=12, color="#111111").encode(
            text=alt.Text("Prozent:Q", format=".1f")
        )
        st.altair_chart(hell((balken + zahlen).properties(height=400)), use_container_width=True, theme=None)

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
            "(Stand Landestrend 15.11.2026). Der blassere Balken ist jeweils das Ergebnis 2022."
        )

    with tab_zweit:
        wahlkreis_ansicht("Zweitstimme")
        st.caption(
            "Ergebnis 2022: amtliches Endergebnis (Landeswahlleiter NRW / IT.NRW). "
            "Prognose: der von WahlForecast.de auf den Wahlkreis übertragene Landestrend "
            "(Stand 15.11.2026). Anders als bei der Erststimme ist das kein Simulationsergebnis, "
            "sondern eine direkte Übertragung des Landestrends. Der blassere Balken ist jeweils das Ergebnis 2022. Bei der Zweitstimme wird die Landesliste gewählt; die Namen im Hover-Feld sind die Direktkandidierenden des Wahlkreises."
        )
