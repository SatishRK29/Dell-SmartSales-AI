
def qualify_lead(lead):
    """
    Evaluate a customer lead using a transparent scoring system.

    Scoring:
    Budget information       : 25 points
    Intended usage           : 25 points
    Contact information      : 20 points
    Preferred category       : 15 points
    Purchase intent          : 15 points

    Total                    : 100 points
    """

    score = 0
    reasons = []
    missing_information = []

    # 1. Customer budget
    budget = lead.get("budget")

    try:
        budget = float(budget) if budget is not None else None
    except (ValueError, TypeError):
        budget = None

    if budget is not None and budget > 0:
        score += 25
        reasons.append("Customer budget identified")
    else:
        missing_information.append("Customer budget")

    # 2. Intended laptop usage
    use_case = lead.get("use_case")

    if use_case and str(use_case).strip():
        score += 25
        reasons.append("Customer requirements identified")
    else:
        missing_information.append("Intended laptop usage")

    # 3. Contact information
    email = lead.get("email")
    phone = lead.get("phone")

    has_contact = bool(
        (email and str(email).strip())
        or (phone and str(phone).strip())
    )

    if has_contact:
        score += 20
        reasons.append("Contact information available")
    else:
        missing_information.append("Email or phone number")

    # 4. Preferred laptop category
    category = lead.get("preferred_category")

    if category and str(category).strip():
        score += 15
        reasons.append("Product preference identified")
    else:
        missing_information.append("Preferred laptop category")

    # 5. Purchase intent
    purchase_intent = lead.get("purchase_intent", False)

    if purchase_intent:
        score += 15
        reasons.append("Positive purchase intent identified")
    else:
        missing_information.append("Purchase intention")

    # 6. Qualification classification
    if score >= 60:
        status = "qualified"

    elif score >= 40:
        status = "needs_information"

    else:
        status = "not_qualified"

    # 7. Customer consent
    consent = bool(lead.get("consent", False))

    contact_allowed = consent and has_contact

    # 8. Return complete qualification result
    return {
        "lead_id": lead.get("id"),
        "customer_name": lead.get("name", "Customer"),
        "qualification_score": score,
        "qualification_status": status,
        "reasons": reasons,
        "missing_information": missing_information,
        "consent": consent,
        "contact_allowed": contact_allowed,
        "recommended_action": get_recommended_action(
            status,
            contact_allowed,
            missing_information
        )
    }


def get_recommended_action(
    status,
    contact_allowed,
    missing_information
):
    """Determine the next appropriate sales action."""

    if status == "qualified":

        if contact_allowed:
            return (
                "Proceed with personalised product recommendations "
                "and sales assistance."
            )

        return (
            "Lead is qualified. Obtain communication consent "
            "before initiating contact."
        )

    if status == "needs_information":
        return (
            "Ask contextual questions to collect: "
            + ", ".join(missing_information)
        )

    return (
        "Gather more customer requirements before "
        "continuing the sales process."
    )


def get_qualification_summary(result):
    """Generate a readable qualification report."""

    summary = [
        "CUSTOMER QUALIFICATION REPORT",
        "-" * 35,
        f"Customer: {result['customer_name']}",
        f"Lead ID: {result['lead_id']}",
        f"Score: {result['qualification_score']}/100",
        f"Status: {result['qualification_status'].upper()}",
        "",
        "Positive signals:"
    ]

    if result["reasons"]:
        for reason in result["reasons"]:
            summary.append(f"- {reason}")
    else:
        summary.append("- No positive signals identified")

    summary.append("")
    summary.append("Missing information:")

    if result["missing_information"]:
        for item in result["missing_information"]:
            summary.append(f"- {item}")
    else:
        summary.append("- None")

    summary.extend([
        "",
        f"Customer consent: {result['consent']}",
        f"Contact permitted: {result['contact_allowed']}",
        "",
        "Recommended action:",
        result["recommended_action"]
    ])

    return "\n".join(summary)
