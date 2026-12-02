"""Pick candidate sentences from TICO-19 test and make one change each, for a human to check.

Groups (120 candidates each, no sentence in two groups):
    number     one standalone number 1-99 changed; also the right and wrong number written in Hausa words
    word_swap  one word swapped with its partner from SWAPS
    omission   one comma-separated part of at least 4 words (no digits) removed

    python make_candidates.py data/raw/test.en-ha.tsv data 0

Arguments: TICO-19 en-ha TSV, output folder, random seed (0 was used).
Writes <out>/review.csv (for the reviewer) and <out>/candidates.jsonl (every version, for the experiment).
"""
import csv, json, os, random, re, sys, unicodedata
from collections import Counter

N_PER_GROUP = 120
MIN_WORDS, MAX_WORDS = 5, 60
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
CLAUSE_COMMA = re.compile(r"(?<!\d),|,(?!\d)")
END_PUNCT = re.compile(r"\s*([.?!]+)\s*$")
MONTHS = re.compile(r"\b(janairu|fabrairu|maris|afrilu|mayu|yuni|yuli|agusta|satumba|oktoba|nuwamba|disamba|"
                    r"january|february|march|april|may|june|july|august|september|october|november|december|ga)\b", re.I)

UNITS = ["", "ɗaya", "biyu", "uku", "huɗu", "biyar", "shida", "bakwai", "takwas", "tara"]
TENS = {10: "goma", 20: "ashirin", 30: "talatin", 40: "arbaʼin", 50: "hamsin",
        60: "sittin", 70: "sabaʼin", 80: "tamanin", 90: "casaʼin"}

SWAPS = [("kafin", "bayan"), ("zazzabi", "tari"), ("ƙara", "rage"), ("huhu", "zuciya"), ("hanci", "baki"),
         ("sama", "ƙasa"), ("shiga", "fita"), ("maza", "mata"), ("mutane", "dabbobi"), ("yara", "manya"),
         ("rana", "dare"), ("safe", "yamma"), ("buɗe", "rufe"), ("yawa", "kaɗan"),
         ("asibiti", "gida")]
HOOKS = str.maketrans({"ɓ": "b", "ɗ": "d", "ƙ": "k", "ƴ": "y", "Ɓ": "B", "Ɗ": "D", "Ƙ": "K", "Ƴ": "Y"})


def hausa_number(n):
    """1-99 in Hausa words."""
    if n < 10:
        return UNITS[n]
    if n < 20:
        return "goma" if n == 10 else f"goma sha {UNITS[n - 10]}"
    t, u = divmod(n, 10)
    return TENS[t * 10] if u == 0 else f"{TENS[t * 10]} da {UNITS[u]}"


def norm(t):
    return " ".join(unicodedata.normalize("NFC", t).split())


def load(path):
    with open(path, encoding="utf-8", newline="") as f:
        return [{"string_id": r["stringID"], "doc": r["stringID"].split(":")[0],
                 "en": norm(r["sourceString"]), "ha": norm(r["targetString"])}
                for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)]


def usable(r):
    n = len(r["ha"].split())
    return (MIN_WORDS <= len(r["en"].split()) and MIN_WORDS <= n <= MAX_WORDS
            and sorted(NUMBER.findall(r["en"])) == sorted(NUMBER.findall(r["ha"])))


def standalone_numbers(ha):
    out = []
    for m in NUMBER.finditer(ha):
        b = ha[m.start() - 1] if m.start() else " "
        a = ha[m.end()] if m.end() < len(ha) else " "
        if (m.group().isdigit() and not m.group().startswith("0") and 1 <= int(m.group()) <= 99
                and not (b.isalnum() or b in "-(./:" or a.isalnum() or a in "-)%/:")):
            out.append(m)
    return out


def is_date(ha, m):
    """A day of the month, e.g. '12 ga watan Maris', 'Afrilu 7'."""
    before = ha[max(0, m.start() - 12):m.start()].split()[-1:]
    after = ha[m.end():m.end() + 12].split()[:1]
    return any(MONTHS.fullmatch(w.strip(",.")) for w in before + after)


def number_versions(r, rng, allow_dates):
    spans = [m for m in standalone_numbers(r["ha"]) if allow_dates or not is_date(r["ha"], m)]
    if not spans:
        return None
    m = rng.choice(spans)
    old = int(m.group())
    top = 28 if is_date(r["ha"], m) else 99   # a wrong date should still be a possible date
    taken = {int(x) for x in NUMBER.findall(r["en"]) if x.isdigit()}
    options = [v for v in [old + 1, old + 2, old + 3, old + 5, old * 2, old - 1, old - 2]
               if 1 < v <= top and v != old and v not in taken and v != 9]   # avoid 1 (ɗaya = "same") and 9 (tara = "gather")
    if not options:
        return None
    new = rng.choice(options)
    put = lambda s: r["ha"][:m.start()] + s + r["ha"][m.end():]
    return {"digits_wrong": put(str(new)), "words_correct": put(hausa_number(old)),
            "words_wrong": put(hausa_number(new)),
            "what_changed": f"{old} -> {new}  (in words: {hausa_number(old)} -> {hausa_number(new)})"}


def match_style(src, word):
    """Write `word` the way `src` is written: capitalised or not, with or without hooked letters."""
    if src == src.translate(HOOKS) and any(c in word for c in "ɓɗƙƴ"):
        word = word.translate(HOOKS)
    return word[0].upper() + word[1:] if src[0].isupper() else word


def swap_version(r, rng):
    found = []
    plain = r["ha"].translate(HOOKS).lower()
    for a, b in SWAPS:
        for x, y in ((a, b), (b, a)):
            for m in re.finditer(rf"(?<!\w){re.escape(x.translate(HOOKS))}(?!\w)", plain):
                found.append((m, x, y))
    if not found:
        return None
    m, x, y = rng.choice(found)
    src = r["ha"][m.start():m.end()]
    new = match_style(src, y)
    return {"changed": r["ha"][:m.start()] + new + r["ha"][m.end():], "what_changed": f"{src} -> {new}"}


def omission_version(r, rng):
    e = END_PUNCT.search(r["ha"])
    body, end = (r["ha"][:e.start()], e.group(1)) if e else (r["ha"], "")
    parts = [p.strip() for p in CLAUSE_COMMA.split(body)]
    if len(parts) < 2 or not all(parts):
        return None
    total = sum(len(p.split()) for p in parts)
    cands = [i for i, p in enumerate(parts) if len(p.split()) >= 4 and not re.search(r"\d", p)
             and total - len(p.split()) >= 4]
    if not cands:
        return None
    i = rng.choice(cands)
    text = ", ".join(parts[:i] + parts[i + 1:])
    if r["ha"][0].isupper():
        text = text[0].upper() + text[1:]
    return {"changed": text + end, "what_changed": f"dropped: {parts[i]}"}


def main(tsv, out, seed=0):
    rng = random.Random(seed)
    rows = [r for r in load(tsv) if usable(r)]
    rng.shuffle(rows)
    used, cands = set(), []
    steps = [("number", lambda r, g: number_versions(r, g, allow_dates=False)),   # health-style numbers first
             ("number", lambda r, g: number_versions(r, g, allow_dates=True)),    # then dates, if still short
             ("word_swap", swap_version), ("omission", omission_version)]
    k, last = 0, None
    for group, make in steps:
        if group != last:
            k, last = 0, group
        for r in rows:
            if k == N_PER_GROUP:
                break
            if r["string_id"] in used:
                continue
            v = make(r, rng)
            if v:
                used.add(r["string_id"])
                k += 1
                cands.append({"group": group, "order": k, **r, **v})
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "candidates.jsonl"), "w", encoding="utf-8") as f:
        for c in cands:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    with open(os.path.join(out, "review.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["group", "order", "string_id", "english", "original_hausa", "changed_hausa",
                    "correct_number_in_words", "what_changed", "original_ok (y/n)", "keep (y/n)",
                    "natural (y/n)", "note"])
        for c in cands:
            if c["group"] == "number":
                w.writerow([c["group"], c["order"], c["string_id"], c["en"], c["ha"], c["words_wrong"],
                            c["words_correct"], c["what_changed"], "", "", "", ""])
            else:
                w.writerow([c["group"], c["order"], c["string_id"], c["en"], c["ha"], c["changed"],
                            "", c["what_changed"], "", "", "", ""])
    print(len(rows), "usable sentences;", dict(Counter(c["group"] for c in cands)), "->", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 0)
