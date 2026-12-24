#!/usr/bin/env python3
"""Sinh word bank tinh (1000 tu CEFR A1-C1, nghia Viet + IPA) tu nguon mo.

Nguon:
- CEFR + POS: minto-dictionary tools/cefr-ref.json (Oxford 3000/5000, CEFR-J 1.5, Octanove C1-C2)
- Nghia Viet + IPA: minto-dictionary data/basic.js (en_vn_dic MIT + CMUdict)
- Thu tu uu tien tan suat: first20hours/google-10000-english
"""
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "scripts" / ".cache"
OUT = ROOT / "content" / "vocabulary_seed.vi.json"

URLS = {
    "cefr-ref.json": "https://raw.githubusercontent.com/mangomint1805/minto-dictionary/main/tools/cefr-ref.json",
    "basic.js": "https://raw.githubusercontent.com/mangomint1805/minto-dictionary/main/data/basic.js",
    "freq.txt": "https://raw.githubusercontent.com/first20hours/google-10000-english/master/google-10000-english-usa.txt",
}
LEVELS = ["A1", "A2", "B1", "B2", "C1"]
QUOTAS = {"A1": 250, "A2": 250, "B1": 250, "B2": 150, "C1": 100}


def fetch(name: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / name
    if not path.exists():
        with urllib.request.urlopen(URLS[name], timeout=120) as resp:
            path.write_bytes(resp.read())
    return path


def load_sources():
    cefr = json.loads(fetch("cefr-ref.json").read_text(encoding="utf-8"))
    raw = fetch("basic.js").read_text(encoding="utf-8")
    m = re.search(r"window\.MD_BASIC\s*=\s*", raw)
    data = json.loads(raw[m.end():].strip().rstrip(";"))
    entries = data["e"]
    freq = [w.strip().lower() for w in fetch("freq.txt").read_text(encoding="utf-8").splitlines()]
    rank = {w: i for i, w in enumerate(freq)}
    return cefr, entries, rank


def pick_entry(entry, positions):
    ipa, pos_blocks = entry[0], entry[1]
    chosen = None
    for pos, meanings in pos_blocks:
        if pos in positions:
            chosen = (pos, meanings)
            break
    if chosen is None and pos_blocks:
        chosen = pos_blocks[0]
    if not chosen:
        return "", "", ""
    pos, meanings = chosen
    meaning = "; ".join(str(x).strip() for x in meanings[:3] if str(x).strip())
    return ipa.strip(), pos, meaning


def main():
    cefr, entries, rank = load_sources()
    pools = {l: [] for l in LEVELS}
    for word, poses in cefr.items():
        if not re.fullmatch(r"[a-z][a-z\-' ]*", word) or len(word.replace(" ", "")) < 2:
            continue
        if word not in entries:
            continue
        lv = [p[0] for p in poses.values() if p[0] in LEVELS]
        if not lv:
            continue
        level = min(lv, key=LEVELS.index)
        positions = [p for p, v in poses.items() if v[0] == level]
        ipa, pos, meaning = pick_entry(entries[word], positions)
        if not meaning or not pos:
            continue
        pos = pos.strip()
        pools[level].append({
            "word": word,
            "cefr": level,
            "pos": pos,
            "meaning_vi": meaning,
            "ipa": ipa,
            "example_en": "",
            "example_vi": "",
            "topic": "general",
            "_rank": rank.get(word, 10001),
        })
    words = []
    seen = set()
    for level in LEVELS:
        items = sorted(pools[level], key=lambda x: (x["_rank"], x["word"]))
        picked = 0
        for item in items:
            if picked >= QUOTAS[level]:
                break
            if item["word"] in seen:
                continue
            seen.add(item["word"])
            item.pop("_rank", None)
            words.append(item)
            picked += 1
        if picked < QUOTAS[level]:
            raise SystemExit(f"level {level}: chi chon duoc {picked}/{QUOTAS[level]}")
    assert len(words) == 1000 and len(seen) == 1000
    payload = {
        "version": 1,
        "source_metadata": {
            "cefr_pos": {
                "name": "minto-dictionary tools/cefr-ref.json",
                "url": "https://github.com/mangomint1805/minto-dictionary",
                "sources": "Oxford 3000/5000; CEFR-J Wordlist 1.5 (openlanguageprofiles/olp-en-cefrj); Octanove Vocabulary Profile C1/C2",
            },
            "meaning_ipa": {
                "name": "minto-dictionary data/basic.js",
                "url": "https://github.com/mangomint1805/minto-dictionary",
                "sources": "en_vn_dic (MIT, github.com/mduccc/en_vn_dic) + CMU Pronouncing Dictionary",
            },
            "frequency_priority": {
                "name": "first20hours/google-10000-english",
                "url": "https://github.com/first20hours/google-10000-english",
            },
        },
        "levels": LEVELS,
        "count": len(words),
        "words": words,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} count={len(words)}")
    for l in LEVELS:
        print(l, sum(1 for w in words if w["cefr"] == l))


if __name__ == "__main__":
    main()
