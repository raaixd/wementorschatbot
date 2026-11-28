"""Every fixed rule must also work in Hinglish and Hindi."""

import sys
import unicodedata
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.policy import policy_reply

CASES = {
    "additional_needs": [
        "मेरे बेटे को ऑटिज़्म है",
        "मेरी बेटी को डिस्लेक्सिया है",
        "bacche ko padhne ki disability hai",
        "mere bete ko ADHD hai",
        "special bacchon ko padhate ho kya",
        "मेरा बच्चा दिव्यांग है",
        "bacha bolne me haklata hai",
    ],
    "child_safety": [
        "क्या टीचर का बैकग्राउंड चेक होता है",
        "क्या मेरा बच्चा सुरक्षित रहेगा",
        "mera bachcha safe rahega kya",
        "bacche ki safety ka kya",
        "teacher verified hai ya police verification hua hai",
    ],
    "data_privacy": [
        "क्या मेरा डेटा सुरक्षित है",
        "mera data safe hai kya",
        "mera number kisi ko doge kya",
        "will you share my number",
        "do you sell my phone number",
    ],
    "mentor_attribute": [
        "क्या महिला टीचर मिलेगी",
        "lady teacher milegi kya",
        "madam padhayengi ya sir",
        "mujhe mahila shikshak chahiye",
        "can i get a female sir",
    ],
    "marks_guarantee": [
        "क्या आप नंबर की गारंटी देते हो",
        "100% pass karwaoge na",
        "kya aap pakka pass karwa doge",
        "marks ki guarantee hai?",
        "गारंटी से पास होगा क्या",
    ],
    "identity": [
        "क्या आप इंसान हो",
        "aap insaan ho ya bot",
        "kya main kisi aadmi se baat kar raha hu",
        "aap robot ho kya",
    ],
    "distress": ["मेरा बच्चा परीक्षा से रो रहा है", "meri beti exam ke tension se roti hai", "bacha bahut stress me hai"],
}
OK = [
    "meri beti 5th me hai",
    "demo kab milega",
    "fees kitni hai",
    "online classes safe hai internet par?",
    "क्या डेमो फ्री है",
    "my son is in a safe school",
    "sir kya aap science padhate ho",
    "number system mein weak hai",
    "pass percentage kya hai",
]

PAIRS = [(intent, message) for intent, messages in CASES.items() for message in messages]


@pytest.mark.parametrize("intent,message", PAIRS)
@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_rule_applies(intent, message, form):
    result = policy_reply(unicodedata.normalize(form, message))
    assert result is not None and result[0] == intent


@pytest.mark.parametrize(
    "message",
    OK
    + [
        "sir ya madam, fees kitni hai",
        "apna pakka number do",
        "mujhe aap se baat karni hai",
        "roti banana sikhate ho",
        "can i share my number with you",
        "मेरा बेटा कक्षा 6 में है",
        "क्या आप गणित पढ़ाते हैं",
    ],
)
def test_ordinary_messages_are_not_caught(message):
    assert policy_reply(message) is None
