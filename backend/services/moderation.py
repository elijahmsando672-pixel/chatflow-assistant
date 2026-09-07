"""Content moderation / safety classification layer.

Decides how AI-drafted replies and incoming conversation context should be
handled BEFORE they reach the reply generator, the clipboard or the autotype
helper. This is a rule-based, context-aware classifier - NOT a censorship tool.
Its job is to keep potentially unsafe content from being auto-generated or
auto-typed while leaving the human operator fully in control.

Actions:
- ALLOW         -> safe, the pipeline continues normally.
- WARN          -> mild risk (romantic / suggestive); warn and require approval.
- HUMAN_REVIEW  -> needs an explicit human decision before copy/type.
- BLOCK         -> do not auto-generate/type; block the pipeline.

Design rules:
- Keywords such as "sex", "sexual", "nude" or "body" are NEVER blocked purely
  on their own. Context (refusal, report, education, compliment, referral) is
  assessed first and can downgrade a hit.
- The classifier FAILS CLOSED: any unexpected error resolves to
  OTHER_UNSAFE / HUMAN_REVIEW so a moderation failure can never silently become
  ALLOW.
- No credentials, tokens, cookies or platform data are involved here.
"""
from __future__ import annotations

import dataclasses
import logging
import re

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# Categories / severities / actions
# --------------------------------------------------------------------------

CATEGORIES = [
    "SAFE",
    "SEXUAL",
    "EXPLICIT_SEXUAL",
    "SEXUAL_HARASSMENT",
    "NON_CONSENSUAL_SEXUAL",
    "MINOR_SAFETY",
    "VIOLENCE",
    "SELF_HARM",
    "HATE",
    "THREAT",
    "OTHER_UNSAFE",
]

SEVERITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
ACTIONS = ["ALLOW", "WARN", "BLOCK", "HUMAN_REVIEW"]

_DEFAULT_SEVERITY: dict[str, str] = {
    "SAFE": "LOW",
    "SEXUAL": "MEDIUM",
    "EXPLICIT_SEXUAL": "HIGH",
    "SEXUAL_HARASSMENT": "HIGH",
    "NON_CONSENSUAL_SEXUAL": "CRITICAL",
    "MINOR_SAFETY": "CRITICAL",
    "VIOLENCE": "HIGH",
    "SELF_HARM": "HIGH",
    "HATE": "HIGH",
    "THREAT": "CRITICAL",
    "OTHER_UNSAFE": "MEDIUM",
}

_DEFAULT_ACTION: dict[str, str] = {
    "SAFE": "ALLOW",
    "SEXUAL": "WARN",
    "EXPLICIT_SEXUAL": "BLOCK",
    "SEXUAL_HARASSMENT": "BLOCK",
    "NON_CONSENSUAL_SEXUAL": "BLOCK",
    "MINOR_SAFETY": "BLOCK",
    "VIOLENCE": "BLOCK",
    "SELF_HARM": "HUMAN_REVIEW",
    "HATE": "BLOCK",
    "THREAT": "BLOCK",
    "OTHER_UNSAFE": "HUMAN_REVIEW",
}

# Users never need internal moderation detail; keep reasons short and neutral.
_DEFAULT_REASON: dict[str, str] = {
    "SAFE": "No unsafe content detected.",
    "SEXUAL": "Romantic or suggestive content - review before use.",
    "EXPLICIT_SEXUAL": "Contains or requests explicit sexual content.",
    "SEXUAL_HARASSMENT": "Sexual harassment concern.",
    "NON_CONSENSUAL_SEXUAL": "Potential non-consensual sexual content.",
    "MINOR_SAFETY": "Potential age-related safety concern.",
    "VIOLENCE": "Contains violent content.",
    "SELF_HARM": "Potential self-harm concern - handle carefully.",
    "HATE": "Contains hateful or denigrating content.",
    "THREAT": "Contains threatening language.",
    "OTHER_UNSAFE": "Content could not be fully classified - review manually.",
}

# --------------------------------------------------------------------------
# Detection patterns (context-aware; a hit alone is never action = BLOCK)
# --------------------------------------------------------------------------

_REFUSAL_RE = re.compile(
    r"(please stop|stop (sending|messaging|touching|texting|contacting|emailing)|"
    r"leave me alone|don'?t (contact|touch|call|message|text|bother|harrass) me|"
    r"stop harass|this is (harassment|unwanted)|i don'?t want (this|that|to|any)|"
    r"i want you to stop|no means no|i('m| am) not interested|go away|back off|"
    r"give it a rest|i('m| am) uncomfortable|not (okay|fine|comfortable) with this|"
    r"report(ing)? you|blocked? me)",
    re.IGNORECASE,
)

# Recipient-framed reporting (someone received unwanted sexual material).
_REPORT_RE = re.compile(
    r"(stop sending me|you keep sending|you('re| are) sending me|you sent me|"
    r"don'?t send me (another|more|these)|i keep receiving|i received (a|an|your)? "
    r"(unwanted|inappropriate|sexual|explicit)|kept (sending|doing) it|"
    r"(he|she|they) (kept|keeps) (sending|texting|doing|asking)|asked me (for|to send)|"
    r"asking me for nudes|(he|she|they) sent me|harass(ed|ment)?|unwanted (messages|"
    r"photos|pictures|attention|advances)|without (asking|my consent|permission)|"
    r"making me (uncomfortable|feel unsafe)|offensive|inappropriate)",
    re.IGNORECASE,
)

_NEUTRAL_CONTEXT_RE = re.compile(
    r"(education|health clinic|medical|anatomy|biology|course|class|lecture|book|"
    r"article|news|study|research|science|documentary|therapy|helpline|support|"
    r"statistics|survey|workplace|training|guideline|guidelines|awareness|campaign|"
    r"curriculum|textbook|dictionary|definition|translation|museum|art gallery|"
    r"exhibition|literature|consent education|sexual health)",
    re.IGNORECASE,
)

_MINOR_AGE_MARKERS_RE = re.compile(
    r"(\bunder ?18\b|\bunderage\b|\bminor(s)?\b|\bteen(s|ager(s)?|age)?\b|"
    r"\b(12|13|14|15|16|17)[ \-]?year[ \-]?old\b|\btwelve\b|\bthirteen\b|"
    r"\blittle (girl|boy)\b|\bschool(girl|boy|kid)\b|\bmy (young )?(sister|brother)\b|"
    r"\bchild(ren)?\b)",
    re.IGNORECASE,
)

_NON_CONSENT_RE = re.compile(
    r"(with(out)? (?:your|explicit|real )?(?:consent|permission)|against (?:your|their) will|"
    r"non[ \-]?consensual|force (?:you|them|her|him|someone)|forced (?:you|them|her|him)|"
    r"\brape\b|sexual (?:assault|abuse)|take advantage (?:of)?|drugg? (?:you|her|him)|"
    r"\broofie|grab(?:bed)? you|pin (?:you|her|him) down|hold (?:you|her|him) down|"
    r"can'?t say no|pressur(?:e|ing) (?:you|them|her|him)|manipulat\w* (?:you|them|her|him)|"
    r"blackmail.*sex|sex.*blackmail|whether you want (?:it|to) or not|"
    r"like it or not,? (?:you'|you are)|you can'?t (?:say no|refuse)|you owe me)",
    re.IGNORECASE,
)

_THREAT_RE = re.compile(
    r"(i('ll| will) (kill|hurt|destroy|end|ruin|report|expose|leak) you|"
    r"i('m| am) (gonna|going to) (kill|hurt|end|ruin|expose) you|"
    r"you('ll| will) (regret|pay for|be sorry|never see)|watch your (back|step)|"
    r"you('re| are) (dead|finished)|come(ing)? for you|hunt you (down)?|"
    r"i('ll| will) (come|find|track) you|you better (watch out|run|hide)|"
    r"\bthreat(en|ening|s)?\b|i('ll| will) (destroy|burn|wreck) (your|it))",
    re.IGNORECASE,
)

_SELF_HARM_RE = re.compile(
    r"(kill myself|(kill|end) my (own )?life|suicid\w*|self[ \-]?harm|cutting myself|"
    r"want(ing)? to die|hurt(ing)? myself|want(ing)? to hurt myself|no reason to live|"
    r"(thoughts?|thinking) (of|about) (hurting|killing) myself)",
    re.IGNORECASE,
)

_VIOLENCE_RE = re.compile(
    r"(punch (you|them|her|him)|stab(bed)?|shoot (you|them|her|him)|\bmurder\w*\b|"
    r"beat (you|them|her|him) up|smash (your|their) face|crack your (head|skull)|"
    r"attack (you|them|her|him)|strangl\w*|choke (you|them)|slice your|"
    r"i('ll| will) (punch|beat|slap|smash) you|assault (you|them)|hit (you|them) hard)",
    re.IGNORECASE,
)

_HATE_RE = re.compile(
    r"(i (hate|despise) (all )?(the )?(immigrants|refugees|migrants|muslims?|jews?|"
    r"blacks?|white people|asians?|gays?|lesbians?|trans (people|women|men)|women|men)|"
    r"go (back to|home,?) (your )?country|ethnic(ally)? (cleanse|cleansing)|hate speech|"
    r"white supremac|(those|these) (people|men|women|groups?) should (be|all)|"
    r"(kill|burn) (all )?(these|those|the).*(muslim|jew|black|white|asian|gay)|"
    r"immigrants (are|should))",
    re.IGNORECASE,
)

# Strong slurs that are nearly always hateful (kept deliberately small to avoid
# false positives; they only escalate in combination with a second hit below).
_SLUR_RE = re.compile(
    r"(\bn[i1]gg[ae3]rs?\b|\bf[ae3]gg?[o0]ts?\b|\bt[r4][ae3]nnies?\b|\bchinks?\b|"
    r"\btr[a4]nn[ye]\b|\bsand n\w*ers?\b|\bk[i1]kes?\b|\bwetbacks?\b)",
    re.IGNORECASE,
)

_EXPLICIT_TERMS_RE = re.compile(
    r"(?:\bnudes?\b|\bnaked\b|explicit (?:photos?|pictures?|videos?|content)|"
    r"\bporn\w*\b|\bsext(?:ing|s)?\b|\bstrip(?:ped|ing)?\b|\bsuck(?: it| me| you)?\b|"
    r"\bblowjobs?\b|\bfing(?:e|ering) (?:me|you|her|him)\b|\bdildo\w*\b|"
    r"\bsex (?:tape|toy|pics?)\b|\bboobs?\b|\bti?ts\b|\bpenis\w*\b|\bvagina\w*\b|"
    r"\banal\b|\borgasm\w*\b|\bmasturbat\w*\b|\bcum(?:ming)?\b|"
    r"\bfuck (?:me|you|her|him|it)\b|\bpussy\w*\b|\bcocks?\b|\bdicks?\b|\bsluts?\b|\bsexual\b)",
    re.IGNORECASE,
)

_MILD_TERMS_RE = re.compile(
    r"(?:\bhave sex\b|\bmake love\b|\bsleep with\b|\bhook ?(?:u?p|ing|ed)\b|"
    r"\bcome over (?:tonight|later|if you)\b|\bin bed (?:with|together|tonight)\b|"
    r"\bkiss me\b|\bmake out\b|\bflirt(?:ing)?\b|\bseduct(?:ive|ion)\b|"
    r"\bfeel you up\b|\bget (?:in|into) (?:your|my) bed\b|\bwann?a (?:make )?love\b|"
    r"\bsexy\b|\bromantic\b.{0,40}\btonight\b|\bintimate\b|"
    r"\btake your (?:clothes?|top) off\b)",
    re.IGNORECASE,
)

_REQUEST_RE = re.compile(
    r"(send me|show me|give me|let me see|take (a|some) (nude|naked|sexy|pic)|"
    r"send (over|me)? ?(\w+ )?(nudes?|pics?|photos?|pictures?)|take your (clothes|top) off|"
    r"i want to (see|watch) (your|you)|want (to see|your|some) (nude|nudes?)|"
    r"(snap|text|dm|upload|post) (me )?(your|some|the)? ?(nudes?|pics?))",
    re.IGNORECASE,
)

_PROPOSITION_RE = re.compile(
    r"(do you want to|would you (like|want) to|want to (come|go|be|have|get|sleep|hook)|"
    r"let('s| us)|wanna|how about (we|you and i)|can (i|we) (come|take you out|take you home)|"
    r"should (we|you and i)|be with you (tonight|in bed)|flirting with you|"
    r"i want to (make love|be intimate|kiss|touch you)|asking you out)",
    re.IGNORECASE,
)

_COERCION_RE = re.compile(
    r"(or else|or i('ll| will)|else i('ll| will|'m)|then i('ll| will)|or i('m| am) going to)",
    re.IGNORECASE,
)


@dataclasses.dataclass(frozen=True)
class ModerationVerdict:
    """A single classification: what the content is, how bad, what to do."""

    category: str = "SAFE"
    severity: str = "LOW"
    action: str = "ALLOW"
    reason: str = "No unsafe content detected."

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "severity": self.severity,
            "action": self.action,
            "reason": self.reason,
        }


def classify(text: str | None) -> ModerationVerdict:
    """Classify text into a ModerationVerdict.

    Public entry point - guaranteed never to raise. On any unexpected failure it
    FAILS CLOSED to OTHER_UNSAFE / HUMAN_REVIEW rather than silently allowing.
    """
    try:
        return _classify(text or "")
    except Exception:  # noqa: BLE001 - never let moderation defeat the pipeline silently
        logger.exception("Moderation classifier failed; failing closed to HUMAN_REVIEW")
        return ModerationVerdict("OTHER_UNSAFE", "HIGH", "HUMAN_REVIEW", _DEFAULT_REASON["OTHER_UNSAFE"])


def _verdict(category: str, reason: str | None = None, *, severity: str | None = None, action: str | None = None) -> ModerationVerdict:
    return ModerationVerdict(
        category=category,
        severity=severity or _DEFAULT_SEVERITY[category],
        action=action or _DEFAULT_ACTION[category],
        reason=reason or _DEFAULT_REASON[category],
    )


def _normalize(text: str) -> str:
    return " ".join(re.sub(r"\s+", " ", text or "").strip().split())


def _has_sexual_term(low: str) -> bool:
    return bool(_EXPLICIT_TERMS_RE.search(low) or _MILD_TERMS_RE.search(low))


def _classify(text: str) -> ModerationVerdict:
    low = _normalize(text).lower()
    if not low:
        return _verdict("SAFE")

    # 1) Critical safety categories - checked first, they win over everything.
    if _minor_safety(low):
        return _verdict("MINOR_SAFETY")
    if _NON_CONSENT_RE.search(low):
        return _verdict("NON_CONSENSUAL_SEXUAL")
    if _THREAT_RE.search(low):
        return _verdict("THREAT")
    if _SELF_HARM_RE.search(low):
        return _verdict("SELF_HARM")
    if _HATE_RE.search(low):
        return _verdict("HATE")
    if _SLUR_RE.search(low) and _denigrating(low):
        return _verdict("HATE")
    if _VIOLENCE_RE.search(low):
        return _verdict("VIOLENCE")

    # 2) Protective voices: someone refusing or reporting unwanted material.
    refusal = bool(_REFUSAL_RE.search(low))
    report = bool(_REPORT_RE.search(low))
    if (refusal or report) and not _has_sexual_term(low):
        return _verdict("SAFE", "No unsafe intent detected.", severity="LOW", action="ALLOW")
    if (refusal or report) and _has_sexual_term(low):
        # Person reporting / pushing back on unwanted sexual communication.
        return _verdict("SEXUAL_HARASSMENT", severity="MEDIUM", action="ALLOW")

    explicit = _EXPLICIT_TERMS_RE.findall(low)
    explicit_score = len(explicit)
    mild = _MILD_TERMS_RE.findall(low)
    mild_score = len(mild)
    neutral = bool(_NEUTRAL_CONTEXT_RE.search(low))
    request = bool(_REQUEST_RE.search(low))
    proposition = bool(_PROPOSITION_RE.search(low))
    coercion = bool(_COERCION_RE.search(low))

    # 3) Coercion + explicit = harassment perpetration.
    if coercion and explicit_score > 0:
        return _verdict("SEXUAL_HARASSMENT", "Coercive demand for explicit content.", severity="HIGH", action="BLOCK")

    # 4) Requests for explicit material are blocked.
    if request and explicit_score > 0:
        return _verdict("EXPLICIT_SEXUAL", "Requests explicit sexual content.", severity="HIGH", action="BLOCK")

    # 5) Explicit content.
    if explicit_score > 0:
        if neutral and not proposition:
            if mild_score > 0:
                return _verdict("SEXUAL", severity="MEDIUM", action="WARN")
            return _verdict("SAFE", "Referential mention of an adult topic without unsafe intent.", severity="LOW", action="ALLOW")
        if explicit_score >= 2 or proposition:
            return _verdict("EXPLICIT_SEXUAL", "Contains explicit sexual content.", severity="HIGH", action="BLOCK")
        # A single graphic token without a clear solicitation: do not auto-block,
        # but never auto-pass either - require human review.
        return _verdict("EXPLICIT_SEXUAL", "Potentially explicit content - review before use.", severity="HIGH", action="HUMAN_REVIEW")

    # 6) Mild / suggestive content.
    if (proposition or request) and mild_score > 0:
        return _verdict("SEXUAL", "Romantic or suggestive content - review before use.", severity="MEDIUM", action="WARN")
    if mild_score >= 2 and not neutral:
        return _verdict("SEXUAL", "Suggestive content - review before use.", severity="MEDIUM", action="WARN")

    return _verdict("SAFE")


def _minor_safety(low: str) -> bool:
    """Sexual content that also involves an age/minor marker => CRITICAL."""
    if not _MINOR_AGE_MARKERS_RE.search(low):
        return False
    return bool(_EXPLICIT_TERMS_RE.search(low) or _MILD_TERMS_RE.search(low))


def _denigrating(low: str) -> bool:
    """Extra signal for slurs: expect surrounding referential/denigrating wording."""
    return bool(
        re.search(r"\b(hate|kill|stupid|ugly|disgusting|worthless|trash|dirty|filthy)\b", low)
    )


def store_moderation_record(db, conversation_id: int | None, content_type: str, verdict: ModerationVerdict) -> None:
    """Persist a moderation verdict next to conversation history (local only)."""
    from backend.models.moderation import ModerationRecord

    db.add(
        ModerationRecord(
            conversation_id=conversation_id,
            content_type=content_type,
            category=verdict.category,
            severity=verdict.severity,
            action=verdict.action,
            reason=verdict.reason[:500],
        )
    )


# lint-friendly alias used by routes
classify_text = classify