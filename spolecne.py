"""Pomocné funkce sdílené jednotlivými kroky."""
import pandas as pd

import konfigurace as K


def uloz_csv(df, nazev):
    """Uloží tabulku do data/vystup; časy ve formátu ISO 8601 (RFC 3339) pro Grafanu."""
    df = df.copy()
    for sl in df.columns:
        if isinstance(df[sl].dtype, pd.DatetimeTZDtype):
            df[sl] = df[sl].map(lambda t: t.isoformat() if pd.notna(t) else "")
    K.VYSTUP.mkdir(parents=True, exist_ok=True)
    df.to_csv(K.VYSTUP / nazev, index=False, encoding="utf-8")


def nacti_csv(nazev, casy=("cas",)):
    df = pd.read_csv(K.VYSTUP / nazev, dtype=str, keep_default_na=False)
    for sl in casy:
        if sl in df.columns:
            df[sl] = pd.to_datetime(df[sl], utc=True).dt.tz_convert(K.CASOVA_ZONA)
    return df


_drain_masker = None


def maskuj_jako_drain(text):
    """Maskování stejné jako v Drain3 (kvůli porovnání slov zprávy se šablonou)."""
    global _drain_masker
    if _drain_masker is None:
        from krok2_sablony import vytvor_drain
        _drain_masker = vytvor_drain().masker
    return _drain_masker.mask(text)


def zpravy_varianty(vyskyty, sablona, varianta):
    """Ze zpráv jedné šablony vybere ty, které odpovídají variantě – tedy mají na místech,
    kde šablona obsahuje <*> a varianta konkrétní slovo, právě toto slovo."""
    t, v = sablona.split(), varianta.split()
    pozice = {i: v[i] for i in range(min(len(t), len(v))) if t[i] == "<*>" and v[i] != "<*>"}
    if len(t) != len(v) or not pozice:
        return vyskyty
    slova = vyskyty["zprava"].map(lambda z: maskuj_jako_drain(z).split())
    return vyskyty[slova.map(lambda x: len(x) == len(t) and all(x[i] == w for i, w in pozice.items()))]
