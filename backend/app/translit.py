"""Text normalisation helpers.

Browser speech recognition returns native script, e.g. hi-IN gives Devanagari ("रमेश जी का दो किलो आटा"),
while people typing or other engines return Roman Hinglish ("Ramesh ji ka do kilo aata").
We convert everything to Roman script, then compare words by a loose "skeleton"
so that spelling variants (udhaar / udhar, jee / ji, doodh / dudh) match.
"""
import re

_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e", "ऎ": "e", "ऒ": "o",
}
_MATRAS = {
    "ॆ": "e", "ॊ": "o",  # short e/o (Dravidian scripts)
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e",
}
_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh", "ष": "sh",
    "स": "s", "ह": "h", "ळ": "l", "ऴ": "zh", "ऱ": "r", "ऩ": "n",
    # precomposed nukta letters
    "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh", "फ़": "f", "य़": "y",
}
_NUKTA_FORMS = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "r", "ढ": "rh", "फ": "f"}
_VIRAMA, _NUKTA = "्", "़"
_ANUSVARA, _CHANDRABINDU, _VISARGA = "ं", "ँ", "ः"
_DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}

_INDIC = re.compile(r"[\u0900-\u0DFF]")
# Letters that don't line up with Devanagari by code point
_SPECIAL = {"ৰ": "र", "ৱ": "व", "ৎ": "त्", "ୱ": "व", "য়": "य़", "ୟ": "य़"}


def has_indic(text: str) -> bool:
    return bool(_INDIC.search(text))


def indic_to_devanagari(text: str) -> str:
    """Bengali, Assamese, Odia, Gujarati, Telugu, Tamil, Kannada ... -> Devanagari.

    Unicode lays out every Brahmic script in the same order (ka is always offset 0x15),
    so shifting the code point maps letters across scripts. Good enough to match
    customer names ("রমেশ" -> "रमेश" -> "ramesh") and keywords.
    """
    out = []
    for ch in text:
        cp = ord(ch)
        if ch in _SPECIAL:
            out.append(_SPECIAL[ch])
        elif 0x0980 <= cp <= 0x0DFF:
            out.append(chr(0x0900 + (cp & 0x7F)))
        else:
            out.append(ch)
    return "".join(out)


def devanagari_to_roman(text: str) -> str:
    """Simple, readable Devanagari -> Roman transliteration (not ISO-perfect).

    Adds the inherent 'a' after consonants and drops it at the end of a word
    (schwa deletion), which is how Hindi is actually pronounced.
    """
    out: list[str] = []
    pending = False      # last consonant still carries an inherent 'a'
    aksharas = 0         # syllables in the current word
    chars = list(text)
    i = 0
    while i < len(chars):
        ch = chars[i]
        nxt = chars[i + 1] if i + 1 < len(chars) else ""
        if ch in _CONSONANTS:
            if pending:
                out.append("a")
            if nxt == _NUKTA and ch in _NUKTA_FORMS:
                out.append(_NUKTA_FORMS[ch])
                i += 1
            else:
                out.append(_CONSONANTS[ch])
            pending = True
            aksharas += 1
        elif ch in _MATRAS:
            pending = False
            out.append(_MATRAS[ch])
        elif ch == _VIRAMA:
            pending = False
        elif ch == _NUKTA:
            pass
        elif ch in (_ANUSVARA, _CHANDRABINDU):
            if pending:
                out.append("a")
                pending = False
            out.append("n")
        elif ch == _VISARGA:
            if pending:
                out.append("a")
                pending = False
            out.append("h")
        elif ch in _VOWELS:
            if pending:
                out.append("a")
                pending = False
            out.append(_VOWELS[ch])
            aksharas += 1
        elif ch in _DIGITS:
            if pending:
                pending = False
            out.append(_DIGITS[ch])
        elif 0x0900 <= ord(ch) <= 0x097F:
            pass  # other signs (length marks etc.): ignore, not a word boundary
        else:
            # word boundary: drop final inherent 'a' unless the word is one syllable
            if pending and aksharas <= 1:
                out.append("a")
            pending = False
            aksharas = 0
            out.append("." if ch == "।" else ch)
        i += 1
    if pending and aksharas <= 1:
        out.append("a")
    return "".join(out)


def to_roman(text: str) -> str:
    return devanagari_to_roman(indic_to_devanagari(text)) if has_indic(text) else text


def skeleton(word: str) -> str:
    """Loose spelling key: 'Udhaar' -> 'udhar', 'jee' -> 'ji', 'doodh' -> 'dudh'."""
    w = word.lower()
    w = re.sub(r"[^a-z0-9.]", "", w)
    for a, b in (("ee", "i"), ("ii", "i"), ("oo", "u"), ("uu", "u"), ("w", "v"),
                 ("z", "j"), ("ph", "f"), ("q", "k")):
        w = w.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", w)


def tokenize(text: str) -> list[str]:
    """Roman text -> tokens. Keeps '₹', splits '240rs' into '240', 'rs'."""
    t = to_roman(text).lower()
    t = re.sub(r"(?<=\d),(?=\d)", "", t)           # 1,140 -> 1140
    t = t.replace("₹", " ₹ ")
    t = re.sub(r"(\d)([a-z])", r"\1 \2", t)
    t = re.sub(r"([a-z])(\d)", r"\1 \2", t)
    return [tok.strip(".") for tok in re.split(r"[^a-z0-9₹.]+", t) if tok.strip(".")]


def levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


_PHONETIC = (("chh", "s"), ("ch", "s"), ("c", "s"), ("sh", "s"), ("bh", "v"), ("b", "v"),
             ("w", "v"), ("ph", "f"), ("kh", "k"), ("gh", "g"), ("jh", "j"), ("th", "t"),
             ("dh", "d"), ("z", "j"), ("q", "k"), ("x", "ks"))


def phonetic(word: str) -> str:
    """Consonant key that survives script quirks: Bengali writes Verma as "ভার্মা"
    (bharma -> vrm), Tamil writes Sunita as "சுனிதா" (chunita -> snt)."""
    w = skeleton(to_roman(word))
    for a, b in _PHONETIC:
        w = w.replace(a, b)
    w = re.sub(r"[aeiouh.]", "", w)
    return re.sub(r"(.)\1+", r"\1", w)


def name_score(spoken: str, part: str) -> float:
    """How well a spoken word matches one part of a customer's name (0 = no match)."""
    sa, sb = skeleton(to_roman(spoken)), skeleton(to_roman(part))
    if not sa or not sb:
        return 0.0
    if sa == sb:
        return 3.0
    pa, pb = phonetic(spoken), phonetic(part)
    short, long_ = sorted((sa, sb), key=len)
    if len(short) >= 4 and long_.startswith(short) and len(long_) - len(short) <= 6:
        return 2.0                     # name + grammar ending: রমেশের, ரமேஷுக்கு
    if len(pb) >= 2 and pa == pb:
        return 2.0
    if len(pb) >= 3 and pa.startswith(pb) and len(pa) - len(pb) <= 3:
        return 1.5
    if min(len(sa), len(sb)) >= 5 and levenshtein(sa, sb) <= 1:
        return 1.0                     # one-letter slip: Ramesg
    return 0.0


def similar(a: str, b: str) -> bool:
    return name_score(a, b) > 0
