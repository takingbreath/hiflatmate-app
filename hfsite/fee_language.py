"""Remove explicit fee waivers before looking for positive brokerage language."""
import re
import unicodedata

_FEE = r'(?:brokerage|commission)'
_LABEL = _FEE + r'(?:\s+(?:charges?|fees?))?'
_COPULA = r'(?:(?:is|are|will(?:\s+be)?)\s+)?'
_WAIVER = re.compile(
    # Only remove the named fees, not the rest of a post or a separate charge.
    r'\b(?:no|zero|nil|without|0(?:\.0+)?\s*%?)[\s-]+(?:any\s+)?'
    + _LABEL + r'\b(?:\s*(?:and|or|&|/)\s*' + _LABEL + r'\b)*'
    + r'|\b(?:no\s+need\s+to|do\s+not|don[’\x27]t)\s+(?:pay|charge)\s+(?:any\s+)?'
    + _LABEL + r'\b'
    + r'|\b' + _LABEL + r'\b\s*(?:[:=–-]\s*)?' + _COPULA
    + r'(?:not\s+(?:be\s+)?(?:applicable|charged|payable|required)\b'
      r'|(?:zero|nil|none|free)\b'
      r'|(?:₹\s*|rs\.?\s*|inr\s*)?0(?:\.0+)?(?:\s*%|/-)?(?![\d.,]))',
    re.I,
)


def without_negated_fees(text):
    """Keep independent broker evidence even when another fee is waived.

    NFKC also handles the decorative letters and digits used in group posts.
    Preserve line breaks while blanking a waiver so surrounding words cannot join.
    """
    text = unicodedata.normalize('NFKC', text or '')
    return _WAIVER.sub(lambda m: re.sub(r'[^\n\r]', ' ', m.group()), text)
