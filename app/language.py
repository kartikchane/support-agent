"""English, Hindi and Hinglish (Hindi typed in English letters).

Two jobs:
1. detect() decides which language to reply in.
2. to_english() turns a Hindi or Hinglish question into English keywords, because
   the store policies are in English. It is a word list, not a translator, so it
   only knows shopping words. With an LLM connected, the AI does this much better.
"""
import re

NAMES = {"en": "English", "hinglish": "Hinglish", "hi": "Hindi"}
FOR_AI = {
    "en": "English",
    "hinglish": "Hinglish (Hindi written in English letters)",
    "hi": "Hindi (Devanagari script)",
}

DEVANAGARI = re.compile(r"[\u0900-\u097F]")
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
SPLIT = re.compile(r"[\s?!.,;:।\"'()]+")

# Words that hardly ever appear in English sentences.
MARKERS = set(
    "hai hain hoon ka ki ke ko mein kya kab kaise kitna kitne kitni kahan kyun kaun mera meri mere "
    "mujhe nahi nahin nhi karna karo karu karun kar chahiye wapas vapas paise paisa aur bhi gaya gaye "
    "gayi aaya aayi milega milta sakta sakte sakti bhool toota tuta kharab galat dikhao batao raha rahi".split()
)

HINGLISH_SKIP = set(
    "hai hain ho hoon hun hu hua hui hue tha the thi ka ki ke ko se me mein mai main par pe kya kab "
    "kaise kaisa kaisi kitna kitne kitni kahan kahaan kyun kyu kaun kaunsa sa si toh to ya aur bhi hi na "
    "nahi nahin nhi mera meri mere mujhe hum hume humara aap apka aapka aapke apna apne yeh ye woh wo is "
    "us ek kar karo karu karun karna karne karte karta karti karke sakta sakte sakti chahiye liye lagta "
    "lagte lagenge lagega aata aati aate aaya aayi aaye aayega aa gaya gaye gayi diya diye do de mil mila "
    "mile milta milte milti milega milegi bhai ji koi kuch tak ab abhi andar wala wale wali hota hote "
    "hoti raha rahe rahi paise paisa rupaye batao".split()
)
HINGLISH_WORDS = {
    "cod": "cash on delivery", "wapas": "return", "vapas": "return", "wapis": "return",
    "din": "days", "saal": "year", "mahine": "months", "saman": "item", "samaan": "item", "cheez": "item",
    "joote": "shoes", "jute": "shoes", "joota": "shoes", "kapde": "clothes", "kapda": "clothes",
    "baar": "times", "shuru": "start", "bill": "invoice", "muft": "free", "ghar": "home",
    "videsh": "international", "pata": "address", "kist": "emi", "kisht": "emi", "nakad": "cash",
    "tuta": "damaged", "tuti": "damaged", "toota": "damaged", "tooti": "damaged", "kharab": "damaged",
    "galat": "wrong", "bhool": "forgot", "khata": "account", "pani": "water", "paani": "water",
    "gayab": "missing", "bhugtan": "payment", "tarika": "methods", "tarike": "methods",
    "badalna": "change", "badal": "change", "badle": "change", "badalni": "change", "hatana": "delete",
    "pehna": "used", "dabba": "packaging", "itwaar": "sunday", "ravivar": "sunday",
}
# Checked before single words, longest first.
PHRASES = {
    "paise wapas": "refund", "paisa wapas": "refund", "paise kat": "money deducted",
    "paisa kat": "money deducted", "order nahi hua": "order placed", "ghar par koi nahi": "nobody home",
    "ghar pe koi nahi": "nobody home", "size badal": "exchange size", "ek baar": "once",
    "kam aaya": "missing", "saman nahi mila": "item missing", "item nahi mila": "item missing",
    "refund nahi": "refund not arrived", "kitne baje": "open",
    "पैसे वापस": "refund", "पैसे कट": "money deducted", "कैश ऑन डिलीवरी": "cash on delivery",
    "साइज बदल": "exchange size", "कम आया": "missing", "नहीं मिला": "missing", "घर पर कोई नहीं": "nobody home",
    "के बाहर": "international", "ke bahar": "international", "सपोर्ट का समय": "support open",
}

HINDI_SKIP = set(
    "है हैं हो हूँ हूं हुआ हुई हुए था थी थे का की के को से में पर क्या कब कैसे कैसा कितना कितने कितनी कहाँ कहां "
    "क्यों कौन तो या और भी ही ना नहीं मेरा मेरी मेरे मुझे हम आप आपका आपके यह ये वह वो इस उस एक कर करें करो करूँ "
    "करूं करना करने करते करता करती सकता सकते सकती चाहिए लिए लगता लगते लगेंगे आता आती आते आया आई आएगा गया गए गई दो "
    "मिला मिलता मिलते मिलती मिलेगा मिलेगी होता होते होती रहा रहे रही जी कृपया पैसे बताओ".split()
)
# Matched by how a word starts, so वापस, वापसी and similar forms all count.
HINDI_STARTS = {
    "यूपीआई": "upi", "रिफंड": "refund", "वापस": "return", "लौटा": "return", "रिटर्न": "return",
    "ऑर्डर": "order", "आर्डर": "order", "डिलीवरी": "delivery", "एक्सप्रेस": "express", "कैंसल": "cancel",
    "रद्द": "cancel", "पता": "address", "एड्रेस": "address", "पासवर्ड": "password", "भूल": "forgot",
    "वारंटी": "warranty", "पानी": "water", "टूट": "damaged", "खराब": "damaged", "गलत": "wrong",
    "नकद": "cash", "कैश": "cash", "कार्ड": "card", "साइज": "size", "जूत": "shoes", "कपड़": "clothes",
    "ईयरफोन": "earphones", "ट्रैक": "track", "चार्ज": "charges", "शुल्क": "charges", "शिपिंग": "shipping",
    "मुफ्त": "free", "फ्री": "free", "अकाउंट": "account", "खात": "account", "डिलीट": "delete",
    "रिवॉर्ड": "reward", "पॉइंट": "points", "एक्सपायर": "expire", "बिल": "invoice", "इनवॉइस": "invoice",
    "जीएसटी": "gst", "ईएमआई": "emi", "किस्त": "emi", "बदल": "change", "दिन": "days", "साल": "year",
    "घर": "home", "विदेश": "international", "भारत": "india", "सपोर्ट": "support", "रविवार": "sunday",
    "सामान": "item", "गायब": "missing", "फोटो": "photos", "कवर": "cover", "लिमिट": "limit",
    "भुगतान": "payment", "पेमेंट": "payment", "इलेक्ट्रॉनिक": "electronics", "शुरू": "start",
}


def clean(text: str) -> str:
    return text.translate(DIGITS).lower()


def detect(text: str) -> str:
    if DEVANAGARI.search(text):
        return "hi"
    return "hinglish" if MARKERS & set(SPLIT.split(text.lower())) else "en"


def search_words(text: str) -> str:
    """What to look for in the English policies."""
    return text if detect(text) == "en" else to_english(text)


def to_english(text: str) -> str:
    text = " ".join(SPLIT.split(clean(text)))
    for phrase in sorted(PHRASES, key=len, reverse=True):
        text = text.replace(phrase, f" {PHRASES[phrase]} ")
    words = []
    for word in text.split():
        if word in HINGLISH_SKIP or word in HINDI_SKIP:
            continue
        if DEVANAGARI.search(word):
            start = next((s for s in HINDI_STARTS if word.startswith(s)), None)
            # An unknown word must still count against a match, or the app
            # would answer questions that it did not understand.
            words.append(HINDI_STARTS[start] if start else f"unknownword{len(words)}")
        else:
            words.append(HINGLISH_WORDS.get(word, word))
    return " ".join(words)
