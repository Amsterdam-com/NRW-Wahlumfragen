import json
import urllib.request

import pandas as pd
import streamlit as st

st.set_page_config(page_title="NRW Wahlumfragen", layout="wide")
st.title("📊 Landtagswahl NRW · 25. April 2027")
st.caption("Quelle: dawum.de")

req = urllib.request.Request(
    "https://api.dawum.de/",
    headers={"User-Agent": "nrw-poll-tracker/1.0"},
)
with urllib.request.urlopen(req, timeout=30) as r:
    api = json.load(r)

with st.expander("Rohdaten ansehen (Beispiel)"):
    st.write(api.get("Elections", "Struktur noch anpassen"))
