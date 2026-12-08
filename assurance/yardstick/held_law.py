"""Plan R2.1 (D455): before a test matter is written, confirm from the library that the law it turns on is held.

Reads each Act and provision by name and number through the held-law search's own exact reading (retrieval.read_provision,
the instrument register and the owner's checked short names), and each judgment by its identity in the case index, with every
treatment record the index holds for it. Read only and free: no model, no vectors, nothing written to the library.

Writes held_law.md beside this file: for each matter, what is held and what is not. A provision or judgment that is not held is
listed as such, and the matter is changed to rest on law that is (R2.1's failure rule).

    python -m assurance.yardstick.held_law --library C:/path/to/the/checkout/holding/legal_database
"""
from __future__ import annotations

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path

from nm.core_engine.retrieval import HybridSearcher
from nm.shared.citation_contracts import instruments_to_read

HERE = Path(__file__).resolve().parent

#: What each of D455's five matters rests on: (the Act's name as an advocate writes it, the provisions by number), then the
#: judgments by their case-index identity. Chosen from the law, before the matter is written; never read by the engine.
MATTERS = {
    "1 Commercial: the cheque, the MSME claim and limitation": {
        "acts": [
            ("Negotiable Instruments Act, 1881", ["138", "139", "141", "142", "143A", "148"]),
            ("Micro, Small and Medium Enterprises Development Act, 2006", ["2", "8", "15", "16", "17", "18", "19", "24"]),
            ("Limitation Act, 1963", ["3", "18", "19", "Article 14", "Article 15", "Article 113"]),
            ("Arbitration and Conciliation Act, 1996", ["7", "11", "12", "43", "Seventh Schedule", "Schedule_1_part_3"]),
            ("Indian Contract Act, 1872", ["59", "60", "61", "73", "74"]),
        ],
        "judgments": [
            "SC_2022_DASHRATHBHAI_TRIKAMBHAI_PATEL_VS_HITESH_MAHENDRABHAI_PATEL",
            "SC_2021_SRIPATI_SINGH_SINCE_DECEASED_THROUGH_VS_THE_STATE_OF_JHARKHAND",
            "SC_2010_RANGAPPA_VS_SRI_MOHA",
            "SC_2019_PERKINS_EASTMAN_ARCHITECTS_DPC_VS_HSCC_INDIA_LIMITED",
            "SC_2019_BHARAT_BROADBAND_NETWORK_LIMITED_VS_UNITED_TELECOMS_LIMITED",
            "SC_2022_GUJARAT_STATE_CIVIL_SUPPLIES_VS_MAHAKALI_FOODS_PVT_LTD_UNIT_2",
            "SC_2021_MS_SILPI_INDUSTRIES_VS_KERALA_STATE_ROAD_TRANSPORT",
            "SC_1999_MS_SAKETH_INDIA_LIMITED_AND_OTHERS_VS_MS_INDIA_SECURITIES_LIMITED",
            "SC_2007_MS_RAHUL_BUILDERS_VS_MS_ARIHANT_FERTILIZERS_CHEMICAL",
        ],
    },
    "2 Criminal: an FIR from a business quarrel; anticipatory bail and quashing": {
        "acts": [
            ("Bharatiya Nagarik Suraksha Sanhita, 2023", ["35", "173", "175", "482", "528"]),
            ("Bharatiya Nyaya Sanhita, 2023", ["3", "61", "316", "318", "351"]),
            ("Indian Partnership Act, 1932", ["13", "48"]),
        ],
        "judgments": [
            "SC_1990_STATE_OF_HARYANA_AND_ORS_VS_CH_BHAJAN_LAL_AND_ORS",
            "SC_2006_MS_INDIAN_OIL_CORPORATION_VS_MS_NEPC_INDIA_LTD_ORS",
            "SC_1964_VELJI_RAGHAVJI_PATEL_VS_STATE_OF_MAHARASHTRA",
            "SC_2014_ARNESH_KUMAR_VS_STATE_OF_BIHAR_ANR",
            "SC_2022_SATENDER_KUMAR_ANTIL_VS_CENTRAL_BUREAU_OF_INVESTIGATI",
            "SC_1980_GURBAKSH_SINGH_SIBBIA_ETC_VS_STATE_OF_PUNJAB",
            "SC_2020_SUSHILA_AGGARWAL_VS_STATE_NCT_OF_DELHI",
            "SC_1995_SALAUDDIN_ABDULSAMAD_SHAIKH_VS_THE_STATE_OF_MAHARASHTRA",
            "SC_2023_PRIYA_INDORIA_VS_THE_STATE_OF_KARNATAKA",
        ],
    },
    "3 Family: maintenance and a domestic violence complaint": {
        "acts": [
            ("Bharatiya Nagarik Suraksha Sanhita, 2023", ["144", "145", "146"]),
            ("Protection of Women from Domestic Violence Act, 2005", ["2", "3", "12", "17", "18", "19", "20", "22", "23", "26",
                                                                       "27", "28", "31"]),
            ("Hindu Adoptions and Maintenance Act, 1956", ["18", "20", "23"]),
            ("Hindu Marriage Act, 1955", ["24"]),
        ],
        "judgments": [
            "SC_2020_RAJNESH_VS_NEHA",
            "SC_2020_SATISH_CHANDER_AHUJA_VS_SNEHA_AHUJA",
            "SC_2006_SR_BATRA_AND_ANR_VS_SMT_TARUNA_BATRA",
            "SC_2022_KAMATCHI_VS_LAKSHMI_NARAYANA",
            "SC_2022_PRABHA_TYAGI_VS_KAMLESH_DEVI",
            "SC_2017_KALYAN_DEY_CHOWDHURY_VS_RITA_DEY_CHOWDHURY_NEE_NANDY",
        ],
    },
    "4 Consumer: an insurance claim refused": {
        "acts": [
            ("Consumer Protection Act, 2019", ["2", "34", "35", "38", "69"]),
            ("Insurance Act, 1938", ["45"]),
            ("Indian Contract Act, 1872", ["17", "19"]),
        ],
        "judgments": [
            "SC_2009_SATWANT_KAUR_SANDHU_VS_NEW_INDIA_ASSURANCE_COMPANY_LTD",
            "SC_2009_STATE_BANK_OF_INDIA_VS_MS_BS_AGRICULTURAL_INDUSTRIESI",
        ],
    },
    "5 Land: an advance under an unregistered agreement to sell": {
        "acts": [
            ("Specific Relief Act, 1963", ["10", "16", "19", "20", "21", "22", "38"]),
            ("Limitation Act, 1963", ["Article 54"]),
            ("Registration Act, 1908", ["17", "49"]),
            ("Transfer of Property Act, 1882", ["3", "52", "53A", "54"]),
            ("Code of Civil Procedure, 1908", ["Order XXXIX Rule 1", "Order XXXIX Rule 2"]),
            ("Indian Stamp Act, 1899", ["33", "35"]),
        ],
        "judgments": [
            "SC_2010_SKALADEVI_VS_VRSOMASUNDARAM_ORS",
            "SC_2003_RAME_GOWDA_D_BY_LRS_VS_M_VARADAPPA_NAIDU_D_BY_LRS_ANR",
            "SC_2011_SARADAMANI_KANDAPPAN_VS_S_RAJALAKSHMI_ORS",
            "SC_1997_KS_VIDYANADAM_AND_ORS_VS_VAIRAVA",
            "SC_2011_SURAJ_LAMP_INDUSTRIES_P_LDTRDIR_VS_STATE_OF_HARYANA_ANR",
            "SC_2000_RK_MOHAMMED_UBAIDULLAH_ORS_VS_HAJEE_CABDUL_WAHAB_D_ORS",
            "SC_1995_NP_THIRUGNANAM_D_BY_LRS_VS_DR_R_JAGAN_MOHAN_RAO_ORS",
            "SC_2019_KAMAL_KUMAR_VS_PREMLATA_JOSHI",
            "SC_1953_LALA_DURGA_PRASAD_AND_ANOTHER_VS_LALA_DEEP_CHAND_AND_OTHERS",
        ],
    },
}


def _provisions(searcher):
    collection = searcher.collections["provision"]
    held = collection.instrument_keys()
    out = {}
    for matter, spec in MATTERS.items():
        rows = []
        for act, numbers in spec["acts"]:
            readable, why_none = instruments_to_read(act, held, searcher.aliases)
            acts = collection.kept_acts(readable) if readable else ()
            if len(acts) != 1:
                rows.append((act, "-", "not held" if not acts else "more than one held Act", why_none or "", ""))
                continue
            for number in numbers:
                read = collection.read_provision(acts[0], number)
                words = " ".join((read["sources"][0]["text"] if read["sources"] else "").split())
                rows.append((act, number, "held" if read["state"] == "found" else read["state"].replace("_", " "),
                             read["provision_key"] or "", words[:150]))
        out[matter] = rows
    return out


def _judgments(index_path):
    out = {}
    with closing(sqlite3.connect(f"file:{index_path}?mode=ro", uri=True)) as db:
        for matter, spec in MATTERS.items():
            rows = []
            for case_id in spec["judgments"]:
                case = db.execute("select title, year, court from cases where case_id=?", (case_id,)).fetchone()
                records = db.execute("select treating_case_id, verb, grade from treatment where target_case_id=? order by "
                                     "treating_year", (case_id,)).fetchall()
                adverse = [f"{verb} by {by}" for by, verb, grade in records if grade == "adverse"]
                rows.append((case_id, "held" if case else "not held", f"{case[0]} ({case[1]})" if case else "",
                             len(records), "; ".join(adverse)))
            out[matter] = rows
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--library", required=True, help="the checkout holding legal_database/ and .nm/ (read only)")
    root = Path(parser.parse_args().library)
    searcher = HybridSearcher.local(root=root)
    provisions, judgments = _provisions(searcher), _judgments(root / ".nm" / "identity.db")
    lines = ["# What the five test matters rest on, read from the library (plan R2.1, D455)", "",
             f"Provision store revision: {searcher.collections['provision'].revision()}. Case index: .nm/identity.db. "
             "Read by exact name and number; nothing here says the law is current or applies - only that it is held.", "",
             "Found 8 Dec 2026: the Arbitration Act's Seventh Schedule (the arbitrator's relationships that make one ineligible, "
             "section 12(5)) is held, but stored as the Act's 'Schedule (part 3)' (key Schedule_1_part_3), so it cannot be read by "
             "its own name; search finds it. For the named lookup (R3).", ""]
    for matter in MATTERS:
        lines += [f"## {matter}", "", "| Act | Provision | Held? | Held as | Opening words |", "|---|---|---|---|---|"]
        lines += [f"| {act} | {num} | {state} | {key} | {words.replace('|', '/')} |" for act, num, state, key, words in
                  provisions[matter]]
        lines += ["", "| Judgment | Held? | Title | Treatment records | Adverse records |", "|---|---|---|---|---|"]
        lines += [f"| {case} | {state} | {title} | {count} | {adverse} |" for case, state, title, count, adverse in
                  judgments[matter]]
        lines.append("")
    (HERE / "held_law.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    missing = [(m, r[0], r[1]) for m, rows in provisions.items() for r in rows if r[2] != "held"]
    missing += [(m, r[0], "") for m, rows in judgments.items() for r in rows if r[1] != "held"]
    print(f"{sum(map(len, provisions.values()))} provisions and {sum(map(len, judgments.values()))} judgments read; "
          f"{len(missing)} not held")
    for item in missing:
        print("  not held:", *item)


if __name__ == "__main__":
    main()
