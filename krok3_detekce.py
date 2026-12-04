"""
Krok 3 – Detekce anomálií.

Tři detektory:
  1. nový typ zprávy   – šablona, která se objevila až po trénovacím období, nebo známá zpráva
                         v nové podobě (Drain3 v ní nově nahradil slovo zástupným symbolem; z kroku 2),
  2. neobvyklá četnost – hodinový počet zpráv (router + šablona) výrazně nad běžným stavem,
  3. sledovaná událost – zpráva odpovídající některému ze sledovaných vzorů v konfiguraci.

Výstup: data/vystup/anomalie.csv – seznam anomálií; sloupce zavaznost a pricina
        zůstávají prázdné a doplní je krok 4 (jazykový model).
"""
import re

import pandas as pd

import konfigurace as K
from spolecne import nacti_csv, uloz_csv, zpravy_varianty

MASKY = [(re.compile(v), f"<{n}>") for v, n in K.MASKOVANI]


def maskuj(text):
    """Nahradí IP a MAC adresy, uživatelská jména apod. zástupnými značkami."""
    for vzor, nahrada in MASKY:
        text = vzor.sub(nahrada, text)
    return text


def hodiny_pokryti(zpravy, poradi):
    """Hodiny, pro které máme data (rozsah exportu podle času vložení)."""
    e = zpravy[zpravy["export_poradi"].isin(poradi)]
    useky = []
    for _, g in e.groupby("export_poradi"):
        od = g["cas_vlozeni"].min().floor("h", ambiguous="NaT", nonexistent="shift_forward")
        do = g["cas_vlozeni"].max().floor("h", ambiguous="NaT", nonexistent="shift_forward")
        useky.append(pd.date_range(od, do, freq="h"))
    return useky


def detekuj_nove(zpravy, sablony):
    nove = nacti_csv("nove_sablony.csv").astype({"sablona_id": int, "zprava_id": int})
    vysledek = []
    for n in nove.itertuples():
        vyskyty = zpravy[(zpravy["sablona_id"] == n.sablona_id)]
        prvni = zpravy[zpravy["zprava_id"] == n.zprava_id].iloc[0]  # první výskyt
        sablona = sablony.loc[n.sablona_id, "sablona"]
        if getattr(n, "druh", "šablona") == "varianta":
            # známá zpráva v nové podobě: v textu šablony se <*> nahradí novými slovy
            slova = sablona.split()
            for p in str(n.varianta).split():
                i, slovo = p.split("=", 1)
                slova[int(i)] = slovo
            varianta = " ".join(slova)
            vyskyty = zpravy_varianty(vyskyty, sablona, varianta)
            sablona = varianta
        vysledek.append({
            "cas_od": vyskyty["cas"].min(), "cas_do": vyskyty["cas"].max(),
            "router": n.router if vyskyty["router"].nunique() == 1
            else f"{n.router} (+{vyskyty['router'].nunique() - 1} dalších)",
            "typ_anomalie": "nový typ zprávy", "sablona_id": n.sablona_id,
            "sablona": sablona, "pocet": len(vyskyty),
            "obvykly_pocet": None, "ukazka": maskuj(prvni["zprava"]),
        })
    return vysledek


def detekuj_cetnost(zpravy, agregace):
    trenink_poradi = range(1, K.POCET_TRENOVACICH_EXPORTU + 1)
    test_poradi = sorted(set(zpravy["export_poradi"]) - set(trenink_poradi))
    klic = ["router", "sablona_id"]
    agg = agregace.set_index(["cas"] + klic)["pocet"]

    # běžný stav: průměr a směrodatná odchylka hodinových počtů v trénovacím období
    hodiny_tr = pd.DatetimeIndex(sorted(set().union(*hodiny_pokryti(zpravy, trenink_poradi))))
    # sledované události hlásí vlastní detektor, známý šum se ignoruje
    vyrazene = re.compile("|".join(f"(?:{v})" for v in K.SLEDOVANE_VZORY + K.ZNAMY_SUM), re.IGNORECASE)
    agregace = agregace[~agregace["sablona"].str.contains(vyrazene)]
    tr = agregace[agregace["cas"].isin(hodiny_tr)]
    dvojice = tr[klic].drop_duplicates()
    statistika = []
    for d in dvojice.itertuples(index=False):
        rada = (tr[(tr["router"] == d.router) & (tr["sablona_id"] == d.sablona_id)]
                .set_index("cas")["pocet"].reindex(hodiny_tr, fill_value=0))
        statistika.append({"router": d.router, "sablona_id": d.sablona_id,
                           "prumer": rada.mean(), "smodch": rada.std(ddof=0)})
    stat = pd.DataFrame(statistika, columns=klic + ["prumer", "smodch"])

    hodiny_test = set().union(*hodiny_pokryti(zpravy, test_poradi)) if test_poradi else set()
    test = agregace[agregace["cas"].isin(hodiny_test)].merge(stat, on=klic, how="left").fillna(
        {"prumer": 0.0, "smodch": 0.0})
    prah = (test["prumer"] + K.CETNOST_SIGMA * test["smodch"]).combine(K.CETNOST_NASOBEK * test["prumer"], max)
    test["anomalie"] = (test["pocet"] >= K.CETNOST_MIN_POCET) & (test["pocet"] > prah)

    # sloučení po sobě jdoucích anomálních hodin téže dvojice do jedné anomálie
    vysledek = []
    for (router, sid), g in test[test["anomalie"]].sort_values("cas").groupby(klic):
        skupina = (g["cas"].diff() != pd.Timedelta(hours=1)).cumsum()
        for _, u in g.groupby(skupina):
            vysledek.append({
                "cas_od": u["cas"].min(), "cas_do": u["cas"].max() + pd.Timedelta(minutes=59),
                "router": router, "typ_anomalie": "neobvyklá četnost", "sablona_id": sid,
                "sablona": u["sablona"].iloc[0], "pocet": int(u["pocet"].sum()),
                "obvykly_pocet": round(float(u["prumer"].iloc[0]) * len(u), 1), "ukazka": None,
            })
    return vysledek


def detekuj_sledovane(zpravy, sablony):
    vzor = re.compile("|".join(f"(?:{v})" for v in K.SLEDOVANE_VZORY), re.IGNORECASE)
    sled = zpravy[zpravy["zprava"].str.contains(vzor)].copy()
    sled["den"] = sled["cas"].dt.date
    vysledek = []
    for (router, den, sid), g in sled.groupby(["router", "den", "sablona_id"]):
        vysledek.append({
            "cas_od": g["cas"].min(), "cas_do": g["cas"].max(), "router": router,
            "typ_anomalie": "sledovaná událost", "sablona_id": sid,
            "sablona": sablony.loc[sid, "sablona"], "pocet": len(g), "obvykly_pocet": None,
            "ukazka": maskuj(g["zprava"].iloc[0]),
        })
    return vysledek


def main():
    zpravy = nacti_csv("zpravy.csv", casy=("cas", "cas_vlozeni"))
    zpravy["export_poradi"] = zpravy["export_poradi"].astype(int)
    zpravy["sablona_id"] = zpravy["sablona_id"].astype(int)
    zpravy["zprava_id"] = zpravy["zprava_id"].astype(int)
    sablony = nacti_csv("sablony.csv", casy=()).astype({"sablona_id": int}).set_index("sablona_id")
    agregace = nacti_csv("agregace.csv").astype({"sablona_id": int, "pocet": int})

    nove = detekuj_nove(zpravy, sablony)
    # sledovaná událost, která je zároveň prvním výskytem nové šablony, se hlásí jen jednou (jako nový typ)
    nove_klice = {(a["sablona_id"], a["cas_od"].date()) for a in nove}
    sledovane = [a for a in detekuj_sledovane(zpravy, sablony)
                if (a["sablona_id"], a["cas_od"].date()) not in nove_klice]
    an = pd.DataFrame(nove + detekuj_cetnost(zpravy, agregace) + sledovane)
    # ukázka u četnosti: první zpráva v daném okně
    for i, a in an[an["ukazka"].isna()].iterrows():
        z = zpravy[(zpravy["router"] == a["router"]) & (zpravy["sablona_id"] == a["sablona_id"])
                   & (zpravy["cas"] >= a["cas_od"])].iloc[0]
        an.at[i, "ukazka"] = maskuj(z["zprava"])

    poradi_typu = {"sledovaná událost": 0, "nový typ zprávy": 1, "neobvyklá četnost": 2}
    an = an.sort_values(["cas_od", "typ_anomalie", "router"],
                        key=lambda s: s.map(poradi_typu) if s.name == "typ_anomalie" else s).reset_index(drop=True)
    an.insert(0, "id", [f"A{i:04d}" for i in range(1, len(an) + 1)])
    an["zavaznost"] = ""
    an["pricina"] = ""
    uloz_csv(an, "anomalie.csv")
    print("Krok 3 – detekce anomálií:")
    for typ, pocet in an["typ_anomalie"].value_counts().items():
        print(f"  {typ}: {pocet}")
    print(f"  celkem: {len(an)}")


if __name__ == "__main__":
    main()
