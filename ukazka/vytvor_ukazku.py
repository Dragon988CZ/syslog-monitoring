"""
Vytvoří dva vymyšlené exporty syslogů ve formátu, v jakém je ukládá správcovský systém ISPadmin
(CSV s nadbytečnými řádky uživatelského rozhraní). Slouží k vyzkoušení řešení bez skutečných dat.

Názvy routerů, IP a MAC adresy jsou smyšlené (adresy z rozsahů vyhrazených pro dokumentaci).
Data obsahují trvalý šum, známý šum, běžné zprávy i několik anomálií, které má řešení najít.

Spuštění:  python ukazka/vytvor_ukazku.py
Výstup:    ukazka/syslog_ukazka_1.csv a ukazka/syslog_ukazka_2.csv
"""
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

random.seed(42)
SLOZKA = Path(__file__).resolve().parent

ROUTERY = {
    11: ("Vysílač Sever", "192.0.2.11"),
    12: ("Vysílač Jih", "192.0.2.12"),
    13: ("Páteřní router A", "192.0.2.13"),
    14: ("Klient Lesní", "192.0.2.14"),
    15: ("Klient Na Kopci", "192.0.2.15"),
    16: ("Vysílač Údolí", "192.0.2.16"),
}
MAC_CIZI = ["02:00:00:AA:BB:01", "02:00:00:AA:BB:02", "02:00:00:AA:BB:03"]


def ntp(cas):
    t = cas.strftime("%b/%d/%Y %H:%M:%S")
    t2 = (cas + timedelta(seconds=1)).strftime("%b/%d/%Y %H:%M:%S")
    return f"ntp change time {t} => {t2}"


def export(od, do, druhy):
    zaznamy = []

    def pridej(cas, rid, typ, zprava):
        zaznamy.append((cas, rid, typ, zprava))

    # trvalý šum: neúspěšné přihlášení na páteřním routeru zhruba každé 3 minuty
    cas = od
    while cas < do:
        if random.random() < 0.9:
            pridej(cas, 13, "critical", "login failure for user admin from 198.51.100.7 via winbox")
        cas += timedelta(minutes=3)

    den = od
    while den < do:
        # známý šum: odmítání cizích zařízení na vysílači Sever
        for _ in range(random.randint(3, 8)):
            c = den + timedelta(minutes=random.randint(0, 1439)); mac = random.choice(MAC_CIZI)
            pridej(c, 11, "wireless", f"AP: {mac} attempts to associate")
            pridej(c, 11, "wireless", f"AP: {mac} not in local ACL, by default reject")
            if random.random() < 0.5:
                pridej(c, 11, "wireless", f"AP: reject {mac}, banned (last failure - not allowed by access-list)")
        # běžné zprávy: seřízení času na několika routerech
        for rid in (12, 14, 15, 16):
            if random.random() < 0.6:
                c = den + timedelta(minutes=random.randint(0, 1439))
                pridej(c, rid, "critical", ntp(c))
        # ojedinělé neúspěšné přihlášení na vysílači Jih
        if random.random() < 0.3:
            c = den + timedelta(minutes=random.randint(0, 1439))
            pridej(c, 12, "critical", "login failure for user admin from 198.51.100.20 via ssh")
        den += timedelta(days=1)

    if druhy == 1:
        # běžný stav: jednorázové restarty
        pridej(od + timedelta(days=2, hours=3), 16, "critical", "router was rebooted without proper shutdown")
        pridej(od + timedelta(days=5, hours=22), 14, "critical",
               "router rebooted without proper shutdown, probably power outage")
    else:
        # sledované události: stupňující se restarty klienta Lesní (1, 3, 12 za den)
        for d, n in ((1, 1), (3, 3), (5, 12)):
            for i in range(n):
                pridej(od + timedelta(days=d, hours=23, minutes=50 + i % 5), 14, "critical",
                       "router rebooted without proper shutdown, probably power outage")
        pridej(od + timedelta(days=2, hours=4), 16, "critical", "router was rebooted without proper shutdown")
        # nové typy zpráv
        for d in (2, 4):
            pridej(od + timedelta(days=d, hours=11, minutes=26), 15, "critical",
                   "System rebooted because of ping watchdog timeout")
        pridej(od + timedelta(days=3, hours=3), 12, "system", "cpu not running at default frequency")
        pridej(od + timedelta(days=4, hours=17), 16, "system",
               "Firmware upgraded successfully, please reboot for changes to take effect!")
        # neobvyklá četnost: krátký nápor neúspěšných přihlášení na vysílači Jih
        start = od + timedelta(days=6, hours=14)
        for i in range(28):
            pridej(start + timedelta(minutes=2 * i), 12, "critical",
                   "login failure for user root from 203.0.113.50 via ssh")

    zaznamy.sort(key=lambda z: z[0], reverse=True)          # systém řadí od nejnovějších
    return zaznamy


def uloz(nazev, zaznamy):
    radky = [["Výchozí", "", "", "", "", "", ""],
             ["", "Čas vložení", "Čas z routeru", "Název routeru", "IP adresa", "Typ", "Zpráva"],
             ["", "-", "-", "Všechny routery", "", "Vše", ""]]                # řádek s filtry
    for i, (cas, rid, typ, zprava) in enumerate(zaznamy, start=1):
        nazev_r, ip = ROUTERY[rid]
        t = cas.strftime("%d.%m.%Y %H:%M")
        radky.append([f"{i}.", t, t, f"{nazev_r} (ID: {rid})", ip, typ, zprava])
    radky += [["", "2020-2029", "", "", "", "", ""], ["Dnes", "", "", "", "", "", ""]]   # zbytky kalendáře
    with open(SLOZKA / nazev, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f, delimiter=";").writerows(radky)
    print(f"{nazev}: {len(zaznamy)} záznamů")


if __name__ == "__main__":
    uloz("syslog_ukazka_1.csv", export(datetime(2026, 1, 5), datetime(2026, 1, 12), 1))
    uloz("syslog_ukazka_2.csv", export(datetime(2026, 1, 19), datetime(2026, 1, 26), 2))
