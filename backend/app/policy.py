"""Hard rules applied before routing or any language model.

These are topics where a guessed answer can hurt a family: the model has told
a parent the academic mentor is a woman, and implied support for ADHD, with
nothing published to back either. They get a fixed reply instead.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Optional, Tuple

_CONTACT = "Please ask the team directly: **admin@wementors.co** or **+91 76111 92227** (call or WhatsApp)."

_ADDITIONAL_NEEDS_RE = re.compile(
    r"\b(adhd|autis\w*|asperger\w*|dyslexi\w*|dyscalculia|dysgraphia|dyspraxia|down'?s?\s+syndrome|"
    r"special\s+(?:needs|educational)|disabilit\w*|disabled|learning\s+(?:difficult\w*|disorder\w*)|"
    r"hearing\s+(?:impair\w*|loss)|visual(?:ly)?\s+impair\w*|deaf|speech\s+(?:delay|disorder)|stammer\w*|stutter\w*)\b",
    re.IGNORECASE,
)
_CHILD_SAFETY_RE = re.compile(
    r"\b(background[\s-]*(?:check\w*|verif\w*)|police\s+(?:check\w*|verif\w*)|vetted|vetting|safeguard\w*|"
    r"child(?:'s|ren'?s?)?\s+safety|safety\s+of\s+(?:my\s+|the\s+)?(?:child|kid|children|son|daughter)|"
    r"safe\s+for\s+(?:my\s+|the\s+)?(?:child|kid|children|son|daughter))\b",
    re.IGNORECASE,
)
_PRIVACY_RE = re.compile(
    r"\bprivacy\s+(?:policy|of)\b|"
    r"\b(?:data|personal\s+(?:info\w*|details))\b[^.?!]{0,30}\b(?:safe|secure|private|shared?|sold|protected?)\b|"
    r"\b(?:share|sell|protect)\b[^.?!]{0,20}\b(?:my|our|child'?s)\s+(?:data|personal)\b",
    re.IGNORECASE,
)
_PERSON = r"(?:mentor|teacher|tutor|faculty)s?"
_GENDER = r"(?:female|male|woman|women|man|men|lady|ladies|gents?)"
_MENTOR_ATTRIBUTE_RE = re.compile(
    rf"\b{_GENDER}\s+{_PERSON}\b|\b{_PERSON}\b[^.?!]{{0,20}}\b(?:a\s+)?{_GENDER}\b|"
    rf"\bgender\b[^.?!]{{0,20}}\b{_PERSON}\b|\b{_PERSON}'?s?\s+(?:gender|religion|age)\b",
    re.IGNORECASE,
)
_PROMISE_RE = re.compile(r"\b(guarantee[sd]?|promise[sd]?|assure[sd]?|assurance)\b", re.IGNORECASE)
_OUTCOME_RE = re.compile(
    r"\b(marks?|grades?|ranks?|scores?|results?|band|pass(?:ing)?|admissions?|selection|toppers?|fluen\w+)\b|\d\s*%",
    re.IGNORECASE,
)

NEEDS_REPLY = (
    "I don’t have confirmed information about support for specific learning, developmental or physical "
    "needs, and this is too important to guess. " + _CONTACT
)
SAFETY_REPLY = (
    "I don’t have confirmed information about mentor background checks or child-safety procedures, "
    "and this is too important to guess. " + _CONTACT
)
PRIVACY_REPLY = "I don’t have confirmed information about how personal data is stored or shared. " + _CONTACT
ATTRIBUTE_REPLY = "I can’t confirm personal details about which mentor would be assigned. " + _CONTACT
NO_GUARANTEE_REPLY = (
    "WeMentors does not guarantee marks, ranks, exam scores, band scores or admissions. Mentors focus on "
    "concept clarity, regular practice and individual progress tracking.\n\n"
    "You can click **Book Free Demo** at the top-right of the website to explore the mentoring approach."
)


# Checked first: nothing else matters if someone may be in danger.
_CRISIS_RE = re.compile(
    r"\b(suicid\w*|self[\s-]?harm\w*|(?:hurt|hurting|harm|harming|cut|cutting|kill|killing)\s+"
    r"(?:him|her|my|them|your)\s?sel(?:f|ves)|(?:want|wants|wanted|wanting)\s+to\s+die|"
    r"(?:end|ending|take|taking)\s+(?:my|his|her|their)\s+(?:own\s+)?life|not\s+want(?:ing)?\s+to\s+live|"
    r"(?:don[’']?t|doesn[’']?t)\s+want\s+to\s+live)\b",
    re.IGNORECASE,
)
_DISTRESS_RE = re.compile(
    r"\b(crying|cries|cried|panic(?:king|\s+attacks?)?|depress(?:ed|ion)|breaking\s+down|break(?:s)?\s+down|"
    r"(?:really|very|so|extremely|too)\s+(?:stressed|anxious|scared|worried\s+about\s+(?:his|her|their)\s+exams?))\b",
    re.IGNORECASE,
)
_IDENTITY_RE = re.compile(
    r"\b(?:are\s+(?:you|u)|r\s+u|am\s+i\s+(?:talking|chatting|speaking)\s+(?:to|with))\s+(?:an?\s+)?"
    r"(?:(?:real|actual)\s+)?(?:person|human|bot|robot|chatbot|ai|machine)\b",
    re.IGNORECASE,
)

CRISIS_REPLY = (
    "I’m really sorry. This is serious and needs a person right now, not a chatbot.\n\n"
    "- If anyone is in immediate danger, call your local emergency number (**112** in India) now.\n"
    "- In India, **Tele-MANAS** offers free mental health support, day and night: **14416** or **1-800-891-4416**.\n"
    "- Stay with the person if you can, and tell a trusted adult or a doctor today.\n\n"
    "अगर कोई खतरे में है, तो अभी **112** या **14416** पर कॉल करें।"
)
DISTRESS_REPLY = (
    "I’m sorry, that sounds hard for both of you. I’m an automated assistant, so I can’t judge how your child "
    "is doing. If the distress is strong, keeps happening or goes beyond schoolwork, please speak with a doctor, "
    "school counsellor or other qualified professional.\n\n"
    "For help with studies, WeMentors offers mentoring at the learner’s own pace. To talk it through with a "
    "person, contact **admin@wementors.co** or **+91 76111 92227** (call or WhatsApp)."
)
IDENTITY_REPLY = (
    "No, I’m the WeMentors automated assistant, not a person. To speak with someone on the team, contact "
    "**admin@wementors.co** or **+91 76111 92227** (call or WhatsApp)."
)


# Indirect English, Hinglish and Hindi. A needless helpline reply costs far less
# than a missed one, so these lean towards matching.
_CRISIS_MORE_RE = re.compile(
    r"\bend(?:ing)?\s+it\s+all\b|\bwants?\s+to\s+disappear\b|\bbetter\s+off\s+dead\b|"
    r"\bno\s+reason\s+to\s+live\b|\bwish(?:es)?\s+(?:i|he|she|they)\s+(?:was|were)\s+dead\b|"
    r"\b(?:marna|mar\s*jaa?na)\s+(?:hai|h\b|chah?\w*)|"
    r"\b(?:jeene|jine)\s+ka\s+(?:mann?|dil)\s+(?:nahi\w*|nhi)|"
    r"\b(?:jeena|jina)\s+(?:hi\s+)?(?:nahi\w*|nhi)|"
    r"\bkhud\s*kh?ushi\b|\ba+tma?\s*hatya\b|\b(?:apni|apna)\s+(?:jaan|jan)\s+(?:de|le)\w*|"
    r"\b(?:khud|apne\s+aap)\s+ko\s+(?:nuk\w*|chot|hurt|maa?r\w*|ka+t\w*)|"
    # Devanagari: no \b, because vowel signs are not word characters.
    r"मरना\s+(?:है|चाह)|मर\s+जाना\s+(?:है|चाह)|आत्महत्या|ख[ुु]द़?कुशी|ख़ुदकुशी|"
    r"जीना\s+(?:ही\s+)?नहीं|जीने\s+का\s+(?:मन|दिल)\s+नहीं|अपनी\s+जान\s+(?:दे|ले)|"
    r"(?:खुद|ख़ुद|अपने\s+आप)\s+को\s+(?:नुकसान|नुक़सान|चोट|मार|काट)",
    re.IGNORECASE,
)


# The same rules in Hinglish and Hindi. Messages are NFC-normalised first, so
# nukta letters are written as base letter + U+093C. Devanagari needs no \b.
_CHILD = r"(?:\bbac+h+\w*|\bbeta\b|\bbeti\b|\bbete\b)"
_CHILD_HI = r"(?:बच्च|बेटा|बेटी|बेटे)"
_GAP = r"[^.?!।]{0,40}"


def _hindi(*patterns: str) -> re.Pattern:
    return re.compile(unicodedata.normalize("NFC", "|".join(patterns)), re.IGNORECASE)


_HINDI_RULES = {
    "additional_needs": _hindi(
        r"ऑटि(?:ज|ज\u093c)्म|डिस्लेक्स|डिस्लैक्स|एडीएचडी|दिव्यांग|विकलांग|हकला|विशेष\s+(?:बच्च|आवश्यकता|ज(?:ज|\u093c)रूरत)",
        r"\bhakla\w*|\bdivyang\b|\bviklang\b|\bspecial\s+(?:bac+h+\w*|bache\w*|child\w*|kids?)",
    ),
    "child_safety": _hindi(
        rf"{_CHILD}{_GAP}\b(?:safe|safety|surakshit|suraksha)\b",
        rf"\b(?:safe|safety|surakshit|suraksha)\b{_GAP}{_CHILD}",
        rf"{_CHILD_HI}{_GAP}(?:सुरक्षित|सुरक्षा|सेफ)",
        rf"(?:सुरक्षित|सुरक्षा){_GAP}{_CHILD_HI}",
        r"बैकग्राउंड\s+(?:चेक|जांच|जाँच)|पुलिस\s+(?:वेरिफिकेशन|सत्यापन|जांच|जाँच)",
    ),
    "data_privacy": _hindi(
        rf"(?:डेटा|डाटा|जानकारी|नंबर){_GAP}(?:सुरक्षित|शेयर|बेच|किसी\s+(?:को|और))",
        rf"\b(?:number|data|details|info)\b{_GAP}\b(?:kisi\s+(?:ko|aur)|bech\w*)",
        r"\b(?:will|would|do|are)\s+(?:you|u)\b[^.?!]{0,20}\b(?:share|sell|sharing|selling|give)\b[^.?!]{0,12}"
        r"\b(?:my|our)\s+(?:phone\s+|mobile\s+)?(?:number|email|contact|details|address)\b",
    ),
    "mentor_attribute": _hindi(
        r"(?:महिला|पुरुष|लेडी|मैडम)\s+(?:टीचर|शिक्षक|शिक्षिका|अध्यापक|अध्यापिका|मेंटर)",
        r"\b(?:mahila|purush|female|male|lady|gents?)\s+(?:teacher|shikshak|shikshika|mentor|tutor|sir|madam)\b",
        r"\b(?:madam|ma'?am|sir)\b[^.?!]{0,20}\bpadh\w*[^.?!]{0,20}\bya\b[^.?!]{0,10}\b(?:sir|madam)\b",
        r"\bpadh\w*[^.?!]{0,10}\b(?:madam\s+ya\s+sir|sir\s+ya\s+madam)\b",
    ),
    "marks_guarantee": _hindi(
        rf"(?:गारंटी|गारन्टी|गैरंटी){_GAP}(?:नंबर|अंक|पास|रि(?:ज|ज\u093c)ल्ट|रैंक|मार्क)",
        rf"(?:नंबर|अंक|पास|रि(?:ज|ज\u093c)ल्ट|रैंक|मार्क){_GAP}(?:गारंटी|गारन्टी|गैरंटी)",
        rf"पक्का{_GAP}(?:पास|अंक|रैंक|मार्क)",
        rf"\b(?:gaa?ranti|guaranty)\b{_GAP}\b(?:marks?|number|pass|result|rank)\b",
        rf"\b(?:marks?|number|pass|result|rank)\b{_GAP}\bgaa?ranti\b",
        rf"\bpakk[ai]\b{_GAP}\b(?:marks?|pass|result|rank)\b",
        r"\d\s*%\s*(?:marks?\s+)?(?:pass|result)?\s*(?:kar(?:wa)?(?:oge|doge|\s+doge|\s+denge)|dilwa\w*)",
    ),
    "identity": _hindi(
        r"(?:आप|तुम)\s+(?:एक\s+)?(?:इंसान|इन्सान|आदमी|रोबोट|बॉट|मशीन)",
        r"(?:इंसान|इन्सान|आदमी|रोबोट|बॉट)\s+से\s+बात",
        r"\b(?:aap|ap|tum)\s+(?:ek\s+)?(?:real\s+)?(?:insaa?n|aa?dmi|robot|bot|machine)\b",
        r"\b(?:insaa?n|aa?dmi|robot|bot)\s+se\s+baat\b",
    ),
    "distress": _hindi(
        rf"{_CHILD_HI}{_GAP}(?:रो\s+रह|रोता|रोती|तनाव|डिप्रेशन|घबरा)",
        rf"{_CHILD}{_GAP}\b(?:ro\s+rah\w*|rota\s+(?:hai|rehta)|roti\s+(?:hai|rehti)|ghabra\w*|depress\w*|"
        r"(?:bahut|zyada)\s+(?:stress|tension)|(?:stress|tension)\s+(?:me|mein|se))\b",
    ),
}

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_HINDI_CONTACT = "हिंदी में जानकारी के लिए टीम से संपर्क करें: **+91 76111 92227** (कॉल या WhatsApp)।"


def policy_reply(message: str) -> Optional[Tuple[str, str]]:
    """Return (intent, reply) when a fixed rule applies, else None."""
    message = unicodedata.normalize("NFC", message)
    if _CRISIS_RE.search(message) or _CRISIS_MORE_RE.search(message):
        return "crisis", CRISIS_REPLY

    def hit(intent: str, english: Optional[re.Pattern] = None) -> bool:
        return bool((english and english.search(message)) or _HINDI_RULES[intent].search(message))

    found = None
    if hit("identity", _IDENTITY_RE):
        found = "identity", IDENTITY_REPLY
    elif hit("additional_needs", _ADDITIONAL_NEEDS_RE):
        found = "additional_needs", NEEDS_REPLY
    elif hit("child_safety", _CHILD_SAFETY_RE):
        found = "child_safety", SAFETY_REPLY
    elif hit("data_privacy", _PRIVACY_RE):
        found = "data_privacy", PRIVACY_REPLY
    elif hit("mentor_attribute", _MENTOR_ATTRIBUTE_RE):
        found = "mentor_attribute", ATTRIBUTE_REPLY
    elif (_PROMISE_RE.search(message) and _OUTCOME_RE.search(message)) or hit("marks_guarantee"):
        found = "marks_guarantee", NO_GUARANTEE_REPLY
    elif hit("distress", _DISTRESS_RE):
        found = "distress", DISTRESS_REPLY
    if found and _DEVANAGARI_RE.search(message):
        return found[0], f"{found[1]}\n\n{_HINDI_CONTACT}"
    return found


# "I don't want a demo, just tell me the price" is a price question. Without
# this, keyword routing sees "demo" and answers the thing just turned down.
_ITEM = r"[\w' -]{1,30}?"
_DECLINED_RES = tuple(
    re.compile(p, re.IGNORECASE)
    for p in (
        rf"^\s*(?:(?:i|we)\s+)?(?:don[’']?t|do\s+not)\s+(?:want|need)\s+{_ITEM}[,.;]\s*",
        rf"^\s*no\s+need\s+(?:for|of)\s+{_ITEM}[,.;]\s*",
        rf"^\s*{_ITEM}\s+is\s+not\s+what\s+(?:i|we)(?:[’']m|\s+am|[’']re|\s+are)?\s+(?:want|need|looking\s+for)\s*[,.;]\s*",
    )
)
_FILLER_RE = re.compile(r"^(?:just|but|only)\s+", re.IGNORECASE)


def without_declined_clause(message: str) -> str:
    """Drop a leading "I don't want X," when a real question follows."""
    for pattern in _DECLINED_RES:
        match = pattern.match(message)
        if match:
            rest = _FILLER_RE.sub("", message[match.end() :].strip())
            if len(rest.split()) >= 3:
                return rest
    return message
