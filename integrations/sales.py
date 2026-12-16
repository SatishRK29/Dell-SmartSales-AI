
from database.db import get_connection


def record_sale(lead_id, product_id, amount, status="completed"):
    """Record a customer purchase."""

    try:
        lead_id = int(lead_id)
        product_id = int(product_id)
        amount = float(amount)
    except (TypeError, ValueError):
        return {
            "success": False,
            "message": "Invalid customer, product or amount."
        }

    if amount <= 0:
        return {
            "success": False,
            "message": "Sale amount must be greater than zero."
        }

    status = str(status).strip().lower()

    if status not in ["completed", "pending", "cancelled"]:
        return {
            "success": False,
            "message": "Invalid sale status."
        }

    conn = get_connection()

    try:
        cur = conn.cursor()

        cur.execute(
            "SELECT id FROM leads WHERE id = ?",
            (lead_id,)
        )

        if not cur.fetchone():
            return {
                "success": False,
                "message": "Customer not found."
            }

        cur.execute(
            "SELECT id FROM products WHERE id = ? AND active = 1",
            (product_id,)
        )

        if not cur.fetchone():
            return {
                "success": False,
                "message": "Product not found or inactive."
            }

        cur.execute(
            """
            INSERT INTO sales
            (lead_id, product_id, amount, status)
            VALUES (?, ?, ?, ?)
            """,
            (lead_id, product_id, amount, status)
        )

        sale_id = cur.lastrowid
        conn.commit()

        return {
            "success": True,
            "sale_id": sale_id,
            "message": "Sale recorded successfully."
        }

    except Exception as e:
        conn.rollback()

        return {
            "success": False,
            "message": str(e)
        }

    finally:
        conn.close()


def get_sales_records():
    """Retrieve all sales records."""

    conn = get_connection()

    try:
        cur = conn.cursor()

        cur.execute("""
            SELECT
                s.id,
                s.lead_id,
                l.name AS customer_name,
                s.product_id,
                p.name AS product_name,
                s.amount,
                s.status,
                s.created_at
            FROM sales s
            LEFT JOIN leads l ON l.id = s.lead_id
            LEFT JOIN products p ON p.id = s.product_id
            ORDER BY s.created_at DESC, s.id DESC
        """)

        return [dict(row) for row in cur.fetchall()]

    finally:
        conn.close()
