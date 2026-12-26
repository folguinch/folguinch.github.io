import argparse
import re
from pathlib import Path
import bibtexparser
import yaml

MONTH_MAP = {
    "jan": "01", "january": "01", "1": "01", "01": "01",
    "feb": "02", "february": "02", "2": "02", "02": "02",
    "mar": "03", "march": "03", "3": "03", "03": "03",
    "apr": "04", "april": "04", "4": "04", "04": "04",
    "may": "05", "5": "05", "05": "05",
    "jun": "06", "june": "06", "6": "06", "06": "06",
    "jul": "07", "july": "07", "7": "07", "07": "07",
    "aug": "08", "august": "08", "8": "08", "08": "08",
    "sep": "09", "sept": "09", "september": "09", "9": "09", "09": "09",
    "oct": "10", "october": "10", "10": "10",
    "nov": "11", "november": "11", "11": "11",
    "dec": "12", "december": "12", "12": "12",
}

JOURNAL_MACROS = {
    r"\apj": "The Astrophysical Journal",
    r"\apjl": "The Astrophysical Journal Letters",
    r"\apjs": "The Astrophysical Journal Supplement Series",
    r"\aj": "The Astronomical Journal",
    r"\mnras": "Monthly Notices of the Royal Astronomical Society",
    r"\aap": "Astronomy & Astrophysics",
    r"\aaps": "Astronomy & Astrophysics Supplement Series",
    r"\pasj": "Publications of the Astronomical Society of Japan",
    r"\pasp": "Publications of the Astronomical Society of the Pacific",
    r"\nat": "Nature",
    r"\sci": "Science",
    r"\araa": "Annual Review of Astronomy and Astrophysics",
    r"\icarus": "Icarus",
}

ACCENTS = {
    r"\'a": "á", r"\'e": "é", r"\'i": "í", r"\'\i": "í", r"\'o": "ó", r"\'u": "ú",
    r"\'A": "Á", r"\'E": "É", r"\'I": "Í", r"\'O": "Ó", r"\'U": "Ú",
    r"\~n": "ñ", r"\~N": "Ñ",
    r'\"a': "ä", r'\"e': "ë", r'\"i': "ï", r'\"o': "ö", r'\"u': "ü",
}
class DoubleQuotedStr(str):
    pass


class NoAliasDumper(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


NoAliasDumper.add_representer(
    DoubleQuotedStr,
    lambda dumper, data: dumper.represent_scalar("tag:yaml.org,2002:str", data, style='"'),
)

def clean_latex(text: str) -> str:
    """Expand common LaTeX macros/accents and strip braces."""
    text = str(text)
    for latex_seq, char in ACCENTS.items():
        text = text.replace(latex_seq, char)
    text = re.sub(r"[{}]", "", text)
    for macro, full_name in JOURNAL_MACROS.items():
        text = re.sub(rf"{re.escape(macro)}\b", full_name, text)
    text = text.replace(r"\&", "&").replace("~", " ")
    return re.sub(r"\s+", " ", text).strip()


def load_bib_entries(bib_path: Path) -> list[dict]:
    """Load entries as plain dicts under both bibtexparser v2 and v1."""
    if hasattr(bibtexparser, "parse_file"):
        library = bibtexparser.parse_file(str(bib_path))
        return [
            {k.lower(): f.value for k, f in entry.fields_dict.items()}
            for entry in library.entries
        ]
    with bib_path.open("r", encoding="utf-8") as f:
        parser = bibtexparser.bparser.BibTexParser(common_strings=True)
        return bibtexparser.load(f, parser=parser).entries


def parse_authors(raw_authors: str, highlight_name: str = "") -> tuple[list[str], bool]:
    """Return formatted author list (with target highlighted) and whether target is first author."""
    authors = []
    is_first = False

    for idx, person in enumerate(re.split(r"\s+and\s+", raw_authors.strip())):
        person = clean_latex(person)
        if not person:
            continue
        if "," in person:
            parts = [p.strip() for p in person.split(",", 1)]
            name = f"{parts[1]} {parts[0]}".strip()
        else:
            name = person

        if highlight_name and highlight_name.lower() in name.lower():
            if idx == 0:
                is_first = True
            name = f"**{name}**"
        authors.append(name)

    return authors, is_first


def parse_date(entry: dict) -> str:
    """Format year and optional month into YYYY or YYYY-MM for RenderCV."""
    year = clean_latex(entry.get("year", ""))
    raw_month = clean_latex(entry.get("month", "")).lower().strip(".")
    month = MONTH_MAP.get(raw_month, "")
    if year and month:
        return f"{year}-{month}"
    return year or "1900"


def bib_to_rendercv_entry(
    entry: dict,
    highlight_name: str = "",
    include_role: bool = True,
) -> tuple[dict, bool]:
    """Convert a BibTeX dict to a RenderCV PublicationEntry dict and first-author flag."""
    authors, is_first = parse_authors(entry.get("author", ""), highlight_name)
    pub = {
        "title": DoubleQuotedStr(clean_latex(entry.get("title", "Untitled"))),
        "authors": authors,
        "date": parse_date(entry),
    }

    journal = entry.get("journal") or entry.get("booktitle") or entry.get("publisher") or ""
    if journal:
        pub["journal"] = clean_latex(journal)

    doi = clean_latex(entry.get("doi", ""))
    arxiv = clean_latex(entry.get("arxiv") or entry.get("eprint", ""))
    url = clean_latex(entry.get("url") or entry.get("html", ""))

    if doi:
        pub["doi"] = doi
    elif arxiv:
        pub["url"] = f"https://arxiv.org{arxiv}"
    elif url:
        pub["url"] = url

    if include_role and not is_first:
        custom_role = clean_latex(entry.get("role", ""))
        role_label = custom_role or ("First Author"
                                     if is_first else
                                     "Provide comments")
        pub["role"] = f"Role: *{role_label}*"

    return pub, is_first

def number_entries_descending(entries: list[dict]) -> list[dict]:
    """Prepend [N] ... [1] to publication titles so newest gets the highest number."""
    total = len(entries)
    numbered = []
    for idx, item in enumerate(entries):
        copy = dict(item)
        copy["title"] = DoubleQuotedStr(f"[{total - idx}] {copy['title']}")
        numbered.append(copy)
    return numbered


def update_cv_yaml(
    bib_path: Path,
    cv_yaml_path: Path,
    highlight_name: str,
    exclude_selected_from_all: bool = False,
) -> None:
    entries = load_bib_entries(bib_path)

    # 1. Preserve input order from papers.bib for Selected Publications (without role)
    selected_pubs = []
    for entry in entries:
        is_selected = clean_latex(entry.get("selected", "")).lower() in {"true", "yes", "1"}
        if is_selected:
            rc_entry, _ = bib_to_rendercv_entry(entry, highlight_name, include_role=False)
            selected_pubs.append(rc_entry)

    # 2. Sort newest-first for First-Author and Co-Author lists (with role)
    sorted_entries = sorted(entries, key=parse_date, reverse=True)
    first_author_pubs = []
    coauthor_pubs = []

    for entry in sorted_entries:
        is_selected = clean_latex(entry.get("selected", "")).lower() in {"true", "yes", "1"}
        if exclude_selected_from_all and is_selected:
            continue

        rc_entry, is_first = bib_to_rendercv_entry(entry, highlight_name, include_role=True)
        if is_first:
            first_author_pubs.append(rc_entry)
        else:
            coauthor_pubs.append(rc_entry)

    numbered_first = number_entries_descending(first_author_pubs)
    numbered_co = number_entries_descending(coauthor_pubs)

    # Mark the boundary between first-author and co-author papers with a divider line
    if numbered_first and numbered_co:
        numbered_co[0]["separator"] = "---"

    combined_pubs = numbered_first + numbered_co

    def norm(k: str) -> str:
        return k.strip().lower().replace(" ", "_")

    with cv_yaml_path.open("r", encoding="utf-8") as f:
        cv_data = yaml.safe_load(f) or {}

    cv_block = cv_data.setdefault("cv", {}) or {}
    cv_data["cv"] = cv_block
    old_sections = cv_block.setdefault("sections", {}) or {}

    selected_key = next(
        (k for k in old_sections if norm(k) == "selected_publications"),
        "selected_publications",
    )
    pubs_key = next(
        (k for k in old_sections if norm(k) == "publications"),
        "publications",
    )

    pub_norms = {"selected_publications", "publications", "first_author_publications", "coauthor_publications"}
    items = [(k, v) for k, v in old_sections.items() if norm(k) not in pub_norms]

    if selected_pubs:
        target_idx = next(
            (i for i, (k, _) in enumerate(items) if norm(k) == "conferences"),
            None,
        )
        if target_idx is None:
            proj_idx = next(
                (i for i, (k, _) in enumerate(items) if "project" in norm(k)),
                None,
            )
            target_idx = (proj_idx + 1) if proj_idx is not None else len(items)

        items.insert(target_idx, (selected_key, selected_pubs))

    if combined_pubs:
        items.append((pubs_key, combined_pubs))

    cv_block["sections"] = dict(items)

    with cv_yaml_path.open("w", encoding="utf-8") as f:
        yaml.dump(cv_data, f, Dumper=NoAliasDumper, sort_keys=False, allow_unicode=True)

    print(
        f"Updated {cv_yaml_path}: "
        f"{len(selected_pubs)} selected, "
        f"{len(numbered_first)} first-author, "
        f"{len(numbered_co)} co-author."
    )

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync _bibliography/papers.bib into _data/cv.yml for RenderCV.")
    parser.add_argument("--bib", type=Path, default=Path("_bibliography/papers.bib"))
    parser.add_argument("--cv", type=Path, default=Path("_data/cv.yml"))
    parser.add_argument("--name", required=True, help="Your last name to detect first-author papers (e.g. 'Olguin')")
    parser.add_argument(
        "--no-duplicate-selected",
        action="store_true",
        help="Exclude selected papers from the first-author and co-author lists",
    )
    args = parser.parse_args()

    update_cv_yaml(
        bib_path=args.bib,
        cv_yaml_path=args.cv,
        highlight_name=args.name,
        exclude_selected_from_all=args.no_duplicate_selected,
    )
