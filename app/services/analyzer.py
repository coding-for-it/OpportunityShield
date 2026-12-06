"""Rule-based risk analysis for job / internship / placement emails.

No machine learning and no external APIs: every rule is a small Python function that
looks at the text and either returns a warning message (rule fired) or None (rule did
not fire). Each rule has a fixed number of points; the total (capped at 100) is the
risk score.

This is a risk assessment, NOT a verdict. It cannot prove an offer is genuine or fake.
"""

import re
from dataclasses import dataclass
from typing import Callable, Optional
from urllib.parse import urlparse

# --------------------------------------------------------------------------------------
# Risk levels and score thresholds
# --------------------------------------------------------------------------------------
LEVEL_LOW = "Low Risk"
LEVEL_SUSPICIOUS = "Suspicious"
LEVEL_FRAUD = "Potentially Fraudulent"

SUSPICIOUS_THRESHOLD = 25
FRAUD_THRESHOLD = 60

RECOMMENDATIONS = {
    LEVEL_FRAUD: (
        "Do not make any payment or share personal or financial details until the "
        "opportunity is independently verified. Check the company's official website and "
        "contact them using details you find yourself, not the ones given in this message."
    ),
    LEVEL_SUSPICIOUS: (
        "Be careful. Do not pay any money or share sensitive documents yet. Verify the "
        "company and the recruiter through the official website, LinkedIn, or your college "
        "placement cell before replying."
    ),
    LEVEL_LOW: (
        "No major warning signs were found, but this is not a guarantee that the "
        "opportunity is genuine. Still verify the company independently, and remember "
        "that genuine employers never ask you to pay money to get a job."
    ),
}


def level_for_score(score: int) -> str:
    if score >= FRAUD_THRESHOLD:
        return LEVEL_FRAUD
    if score >= SUSPICIOUS_THRESHOLD:
        return LEVEL_SUSPICIOUS
    return LEVEL_LOW


def score_label(score: int) -> str:
    """Human-friendly band for the number: Low / Medium / High."""
    if score >= FRAUD_THRESHOLD:
        return "High"
    if score >= SUSPICIOUS_THRESHOLD:
        return "Medium"
    return "Low"


# --------------------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------------------
NEGATION_RE = re.compile(r"\b(no|not|never|without|zero|don't|doesn't|won't)\b", re.I)


def _negated(text: str, start: int) -> bool:
    """True if a negation word appears just before position `start`.

    Stops "we never charge any registration fee" from being flagged as a fee request.
    """
    window = text[max(0, start - 25):start]
    return bool(NEGATION_RE.search(window))


def _phrases_regex(phrases: list[str]) -> re.Pattern:
    """Build one case-insensitive regex that matches any of the phrases as whole words."""
    escaped = [re.escape(p) for p in phrases]
    return re.compile(r"(?<!\w)(?:" + "|".join(escaped) + r")(?!\w)", re.I)


def _quote(items: list[str], limit: int = 3) -> str:
    """Format up to `limit` unique matches as: "a", "b", "c"."""
    unique = list(dict.fromkeys(i.lower().strip() for i in items))
    return ", ".join(f'"{i}"' for i in unique[:limit])


# --------------------------------------------------------------------------------------
# Rule 1: requests for money (registration fee, security deposit, interview fee...)
# --------------------------------------------------------------------------------------
FEE_PATTERNS = [
    re.compile(
        r"\b(?:registration|processing|interview|training|joining|application|verification|"
        r"security|refundable|document|kit|laptop|courier|administration|admin|onboarding|"
        r"assessment|certification|insurance)\s+(?:fees?|charges?|deposit|amount|payment)\b",
        re.I,
    ),
    re.compile(r"\b(?:pay|deposit|send|transfer|remit)\b[^.\n]{0,60}\b(?:fees?|deposit|charges?)\b", re.I),
    re.compile(r"\bpay\s+(?:rs\.?|₹|inr)\s*[\d,]+", re.I),
]


def check_fee_request(text: str) -> Optional[str]:
    for pattern in FEE_PATTERNS:
        for match in pattern.finditer(text):
            if not _negated(text, match.start()):
                return (
                    "Registration fee or payment requested: the message asks you to pay money "
                    "(for example a registration, training or security deposit). Genuine "
                    "employers do not charge candidates to hire them."
                )
    return None


# --------------------------------------------------------------------------------------
# Rule 2: unrealistic salary
# --------------------------------------------------------------------------------------
# Matches "₹50,000", "Rs. 1.5 lakh", or a number right after "salary of" / "earn" etc.
AMOUNT_RE = re.compile(
    r"(?:(?:₹|rs\.?|inr)\s*|(?:salary|stipend|earn(?:ing)?s?|income|package|ctc)\D{0,15}?)"
    r"(\d[\d,]*(?:\.\d+)?)\s*(k|lakhs?|lacs?)?",
    re.I,
)
LPA_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?\s*per\s*annum)", re.I)
EASY_JOB_RE = _phrases_regex([
    "work from home", "work-from-home", "wfh", "part time", "part-time", "no experience",
    "without experience", "fresher", "freshers", "typing", "data entry", "simple task",
    "simple tasks", "copy paste", "copy-paste", "form filling", "no interview",
    "without interview", "12th pass", "any qualification", "few hours", "2 hours",
    "mobile phone", "from your phone", "at home",
])
FRESHER_RE = _phrases_regex(["fresher", "freshers", "no experience", "without experience", "intern"])
MONTH_RE = re.compile(r"(?:per|/|a|each)\s*month|monthly|\bp\.?m\b", re.I)
DAY_RE = re.compile(r"(?:per|/|a|each)\s*day|daily", re.I)
WEEK_RE = re.compile(r"(?:per|/|a|each)\s*week|weekly", re.I)
YEAR_RE = re.compile(r"(?:per|/|a)\s*(?:year|annum)|annually|\blpa\b", re.I)
FEE_WORDS_RE = re.compile(r"\b(pay|fee|fees|deposit|charges?)\b", re.I)


def _monthly_amounts(text: str) -> list[float]:
    """Find salary-like amounts and convert each one to an approximate monthly figure."""
    amounts = []
    for m in AMOUNT_RE.finditer(text):
        # Skip amounts the reader is being asked to PAY ("Pay Rs 2000 per month ...").
        if FEE_WORDS_RE.search(text[max(0, m.start() - 25):m.start()]):
            continue
        value = float(m.group(1).replace(",", "").rstrip(",") or 0)
        unit = (m.group(2) or "").lower()
        if unit == "k":
            value *= 1_000
        elif unit.startswith(("lakh", "lac")):
            value *= 100_000
        tail = text[m.end():m.end() + 25]
        if MONTH_RE.search(tail):
            amounts.append(value)
        elif DAY_RE.search(tail):
            amounts.append(value * 26)
        elif WEEK_RE.search(tail):
            amounts.append(value * 4)
        elif YEAR_RE.search(tail):
            if value < 1000:  # "12 LPA" style
                value *= 100_000
            amounts.append(value / 12)
    for m in LPA_RE.finditer(text):
        amounts.append(float(m.group(1)) * 100_000 / 12)
    return amounts


def check_unrealistic_salary(text: str) -> Optional[str]:
    amounts = _monthly_amounts(text)
    if not amounts:
        return None
    highest = max(amounts)
    easy = bool(EASY_JOB_RE.search(text))
    fresher = bool(FRESHER_RE.search(text))
    if (highest >= 40_000 and easy) or (highest >= 150_000 and fresher):
        return (
            f"Unrealistic salary offer: about Rs {int(highest):,} per month for work that "
            "is described as easy or needs no experience. Real jobs rarely pay this much "
            "for simple work."
        )
    return None


# --------------------------------------------------------------------------------------
# Rule 3: urgent or threatening language
# --------------------------------------------------------------------------------------
URGENT_RE = _phrases_regex([
    "immediately", "urgent", "urgently", "right now", "act now", "hurry", "last chance",
    "limited seats", "limited slots", "limited vacancies", "today only", "offer expires",
    "expires today", "respond asap", "reply asap", "confirm your position",
    "don't miss", "do not miss", "don't delay", "do not delay",
    "legal action", "legal notice", "will be cancelled", "will be canceled",
    "will be blocked", "will be suspended", "will be terminated", "will be withdrawn",
    "will be revoked", "will be forfeited", "lose this opportunity", "lose your seat",
    "blacklisted", "penalty",
])


def check_urgent_language(text: str) -> Optional[str]:
    found = [m.group(0) for m in URGENT_RE.finditer(text)]
    if not found:
        return None
    return (
        f"Urgent or threatening language detected ({_quote(found)}): scammers pressure you "
        "to act before you have time to check."
    )


# --------------------------------------------------------------------------------------
# Rule 4: requests for sensitive personal information
# --------------------------------------------------------------------------------------
SENSITIVE_RE = re.compile(
    r"\b(aadh?a+r|pan\s*(?:card|number|no\.?)|passport\s*(?:number|copy|scan|details)|"
    r"bank\s*(?:account|details|statement|login)|account\s*(?:number|no\.?|details)|ifsc|"
    r"(?:debit|credit|atm)\s*card|card\s*(?:number|details)|cvv|otp|one[- ]time\s*password|"
    r"(?:atm|upi)\s*pin|net\s*banking|password|passcode|login\s*credentials)\b",
    re.I,
)
ASK_VERB_RE = re.compile(
    r"\b(send|share|provide|submit|enter|give|reply\s+with|mail|email|forward|upload|fill|"
    r"confirm|verify|tell|need|require|required)\b",
    re.I,
)


def check_sensitive_info(text: str) -> Optional[str]:
    found = []
    for m in SENSITIVE_RE.finditer(text):
        before = text[max(0, m.start() - 80):m.start()]
        if ASK_VERB_RE.search(before) and not _negated(text, m.start()):
            found.append(m.group(0))
    if not found:
        return None
    return (
        f"Sensitive personal information requested ({_quote(found)}): never share bank "
        "details, OTPs, passwords or ID numbers with someone you have not verified."
    )


# --------------------------------------------------------------------------------------
# Rule 5: suspicious "too good to be true" phrases
# --------------------------------------------------------------------------------------
SUSPICIOUS_PHRASE_RE = _phrases_regex([
    "guaranteed job", "guaranteed placement", "guaranteed salary", "100% placement",
    "100% job guarantee", "job guarantee", "no interview", "without interview",
    "without any interview", "no experience required", "no experience needed",
    "no skills required", "no qualification required", "earn money from home",
    "earn from home", "easy money", "quick money", "make money online", "daily payment",
    "weekly payout", "get paid daily", "no investment", "direct joining",
    "direct selection", "lottery", "you have won", "limited time offer",
    "selected without",
])


def check_suspicious_phrases(text: str) -> Optional[str]:
    found = [m.group(0) for m in SUSPICIOUS_PHRASE_RE.finditer(text)]
    if not found:
        return None
    return (
        f"Suspicious 'too good to be true' wording ({_quote(found)}): real hiring involves "
        "screening and an interview."
    )


# --------------------------------------------------------------------------------------
# Rule 6: suspicious URLs
# --------------------------------------------------------------------------------------
URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"')\]]+", re.I)
SHORTENERS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "cutt.ly", "rb.gy", "is.gd", "shorturl.at",
    "ow.ly", "buff.ly", "tiny.cc",
}
SUSPICIOUS_TLDS = {
    "xyz", "top", "click", "work", "live", "online", "site", "icu", "tk", "ml", "ga", "cf",
    "gq", "buzz", "club", "rest", "monster", "cyou",
}
IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")


def _url_problems(url: str) -> list[str]:
    url = url.rstrip(".,;:!?")
    parsed = urlparse(url if "://" in url else "http://" + url)
    host = (parsed.hostname or "").lower()
    problems = []
    if url.lower().startswith("http://"):
        problems.append("not secure (http)")
    if host in SHORTENERS:
        problems.append("link shortener hides the real destination")
    if IPV4_RE.match(host):
        problems.append("uses a raw IP address")
    if host.rsplit(".", 1)[-1] in SUSPICIOUS_TLDS:
        problems.append(f"unusual domain ending (.{host.rsplit('.', 1)[-1]})")
    if "@" in parsed.netloc:
        problems.append("contains '@' to disguise the real address")
    if host.count("-") >= 3 or host.count(".") >= 4:
        problems.append("unusually long or hyphenated domain")
    if "xn--" in host:
        problems.append("look-alike (punycode) characters")
    return problems


def check_suspicious_urls(text: str) -> Optional[str]:
    notes = []
    for match in URL_RE.finditer(text):
        url = match.group(0).rstrip(".,;:!?")
        problems = _url_problems(url)
        if problems:
            host = urlparse(url if "://" in url else "http://" + url).hostname or url
            notes.append(f"{host} ({'; '.join(problems)})")
    if not notes:
        return None
    return "Suspicious link detected: " + "; ".join(notes[:3]) + ". Do not click it until verified."


# --------------------------------------------------------------------------------------
# Rule 7: free email address used for "official" recruitment
# --------------------------------------------------------------------------------------
EMAIL_RE = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)", re.I)
FREE_EMAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.in", "yahoo.co.in", "ymail.com",
    "outlook.com", "hotmail.com", "live.com", "msn.com", "rediffmail.com", "aol.com",
    "proton.me", "protonmail.com", "icloud.com", "mail.com", "gmx.com",
}
RECRUITMENT_CONTEXT_RE = re.compile(
    r"\b(hr|recruit\w*|hiring|career|offer\s+letter|job|internship|placement|vacancy|"
    r"joining|selected|candidate|position)\b",
    re.I,
)


def check_free_email(text: str) -> Optional[str]:
    if not RECRUITMENT_CONTEXT_RE.search(text):
        return None
    domains = [m.group(1).lower() for m in EMAIL_RE.finditer(text)]
    free = [d for d in domains if d in FREE_EMAIL_DOMAINS]
    if not free:
        return None
    return (
        f"Free email address used for recruitment ({_quote(free, 2)}): established companies "
        "normally write from their own company domain (name@company.com)."
    )


# --------------------------------------------------------------------------------------
# Rule 8: contact moved to WhatsApp / Telegram
# --------------------------------------------------------------------------------------
MESSAGING_RE = re.compile(r"\b(whatsapp|telegram)\b|\bwa\.me\b|\bt\.me/", re.I)


def check_messaging_apps(text: str) -> Optional[str]:
    if not MESSAGING_RE.search(text):
        return None
    return (
        "Asks you to continue on WhatsApp or Telegram: scammers prefer chat apps that are "
        "hard to trace. Confirm the recruiter through the company's official channels."
    )


# --------------------------------------------------------------------------------------
# Rule 9: missing company or recruiter details
# --------------------------------------------------------------------------------------
COMPANY_RE = re.compile(
    r"\b(pvt\.?|private\s+limited|ltd\.?|limited|llp|inc\.?|corp\.?|corporation|"
    r"technologies|solutions|infotech|systems|software)\b",
    re.I,
)
SIGNATURE_RE = re.compile(
    r"\b(regards|sincerely|best\s+wishes|yours\s+(?:truly|faithfully|sincerely)|"
    r"thanks\s+and\s+regards|thank\s+you)\b",
    re.I,
)


def check_missing_details(text: str) -> Optional[str]:
    if COMPANY_RE.search(text) or SIGNATURE_RE.search(text):
        return None
    return (
        "Company or recruiter details missing: no company name, recruiter name or signature "
        "was found. Genuine offers clearly say who is writing and from which company."
    )


# --------------------------------------------------------------------------------------
# The rule table and the main function
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Rule:
    name: str
    points: int
    check: Callable[[str], Optional[str]]


RULES = [
    Rule("fee_request", 60, check_fee_request),
    Rule("sensitive_info", 30, check_sensitive_info),
    Rule("unrealistic_salary", 25, check_unrealistic_salary),
    Rule("suspicious_urls", 20, check_suspicious_urls),
    Rule("urgent_language", 15, check_urgent_language),
    Rule("suspicious_phrases", 15, check_suspicious_phrases),
    Rule("free_email", 15, check_free_email),
    Rule("messaging_apps", 10, check_messaging_apps),
    Rule("missing_details", 10, check_missing_details),
]


@dataclass
class AnalysisResult:
    risk_score: int
    risk_level: str
    warning_signs: list[str]
    recommendation: str


def analyze_email(text: str) -> AnalysisResult:
    """Run every rule on the text and combine the results into a risk assessment."""
    score = 0
    warnings: list[str] = []
    for rule in RULES:
        message = rule.check(text)
        if message:
            score += rule.points
            warnings.append(message)

    score = min(score, 100)
    level = level_for_score(score)
    return AnalysisResult(
        risk_score=score,
        risk_level=level,
        warning_signs=warnings,
        recommendation=RECOMMENDATIONS[level],
    )
