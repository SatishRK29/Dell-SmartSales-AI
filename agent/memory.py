
"""
Dell SmartSales AI - Customer Memory System

Stores customer conversations, preferences,
and retrieves previous interactions.
"""

from database.db import (
    get_connection,
    log_interaction,
    get_conversation_history
)


# --------------------------------------------------
# SAVE CUSTOMER CONVERSATION
# --------------------------------------------------

def save_customer_interaction(
    lead_id,
    customer_message,
    agent_response,
    intent=None,
    sentiment=None,
    disposition=None
):
    """Save a customer conversation."""

    try:
        log_interaction(
            lead_id=lead_id,
            customer_message=customer_message,
            agent_response=agent_response,
            intent=intent,
            sentiment=sentiment,
            disposition=disposition
        )
        return True

    except Exception as error:
        print(f"Memory save error: {error}")
        return False


# --------------------------------------------------
# GET CUSTOMER CONVERSATION HISTORY
# --------------------------------------------------

def get_customer_memory(lead_id):
    """Retrieve all previous conversations."""

    try:
        return get_conversation_history(lead_id) or []

    except Exception as error:
        print(f"Memory retrieval error: {error}")
        return []


# --------------------------------------------------
# GET CUSTOMER PROFILE
# --------------------------------------------------

def get_customer_profile(lead_id):
    """Retrieve customer details and preferences."""

    conn = get_connection()

    try:
        lead = conn.execute(
            "SELECT * FROM leads WHERE id = ?",
            (lead_id,)
        ).fetchone()

        return dict(lead) if lead else None

    except Exception as error:
        print(f"Profile retrieval error: {error}")
        return None

    finally:
        conn.close()


# --------------------------------------------------
# UPDATE CUSTOMER PREFERENCES
# --------------------------------------------------

def update_customer_preferences(
    lead_id,
    budget=None,
    use_case=None,
    preferred_category=None
):
    """Update customer laptop preferences."""

    updates = []
    values = []

    if budget is not None:
        updates.append("budget = ?")
        values.append(budget)

    if use_case is not None:
        updates.append("use_case = ?")
        values.append(use_case)

    if preferred_category is not None:
        updates.append("preferred_category = ?")
        values.append(preferred_category)

    if not updates:
        return False

    updates.append("updated_at = CURRENT_TIMESTAMP")
    values.append(lead_id)

    conn = get_connection()

    try:
        cursor = conn.execute(
            f"""
            UPDATE leads
            SET {", ".join(updates)}
            WHERE id = ?
            """,
            values
        )

        conn.commit()

        return cursor.rowcount > 0

    except Exception as error:
        print(f"Preference update error: {error}")
        conn.rollback()
        return False

    finally:
        conn.close()


# --------------------------------------------------
# BUILD COMPLETE CUSTOMER CONTEXT
# --------------------------------------------------

def build_customer_context(lead_id):
    """Build complete customer context for the AI agent."""

    profile = get_customer_profile(lead_id)

    if not profile:
        return None

    history = get_customer_memory(lead_id)

    context = {
        "customer": profile.get("name") or "Unknown",
        "email": profile.get("email"),
        "phone": profile.get("phone"),
        "budget": profile.get("budget"),
        "use_case": profile.get("use_case"),
        "preferred_category": profile.get(
            "preferred_category"
        ),
        "consent": bool(profile.get("consent", 0)),
        "preferred_channel": profile.get("preferred_channel"),
        "previous_conversations": history,
        "conversation_count": len(history)
    }

    return context


# --------------------------------------------------
# GET CUSTOMER SUMMARY
# --------------------------------------------------

def get_customer_summary(lead_id):
    """Generate readable customer memory report."""

    context = build_customer_context(lead_id)

    if not context:
        return "Customer not found."

    budget = context["budget"]

    budget_text = (
        f"Rs. {budget:,.0f}"
        if budget is not None
        else "Not provided"
    )

    report = [
        "CUSTOMER MEMORY REPORT",
        "=" * 40,
        f"Customer: {context['customer']}",
        f"Email: {context['email'] or 'Not provided'}",
        f"Phone: {context['phone'] or 'Not provided'}",
        f"Budget: {budget_text}",
        f"Usage: {context['use_case'] or 'Not provided'}",
        f"Preferred Category: {context['preferred_category'] or 'Not provided'}",
        f"Previous Conversations: {context['conversation_count']}",
        "",
        "CONVERSATION HISTORY",
        "=" * 40
    ]

    if not context["previous_conversations"]:
        report.append("No previous conversations found.")

    for index, interaction in enumerate(
        context["previous_conversations"],
        start=1
    ):
        report.extend([
            "",
            f"Conversation {index}",
            f"Customer: {interaction.get('customer_message') or ''}",
            f"AI: {interaction.get('agent_response') or ''}",
            f"Intent: {interaction.get('intent') or 'Unknown'}",
            f"Sentiment: {interaction.get('sentiment') or 'Unknown'}"
        ])

    return "\n".join(report)


# --------------------------------------------------
# GET CUSTOMER MEMORY AS A SIMPLE DICTIONARY
# --------------------------------------------------

def get_customer_memory_summary(lead_id):
    """Return customer memory in structured format."""

    context = build_customer_context(lead_id)

    if not context:
        return {}

    return {
        "customer": context["customer"],
        "budget": context["budget"],
        "use_case": context["use_case"],
        "preferred_category": context["preferred_category"],
        "conversation_count": context["conversation_count"]
    }
