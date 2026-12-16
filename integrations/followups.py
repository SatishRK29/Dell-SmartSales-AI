
"""
Dell SmartSales AI - Automated Customer Follow-ups
"""

from datetime import datetime, timedelta
from database.db import get_connection


# --------------------------------------------------
# 1. GENERATE FOLLOW-UP MESSAGE
# --------------------------------------------------

def generate_followup_message(customer_name, product_name=None):

    if product_name:
        return (
            f"Hello {customer_name}, thank you for your interest "
            f"in the Dell {product_name}. Do you have any questions "
            "about its specifications or features? "
            "We would be happy to help."
        )

    return (
        f"Hello {customer_name}, thank you for considering Dell. "
        "Are you still looking for a laptop? "
        "We would be happy to help you find the right option."
    )


# --------------------------------------------------
# 2. SCHEDULE FOLLOW-UP
# --------------------------------------------------

def schedule_followup(
    lead_id,
    scheduled_at,
    channel="email",
    message=None
):
    """
    Schedule a follow-up only when customer consent exists.

    scheduled_at must be a datetime or ISO-format string.
    """

    if isinstance(scheduled_at, datetime):
        scheduled_at = scheduled_at.isoformat()

    try:
        scheduled_time = datetime.fromisoformat(scheduled_at)
    except (TypeError, ValueError):
        return {
            "success": False,
            "message": "Invalid follow-up date and time."
        }

    if scheduled_time <= datetime.now():
        return {
            "success": False,
            "message": "Follow-up must be scheduled in the future."
        }

    conn = get_connection()

    try:
        lead = conn.execute(
            "SELECT id, name, consent FROM leads WHERE id = ?",
            (lead_id,)
        ).fetchone()

        if not lead:
            return {
                "success": False,
                "message": "Customer not found."
            }

        if not bool(lead["consent"]):
            return {
                "success": False,
                "message": "Customer has not provided follow-up consent."
            }

        if not message:
            message = generate_followup_message(lead["name"])

        cursor = conn.execute(
            """
            INSERT INTO followups
            (lead_id, scheduled_at, channel, message, status)
            VALUES (?, ?, ?, ?, 'scheduled')
            """,
            (lead_id, scheduled_at, channel, message)
        )

        conn.commit()

        return {
            "success": True,
            "followup_id": cursor.lastrowid,
            "message": "Follow-up scheduled successfully."
        }

    finally:
        conn.close()


# --------------------------------------------------
# 3. GET FOLLOW-UPS
# --------------------------------------------------

def get_followups(lead_id=None, status=None):

    conn = get_connection()

    try:
        query = """
            SELECT
                f.*,
                l.name AS customer_name,
                l.email,
                l.phone,
                l.consent
            FROM followups f
            JOIN leads l ON f.lead_id = l.id
            WHERE 1=1
        """

        values = []

        if lead_id is not None:
            query += " AND f.lead_id = ?"
            values.append(lead_id)

        if status is not None:
            query += " AND f.status = ?"
            values.append(status)

        query += " ORDER BY f.scheduled_at ASC"

        rows = conn.execute(query, values).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# --------------------------------------------------
# 4. COMPLETE FOLLOW-UP
# --------------------------------------------------

def complete_followup(followup_id):

    conn = get_connection()

    try:
        cursor = conn.execute(
            """
            UPDATE followups
            SET status = 'completed'
            WHERE id = ? AND status = 'scheduled'
            """,
            (followup_id,)
        )

        conn.commit()

        return cursor.rowcount > 0

    finally:
        conn.close()


# --------------------------------------------------
# 5. CANCEL FOLLOW-UP
# --------------------------------------------------

def cancel_followup(followup_id):

    conn = get_connection()

    try:
        cursor = conn.execute(
            """
            UPDATE followups
            SET status = 'cancelled'
            WHERE id = ? AND status = 'scheduled'
            """,
            (followup_id,)
        )

        conn.commit()

        return cursor.rowcount > 0

    finally:
        conn.close()


# --------------------------------------------------
# 6. FOLLOW-UP SUMMARY
# --------------------------------------------------

def get_followup_summary():

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT status, COUNT(*) AS total
            FROM followups
            GROUP BY status
            """
        ).fetchall()

        summary = {
            "scheduled": 0,
            "completed": 0,
            "cancelled": 0
        }

        for row in rows:
            summary[row["status"]] = row["total"]

        summary["total"] = sum(summary.values())

        return summary

    finally:
        conn.close()


# --------------------------------------------------
# 7. GET DUE FOLLOW-UPS
# --------------------------------------------------

def get_due_followups():

    now = datetime.now().isoformat()

    conn = get_connection()

    try:
        rows = conn.execute(
            """
            SELECT
                f.*,
                l.name AS customer_name,
                l.email,
                l.phone,
                l.consent
            FROM followups f
            JOIN leads l ON f.lead_id = l.id
            WHERE f.status = 'scheduled'
            AND f.scheduled_at <= ?
            ORDER BY f.scheduled_at ASC
            """,
            (now,)
        ).fetchall()

        # Only return customers who still have consent.

        return [
            dict(row)
            for row in rows
            if bool(row["consent"])
        ]

    finally:
        conn.close()
