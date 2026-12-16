
import pandas as pd

from database.db import (
    initialize_database,
    get_connection
)

initialize_database()

df = pd.read_csv("data/products.csv")

conn = get_connection()

for _, product in df.iterrows():
    conn.execute("""
        INSERT INTO products
        (name, category, processor, ram_gb,
         storage_gb, gpu, display, price, description)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        product["name"],
        product["category"],
        product["processor"],
        int(product["ram_gb"]),
        int(product["storage_gb"]),
        product["gpu"],
        product["display"],
        float(product["price"]),
        product["description"]
    ))

conn.commit()
conn.close()

print("Database initialized successfully!")
print(f"{len(df)} demo products imported.")
