#!/usr/bin/env python3
# by Torben Menke https://entorb.net

# ruff: noqa: RUF001, RUF003, D103

"""
Check chapter .tex files for known issues and propose fixes.

reads hpmor.tex for list of uncommented/relevant/e.g. translated) chapter files
ignores all lines starting with '%'
improvements are proposed via chapters/*-autofix.tex files
configuration in check_chapters_settings.py
"""

import difflib
import re
from multiprocessing import Pool, cpu_count
from os import chdir
from pathlib import Path

from check_chapters_settings import settings

# ensure we are in hpmor root dir
chdir(Path(__file__).parents[1])
assert Path("./chapters").is_dir()


# pos lookahead: (?=...)
# neg lookahead: (?!...)
# pos lookbehind (?<=...)
# neg lookbehind (?<!...)

# in EN the quotations are “...” and ‘...’ (for quotations in quotations)
# in DE the quotations are „...“ and ‚...‘ (for quotations in quotations)
# Apostroph: ’

# TODO: \latersection must be at newline

# chars manually find and replace
# *, ", ', », «, ”,

# continue sentence in lower case
# (,“[^„]+„)([A-Z]) -> \1\l\2


def get_list_of_chapter_files() -> list[Path]:
    """
    Read hpmor.tex, extract list of (not-commented out) chapter files.

    returns list of filenames
    """
    list_of_files: list[Path] = []
    with Path("hpmor.tex").open(encoding="utf-8") as fh:
        for line in fh:
            my_match = re.search(r"^.*include\{(chapters/.+?)\}.*$", line)
            if my_match:
                include_path = my_match.group(1)
                p = Path(f"{include_path}.tex")
                if p.is_file():
                    list_of_files.append(p)
    return list_of_files


def multiline_check(s: str) -> str:
    """Check regarding linebreaks."""
    # end of line: LF only
    s = re.sub(r"\r\n?", r"\n", s)

    # more than 1 empty line
    s = re.sub(r"\n\n\n+", r"\n\n", s)

    if settings["lang"] != "EN":
        # line before \translatorsnote must end with %
        s = re.sub(r"(?<!%)\n(\\translatorsnote)", r"%\n\1", s)
    return s


def process_file(file_in: Path) -> bool:
    """
    Check file for known issues.

    returns issues_found = True if we have a finding
    a proposed fix is written to chapters/*-autofix.tex
    """
    issues_found = False
    cont = file_in.read_text(encoding="utf-8")

    cont_orig = cont
    cont = multiline_check(s=cont_orig)
    if cont != cont_orig:
        issues_found = True
    del cont_orig

    # now split per line
    cont_lines_orig = cont.split("\n")
    del cont
    cont_lines_new: list[str] = []
    for line in cont_lines_orig:
        line_orig = line
        # keep commented-out lines as they are
        if re.match(r"^\s*%", line):
            cont_lines_new.append(line)
        else:
            # check not commented-out lines
            line = fix_line(s=line)  # noqa: PLW2901
            cont_lines_new.append(line)
            if issues_found is False and line_orig != line:
                issues_found = True
    unbalanced = check_quote_balance(cont_lines_new) if settings["lang"] == "DE" else []
    if settings["lang"] == "DE":
        unbalanced += check_manual_terms(cont_lines_new)
    for msg in unbalanced:
        print(f"{file_in.name}:{msg}")
    # report only, does not fail: EN markup is not always reliable
    if settings["lang"] == "DE":
        for msg in check_parsel_count(cont_lines_new):
            print(f"{file_in.name}:{msg}")

    if issues_found:
        # write proposal to *-autofix.tex
        print(" issues found!")
        file_out = file_in.parent / (file_in.stem + "-autofix.tex")

        # USE WITH CAUTION!!!
        if settings["inline_fixing"]:
            file_out = file_in
            issues_found = False

        with file_out.open(mode="w", encoding="utf-8", newline="\n") as fh:
            fh.write("\n".join(cont_lines_new))

        if settings["print_diff"]:
            with (
                file_in.open(encoding="utf-8") as file1,
                file_out.open(encoding="utf-8") as file2,
            ):
                diff = difflib.ndiff(file1.readlines(), file2.readlines())
            delta = "".join(x for x in diff if x.startswith(("+ ", "- ")))
            print(file_in.name + "\n" + delta)

    # cannot be autofixed, so it fails even with inline_fixing
    return issues_found or bool(unbalanced)


# terms with no safe autofix (gender/case/wording differ): fail and fix by hand
MANUAL_TERMS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"Hausoberhaupt\w*"
            r"|Leiter(?:in|s)? (?:des Hauses|von (?:Haus )?(?:Gryffindor|Hufflepuff|Ravenclaw|Slytherin))"
            r"|Leiterin des \w+-Hauses"
        ),
        "Hauslehrer(in) (von X), check gender/case",
    ),
    # Rowling/Klaus Fritz: Transfigure → verwandeln
    (re.compile(r"[Tt]ransfigur\w*"), "verwandeln, rephrase if needed"),
    # dungeons → Kerker, Verlies only for the Gringotts vaults
    (
        re.compile(r"Slytherin-Verlies\w*|Verlies\w* (?:von Slytherin|Slytherins)"),
        "Kerker (dungeons), Verlies only for Gringotts",
    ),
]


def check_manual_terms(lines: list[str]) -> list[str]:
    """Return lines with terms to replace by hand, e.g. Hausoberhaupt → Hauslehrer(in)."""
    return [
        f"{i}: replace „{m.group(0)}“ by {hint}"
        for i, line in enumerate(lines, 1)
        if not re.match(r"^\s*%", line)
        for pattern, hint in MANUAL_TERMS
        for m in pattern.finditer(line)
    ]


assert check_manual_terms(
    ["% Hausoberhaupt", "die Leiterin des Hauses Gryffindor"]
) == ["2: replace „Leiterin des Hauses“ by Hauslehrer(in) (von X), check gender/case"]


def check_quote_balance(lines: list[str]) -> list[str]:
    """Return paragraphs (start line: text) with unbalanced „“ or ‚‘, report only."""
    issues: list[str] = []
    para: list[str] = []
    start = 0
    for i, line in enumerate([*lines, ""], 1):
        if re.match(r"^\s*%", line):
            continue
        if line.strip():
            if not para:
                start = i
            para.append(line)
            continue
        text = " ".join(para)
        para = []
        # shortcut: skips poems/letters with \\ line breaks, may span paragraphs
        if "\\\\" in text:
            continue
        if text.count("„") != text.count("“") or text.count("‚") != text.count("‘"):
            issues.append(f"{start}: unbalanced quotes: {text[:80]}")
    return issues


def check_parsel_count(lines: list[str]) -> list[str]:
    """Return paragraphs whose \\parsel{ count differs between EN % lines and DE."""
    issues: list[str] = []
    en: list[str] = []
    de: list[str] = []
    start = 0
    for i, line in enumerate([*lines, ""], 1):
        is_en = bool(re.match(r"^\s*%", line))
        # paragraph ends at empty line or at a new EN block after DE lines
        if not line.strip() or (is_en and de):
            n_en = " ".join(en).count("\\parsel{")
            n_de = " ".join(de).count("\\parsel{")
            if en and de and n_en != n_de:
                issues.append(f"{start}: \\parsel count EN {n_en} != DE {n_de}")
            en, de = [], []
        if is_en:
            en.append(line)
        elif line.strip():
            if not de:
                start = i
            de.append(line)
    return issues


def _test_check_parsel_count() -> None:
    ok = ["% “\\parsel{Hi}” he said", "„\\parsel{Hallo}“, sagte er", ""]
    bad = ["% “Hi,” he said", "„\\parsel{Hallo}“, sagte er", ""]
    assert check_parsel_count(ok) == []
    assert check_parsel_count(bad) == ["2: \\parsel count EN 0 != DE 1"]


_test_check_parsel_count()


# Muggel compounds are one word (Muggelwelt), hyphen stays before place names,
# compound second parts and foreign words (prefixes, cover inflected forms)
MUGGEL_KEEP_HYPHEN = (
    "Asien",
    "Britannien",
    "Dojo",
    "Druckerpresse",
    "Fähigkeitssatz",
    "Forschungslabor",
    "Lagerhaus",
    "Leuchtstab",
    "Physikbuch",
    "Raketenwerfer",
    "Sicherheitsexpert",
    "Tarnmuster",
    "Tarnuniform",
    "Waisenhaus",
)


def fix_muggel_compounds(s: str) -> str:
    return re.sub(
        r"\bMuggel-([A-ZÄÖÜ])(\w*)",
        lambda m: (
            m.group(0)
            if (m.group(1) + m.group(2)).startswith(MUGGEL_KEEP_HYPHEN)
            else "Muggel" + m.group(1).lower() + m.group(2)
        ),
        s,
    )


assert fix_muggel_compounds("Muggel-Welt, Muggel-Britannien") == (
    "Muggelwelt, Muggel-Britannien"
)
assert fix_muggel_compounds("Muggel- und Zaubererwelt") == "Muggel- und Zaubererwelt"


def fix_line(s: str) -> str:
    """Apply all fix functions to each line."""
    # simple and safe
    s = fix_spaces(s)
    s = fix_common_typos(s)
    s = fix_ellipsis(s)
    s = fix_latex(s)
    s = fix_mr_mrs(s)
    s = fix_numbers(s)
    s = fix_punctuation(s)
    s = fix_spaces(s)

    # advanced stuff
    s = fix_emph(s)
    s = fix_hyphens(s)
    s = fix_quotations(s)
    s = fix_comma_speech(s)

    # force linebreaks before speech marks
    if settings["lang"] == "DE":
        s = fix_linebreaks_speech(s)

    # add spell macro
    if settings["lang"] == "DE":
        s = fix_spell(s)

    # spaces, again
    s = fix_spaces(s)
    return s


def fix_spaces(s: str) -> str:
    """Fix spaces."""
    # invisible strange spaces
    s = re.sub(r" +", " ", s)
    # tabs to space
    s = re.sub(r"\t+", " ", s)
    # trailing spaces
    s = re.sub(r" +$", "", s)
    # remove spaces from empty lines
    s = re.sub(r"^\s+$", "", s)
    # multiple spaces (excluding start of new line)
    s = re.sub(r"(?<!^)  +", " ", s)
    return s


def fix_ellipsis(s: str) -> str:
    """Fix spaces around ellipsis."""
    # ... -> …
    s = s.replace("...", "…")
    # remove all spaces around ellipsis
    s = re.sub(r" *… *", r"…", s)

    if settings["lang"] != "DE":
        # after punctuation: add space
        s = re.sub(r"(?<=[\.\?!:,;])…", " …", s)

    # new rule for German (SYNC with fix_hyphens)
    if settings["lang"] == "DE":
        # AI Review of the rules:
        # German typographic rules distinguish two cases:
        # 1. Ellipsis replacing omitted letters within a word: no spaces.
        # E.g. Sch… or ver…:
        #  the ellipsis is glued to the word fragment.
        # 2. Ellipsis replacing one or more omitted words: spaces on both sides.
        # E.g. Er ging … und kam zurück.
        # before: add space if not at start of line or quote
        # for simplification I decided to harmonize to 2.
        s = re.sub(r"(?<=[^ „‚\(\{\n])…", " …", s)

        # after: add space if not followed by punctuation
        s = re.sub(r"…(?=[^ \.\?\)\}!:,;“‘\n])", "… ", s)

        # after: …“Text -> …“ Text
        s = re.sub(r"…“(?=[^\s.,;:!?])", r"…“ ", s)

    return s


def fix_latex(s: str) -> str:
    # Latex: \begin and \end{...} at new line
    s = re.sub(r"([^\s%]+)\s*\\(begin|end)\{", r"\1\n\\\2{", s)
    # Latex: \\ not followed by text
    s = re.sub(r"\\\\\s*(?!($|\[|%))", r"\\\\\n", s)
    if settings["lang"] != "EN":
        # \translatorsnote in newline
        s = re.sub(r"(?<!^)(\\translatorsnote)", r"%\n\1", s)
    return s


def fix_linebreaks_speech(s: str) -> str:
    """
    Add linebreaks before speech marks.

    not in use in EN
    """
    if settings["lang"] == "EN":
        return s

    if settings["lang"] == "DE":
        s = re.sub(r" „(\\(?:emph|shout|spell|scream|prophesy)|[A-Z])", r"\n„\1", s)

    return s


def fix_comma_speech(s: str) -> str:
    """Close quote followed by speech verb requires comma (Duden, also after ! and ?)."""
    # „Ich“ sagte Draco. -> „Ich“, sagte Draco.
    # „Ich?“ sagte Draco. -> „Ich?“, sagte Draco.
    if settings["lang"] == "DE":
        # skip for some known false positives
        lst = ["„SLYTHERIN“ sagte", "„blorp … blorp … blorp“ flüsterte"]
        for phrase in lst:
            if phrase in s:
                return s
        de_verbs = r"(sagte|fragte|rief|flüsterte|schrie|murmelte|antwortete|erwiderte|meinte|dachte|zischte|seufzte|stöhnte|brüllte|knurrte|hauchte|jammerte|schluchzte|kreischte|wimmerte|keuchte|unterbrach|stammelte|sprach|setzte|fuhr|wiederholte|korrigierte|protestierte|bemerkte|fügte|verkündete|erklärte)"  # noqa: E501
        # not „X“ sagte und …: quote is the object, subject came before
        s = re.sub(r"“(?!,)\s+" + de_verbs + r"\b(?! und\b)", r"“, \1", s)
    return s


def fix_mr_mrs(s: str) -> str:
    # Mr / Mrs
    s = s.replace("Mr. H. Potter", "Mr~H.~Potter")
    # s = s.replace("Mr. Potter", "Mr~Potter")
    if settings["lang"] == "DE":
        s = re.sub(r"\b(Mr|Mrs|Miss|Dr)\b\.?\s+(?!”)", r"\1~", s)
    # Dr.~ -> Dr~Potter etc.
    s = re.sub(r"\b(Mr|Mrs|Miss|Dr)\b\.~", r"\1~", s)
    return s


def fix_numbers(s: str) -> str:
    if settings["lang"] == "DE":
        s = re.sub(r"(\d) +(Uhr)", r"\1~\2", s)
    return s


def fix_common_typos(s: str) -> str:
    if settings["lang"] == "DE":
        # cspell:disable
        s = s.replace("Adoleszenz", "Pubertät")
        s = s.replace("Azkaban", "Askaban")
        s = s.replace("Avadakedavra", "Avada Kedavra")
        s = s.replace("Diagon Alley", "Winkelgasse")
        s = s.replace("Hermione", "Hermine")
        s = s.replace("Junge-der-überlebt-hatte", "Junge-der-überlebte")
        s = s.replace("Junge-der-überlebt-hat", "Junge-der-überlebte")
        s = s.replace("Jungen-der-überlebt-hat", "Jungen-der-überlebte")
        s = s.replace("Junge, der lebte", "Junge-der-überlebte")
        s = s.replace("Muggelforscher", "Muggelwissenschaftler")
        s = s.replace("Stupefy", "Stupor")
        s = s.replace("Sunshine", "Sonnenschein")  # Hermines Armee
        s = s.replace("Wizengamot", "Zaubergamot")
        s = s.replace("S.P.H.E.W.", r"\SPHEW")
        s = s.replace("ut mir Leid", "ut mir leid")
        s = s.replace("Godric’s", "Godrics")
        s = s.replace("Godric's", "Godrics")
        s = s.replace("Bumpf", "Wumm")
        s = s.replace("Alptraum", "Albtraum")
        s = s.replace("Alpträume", "Albträume")
        s = re.sub(r"Galeone(n?)", r"Galleone\1", s)
        s = re.sub(
            r"\bstellvertretende(n?) Schulleiterin",
            r"Stellvertretende\1 Schulleiterin",
            s,
        )
        s = s.replace("Professorin für Verwandlung", "Verwandlungsprofessorin")
        s = s.replace("Zauberkunst-Professor", "Zauberkunstprofessor")
        s = s.replace("Zauberkunstlehrer", "Zauberkunstprofessor")  # Flitwick
        s = re.sub("Mungo(|’|')s", "Mungo", s)  #  Mungo’s -> Mungo
        s = fix_muggel_compounds(s)
        s = s.replace("Zaubertrankmeisters", "Meisters der Zaubertränke")
        s = s.replace("Zaubertrankmeister", "Meister der Zaubertränke")
        # Duden: these verbs are written as one word
        s = re.sub(r"\bweh (tut|tat|taten|tun|getan)\b", r"weh\1", s)
        s = re.sub(r"\bweh zu tun\b", "wehzutun", s)
        s = re.sub(
            r"\bhierher (kam|kamen|kommen|komme|kommst|kommt|gekommen)\b",
            r"hierher\1",
            s,
        )
        s = re.sub(
            r"\bwieder gut (zu machen|machen|gemacht|macht|machte)\b",
            lambda m: "wiedergut" + m.group(1).replace(" ", ""),
            s,
        )
        # s = s.replace("das einzige", "das Einzige")
        # cspell:enable
    # Apostroph
    # "word's"
    s = re.sub(r"(\w)'(s)\b", r"\1’\2", s)
    if settings["lang"] == "DE":
        # cspell:disable-next-line
        s = re.sub(r"(\w)'(sche|scher|schen)\b", r"\1’\2", s)
    if settings["lang"] == "EN":
        # "wouldn't"
        s = re.sub(r"(\w)'(t)\b", r"\1’\2", s)
        # I'm
        s = re.sub(r"\bI'm\b", r"I’m", s)
    return s


def fix_quotations(s: str) -> str:  # noqa: C901, PLR0912, PLR0915
    # in EN the quotations are “...” and ‘...’ (for quotations in quotations)
    # in DE the quotations are „...“ and ‚...‘ (for quotations in quotations)

    # TODO: add tests

    # "..." -> “...”
    if settings["lang"] == "EN":
        s = re.sub(r'"([^"]+)"', r"“\1”", s)
    if settings["lang"] == "DE":
        # not "= (hyphen shorthand: unmöglich"=vorherzusehende)
        s = re.sub(r'"(?!=)([^"]+)"(?!=)', r"„\1“", s)

    # '...' -> ‘...’
    # cspell:disable-next-line
    if "nglui mglw" not in s:
        if settings["lang"] == "EN":
            s = re.sub(r"'([^']+)'", r"‘\1’", s)
        if settings["lang"] == "DE":
            s = re.sub(r"'([^']+)'", r"‚\1‘", s)

    if settings["lang"] == "DE":
        # fix bad single word quotes
        # ’Ja‘ -> ‚Ja‘
        s = re.sub(r"’([^ ]+?)‘", r"‚\1‘", s)
        # migrate EN quotations
        s = re.sub(r"“([^“”]+?)”", r"„\1“", s)
        # migrate EN single quotations
        s = re.sub(r"‘([^‘’]+?)’", r"‚\1‘", s)
        # migrate FR quotations »...«
        s = re.sub(r"»([^»«]+?)«", r"„\1“", s)

        # migrate EN quotations at first word of chapter
        s = re.sub(r"\\(lettrine|lettrinepara)\[ante=“\]", r"\\\1[ante=„]", s)

    # fixing ' "Word..."' and ' "\command..."'
    if settings["lang"] == "EN":
        s = re.sub(r'(^|\s)"([\\\w].*?)"', r"\1“\2”", s)
    if settings["lang"] == "DE":
        s = re.sub(r'(^|\s)"([\\\w].*?)"', r"\1„\2“", s)

    # space at opening "
    if settings["lang"] == "EN":
        s = re.sub(r"“ +", r"“", s)
    if settings["lang"] == "DE":
        s = re.sub(r"„ +", r"„", s)

    # space before closing “
    if settings["lang"] == "EN":
        s = re.sub(r" +”", r"”", s)
    if settings["lang"] == "DE":
        s = re.sub(r" +“", r"“", s)

    # space between "…" and "“"
    # if settings["lang"] == "EN":
    #     s = re.sub(r"…„", r"… “", s)
    #     # rrthomas voted againt it
    if settings["lang"] == "DE":
        s = s.replace("…„", "… „")

    # ” } -> ”}
    if settings["lang"] == "EN":
        s = s.replace("” }", "”} ")
    if settings["lang"] == "DE":
        s = s.replace("“ }", "“} ")
    # now fix possible new double spaces created by line above
    s = re.sub(r"(?<!^)[ \t][ \t]+", " ", s)
    s = re.sub(r" +$", r"", s)

    # quotation marks should go outside of emph:
    # \emph{“.....”} -> “\emph{.....}”
    if settings["lang"] == "EN":
        s = re.sub(r"\\(emph|shout)\{“([^”]+?)”\}", r"“\\\1{\2}”", s)
    if settings["lang"] == "DE":
        s = re.sub(r"\\(emph|shout)\{„([^“]+?)“\}", r"„\\\1{\2}“", s)

    # lone “ at end of \emph
    # “...\emph{.....”} -> “...\emph{.....}”
    if settings["lang"] == "EN":
        s = re.sub(r"(\\emph\{[^“]+?)”\}", r"\1}”", s)
    if settings["lang"] == "DE":
        s = re.sub(r"(\\emph\{[^„]+?)“\}", r"\1}“", s)

    # punctuation at end of quotation (and emph)
    # attention: false positives when quoting a book titles etc.
    # for EN mostly correct already
    #    if settings["lang"] == "EN":
    #        s = re.sub(r"(?<![\.,!\?;])(?<![\.,!\?;]\})”,", r",”", s)
    if settings["lang"] == "DE":
        # not, this is wrong, it is correct to have „...“,
        # s = re.sub(r"(?<![\.,!\?;])(?<![\.,!\?;]\})“,", r",“", s)
        s = re.sub(r"(?<![\.,!\?;]),“", "“,", s)

    # nested single quote + emph
    if settings["lang"] == "EN":
        s = re.sub(r"‘\\emph{([^}]+)}’", r"‘\1’", s)
        s = re.sub(r"\\emph{‘([^}]+)’}", r"‘\1’", s)
    if settings["lang"] == "DE":
        s = re.sub(r"‚\\emph{([^}]+)}‘", r"‚\1‘", s)
        s = re.sub(r"\\emph{‚([^}]+)‘}", r"‚\1‘", s)

    # comma at end of emph and quotation
    if settings["lang"] == "EN":
        pass
        # false positives at book titles etc.
        # s = s.replace("}”,", ",}”")
        # s = s.replace("”,", ",”")
    if settings["lang"] == "DE":
        s = s.replace(",}”", "}”,")
        s = s.replace(",”", "”,")
        s = s.replace("“ ,", "“,")

    # space after closing “
    if settings["lang"] == "DE":
        s = re.sub(r"(“)([\w])", r"\1 \2", s)

    # EN closing quotations
    if settings["lang"] == "DE":
        s = s.replace("”", "“")
        # s = s.replace("’", "’")

    # TODO: check for uneven quotations
    # if settings["lang"] == "DE":
    #     s = re.sub(r"(„[^“]+„)", r"<FIXME: quotations \1>", s)
    #     s = re.sub(r"(`)", r"<FIXME: quotations: \1>", s)

    #     if "\\\\" not in s:
    #         if s.count("„") != s.count("“"):
    #             s = "<FIXME: quotation „/“ mismatch> " + s
    #         if s.count("‚") != s.count("‘"):
    #             s = "<FIXME: quotation ‚/‘ mismatch> " + s

    return s


def fix_emph(s: str) -> str:
    # space at start of emph -> move before emph
    s = re.sub(r"(\\emph{) +", r" \1", s)

    # move punctuation out of lowercase 1-word-emph
    # ... \emph{WORD.} -> \emph{WORD}.
    # Note: only for , and .
    if settings["lang"] == "EN" and "lettrinepara" not in s:
        # not \lettrinepara{W}{\emph{hat?}}:
        # s = re.sub(r"(?<!^)\\emph\{([^\}A-Z]+)([,\.])\}(?!”)", r"\\emph{\1}\2", s)
        s = re.sub(r"\\emph\{([^\}A-Z]+)([,\.;!\?])\}(?!”)", r"\\emph{\1}\2", s)
    if settings["lang"] == "DE":
        s = re.sub(r"(?<!^)\\emph\{([^ …\}]+)([,\.])\}(?!“)", r"\\emph{\1}\2", s)

    #  only after space fix ! and ?
    # " \emph{true!}" -> " \emph{true}!"
    s = re.sub(r" \\emph\{([^ …\}A-Z]+)([,\.;!\?])\}", r" \\emph{\1}\2", s)

    # Note: good, but MANY false positives
    # \emph{...} word \emph{...} -> \emph{... \emph{word} ...
    # s = re.sub(r"(\\emph\{[^\}]+)\} ([^ ]+) \\emph\{", r"\1 \\emph{\2} ", s)
    return s


def fix_hyphens(s: str) -> str:
    # fix simple dash to em dash
    # --- -> em dash —
    s = s.replace("---", "—")
    # -- -> em dash —
    s = s.replace("--", "—")
    # hyphens: (space-hyphen-space) should be "—" (em dash).
    # trim space around em-dash
    s = s.replace(" — ", "—")
    # mid dash as well (but not between numbers: 2 – 4 -> 2–4)
    s = re.sub(r"(?<!\d) – (?!\d)", "—", s)
    s = re.sub(r"(\d) – (?=\d)", r"\1–", s)
    s = re.sub(r"(?<!\d) –(?=[,;\.])", "—", s)
    # NOT for '— ' as in ', no— “I'
    # s = re.sub(r"— ", r"—", s)
    # " - " -> "—"
    s = s.replace(" - ", "—")
    # remove space before — followed by punctuation
    s = re.sub(r" —([,\.!\?;])", r"—\1", s)

    # mid dash is used between numbers:
    # 2-4 -> 2–4 using mid length hyphen
    s = re.sub(r"(\d)\-(?=\d)", r"\1–", s)

    # fix spaces around —
    if settings["lang"] == "EN":
        # - at start of line
        s = re.sub(r"^[\-—] *", r"—", s)
        # if settings["lang"] == "EN":
        #     s = re.sub(r" [\-—]$", r"—", s) # rrthomas voted againt it
        # - at end of emph
        s = re.sub(r"(\s*)\-\}", r"—}\1", s)
        # at start of quote
        # if settings["lang"] == "EN":
        #     s = re.sub(r"—“", r"— “", s) # rrthomas voted againt it

        # at end of quote
        s = re.sub(r"(\s*)\-”", r"—”\1", s)

        # space-hyphen-quotation end
        s = re.sub(r"\s+(—”)", r"\1", s)

    # new rule for German (SYNC with fix_ellipsis)
    if settings["lang"] == "DE":
        # AI Review: For em dash (—): The rules are correct.
        # German typographic convention (Duden) calls for spaces on both sides of an em
        # dash (Gedankenstrich), e.g. Wort — Wort.
        # This differs from English, which uses no spaces.
        # remove all spaces around hyphens
        s = re.sub(r" *— *", "—", s)

        # before: add space if not at start of line or quote
        s = re.sub(r"(?<=[^ „‚\(\{\n])—", " —", s)

        # after: add space if not followed by punctuation
        s = re.sub(r"—(?=[^ \.\?\)\}!:,;“‘\n])", "— ", s)

        # after: —“Text -> —“ Text
        s = re.sub(r"—“(?=[^\s.,;:!?])", r"—“ ", s)

    return s


def fix_punctuation(s: str) -> str:
    """Fix 2x same punctuation: ,.!?:;"""  # noqa: D400, D415
    s = re.sub(r"([,\.!\?:;])\s*\1", r"\1", s)
    return s


def fix_spell(s: str) -> str:
    if settings["lang"] == "EN":
        # no spell macro in EN yet
        return s
    # cspell: disable
    spells = {
        "Accio",
        "Alohomora",
        # "Avada Kedavra", not here, since sometimes in emph ok.
        "Aguamenti",
        "Cluthe",
        "Colloportus",
        "Contego",
        "Crystferrium",
        "Diffindo",
        "Deligitor prodeas",
        "Dulak",
        "Elmekia",
        "Episkey",
        "Expecto Patronum",
        "Expelliarmus",
        "Finite Incantatem",
        "Finite",
        "Flipendo",
        "Frigideiro",
        "Glisseo",
        "Gom jabbar",
        "Hyakuju montauk",
        "Homenum Revelio",
        "Impedimenta",
        # "Imperius", not as spell, as often used in text
        "Incendium",
        "Inflammare",
        "Innervate",
        "Jellify",
        "Lagann",
        "Lucis Gladius",
        "Luminos",
        "Lumos",
        "Mahasu",
        "Obliviate",
        "Oogely boogely",
        "Prismatis",
        "Polyfluis Reverso",
        "Protego",
        "Protego Maximus",
        "Quiescus",
        "Quietus",
        "Ravum Calvaria",
        "Rennervate",
        "Scourgify",
        "Steleus",
        "Ratzeputz",
        "Silencio",
        "Somnium",
        "Stupefy",
        "Stupor",
        "Thermos",
        "Tonare",
        "Ventriliquo",
        "Veritas Oculum",
        "Ventus",
        "Wingardium Leviosa",
    }
    # cspell: enable
    spells_str = "(" + "|".join(sorted(spells, key=len, reverse=True)) + ")"

    if settings["lang"] == "EN":
        for spell in spells:
            s = s.replace("‘" + spell + "’", "\\spell{" + spell + "}")
    if settings["lang"] == "DE":
        # \emph{spell}
        s = re.sub(r"\\emph{„?" + spells_str + r"[!\.“]?}", r"\\spell{\1}", s)
        # „\emph{spell}“
        s = re.sub(r"„\\emph{„?" + spells_str + r"[!\.]?“?}", r"\\spell{\1}“", s)
        # ‚spell‘
        s = re.sub(r"‚" + spells_str + r"!?‘", r"\\spell{\1}", s)
        # „spell“
        s = re.sub(r"„" + spells_str + r"!?“", r"\\spell{\1}", s)
        # " spell "
        # 2 false positives
        # s = re.sub(r"(?<= )" + spells_str + r"(?= )(?!\1)", r"\\spell{\1}", s)

    # \spell without !
    s = re.sub(r"(\\spell{[^}]+)!}", r"\1}", s)
    # \spell followed by ! -> remove !
    s = re.sub(r"(\\spell{[^}]+)}!", r"\1}", s)
    # no „...“ around \spell
    s = re.sub(r"„(\{\})?(\\spell{[^}]+})“", r"\2", s)

    # # some false positives
    # " Alohomora "
    # for spell in spells:
    #     s = re.sub(
    #         r"( |—)" + spell + r"( |—|,|\.|!)", r"\1\\spell{" + spell + r"}\2", s
    #     )
    # Imperius not as spell
    s = s.replace("\\spell{Imperius}", "Imperius")

    return s


if __name__ == "__main__":
    # cleanup first
    for file_out in Path("chapters").glob("*-autofix.tex"):
        file_out.unlink()

    list_of_chapter_files = get_list_of_chapter_files()

    # reduce to debugging just one file
    # list_of_chapter_files = (Path("chapters/hpmor-chapter-021.tex"),)

    # V2: using multiprocessing
    # prepare
    num_processes = min(cpu_count(), len(list_of_chapter_files))
    with Pool(processes=num_processes) as pool:
        # run
        results = pool.map(process_file, list_of_chapter_files)
    any_issue_found = True in results

    # V1: single processing
    # any_issue_found = False
    # for file_in in list_of_chapter_files:
    #     print(file_in.name)
    #     issue_found = process_file(file_in=file_in)
    #     if issue_found:
    #         any_issue_found = True

    if settings["raise_error"] and any_issue_found:
        msg = "Issues found, please fix!"
        raise RuntimeError(msg)
