import re
from typing import Dict, List, Tuple
from urllib.parse import urlparse


SCAM_RED_FLAGS = [
    "registration fee",
    "security deposit",
    "pay to apply",
    "training fee",
    "refundable deposit",
    "whatsapp only",
    "telegram only",
    "earn 50000 per week",
    "part time typing job",
    "data entry without interview",
    "guaranteed placement with fee",
    "send money",
    "bank details required before interview",
]

TRUSTED_ENTERPRISE_COMPANIES = {
    "tcs", "tata consultancy services", "infosys", "wipro", "hcl", "hcltech",
    "cognizant", "accenture", "capgemini", "tech mahindra", "zoho", "freshworks",
    "amazon", "google", "microsoft", "ibm", "oracle", "sap", "deloitte",
    "pwc", "ey", "kpmg", "ltimindtree", "mphasis", "hexaware", "mindtree",
    "virtusa", "ust", "paypal", "walmart", "jpmorgan", "goldman sachs",
    "cisco", "qualcomm", "nvidia", "adobe", "atlassian", "swiggy", "zomato",
    "razorpay", "phonepe", "flipkart", "myntra", "chargebee", "kissflow"
}

FREE_EMAIL_DOMAINS = ("gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "rediffmail.com")

TRUSTED_ATS_DOMAINS = (
    "greenhouse.io", "lever.co", "myworkdayjobs.com", "icims.com",
    "smartrecruiters.com", "ashbyhq.com", "jobvite.com", "bamboohr.com",
    "naukri.com", "linkedin.com", "adzuna.in", "remotive.com", "arbeitnow.com"
)


def evaluate_company_trust(
    company: str,
    title: str,
    description: str,
    apply_url: str,
) -> Tuple[int, str, List[str]]:
    """
    Evaluates company legitimacy and scam risk.
    Returns (trust_score: 0-100, trust_status: VERIFIED | CAUTION | BLOCKED, reasons: List[str]).
    """
    score = 65
    reasons: List[str] = []
    text = f"{title} {description}".lower()
    comp_clean = (company or "").strip().lower()

    # 1. Hard scam red-flag check
    for flag in SCAM_RED_FLAGS:
        if flag in text:
            score -= 45
            reasons.append(f"Scam indicator detected: '{flag}'")

    # 2. Known trusted company allowlist
    if any(known in comp_clean for known in TRUSTED_ENTERPRISE_COMPANIES):
        score += 30
        reasons.append("Recognized established employer")

    # 3. Missing / vague company name check
    if not comp_clean or comp_clean in ("confidential", "hiring company", "undisclosed", "n/a"):
        score -= 25
        reasons.append("Company name is undisclosed or generic")

    # 4. URL & ATS domain verification
    parsed = urlparse(apply_url or "")
    domain = parsed.netloc.lower()
    if parsed.scheme == "https":
        score += 5
    else:
        score -= 15
        reasons.append("Application link is not HTTPS")

    if any(ats in domain for ats in TRUSTED_ATS_DOMAINS):
        score += 10
        reasons.append(f"Hosted on recognized job board/ATS ({domain})")

    # 5. Personal email in description check
    emails = re.findall(r"[\w\.-]+@[\w\.-]+\.\w+", text)
    if emails:
        if all(any(e.endswith(free) for free in FREE_EMAIL_DOMAINS) for e in emails):
            score -= 15
            reasons.append("Uses personal/free email address instead of corporate domain")
        else:
            score += 5
            reasons.append("Corporate email domain present")

    # 6. Job description completeness
    if len(description or "") < 120:
        score -= 10
        reasons.append("Very short job description (low transparency)")
    else:
        score += 5
        reasons.append("Detailed role description provided")

    score = max(0, min(100, score))
    if score >= 75:
        status = "VERIFIED"
    elif score >= 45:
        status = "CAUTION"
    else:
        status = "BLOCKED"

    return score, status, reasons
