"""Unit tests for the rule engine. No database or HTTP needed: just plain functions."""

from app.services.analyzer import (
    LEVEL_FRAUD,
    LEVEL_LOW,
    LEVEL_SUSPICIOUS,
    analyze_email,
    check_fee_request,
    check_free_email,
    check_sensitive_info,
    check_suspicious_urls,
    check_unrealistic_salary,
    check_urgent_language,
)

SCAM_EXAMPLE = (
    "Congratulations! You have been selected for a work-from-home job with a salary of "
    "₹50,000 per month. Pay ₹2,000 as a registration fee to confirm your position immediately."
)

GENUINE_EXAMPLE = (
    "Dear Priya, Thank you for attending the interview at Acme Technologies Pvt Ltd. "
    "We are pleased to share that the HR team will send your offer letter from "
    "hr@acmetech.com next week. Regards, Rahul Sharma, Talent Acquisition, Acme Technologies"
)


def test_example_from_the_brief_is_potentially_fraudulent():
    result = analyze_email(SCAM_EXAMPLE)
    assert result.risk_level == LEVEL_FRAUD
    assert result.risk_score >= 60
    text = " ".join(result.warning_signs).lower()
    assert "registration fee" in text
    assert "unrealistic salary" in text
    assert "urgent" in text
    assert "not make any payment" in result.recommendation.lower()


def test_genuine_looking_email_is_low_risk():
    result = analyze_email(GENUINE_EXAMPLE)
    assert result.risk_level == LEVEL_LOW
    assert result.warning_signs == []
    assert result.risk_score == 0


def test_score_never_exceeds_100():
    nasty = SCAM_EXAMPLE + " Send your Aadhaar and OTP. Click http://bit.ly/abc. Mail hr@gmail.com on WhatsApp."
    assert analyze_email(nasty).risk_score == 100


def test_fee_request_detected():
    assert check_fee_request("Please pay a security deposit of Rs 5000 to join.")
    assert check_fee_request("A refundable training fee is required.")


def test_negated_fee_is_not_flagged():
    assert check_fee_request("We never charge any registration fee from candidates.") is None
    assert check_fee_request("There is no interview fee.") is None


def test_salary_rule_needs_unrealistic_context():
    # High salary but a normal experienced role: not flagged
    assert check_unrealistic_salary("Senior engineer, salary of ₹90,000 per month, 8 years experience.") is None
    # Same salary for easy work-from-home: flagged
    assert check_unrealistic_salary("Earn ₹90,000 per month doing simple data entry work from home.")
    # Daily figures are converted to monthly
    assert check_unrealistic_salary("Part time typing job, earn ₹3,000 per day from home.")


def test_urgent_language_detected():
    assert check_urgent_language("Reply immediately, this is your last chance!")
    assert check_urgent_language("Thanks for your time, see you at the interview.") is None


def test_sensitive_info_requires_a_request():
    assert check_sensitive_info("Please send your Aadhaar number and bank account details.")
    assert check_sensitive_info("Share the OTP you receive on your phone.")
    # Mentioning the word without asking for it is not flagged
    assert check_sensitive_info("Never share your OTP with anyone.") is None


def test_suspicious_urls():
    assert check_suspicious_urls("Apply at http://bit.ly/job123")
    assert check_suspicious_urls("Register here: https://careers-apply-now-india.xyz/form")
    assert check_suspicious_urls("Open http://192.168.4.5/login")
    assert check_suspicious_urls("See https://www.acmetech.com/careers") is None


def test_free_email_only_flagged_in_recruitment_context():
    assert check_free_email("HR recruiter here, mail your CV to acme.hr@gmail.com")
    assert check_free_email("Mail your CV to hr@acmetech.com for the job") is None
    assert check_free_email("Lunch tomorrow? Mail me at friend@gmail.com") is None


def test_medium_score_is_suspicious():
    # urgent (15) + free email (15) + missing details (10) = 40
    text = "Hiring now for a job opening, reply urgently to recruiter at jobs.team@gmail.com"
    result = analyze_email(text)
    assert result.risk_level == LEVEL_SUSPICIOUS
