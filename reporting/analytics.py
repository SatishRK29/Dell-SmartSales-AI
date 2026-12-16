
import csv
import io

from database.db import get_connection


def get_monthly_sales():
    """Get completed sales revenue grouped by month."""

    conn = get_connection()

    try:
        cur = conn.cursor()

        cur.execute("""
            SELECT
                strftime('%Y-%m', created_at) AS month,
                COUNT(*) AS total_sales,
                SUM(amount) AS revenue
            FROM sales
            WHERE LOWER(status) = 'completed'
            GROUP BY strftime('%Y-%m', created_at)
            ORDER BY month
        """)

        return [dict(row) for row in cur.fetchall()]

    finally:
        conn.close()


def get_product_performance():
    """Get completed sales performance by product."""

    conn = get_connection()

    try:
        cur = conn.cursor()

        cur.execute("""
            SELECT
                p.name AS product_name,
                COUNT(s.id) AS total_sales,
                COALESCE(SUM(s.amount), 0) AS revenue
            FROM sales s
            JOIN products p ON p.id = s.product_id
            WHERE LOWER(s.status) = 'completed'
            GROUP BY p.id, p.name
            ORDER BY revenue DESC
        """)

        return [dict(row) for row in cur.fetchall()]

    finally:
        conn.close()


def get_lead_conversion_analysis():
    """Compare total leads with customers who completed a purchase."""

    conn = get_connection()

    try:
        cur = conn.cursor()

        cur.execute("""
            SELECT COUNT(*) AS total_leads
            FROM leads
        """)

        total_leads = cur.fetchone()["total_leads"]

        cur.execute("""
            SELECT COUNT(DISTINCT lead_id) AS converted_leads
            FROM sales
            WHERE LOWER(status) = 'completed'
        """)

        converted = cur.fetchone()["converted_leads"]

        rate = (
            (converted / total_leads) * 100
            if total_leads else 0
        )

        return {
            "total_leads": total_leads,
            "converted_leads": converted,
            "not_converted": max(0, total_leads - converted),
            "conversion_rate": round(rate, 2)
        }

    finally:
        conn.close()


def get_top_customers():
    """Get customers ranked by completed purchase value."""

    conn = get_connection()

    try:
        cur = conn.cursor()

        cur.execute("""
            SELECT
                l.name AS customer_name,
                COUNT(s.id) AS total_purchases,
                SUM(s.amount) AS total_spent
            FROM sales s
            JOIN leads l ON l.id = s.lead_id
            WHERE LOWER(s.status) = 'completed'
            GROUP BY l.id, l.name
            ORDER BY total_spent DESC
        """)

        return [dict(row) for row in cur.fetchall()]

    finally:
        conn.close()


def export_analytics_csv():
    """Export completed sales records as CSV."""

    conn = get_connection()

    try:
        cur = conn.cursor()

        cur.execute("""
            SELECT
                s.id AS sale_id,
                l.name AS customer,
                p.name AS product,
                s.amount,
                s.status,
                s.created_at
            FROM sales s
            LEFT JOIN leads l ON l.id = s.lead_id
            LEFT JOIN products p ON p.id = s.product_id
            WHERE LOWER(s.status) = 'completed'
            ORDER BY s.created_at DESC
        """)

        rows = cur.fetchall()

        output = io.StringIO()
        writer = csv.writer(output)

        writer.writerow([
            "Sale ID",
            "Customer",
            "Product",
            "Amount",
            "Status",
            "Date"
        ])

        for row in rows:
            writer.writerow(list(row))

        return output.getvalue()

    finally:
        conn.close()
