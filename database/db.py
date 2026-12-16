
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "sales.db"


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_database():
    conn = get_connection()

    conn.executescript("""
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT,
        processor TEXT,
        ram_gb INTEGER,
        storage_gb INTEGER,
        gpu TEXT,
        display TEXT,
        price REAL NOT NULL,
        description TEXT,
        active INTEGER DEFAULT 1
    );

    CREATE TABLE IF NOT EXISTS leads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT,
        phone TEXT,
        budget REAL,
        use_case TEXT,
        preferred_category TEXT,
        status TEXT DEFAULT 'new',
        consent INTEGER DEFAULT 0,
        preferred_channel TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS interactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id INTEGER NOT NULL,
        customer_message TEXT,
        agent_response TEXT,
        intent TEXT,
        sentiment TEXT,
        disposition TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (lead_id) REFERENCES leads(id)
    );

    CREATE TABLE IF NOT EXISTS followups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id INTEGER NOT NULL,
        scheduled_at TEXT NOT NULL,
        channel TEXT,
        message TEXT,
        status TEXT DEFAULT 'scheduled',
        FOREIGN KEY (lead_id) REFERENCES leads(id)
    );

    CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id INTEGER NOT NULL,
        product_id INTEGER,
        amount REAL NOT NULL,
        status TEXT DEFAULT 'pending',
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (lead_id) REFERENCES leads(id),
        FOREIGN KEY (product_id) REFERENCES products(id)
    );

    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id INTEGER,
        event_type TEXT NOT NULL,
        details TEXT,
        latency_ms REAL,
        cost_usd REAL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (lead_id) REFERENCES leads(id)
    );

    CREATE INDEX IF NOT EXISTS idx_leads_status
    ON leads(status);

    CREATE INDEX IF NOT EXISTS idx_interactions_lead
    ON interactions(lead_id);

    CREATE INDEX IF NOT EXISTS idx_followups_status
    ON followups(status);
    """)

    conn.commit()
    conn.close()


def add_lead(name, email=None, phone=None, budget=None,
             use_case=None, preferred_category=None,
             consent=False, preferred_channel=None):

    conn = get_connection()

    cursor = conn.execute("""
        INSERT INTO leads
        (name, email, phone, budget, use_case,
         preferred_category, consent, preferred_channel)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        name, email, phone, budget, use_case,
        preferred_category, int(consent), preferred_channel
    ))

    lead_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return lead_id


def log_interaction(lead_id, customer_message,
                    agent_response, intent=None,
                    sentiment=None, disposition=None):

    conn = get_connection()

    conn.execute("""
        INSERT INTO interactions
        (lead_id, customer_message, agent_response,
         intent, sentiment, disposition)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        lead_id, customer_message, agent_response,
        intent, sentiment, disposition
    ))

    conn.commit()
    conn.close()


def log_event(event_type, details=None, lead_id=None,
              latency_ms=None, cost_usd=None):

    conn = get_connection()

    conn.execute("""
        INSERT INTO events
        (lead_id, event_type, details, latency_ms, cost_usd)
        VALUES (?, ?, ?, ?, ?)
    """, (lead_id, event_type, details, latency_ms, cost_usd))

    conn.commit()
    conn.close()


def get_leads():
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM leads ORDER BY id DESC"
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_products():
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM products WHERE active = 1"
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


def get_conversation_history(lead_id):
    conn = get_connection()
    rows = conn.execute("""
        SELECT * FROM interactions
        WHERE lead_id = ?
        ORDER BY id
    """, (lead_id,)).fetchall()
    conn.close()
    return [dict(row) for row in rows]




def update_lead_preferences(
    lead_id,
    budget=None,
    use_case=None,
    preferred_category=None
):
    """Update customer preferences without overwriting missing values."""

    conn = get_connection()

    updates = []
    values = []

    if budget is not None:
        updates.append("budget = ?")
        values.append(float(budget))

    if use_case is not None:
        updates.append("use_case = ?")
        values.append(use_case)

    if preferred_category is not None:
        updates.append("preferred_category = ?")
        values.append(preferred_category)

    if not updates:
        conn.close()
        return False

    updates.append("updated_at = CURRENT_TIMESTAMP")

    values.append(lead_id)

    query = f"""
        UPDATE leads
        SET {", ".join(updates)}
        WHERE id = ?
    """

    cursor = conn.execute(query, values)

    conn.commit()

    updated = cursor.rowcount > 0

    conn.close()

    return updated
