"""Answer common questions without calling the model.

The model needs 0.7-4 seconds per question. Most visitors ask the same few
dozen things, so those answers are written ahead of time
(scripts/generate_fast_answers.py, saved in knowledge/fast_answers.json) and
matched here in about a millisecond.

Two stores, one rule: a stored answer is only used when the question is a
self-contained match, never to guess.

  * bank   : answers to the knowledge base's own questions and phrasings.
             A visitor message matches only when nearly every meaningful word
             in it is explained by ONE stored phrasing (see `lookup`).
  * recent : answers the model gave earlier to a first message, kept in memory
             so the same question asked again is instant. Never used after the
             conversation has started, so a follow-up such as "who teaches it?"
             is never answered from another visitor's context.

Once a conversation has started, a message that points back to it ("which
ages is it for?", "and the fees?") skips both stores: its subject is in the
conversation, not in the words (see `refers_back`).

Anything that does not match clearly goes to the model, exactly as before.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from . import config, personality
from .knowledge import KBEntry

OUTPUT_FILE = config.PROJECT_ROOT / "knowledge" / "fast_answers.json"
ALIASES_FILE = config.PROJECT_ROOT / "knowledge" / "fast_aliases.json"

# Small talk has no knowledge base entry; it gets its own items.
EXTRA_ITEMS: List[Dict] = [
    {
        "id": "smalltalk-greeting",
        "question": "hi",
        "answer": "Hello! \U0001f44b I'm the WeMentors Assistant, an automated helper. I can answer questions about our programs, classes and the free demo. What would you like to know?",
        "aliases": [
            "hi",
            "hii",
            "hiii",
            "hello",
            "hey",
            "hey there",
            "hi there",
            "hello there",
            "heyy",
            "hlo",
            "namaste",
            "good morning",
            "good afternoon",
            "good evening",
            "hello wementors",
            "hi wementors",
            "hey wementors",
            "anyone there",
        ],
    },
    {
        "id": "smalltalk-thanks",
        "question": "thank you",
        "answer": "You're welcome! Let me know if there's anything else I can help with.",
        "aliases": [
            "thanks",
            "thank you",
            "thank u",
            "thanks a lot",
            "thank you so much",
            "thanks so much",
            "ok thanks",
            "okay thank you",
            "thx",
            "ty",
            "great thanks",
            "thanks for the help",
            "thank you for your help",
        ],
    },
    {
        "id": "smalltalk-bye",
        "question": "bye",
        "answer": "Goodbye! Feel free to come back whenever you have questions about WeMentors.",
        "aliases": ["bye", "goodbye", "good bye", "see you", "bye bye", "ok bye", "see you later", "talk to you later"],
    },
]

# Entries that never use a stored answer.
#   confident-speaker-general-communicative: its wording duplicates another entry's
#       and would tie with it.
#   curricula-supported: the knowledge base lists State Boards but the website's
#       FAQ lists only CBSE, ICSE, IGCSE and IB. Until the team settles that
#       (docs/OPEN_QUESTIONS.md) the claim is not frozen into a stored answer.
EXCLUDED_ENTRY_IDS = {"confident-speaker-general-communicative", "curricula-supported"}

MAX_QUERY_WORDS = 14
MIN_QUERY_COVERAGE = 0.85  # share of the visitor's meaning that one phrasing must explain
MIN_ALIAS_COVERAGE = 0.5  # share of that phrasing the visitor must have said
MIN_MARGIN = 0.12  # lead over the best phrasing of a different item

# ---- text normalisation --------------------------------------------------------

_STOP = frozenset(
    """
    a an the is are am was be been being do does did you your yours i me my mine we our ours us
    to of for in on at by as it its this that these those there their they them
    can could would will shall should may might please pls kindly
    tell say give let know wanna want like need
    what whats which whom whose why how
    about regarding some any also just so very really more other
    have has offer offers offered provide provides here
    and or but if then than too
    ok okay yes yeah
    """.split()
)
# Words that look like function words but change the meaning of a question.
_KEEP = frozenset(
    {
        "who",
        "when",
        "where",
        "no",
        "not",
        "never",
        "without",
        "only",
        "free",
        "much",
        "many",
        "long",
        "old",
    }
)

_SYNONYMS = {
    "each": "one",
    "every": "one",
    "tutor": "mentor",
    "tutors": "mentor",
    "tutoring": "mentoring",
    "teacher": "mentor",
    "teachers": "mentor",
    "faculty": "mentor",
    "coach": "mentor",
    "coaches": "mentor",
    "instructor": "mentor",
    "instructors": "mentor",
    "cost": "fee",
    "costs": "fee",
    "price": "fee",
    "prices": "fee",
    "pricing": "fee",
    "charge": "fee",
    "charges": "fee",
    "fees": "fee",
    "courses": "program",
    "course": "program",
    "programs": "program",
    "programme": "program",
    "programmes": "program",
    "offerings": "program",
    "sessions": "class",
    "session": "class",
    "lessons": "class",
    "lesson": "class",
    "classes": "class",
    "whatsapp": "contact",
    "phone": "contact",
    "call": "contact",
    "email": "contact",
    "mail": "contact",
    "reach": "contact",
    "contacting": "contact",
    "standard": "grade",
    "std": "grade",
    "grades": "grade",
    "founder": "found",
    "founders": "found",
    "founded": "found",
    "founding": "found",
    "started": "start",
    "starting": "start",
    "owners": "found",
    "owner": "found",
    "wementors": "wementors",
    "wementor": "wementors",
    "we mentors": "wementors",
    "u": "you",
    "ur": "your",
    "r": "are",
    "abt": "about",
    "pls": "please",
    "plz": "please",
}
_WORD_RE = re.compile(r"[a-z0-9]+")
_GRADE_WORD = re.compile(r"\b(?:class|grade|std|standard)\s*(\d{1,2})\b")


def _grade_token(match: "re.Match[str]") -> str:
    n = int(match.group(1))
    if 3 <= n <= 10:
        return "ingrade"
    if 11 <= n <= 12:
        return "outgrade"
    return f"grade{n}"


def _stem(word: str) -> str:
    if len(word) > 5 and word.endswith("ing"):
        return word[:-3]
    if len(word) > 4 and word.endswith("es"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def normalize(text: str) -> List[str]:
    """Meaningful words of `text`, lower-cased and stemmed, in order."""
    t = text.lower().replace("’", "'").replace("we mentors", "wementors")
    t = re.sub(r"(\d+)\s*(?:-|to)\s*(\d+)", r"\1 \2", t)
    t = _GRADE_WORD.sub(_grade_token, t)
    out: List[str] = []
    for raw in _WORD_RE.findall(t.replace("'", "")):
        if raw in _SYNONYMS:
            raw = _SYNONYMS[raw]
        if raw in _STOP and raw not in _KEEP:
            continue
        out.append(_stem(raw))
    return out


# Words that point back to something said earlier. They are filler in a first
# message, but in a follow-up they carry the subject ("which ages is it for?").
_REFERS_BACK = frozenset(
    "it its itself this that these those they them their theirs he she him her his hers same one ones".split()
)
_FOLLOW_UP_OPENING = re.compile(r"^\s*(?:and|also|so|then|but|what about|how about)\b", re.IGNORECASE)


def refers_back(text: str) -> bool:
    """True when `text` leans on an earlier message for its meaning."""
    words = _WORD_RE.findall(text.lower().replace("’", "'").replace("'", ""))
    return bool(_FOLLOW_UP_OPENING.match(text)) or any(w in _REFERS_BACK for w in words)


def cache_key(text: str) -> str:
    """Exact-wording key for the recent-answers store (no fuzzy matching)."""
    return " ".join(_WORD_RE.findall(text.lower().replace("’", "'").replace("'", "")))


# ---- the bank --------------------------------------------------------------------


@dataclass(frozen=True)
class _Alias:
    item_id: str
    tokens: frozenset


def source_hash(entries_file=None) -> str:
    """Hash of everything a stored answer was written from."""
    kb_path = entries_file or config.KNOWLEDGE_FILE
    h = hashlib.sha256()
    h.update(kb_path.read_bytes().replace(b"\r\n", b"\n"))
    h.update(personality.PERSONA_SYSTEM_PROMPT.encode("utf-8"))
    h.update(json.dumps(EXTRA_ITEMS, sort_keys=True).encode("utf-8"))
    return h.hexdigest()


class FastAnswerBank:
    def __init__(
        self, entries: Sequence[KBEntry], answers: Dict[str, str], extra_aliases: Optional[Dict[str, List[str]]] = None
    ):
        self.answers = answers
        extra_aliases = extra_aliases or {}
        aliases: List[_Alias] = []
        seen: Dict[frozenset, set] = {}
        curated: Dict[frozenset, set] = {}

        def add(item_id: str, phrase: str, is_curated: bool = False) -> None:
            toks = frozenset(normalize(phrase))
            if not toks:
                return
            if is_curated:
                curated.setdefault(toks, set()).add(item_id)
            elif toks in curated:
                return  # a curated alias already decides who owns this wording
            seen.setdefault(toks, set()).add(item_id)
            aliases.append(_Alias(item_id, toks))

        known = {e.id for e in entries if e.id not in EXCLUDED_ENTRY_IDS} | {i["id"] for i in EXTRA_ITEMS}
        # Curated wordings first, so they win over the looser ones in the knowledge base.
        for item_id, phrases in extra_aliases.items():
            if item_id in known and item_id in answers:
                for phrase in phrases:
                    add(item_id, phrase, is_curated=True)
        for item in EXTRA_ITEMS:
            if item["id"] in answers:
                for phrase in [item["question"], *item["aliases"]]:
                    add(item["id"], phrase, is_curated=True)
        for e in entries:
            if e.id in EXCLUDED_ENTRY_IDS or e.id not in answers:
                continue
            for phrase in [e.question, *e.phrasings]:
                add(e.id, phrase)

        # A wording that belongs to two items is ambiguous: drop it.
        self._aliases = [a for a in aliases if len(seen[a.tokens]) == 1]
        df: Dict[str, int] = {}
        for toks in {a.tokens for a in self._aliases}:
            for t in toks:
                df[t] = df.get(t, 0) + 1
        self._n = max(1, len({a.tokens for a in self._aliases}))
        self._df = df
        self._unknown_idf = math.log(self._n + 1) + 1.0

    def _idf(self, token: str) -> float:
        d = self._df.get(token)
        return self._unknown_idf if d is None else math.log((self._n + 1) / (d + 0.5)) + 1.0

    def lookup(self, message: str) -> Optional[Tuple[str, str]]:
        """Return (item_id, answer) when `message` clearly matches one stored
        question, otherwise None."""
        if len(message.split()) > MAX_QUERY_WORDS:
            return None
        q = set(normalize(message))
        if not q:
            return None
        if len(q) == 1 and not any(a.tokens == q for a in self._aliases):
            return None  # one stray word ("more", "details") is never enough to pick an answer
        q_mass = sum(self._idf(t) for t in q)
        best: Dict[str, float] = {}
        for a in self._aliases:
            inter = q & a.tokens
            if not inter:
                continue
            shared = sum(self._idf(t) for t in inter)
            q_cov = shared / q_mass
            if q_cov < MIN_QUERY_COVERAGE:
                continue
            a_cov = shared / sum(self._idf(t) for t in a.tokens)
            if a_cov < MIN_ALIAS_COVERAGE:
                continue
            # Numbers decide meaning ("class 12" is not "class 8").
            if {t for t in q if t.isdigit()} - {t for t in a.tokens if t.isdigit()}:
                continue
            score = 2 * q_cov * a_cov / (q_cov + a_cov)
            if score > best.get(a.item_id, 0.0):
                best[a.item_id] = score
        if not best:
            return None
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
        if len(ranked) > 1 and ranked[0][1] - ranked[1][1] < MIN_MARGIN:
            return None
        item_id = ranked[0][0]
        return item_id, self.answers[item_id]


def load_bank(entries: Sequence[KBEntry]) -> Optional[FastAnswerBank]:
    """Load knowledge/fast_answers.json. Returns None (fast path off) when the
    file is missing, unreadable, or was written from different facts."""
    try:
        data = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
        if data.get("_meta", {}).get("source_hash") != source_hash():
            return None
        answers = {k: v for k, v in data.get("answers", {}).items() if isinstance(v, str) and v.strip()}
    except (OSError, ValueError):
        return None
    try:
        extra = json.loads(ALIASES_FILE.read_text(encoding="utf-8")).get("aliases", {})
    except (OSError, ValueError):
        extra = {}
    return FastAnswerBank(entries, answers, extra) if answers else None


# ---- recent answers ----------------------------------------------------------------


class RecentAnswers:
    """Small in-memory store of model answers to first messages."""

    def __init__(self, max_items: int = 512, ttl_seconds: float = 6 * 3600):
        self._items: "OrderedDict[str, Tuple[float, str]]" = OrderedDict()
        self._max = max_items
        self._ttl = ttl_seconds
        self._lock = threading.Lock()

    def get(self, message: str) -> Optional[str]:
        key = cache_key(message)
        with self._lock:
            hit = self._items.get(key)
            if not hit:
                return None
            if time.time() - hit[0] > self._ttl:
                self._items.pop(key, None)
                return None
            self._items.move_to_end(key)
            return hit[1]

    def put(self, message: str, answer: str) -> None:
        key = cache_key(message)
        if not key:
            return
        with self._lock:
            self._items[key] = (time.time(), answer)
            self._items.move_to_end(key)
            while len(self._items) > self._max:
                self._items.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
