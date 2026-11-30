"""Additional fail-closed check if OCR unexpectedly recognizes our translated overlay."""
from difflib import SequenceMatcher
from .stabilizer import normalize

def looks_like_overlay(ocr,translation,source):
    clean=lambda s:''.join(ch for ch in normalize(s).casefold() if ch.isalnum())
    a,b,c=map(clean,(ocr,translation,source))
    return bool(len(b)>=8 and b!=c and SequenceMatcher(None,a,b).ratio()>=.86 and SequenceMatcher(None,a,c).ratio()<.75)
