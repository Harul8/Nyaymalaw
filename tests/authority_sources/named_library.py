"""A library made to be asked for by name, in the shape of the real one, which no test reads (CR-21). Its judgments' names carry what the real
library's names carry: "& Ors", a name cut short with " ...", a last word that has lost its letters, a misspelling, and one name for several
judgments. Every judgment, party and citation in it is invented. Its Acts have the titles of real ones, because a short name such as IPC stands
for a real Act; the words of their sections are made up.
"""
import json

from nm.authority_sources.case_names import Found, Held, Names
from tests.authority_sources.small_library import HC, SC, _judgment, _section, _store, _the_judgments

TELANGANA = "High Court for the State of Telangana"

#: Each judgment: its name in the library, its court, its year, and its citations, each with whether it is confirmed.
JUDGED = [
    # Cut short in the middle of the first party's name.
    ("M/S Kaveri Rubber Industries Private ... vs Anil Chand Mitra", SC, 2023, [("(2023) 5 SCC 100", True), ("AIR 2023 SUPREME COURT 3000", True)]),
    ("Gulmohar Textiles Ltd. & Ors vs Union Of India (Uoi) & Anr", SC, 1984, [("1984 AIR 121", True), ("AIRONLINE 1984 SC 309", False)]),
    # Its last word has lost its last letter.
    ("Land Acquisition Officer, Guntur vs P. Appa Ra", HC, 2007, [("2007(4)ALD137", True)]),
    # Misspelt in the library.
    ("Smt. Nirmala Devi Chaturvedi vs Bhaskar Cemant Works", SC, 1991, [("1991 Supp (2) SCC 40", True), ("AIR1991SC1950", True)]),
    # One name for three judgments.
    ("Mallesham vs State Of A.P.", HC, 2001, []),
    ("G. Mallesham And Another vs The State Of Andhra Pradesh", HC, 2002, [("2002 (1) ALT 77", True)]),
    ("Mallesham vs State Of A.P., Rep. By Its Public Prosecutor", HC, 2002, [("2002 (5) ALT 12", True)]),
    # Parties like those of a judgment that is not held.
    ("Rakesh Kumar Tandon vs Sunanda Tandon", SC, 1999, [("(1999) 3 SCC 210", True)]),
    ("T. Venkanna vs Kotamma And Ors. Etc. Etc", HC, 1988, [("AIR 1988 AP 14", True)]),
    ("Varuna Seaboard Bank vs Harisena Velgonda", SC, 1996, [("(1996) 2 SCC 5", False)]),
]
ACTS = {
    "UNION_1860_PENAL": "The Indian Penal Code, 1860",
    "UNION_1973_PROCEDURE": "The Code of Criminal Procedure, 1973",
    "UNION_1881_INSTRUMENTS": "The Negotiable Instruments Act, 1881",
    "UNION_1956_COMPANIES": "The Companies Act, 1956",
    "UNION_2013_COMPANIES": "The Companies Act, 2013",
    "UNION_2005_VIOLENCE": "The Protection of Women from Domestic Violence Act, 2005",
    "UNION_1950_CONSTITUTION": "The Constitution of India",
    "STATE_1967_FOREST": "Telangana Forest Act, 1967.",  # some titles in the store end with a stop
}
PROVISIONS = {"UNION_1860_PENAL": ("420", "420A", "498A"), "UNION_1973_PROCEDURE": ("41", "482"), "UNION_1881_INSTRUMENTS": ("138",),
              "UNION_1956_COMPANIES": ("433",), "UNION_2013_COMPANIES": ("241",), "UNION_2005_VIOLENCE": ("12",), "UNION_1950_CONSTITUTION": ("21", "226"), "STATE_1967_FOREST": ("20",)}


def full_title(name: str, court: str, year: int, cited: list[tuple[str, bool]]) -> str:
    """What NM calls a judgment: its name, its first confirmed citation, its court and its year."""
    return f"{name}{next((f', {text}' for text, sure in cited if sure), '')} ({court}, {year})"


def title(name: str) -> str:
    """The full title of a judgment of the library above."""
    return full_title(*next(one for one in JUDGED if one[0] == name))


class OnlyNames:
    """The judgments' names without the library's files. Each judgment is given as `JUDGED` gives it."""

    def __init__(self, *judged):
        self.held = [Held(f"CASE_{at:05}", full_title(name, court, year, cited), name, court, year, tuple(cited))
                     for at, (name, court, year, cited) in enumerate(judged)]
        self.names = Names(self.held)

    def find(self, asked: str) -> Found:
        return self.names.find(asked)

    def opened(self, asked: str) -> str | None:
        """The name of the judgment that opens, as the library has it."""
        found = self.find(asked).case
        return next((one.name for one in self.held if one.case == found), None)

    def near(self, asked: str) -> list[str]:
        """The names of the judgments that are offered instead, as the library has them, the closest first."""
        found = self.find(asked)
        assert found.case is None or not found.near, "one is opened, or several are offered"
        return [next(one.name for one in self.held if title.startswith(one.title)) for title in found.near]


def crowd(count: int, first: str = "", second: str = "", *, year: int | None = None):
    """As many judgments between strangers. `first` is a word that every first party has, and `second` is every second party."""
    begin, middle, end = ("Bor", "Chet", "Dhan", "Gop", "Kist", "Lach", "Mogl", "Nars", "Pull", "Tark"), ("a", "e", "o", "u"), ("ddolla", "konda", "manchi", "palli", "velli")
    made = [one + two + three for one in begin for two in middle for three in end]
    return [(f"{first} {made[at % 200]} vs {second or made[(7 * at + at // 200 + 1) % 200]}".strip(), HC, year or 1960 + at % 60, []) for at in range(count)]


def make(folder, judged=None, spoil=lambda db, place: None):
    """The library on disk. `judged` puts other judgments in it than the ones above, and `spoil` a fault before the files are sealed."""
    kept = [("Supreme Court" if court == SC else "Telangana HC", _judgment(f"CASE_{at:05}_{year}", name, court, year, [
        ("1", 1, 1, f"1. Leave is granted in matter {at}."), ("2", 1, 1, "2. The appeal is allowed.")], cited))
        for at, (name, court, year, cited) in enumerate(JUDGED if judged is None else judged)]
    _store(folder, "acts_v5", "bare_act", [row for act, numbers in PROVISIONS.items() for number in numbers for row in _section(
        act, ACTS[act], number, f"{number}. What this section says was made up for a test.")], "bare_acts.lineage.json", _the_acts)
    _store(folder, "judgments_v4", "case_law", [row for _, rows in kept for row in rows], "judgments.lineage.json",
           lambda db, place: (_the_judgments(db, place, kept), spoil(db, place)))


def _the_acts(db, _):
    db.execute("create index idx_chunks_doc_act on chunks(doc_type, act_id, section_number)")
    db.execute("create table acts (act_id text primary key, record text)")
    db.executemany("insert into acts values (?, ?)", [(act, json.dumps({"title": called, "standing": "in force", "source": "india_code"}))
                                                     for act, called in ACTS.items()])
