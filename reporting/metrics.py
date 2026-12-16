"""Reporting queries for the Dell SmartSales AI dashboard."""
from datetime import date
from database.db import get_connection


def get_reporting_data():
    conn = get_connection()
    try:
        cur = conn.cursor()

        cur.execute("SELECT COUNT(*) AS total FROM leads")
        total_leads = cur.fetchone()["total"] or 0

        cur.execute("SELECT COUNT(*) AS total FROM interactions")
        total_interactions = cur.fetchone()["total"] or 0

        cur.execute("SELECT COUNT(*) AS total FROM sales WHERE LOWER(status) IN ('completed', 'won', 'converted')")
        converted_sales = cur.fetchone()["total"] or 0

        cur.execute("SELECT COALESCE(SUM(amount), 0) AS revenue FROM sales WHERE LOWER(status) IN ('completed', 'won', 'converted')")
        revenue = float(cur.fetchone()["revenue"] or 0)

        cur.execute("SELECT COUNT(*) AS total FROM followups WHERE LOWER(status) = 'scheduled'")
        scheduled_followups = cur.fetchone()["total"] or 0

        cur.execute("SELECT COUNT(*) AS total FROM followups WHERE LOWER(status) = 'completed'")
        completed_followups = cur.fetchone()["total"] or 0

        cur.execute("SELECT COUNT(*) AS total FROM followups WHERE LOWER(status) = 'cancelled'")
        cancelled_followups = cur.fetchone()["total"] or 0

        cur.execute("""
            SELECT COALESCE(p.name, 'Unknown product') AS product,
                   COUNT(s.id) AS units,
                   COALESCE(SUM(s.amount), 0) AS revenue
            FROM sales s
            LEFT JOIN products p ON p.id = s.product_id
            WHERE LOWER(s.status) IN ('completed', 'won', 'converted')
            GROUP BY p.name
            ORDER BY units DESC, revenue DESC
        """)
        product_sales = [dict(row) for row in cur.fetchall()]

        cur.execute("""
            SELECT COALESCE(intent, 'Unclassified') AS intent, COUNT(*) AS interactions
            FROM interactions
            GROUP BY intent
            ORDER BY interactions DESC
        """)
        intent_breakdown = [dict(row) for row in cur.fetchall()]

        cur.execute("""
            SELECT l.id AS lead_id, l.name AS customer,
                   COUNT(i.id) AS interaction_count,
                   MAX(i.created_at) AS last_interaction,
                   COALESCE(GROUP_CONCAT(DISTINCT i.intent), '') AS intents
            FROM leads l
            LEFT JOIN interactions i ON i.lead_id = l.id
            GROUP BY l.id, l.name
            ORDER BY interaction_count DESC, l.name
        """)
        lead_activity = [dict(row) for row in cur.fetchall()]

        cur.execute("""
            SELECT COUNT(*) AS event_count,
                   COALESCE(AVG(latency_ms), 0) AS avg_latency_ms,
                   COALESCE(SUM(cost_usd), 0) AS total_cost_usd
            FROM events
        """)
        event_row = dict(cur.fetchone())

        conversion_rate = (converted_sales / total_leads * 100) if total_leads else 0

        return {
            "report_date": date.today().isoformat(),
            "total_leads": total_leads,
            "total_interactions": total_interactions,
            "converted_sales": converted_sales,
            "revenue": revenue,
            "conversion_rate": conversion_rate,
            "scheduled_followups": scheduled_followups,
            "completed_followups": completed_followups,
            "cancelled_followups": cancelled_followups,
            "product_sales": product_sales,
            "intent_breakdown": intent_breakdown,
            "lead_activity": lead_activity,
            "event_count": event_row.get("event_count", 0),
            "avg_latency_ms": float(event_row.get("avg_latency_ms", 0) or 0),
            "total_cost_usd": float(event_row.get("total_cost_usd", 0) or 0),
        }
    finally:
        conn.close()


def build_management_report(data):
    lines = [
        "DELL SMARTSALES AI — MANAGEMENT REPORT",
        f"Report date: {data['report_date']}",
        "",
        "BUSINESS OVERVIEW",
        f"Total leads: {data['total_leads']}",
        f"Customer interactions: {data['total_interactions']}",
        f"Converted sales: {data['converted_sales']}",
        f"Conversion rate: {data['conversion_rate']:.1f}%",
        f"Recorded revenue: INR {data['revenue']:,.2f}",
        "",
        "FOLLOW-UP ACTIVITY",
        f"Scheduled: {data['scheduled_followups']}",
        f"Completed: {data['completed_followups']}",
        f"Cancelled: {data['cancelled_followups']}",
        "",
        "AI PERFORMANCE / COST (where event data has been logged)",
        f"Logged events: {data['event_count']}",
        f"Average latency: {data['avg_latency_ms']:.1f} ms",
        f"Recorded model cost: USD {data['total_cost_usd']:.6f}",
        "",
        "PRODUCT SALES",
    ]
    if data["product_sales"]:
        for item in data["product_sales"]:
            lines.append(
                f"- {item['product']}: {item['units']} converted sale(s), "
                f"INR {float(item['revenue'] or 0):,.2f} revenue"
            )
    else:
        lines.append("No converted sales recorded yet.")

    lines.extend(["", "CUSTOMER INTENT / INTERACTION TYPES"])
    if data["intent_breakdown"]:
        for item in data["intent_breakdown"]:
            lines.append(f"- {item['intent']}: {item['interactions']}")
    else:
        lines.append("No interaction records available yet.")

    lines.extend([
        "",
        "MANAGEMENT NOTES",
        "- Review leads with no recent interaction and decide whether a follow-up is appropriate.",
        "- Review objection and intent patterns before changing sales messaging.",
        "- Revenue and conversion figures include only sales marked completed, won or converted.",
        "- AI latency and cost depend on events being logged by the application.",
    ])
    return "\n".join(lines)
