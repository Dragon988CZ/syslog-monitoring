"""
Krok 1 – Vstupní vrstva.

Načte všechny exporty syslogů ze složky data/vstup (Excel .xls/.xlt/.xlsx nebo CSV),
odstraní nadbytečné řádky uživatelského rozhraní a převede záznamy do jednotného formátu.

Výstup: data/vystup/zpravy.csv (bez šablon – ty doplní krok 2)
"""
import csv
import hashlib
import io
import re
from datetime import datetime

import pandas as pd

import konfigurace as K
from spolecne import uloz_csv

RE_ID_ZAZNAMU = re.compile(r"^\d+\.$")          # platný záznam má ID ve tvaru "123."
RE_ROUTER = re.compile(r"^(.*?)\s*\(ID:\s*(\d+)\)\s*$")


def _radky_excel(cesta):
    """Vrátí řádky listu jako seznam seznamů řetězců (datum z Excelu převede na text)."""
    if cesta.suffix.lower() == ".xlsx":
        df = pd.read_excel(cesta, header=None, dtype=object)
        return [["" if pd.isna(v) else v for v in r] for r in df.values.tolist()]
    import xlrd
    kniha = xlrd.open_workbook(cesta)
    list_ = kniha.sheet_by_index(0)
    radky = []
    for i in range(list_.nrows):
        radek = []
        for bunka in list_.row(i):
            if bunka.ctype == xlrd.XL_CELL_DATE:
                radek.append(xlrd.xldate.xldate_as_datetime(bunka.value, kniha.datemode))
            else:
                radek.append(bunka.value)
        radky.append(radek)
    return radky


def _radky_csv(cesta):
    text = cesta.read_bytes().decode("utf-8-sig")
    oddelovac = ";" if text.count(";") > text.count(",") else ","
    return list(csv.reader(io.StringIO(text), delimiter=oddelovac))


def _na_cas(hodnota):
    if isinstance(hodnota, datetime):
        return hodnota
    if isinstance(hodnota, float):                       # sériové číslo Excelu
        return pd.Timestamp("1899-12-30") + pd.to_timedelta(hodnota, unit="D")
    return datetime.strptime(str(hodnota).strip(), K.FORMAT_CASU)


def nacti_export(cesta):
    """Načte jeden export a vrátí DataFrame v jednotném formátu."""
    radky = _radky_excel(cesta) if cesta.suffix.lower() in (".xls", ".xlt", ".xlsx") else _radky_csv(cesta)

    # najít řádek hlavičky (obsahuje názvy sloupců)
    hlavicka_i = next(i for i, r in enumerate(radky) if "Čas z routeru" in [str(x).strip() for x in r])
    hlavicka = [str(x).strip() for x in radky[hlavicka_i]]
    idx = {nazev: hlavicka.index(nazev) for nazev in K.SLOUPCE}

    zaznamy, nadbytecne = [], 0
    for r in radky[hlavicka_i + 1:]:
        if not r or not RE_ID_ZAZNAMU.match(str(r[0]).strip()):
            nadbytecne += 1
            continue
        zaznamy.append({K.SLOUPCE[n]: r[i] for n, i in idx.items()})

    df = pd.DataFrame(zaznamy)
    df["cas"] = df["cas"].map(_na_cas)
    df["cas_vlozeni"] = df["cas_vlozeni"].map(_na_cas)
    rozdel = df["router"].astype(str).str.extract(RE_ROUTER)
    df["router_id"] = rozdel[1]
    df["router"] = rozdel[0].fillna(df["router"].astype(str)).str.strip()
    bez_nazvu = df["router"].str.fullmatch(r"[-\s]*")          # router bez názvu v systému
    df.loc[bez_nazvu, "router"] = "router ID " + df.loc[bez_nazvu, "router_id"].fillna("?")
    if K.ANONYMIZOVAT_ROUTERY:                                  # názvy nahradit identifikátorem
        df["router"] = "router ID " + df["router_id"].fillna("?")
    df["zprava"] = df["zprava"].astype(str).str.strip()
    df["kategorie"] = df["kategorie"].astype(str).str.strip()
    df["export"] = cesta.name
    return df, nadbytecne + hlavicka_i + 1


def nacti_vse():
    soubory = sorted(p for p in K.VSTUP.iterdir()
                     if p.suffix.lower() in (".xls", ".xlt", ".xlsx", ".csv"))
    if not soubory:
        raise SystemExit(f"Ve složce {K.VSTUP} nejsou žádné exporty (.xls, .xlt, .xlsx, .csv). "
                         "Pro vyzkoušení lze použít ukázková data ze složky ukazka (viz README.md).")
    exporty, otisky = [], set()
    for cesta in soubory:
        df, nadbytecne = nacti_export(cesta)
        otisk = hashlib.md5(pd.util.hash_pandas_object(
            df[["cas", "router", "zprava"]], index=False).values.tobytes()).hexdigest()
        if otisk in otisky:                       # stejný export v jiném formátu
            print(f"  {cesta.name}: duplicitní export, přeskočen")
            continue
        otisky.add(otisk)
        print(f"  {cesta.name}: {len(df)} záznamů, {nadbytecne} nadbytečných řádků")
        exporty.append(df)

    # seřadit exporty podle času vložení a očíslovat (1 = nejstarší)
    exporty.sort(key=lambda d: d["cas_vlozeni"].min())
    for poradi, df in enumerate(exporty, start=1):
        df["export_poradi"] = poradi
    vse = pd.concat(exporty, ignore_index=True)

    tz = K.CASOVA_ZONA
    for sl in ("cas", "cas_vlozeni"):
        vse[sl] = pd.to_datetime(vse[sl]).dt.tz_localize(tz, ambiguous="NaT", nonexistent="shift_forward")
    # zprávy zapsané hned po startu routeru nesou neseřízený čas – použije se čas vložení
    po_startu = vse["zprava"].str.contains("|".join(f"(?:{v})" for v in K.ZPRAVY_PO_STARTU),
                                           case=False, regex=True)
    vse.loc[po_startu, "cas"] = vse.loc[po_startu, "cas_vlozeni"]
    if po_startu.any():
        print(f"  u {po_startu.sum()} zpráv zapsaných po startu routeru použit čas vložení")
    vse = vse.sort_values(["cas", "cas_vlozeni"], kind="stable").reset_index(drop=True)
    vse.insert(0, "zprava_id", range(1, len(vse) + 1))
    return vse[["zprava_id", "cas", "cas_vlozeni", "router", "router_id", "ip",
                "kategorie", "zprava", "export", "export_poradi"]]


if __name__ == "__main__":
    K.VYSTUP.mkdir(parents=True, exist_ok=True)
    print("Krok 1 – načítání exportů:")
    zpravy = nacti_vse()
    uloz_csv(zpravy, "zpravy.csv")
    print(f"Celkem {len(zpravy)} záznamů z {zpravy['export'].nunique()} exportů "
          f"({zpravy['cas'].min():%d. %m. %Y} – {zpravy['cas'].max():%d. %m. %Y}).")
