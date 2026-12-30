from typing import Any, Dict, List, Tuple


def score_job_against_profile(
    title: str,
    description: str,
    location: str,
    profile: Dict[str, Any],
) -> Tuple[int, List[str], bool]:
    """
    Scores how well a job matches the candidate's resume profile.
    Returns (match_score: 0-100, matched_skills: List[str], excluded: bool).
    """
    text = f"{title} {description}".lower()
    title_lower = (title or "").lower()
    loc_lower = (location or "").lower()

    # Check exclusion keywords (e.g., Senior, 7+ years, unpaid)
    exclude_keywords = profile.get("preferences", {}).get("exclude_keywords", [])
    for kw in exclude_keywords:
        if kw.lower() in title_lower or (kw.lower() in text and "fee" in kw.lower()):
            return 0, [], True

    # Skill matching
    skills = profile.get("skills", [])
    matched_skills = [s for s in skills if s.lower() in text]
    # Deduplicate case-insensitively
    seen = set()
    unique_matched = []
    for s in matched_skills:
        if s.lower() not in seen:
            seen.add(s.lower())
            unique_matched.append(s)

    skill_score = min(60, len(unique_matched) * 12)

    # Role title matching
    target_roles = profile.get("target_roles", [])
    role_score = 0
    for role in target_roles:
        role_tokens = [tok for tok in role.lower().split() if len(tok) > 2]
        if any(tok in title_lower for tok in role_tokens):
            role_score = 25
            break
    if "java" in title_lower:
        role_score = 30

    # Location preference matching
    pref_locations = profile.get("preferred_locations", [])
    loc_score = 10 if any(pl.lower() in loc_lower for pl in pref_locations) else 0

    total = min(100, skill_score + role_score + loc_score)
    return total, unique_matched, False
