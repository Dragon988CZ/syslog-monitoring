"""
Krok 5 – Příprava přehledů pro dashboard.

Z výstupů předchozích kroků vytvoří malé souhrnné tabulky, které Grafana jen zobrazí
(není nutné, aby při každém zobrazení přepočítávala všechny zprávy).

Šum se z přehledů vyřazuje, v datech zůstává (požadavek F9). Rozlišují se dva druhy:
  - trvalý šum – dvojice router + šablona, která se v trénovacím období vyskytovala ve většině hodin
    (viz TRVALY_SUM_PODIL v konfiguraci); řešení ji najde samo,
  - známý šum – šablony, které poskytovatel v konfiguraci označil za běžné (ZNAMY_SUM).

Výstupy (data/vystup): souhrn.csv, hodiny.csv, anomalie_den.csv, routery.csv, pokryti.csv,
                       zpravy_bez_sumu.csv, anomalie_routery.csv, sablony_routery.csv
                       a doplněné sloupce znamy_sum v sablony.csv a zavaznost_stupen v anomalie.csv
"""
import re

import pandas as pd

import konfigurace as K
from krok3_detekce import hodiny_pokryti
from spolecne import nacti_csv, uloz_csv, zpravy_varianty

ZAVAZNOSTI = ["nízká", "střední", "vysoká", "kritická"]


def trvaly_sum(zpravy, agregace):
    """Vrátí množinu dvojic (router, sablona_id), které tvoří trvalé pozadí."""
    hodiny_tr = set().union(*hodiny_pokryti(zpravy, range(1, K.POCET_TRENOVACICH_EXPORTU + 1)))
    tr = agregace[agregace["cas"].isin(hodiny_tr)]
    podil = tr.groupby(["router", "sablona_id"])["cas"].nunique() / max(len(hodiny_tr), 1)
    return set(podil[podil >= K.TRVALY_SUM_PODIL].index)


def anomalie_po_routerech(an, zpravy, sablony):
    """Anomálie po jednotlivých routerech. Nový typ zprávy, který se objevil na více routerech,
    se rozepíše na každý router zvlášť (s počtem a obdobím výskytu na daném routeru)."""
    radky = []
    for a in an.to_dict("records"):
        if a["typ_anomalie"] != "nový typ zprávy":
            radky.append(a)
            continue
        vyskyty = zpravy[zpravy["sablona_id"] == int(a["sablona_id"])]
        sablona = sablony.loc[sablony["sablona_id"] == int(a["sablona_id"]), "sablona"].iloc[0]
        vyskyty = zpravy_varianty(vyskyty, sablona, a["sablona"])   # u nové varianty jen její zprávy
        for router, g in vyskyty.groupby("router"):
            radky.append({**a, "router": router, "pocet": len(g),
                          "cas_od": g["cas"].min(), "cas_do": g["cas"].max()})
    return pd.DataFrame(radky, columns=an.columns)


def main():
    zpravy = nacti_csv("zpravy.csv", casy=("cas", "cas_vlozeni"))
    zpravy = zpravy.astype({"export_poradi": int, "sablona_id": int})
    agregace = nacti_csv("agregace.csv").astype({"sablona_id": int, "pocet": int})
    sablony = nacti_csv("sablony.csv", casy=("prvni_vyskyt", "posledni_vyskyt")).astype({"sablona_id": int})
    an = nacti_csv("anomalie.csv", casy=("cas_od", "cas_do"))
    # číselný stupeň závažnosti (1 = nízká … 4 = kritická), aby šlo v dashboardu řadit podle závažnosti
    an["zavaznost_stupen"] = an["zavaznost"].map({z: i + 1 for i, z in enumerate(ZAVAZNOSTI)}).astype("Int64")

    sum_dvojice = trvaly_sum(zpravy, agregace)
    je_trvaly_z = pd.Series(list(zip(zpravy["router"], zpravy["sablona_id"]))).isin(sum_dvojice).values
    je_trvaly_a = pd.Series(list(zip(agregace["router"], agregace["sablona_id"]))).isin(sum_dvojice).values

    vzor_znamy = re.compile("|".join(f"(?:{v})" for v in K.ZNAMY_SUM), re.IGNORECASE) if K.ZNAMY_SUM else None
    sablony["znamy_sum"] = sablony["sablona"].str.contains(vzor_znamy) if vzor_znamy else False
    znamy_id = set(sablony.loc[sablony["znamy_sum"], "sablona_id"])
    je_sum_z = je_trvaly_z | zpravy["sablona_id"].isin(znamy_id).values      # trvalý nebo známý šum
    je_sum_a = je_trvaly_a | agregace["sablona_id"].isin(znamy_id).values

    # hodinový vývoj – jen hodiny, za které existují data (mezery v exportech zůstanou prázdné)
    hodiny = sorted(set().union(*hodiny_pokryti(zpravy, sorted(zpravy["export_poradi"].unique()))))
    vse = agregace.groupby("cas")["pocet"].sum()
    bez_tr = agregace[~je_trvaly_a].groupby("cas")["pocet"].sum()
    bez = agregace[~je_sum_a].groupby("cas")["pocet"].sum()
    h = pd.DataFrame({"cas": pd.DatetimeIndex(hodiny)})
    h["vsechny_zpravy"] = h["cas"].map(vse).fillna(0).astype(int)
    h["bez_trvaleho_sumu"] = h["cas"].map(bez_tr).fillna(0).astype(int)
    h["bez_sumu"] = h["cas"].map(bez).fillna(0).astype(int)

    # anomálie po dnech podle závažnosti
    an["den"] = an["cas_od"].dt.normalize()
    ad = (an.pivot_table(index="den", columns="zavaznost", values="id", aggfunc="count", fill_value=0)
          .reindex(columns=ZAVAZNOSTI, fill_value=0).reset_index().rename(columns={"den": "cas"}))

    # routery
    poradi_z = {z: i for i, z in enumerate(ZAVAZNOSTI)}
    r = zpravy.groupby("router").agg(zpravy=("zprava_id", "size"))
    r["zpravy_bez_sumu"] = zpravy[~je_sum_z].groupby("router").size()
    ar = anomalie_po_routerech(an.drop(columns="den"), zpravy, sablony)
    r["anomalie"] = ar.groupby("router").size()
    for z in ZAVAZNOSTI:                                    # počty anomálií podle závažnosti
        r[z] = ar[ar["zavaznost"] == z].groupby("router").size()
    r["nejvyssi_zavaznost"] = ar.assign(p=ar["zavaznost"].map(poradi_z)).groupby("router")["p"].max().map(
        lambda p: ZAVAZNOSTI[int(p)] if pd.notna(p) else "")
    r = r.fillna({"zpravy_bez_sumu": 0, "anomalie": 0, "nejvyssi_zavaznost": "", **{z: 0 for z in ZAVAZNOSTI}}).astype(
        {"zpravy_bez_sumu": int, "anomalie": int, **{z: int for z in ZAVAZNOSTI}}).reset_index()
    # řazení podle závažnosti: nejdřív počet kritických, pak vysokých, středních a nízkých anomálií,
    # nakonec celkový počet (bez vyhodnocení modelem tak rozhoduje jen počet anomálií)
    r = r.sort_values(ZAVAZNOSTI[::-1] + ["anomalie", "zpravy_bez_sumu"], ascending=False)

    # pokrytí dat jednotlivými exporty
    pok = (zpravy.groupby(["export_poradi", "export"])
           .agg(od=("cas_vlozeni", "min"), do=("cas_vlozeni", "max"), zpravy=("zprava_id", "size"))
           .reset_index().rename(columns={"export_poradi": "poradi"}))

    # souhrn
    s = pd.DataFrame([{
        "zpravy": len(zpravy), "zpravy_bez_trvaleho_sumu": int((~je_trvaly_z).sum()),
        "zpravy_bez_sumu": int((~je_sum_z).sum()), "podil_sumu_pct": round(100 * je_sum_z.mean(), 1), "routery": zpravy["router"].nunique(),
        "sablony": len(sablony), "nove_sablony": int((sablony["nova"] == "True").sum()),
        "anomalie": len(an), "anomalie_vysoka_kriticka": int(an["zavaznost"].isin(["vysoká", "kritická"]).sum()),
        "dny_s_daty": h["cas"].dt.normalize().nunique(),
    }])

    detail = zpravy[~je_sum_z].merge(sablony[["sablona_id", "sablona"]], on="sablona_id", how="left")
    detail = detail[["cas", "router", "kategorie", "zprava", "sablona"]].sort_values("cas", ascending=False)
    if K.ANONYMIZOVAT_ROUTERY:          # v anonymizovaném režimu skrýt adresy a jména i v textu zpráv
        citlive = [(re.compile(v), f"<{n}>") for v, n in K.MASKOVANI if n in ("MAC", "IP", "USER")]
        for vzor, nahrada in citlive:
            detail["zprava"] = detail["zprava"].str.replace(vzor, nahrada, regex=True)

    # šablony po routerech (přesný první a poslední výskyt) – pro dashboard Detail zařízení
    sr = (zpravy.groupby(["router", "sablona_id"])
          .agg(pocet=("zprava_id", "size"), prvni_vyskyt=("cas", "min"), posledni_vyskyt=("cas", "max"))
          .reset_index().merge(sablony[["sablona_id", "sablona", "znamy_sum"]], on="sablona_id", how="left"))
    trvaly = pd.Series(list(zip(sr["router"], sr["sablona_id"]))).isin(sum_dvojice).values
    sr["sum"] = ""
    sr.loc[sr["znamy_sum"].astype(bool).values, "sum"] = "známý"
    sr.loc[trvaly, "sum"] = "trvalý"
    sr = sr[["router", "sablona", "pocet", "prvni_vyskyt", "posledni_vyskyt", "sum"]]

    uloz_csv(sablony, "sablony.csv")
    uloz_csv(sr.sort_values(["router", "pocet"], ascending=[True, False]), "sablony_routery.csv")
    uloz_csv(s, "souhrn.csv")
    uloz_csv(h, "hodiny.csv")
    uloz_csv(ad, "anomalie_den.csv")
    uloz_csv(r, "routery.csv")
    uloz_csv(pok, "pokryti.csv")
    uloz_csv(detail, "zpravy_bez_sumu.csv")
    uloz_csv(ar.sort_values("cas_od", ascending=False), "anomalie_routery.csv")
    uloz_csv(an.drop(columns="den"), "anomalie.csv")                  # doplněn sloupec zavaznost_stupen
    print(f"Krok 5 – přehledy pro dashboard: trvalý šum {int(je_trvaly_z.sum())} zpráv "
          f"({len(sum_dvojice)} dvojic router + šablona), známý šum {int(zpravy['sablona_id'].isin(znamy_id).sum())} zpráv "
          f"({len(znamy_id)} šablon); bez šumu zbývá {s.at[0, 'zpravy_bez_sumu']} z {len(zpravy)} zpráv.")


if __name__ == "__main__":
    main()
