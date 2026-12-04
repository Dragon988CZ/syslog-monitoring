"""
Krok 2 – Zpracování: přiřazení šablon algoritmem Drain3 a agregace počtů.

Drain3 se nejprve naučí na trénovacích exportech (běžný stav sítě). Poté zpracuje
zbývající exporty v časovém pořadí; zpráva, pro kterou Drain3 založí novou šablonu,
je označena jako první výskyt nového typu zprávy. Jako nový typ se hlásí i známá zpráva
v nové podobě – s novým slovem na proměnném místě šablony (viz nove_varianty).

Výstupy: data/vystup/zpravy.csv   (doplněn sloupec sablona_id)
         data/vystup/sablony.csv  (přehled šablon)
         data/vystup/agregace.csv (počty zpráv za hodinu podle routeru a šablony)
         data/vystup/nove_sablony.csv (první výskyty nových šablon – vstup pro krok 3)
"""
import pandas as pd
from drain3 import TemplateMiner
from drain3.masking import MaskingInstruction
from drain3.template_miner_config import TemplateMinerConfig

import konfigurace as K
from spolecne import nacti_csv, uloz_csv


def vytvor_drain():
    cfg = TemplateMinerConfig()
    cfg.drain_sim_th = K.DRAIN_PODOBNOST
    cfg.drain_depth = K.DRAIN_HLOUBKA
    cfg.masking_instructions = [MaskingInstruction(vzor, nazev) for vzor, nazev in K.MASKOVANI]
    cfg.mask_prefix, cfg.mask_suffix = "<", ">"
    cfg.profiling_enabled = False
    return TemplateMiner(config=cfg)


def nove_varianty(zpravy, texty, trenink, drain):
    """Známé zprávy v nové podobě. Pro každé proměnné místo (<*>) šablony si zapamatuje slova,
    která se na něm objevila v trénovacím období. Zpráva, která má po trénovacím období na
    proměnném místě nové slovo (bez číslic), je první výskyt nové varianty známé zprávy –
    např. „…by default accept“ u šablony, která v tréninku znala jen „…by default reject“."""
    nove_sablony = set(zpravy.loc[~trenink, "sablona_id"]) - set(zpravy.loc[trenink, "sablona_id"])
    vysledek = []
    for sid, g in zpravy.groupby("sablona_id"):
        sablona = texty[sid].split()
        pozice = [i for i, slovo in enumerate(sablona) if slovo == "<*>"]
        if not pozice or sid in nove_sablony:           # nové šablony se hlásí samy
            continue
        slova = g["zprava"].map(lambda t: drain.masker.mask(t).split())
        stejna_delka = slova.map(len) == len(sablona)
        znama = {i: set(slova[trenink[g.index] & stejna_delka].map(lambda s: s[i])) for i in pozice}
        hlidat = [i for i in pozice if len(znama[i]) <= K.VARIANTY_MAX_SLOV]
        videne = set()
        for z, s in zip(g.loc[~trenink[g.index] & stejna_delka].itertuples(), slova[~trenink[g.index] & stejna_delka]):
            klic = tuple((i, s[i]) for i in hlidat
                         if s[i] not in znama[i] and not any(c.isdigit() for c in s[i]))
            if klic and klic not in videne:
                videne.add(klic)
                vysledek.append({"sablona_id": sid, "cas": z.cas, "router": z.router,
                                 "zprava_id": z.zprava_id, "export_poradi": z.export_poradi,
                                 "druh": "varianta", "varianta": " ".join(f"{i}={w}" for i, w in klic)})
    return vysledek


def main():
    zpravy = nacti_csv("zpravy.csv", casy=("cas", "cas_vlozeni"))
    zpravy["export_poradi"] = zpravy["export_poradi"].astype(int)
    drain = vytvor_drain()

    trenink = zpravy["export_poradi"] <= K.POCET_TRENOVACICH_EXPORTU
    sablona_id, nove = [], []
    for z in zpravy.itertuples():
        vysledek = drain.add_log_message(z.zprava)
        sablona_id.append(vysledek["cluster_id"])
        if vysledek["change_type"] == "cluster_created" and not trenink[z.Index]:
            nove.append({"sablona_id": vysledek["cluster_id"], "cas": z.cas, "router": z.router,
                         "zprava_id": z.zprava_id, "export_poradi": z.export_poradi,
                         "druh": "šablona", "varianta": ""})
    zpravy["sablona_id"] = sablona_id

    # konečné znění šablon (Drain3 je během učení zobecňuje)
    texty = {c.cluster_id: c.get_template() for c in drain.drain.clusters}
    nove += nove_varianty(zpravy, texty, trenink, drain)
    sablony = (zpravy.groupby("sablona_id")
               .agg(prvni_vyskyt=("cas", "min"), posledni_vyskyt=("cas", "max"),
                    pocet=("zprava_id", "size"), pocet_routeru=("router", "nunique"))
               .reset_index())
    sablony["sablona"] = sablony["sablona_id"].map(texty)
    sablony["nova"] = sablony["sablona_id"].isin({n["sablona_id"] for n in nove if n["druh"] == "šablona"})
    sablony = sablony[["sablona_id", "sablona", "pocet", "pocet_routeru",
                       "prvni_vyskyt", "posledni_vyskyt", "nova"]].sort_values("pocet", ascending=False)

    # agregace: počet zpráv za hodinu podle routeru a šablony
    zpravy["hodina"] = zpravy["cas"].dt.floor("h", ambiguous="NaT", nonexistent="shift_forward")
    agregace = (zpravy.groupby(["hodina", "router", "sablona_id"]).size()
                .reset_index(name="pocet").rename(columns={"hodina": "cas"}))
    agregace["sablona"] = agregace["sablona_id"].map(texty)

    uloz_csv(zpravy.drop(columns=["hodina"]), "zpravy.csv")
    uloz_csv(sablony, "sablony.csv")
    uloz_csv(agregace, "agregace.csv")
    uloz_csv(pd.DataFrame(nove, columns=["sablona_id", "cas", "router", "zprava_id", "export_poradi",
                                         "druh", "varianta"]).sort_values("cas"),
             "nove_sablony.csv")

    print(f"Krok 2 – Drain3: {len(sablony)} šablon, z toho {int(sablony['nova'].sum())} nových "
          f"(objevily se až po trénovacím období); nových variant známých zpráv: "
          f"{sum(n['druh'] == 'varianta' for n in nove)}.")
    return drain


if __name__ == "__main__":
    main()
