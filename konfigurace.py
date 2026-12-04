"""
Konfigurace řešení. Jiný poskytovatel upravuje především tento soubor
(a případně funkci nacti_export v krok1_nacteni.py, pokud má jiný formát exportu).
"""
from pathlib import Path

ZAKLAD = Path(__file__).resolve().parent
VSTUP = ZAKLAD / "data" / "vstup"      # sem se ukládají exporty syslogů (Excel / CSV)
VYSTUP = ZAKLAD / "data" / "vystup"    # sem se zapisují výstupní CSV soubory pro Grafanu

CASOVA_ZONA = "Europe/Prague"

# --- Vstupní formát (ISPadmin) ---------------------------------------------
# Názvy sloupců v exportu a jejich význam v jednotném formátu.
SLOUPCE = {
    "Čas vložení": "cas_vlozeni",
    "Čas z routeru": "cas",
    "Název routeru": "router",
    "IP adresa": "ip",
    "Typ": "kategorie",
    "Zpráva": "zprava",
}
FORMAT_CASU = "%d.%m.%Y %H:%M"

# Anonymizace: True = názvy routerů se nahradí identifikátorem z ISPadminu („router ID 37“)
# a v textu zpráv zobrazovaných v dashboardech se skryjí IP a MAC adresy a uživatelská jména,
# např. pro ukázky a screenshoty. Pro běžný provoz nastavte False (technik uvidí skutečné údaje).
ANONYMIZOVAT_ROUTERY = True

# Zprávy, které router zapisuje hned po startu, ještě před seřízením svých hodin (např. o restartu
# po výpadku napájení). Čas z routeru u nich neodpovídá skutečnosti, proto se jako čas události
# použije čas vložení do správcovského systému.
ZPRAVY_PO_STARTU = [
    r"rebooted without proper shutdown",
    r"rebooted because of",
]

# --- Učení ------------------------------------------------------------------
# Kolik prvních exportů (seřazených podle času) slouží k naučení běžného stavu.
POCET_TRENOVACICH_EXPORTU = 1

# --- Drain3 -----------------------------------------------------------------
DRAIN_PODOBNOST = 0.4     # práh podobnosti zprávy se šablonou
DRAIN_HLOUBKA = 4         # hloubka stromu
# Nové varianty známých zpráv: nové slovo na proměnném místě (<*>) šablony se hlásí jako nový typ
# zprávy. Místa, na kterých se už v trénovacím období střídalo více slov, jsou skutečně proměnná
# a nehlídají se.
VARIANTY_MAX_SLOV = 10
# Maskování proměnných částí zpráv (pořadí je důležité).
MASKOVANI = [
    (r"([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}", "MAC"),
    (r"((?<=[^A-Za-z0-9])|^)(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})((?=[^A-Za-z0-9])|$)", "IP"),
    (r"[A-Z][a-z]{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}", "CAS"),
    (r"(?<=for user )\S+", "USER"),
    (r"((?<=[^A-Za-z0-9])|^)([\-\+]?\d+)((?=[^A-Za-z0-9])|$)", "NUM"),
]

# --- Detekce anomálií ---------------------------------------------------------
# Neobvyklá četnost: hodinový počet zpráv (router + šablona) je anomálií, pokud
#   počet >= MIN_POCET  a  počet > max(průměr + SIGMA * směrodatná odchylka, NASOBEK * průměr)
CETNOST_SIGMA = 3
CETNOST_NASOBEK = 2
CETNOST_MIN_POCET = 10

# Sledované události: zprávy, o kterých chce poskytovatel vědět vždy, i když nejsou nové
# ani časté (regulární výrazy, bez ohledu na velikost písmen). Seznam lze libovolně rozšířit.
SLEDOVANE_VZORY = [
    r"rebooted without proper shutdown",
    r"rebooted because of .*watchdog",
    r"kernel failure",
    r"out of memory",
]

# Známý šum: šablony, které detektor neobvyklé četnosti ignoruje (zůstávají v datech
# i v dashboardu). U referenčního poskytovatele jde podle technika o běžné odmítání
# neznámých zařízení seznamem povolených klientů (access list) na přístupových bodech.
ZNAMY_SUM = [
    r"attempts to associate",
    r"not in local ACL",
    r"banned \(last failure",
]

# Trvalý šum (pro přehledy v dashboardu): dvojice router + šablona, která se v trénovacím
# období vyskytovala alespoň v TRVALY_SUM_PODIL hodin (0.5 = v polovině hodin). Takové zprávy jsou „běžným pozadím“
# (např. neustále se opakující neúspěšné přihlášení) a v přehledech se zobrazují zvlášť.
TRVALY_SUM_PODIL = 0.5

# Adresa, na které jsou výstupní CSV dostupné pro Grafanu (python -m http.server 8000 --directory data/vystup)
ADRESA_DAT = "http://localhost:8000"
