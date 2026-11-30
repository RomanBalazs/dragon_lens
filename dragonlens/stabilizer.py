"""Exact consecutive OCR matches after whitespace normalization."""
import re
from difflib import SequenceMatcher


def normalize(text):
    return re.sub(r'\s+', ' ', text).strip()


def comparison_key(text):
    # Only terminal punctuation/whitespace jitter. Keep case, internal punctuation,
    # numbers, apostrophes, negations and speaker separators significant.
    text=normalize(text)
    return text.rstrip(' .,…') if len(text)>12 else text


class Stabilizer:
    def __init__(self, required_frames=2):
        self.required_frames = required_frames
        self.candidate = ''
        self.count = 0
        self.emitted = ''

    def feed(self, text):
        text = normalize(text)
        if not text:
            self.candidate, self.count, self.emitted = '', 0, ''
            return None
        if text == self.candidate:
            self.count += 1
        else:
            self.candidate, self.count = text, 1
            self.emitted = ''
        if self.count >= self.required_frames and text != self.emitted:
            self.emitted = text
            return text
        return None

    def retry(self):
        self.emitted = ''


def uncertain_variant(accepted,observed):
    """A reason to corroborate longer, NEVER a permanent fuzzy identity key."""
    a,b=normalize(accepted),normalize(observed)
    if comparison_key(a)==comparison_key(b):return False
    if min(len(a),len(b))<=12:return False
    numbers=lambda s:re.findall(r'\b(?:\d+|[A-Za-z]+\d+)\b',s)
    if any(number not in numbers(a) for number in numbers(b)):return False
    if min(len(a),len(b))/max(len(a),len(b))>=.40 and (a in b or b in a):return True
    negatives=lambda s:set(re.findall(r'\b(?:no|not|never|cannot|can\x27t|don\x27t|won\x27t)\b',s.casefold()))
    if negatives(a)!=negatives(b):return False
    speaker=lambda s:re.match(r'^([^:]{1,30}):\s',s)
    sa,sb=speaker(a),speaker(b)
    if sa and sb and sa[1].casefold()!=sb[1].casefold():return False
    # Missing prefix/suffix is often partial OCR, but persistent progressive
    # dialogue must still become a new event after corroboration.
    words_a,words_b=a.split(),b.split()
    if len(words_a)!=len(words_b):return False
    different=[(x,y) for x,y in zip(words_a,words_b) if x!=y]
    return bool(len(different)==1 and min(map(len,different[0]))>=4 and
        SequenceMatcher(None,*different[0],autojunk=False).ratio()>=.7 and SequenceMatcher(None,a,b,autojunk=False).ratio()>=.92)


class CaptionTracker:
    """Confirmed source lifecycle, independent from translation and rendering.

    The existing two-sample fast path is unchanged for genuine replacements.
    Weak observations neither end an event nor mutate its immutable wording.
    """
    def __init__(self,required_frames=2):
        self.required_frames=required_frames;self.accepted='';self.candidate=''
        self.count=0;self.fresh_count=0;self.first=None;self.since=None
        self.blank_first=None;self.blank_since=None;self.blank_reads=0
        self.reason='initial';self.accepted_at=None
    def interrupt(self):
        self.blank_first=self.blank_since=None;self.blank_reads=0
        self.candidate='';self.count=self.fresh_count=0;self.first=self.since=None
        self.reason='ocr_unavailable'
    def feed(self,text,captured,now,*,fresh=True,glyphs_present=False,partial_supported=False):
        text=normalize(text)
        if not text:
            self.candidate='';self.count=self.fresh_count=0
            if not self.accepted or glyphs_present:
                self.blank_first=self.blank_since=None;self.blank_reads=0
                self.reason='weak_blank' if glyphs_present else 'empty'
                return None
            if self.blank_since is None:
                # Absence started in the captured frame, not when OCR finished.
                # Queue/OCR time must not be added to the 200 ms grace period.
                self.blank_first=captured;self.blank_since=min(captured,now);self.blank_reads=int(fresh)
            elif fresh:self.blank_reads+=1
            self.reason='blank_candidate'
            if self.blank_reads>=2 and now-self.blank_since>=.20-1e-6:
                boundary=self.blank_first;self.accepted='';self.accepted_at=None
                self.blank_first=self.blank_since=None;self.blank_reads=0;self.reason='confirmed_blank'
                return 'end','',boundary
            return None
        self.blank_first=self.blank_since=None;self.blank_reads=0
        if self.accepted and comparison_key(text)==comparison_key(self.accepted):
            self.candidate='';self.count=self.fresh_count=0;self.reason='same_caption'
            return None
        if self.accepted and partial_supported and uncertain_variant(self.accepted,text):
            self.candidate='';self.count=self.fresh_count=0;self.reason='partial_with_visible_glyphs'
            return None
        if comparison_key(text)==comparison_key(self.candidate):
            self.count+=1;self.fresh_count+=int(fresh)
        else:
            self.candidate=text;self.count=1;self.fresh_count=int(fresh);self.first=captured;self.since=now
        uncertain=bool(self.accepted and uncertain_variant(self.accepted,text))
        self.reason='uncertain_variant' if uncertain else 'new_candidate'
        corroborated=(self.fresh_count>=3 and now-self.since>=.30-1e-6) if uncertain else self.count>=self.required_frames
        if not corroborated:return None
        self.accepted=text;self.accepted_at=now;boundary=self.first
        self.candidate='';self.count=self.fresh_count=0;self.reason='confirmed_change'
        return 'accept',text,boundary
