from flask import Flask, render_template, request, jsonify, redirect
import sqlite3
import json
import os
from datetime import datetime
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph
from flask import send_file
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Table,
    TableStyle,
    Paragraph,
    Spacer
)

app = Flask(__name__)
DB_PATH = "database/milk_orders.db"

def create_database():

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Orders Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS orders(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        milk REAL DEFAULT 0,
        curd REAL DEFAULT 0,
        paneer REAL DEFAULT 0
    )
    """)

    # Products Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS products(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_name TEXT UNIQUE,
        unit TEXT,
        is_active INTEGER DEFAULT 1
    )
    """)

    # Add is_active column for old databases
    try:
        cursor.execute("""
            ALTER TABLE products
            ADD COLUMN is_active INTEGER DEFAULT 1
        """)
    except sqlite3.OperationalError:
        pass

    # Order Items Table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS order_items(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER,
        product_id INTEGER,
        quantity REAL,
        FOREIGN KEY(order_id) REFERENCES orders(id),
        FOREIGN KEY(product_id) REFERENCES products(id)
    )
    """)

    # Default Products
    products = [
        ("Milk", "Litres"),
        ("Curd", "Kg"),
        ("Paneer", "Kg")
    ]

    cursor.executemany("""
        INSERT OR IGNORE INTO products(
            product_name,
            unit
        )
        VALUES (?, ?)
    """, products)

    conn.commit()
    conn.close()

def migrate_old_data():

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM order_items")

    if cursor.fetchone()[0] == 0:

        cursor.execute("SELECT id, milk, curd, paneer FROM orders")

        orders = cursor.fetchall()

        product_map = {
            "Milk": 1,
            "Curd": 2,
            "Paneer": 3
        }

        for order in orders:

            order_id = order[0]

            cursor.execute(
                "INSERT INTO order_items(order_id, product_id, quantity) VALUES (?, ?, ?)",
                (order_id, product_map["Milk"], order[1])
            )

            cursor.execute(
                "INSERT INTO order_items(order_id, product_id, quantity) VALUES (?, ?, ?)",
                (order_id, product_map["Curd"], order[2])
            )

            cursor.execute(
                "INSERT INTO order_items(order_id, product_id, quantity) VALUES (?, ?, ?)",
                (order_id, product_map["Paneer"], order[3])
            )

    conn.commit()
    conn.close()
create_database()
migrate_old_data()

@app.route("/")
def home():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT product_name
        FROM products
        WHERE is_active = 1
        ORDER BY id
        """)

    products = cursor.fetchall()
    conn.close()

    return render_template("index.html", products=products)

@app.route("/save", methods=["POST"])
def save():

    data = request.json

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Check if today's order exists
    cursor.execute(
        "SELECT id FROM orders WHERE date=?",
        (data["date"],)
    )

    existing = cursor.fetchone()

    if existing:

        order_id = existing[0]

    else:

        cursor.execute("""
            INSERT INTO orders(date, milk, curd, paneer)
            VALUES (?, ?, ?, ?)
        """, (
            data["date"],
            0,
            0,
            0
        ))

        order_id = cursor.lastrowid

    # Save all products dynamically
    for product_name, qty in data["items"].items():

        qty = float(qty or 0)

        if qty <= 0:
            continue

        # Get Product ID
        cursor.execute(
            "SELECT id FROM products WHERE product_name=?",
            (product_name,)
        )

        product = cursor.fetchone()

        if not product:
            continue

        product_id = product[0]

        # Check if product already exists in today's order
        cursor.execute("""
            SELECT id, quantity
            FROM order_items
            WHERE order_id=? AND product_id=?
        """, (
            order_id,
            product_id
        ))

        existing_item = cursor.fetchone()

        if existing_item:

            cursor.execute("""
                UPDATE order_items
                SET quantity = quantity + ?
                WHERE id = ?
            """, (
                qty,
                existing_item[0]
            ))

        else:

            cursor.execute("""
                INSERT INTO order_items(
                    order_id,
                    product_id,
                    quantity
                )
                VALUES (?, ?, ?)
            """, (
                order_id,
                product_id,
                qty
            ))

    # Update old orders table (for Dashboard compatibility)
    cursor.execute("""
        UPDATE orders
        SET
            milk = COALESCE(
                (SELECT quantity
                 FROM order_items
                 WHERE order_id=? AND product_id=1),
                 0
            ),
            curd = COALESCE(
                (SELECT quantity
                 FROM order_items
                 WHERE order_id=? AND product_id=2),
                 0
            ),
            paneer = COALESCE(
                (SELECT quantity
                 FROM order_items
                 WHERE order_id=? AND product_id=3),
                 0
            )
        WHERE id=?
    """, (
        order_id,
        order_id,
        order_id,
        order_id
    ))

    conn.commit()
    conn.close()

    return jsonify({
        "success": True,
        "message": "Order Saved Successfully."
    })

@app.route("/dashboard")
def dashboard():

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Total Active Products
    cursor.execute("""
        SELECT COUNT(*)
        FROM products
        WHERE is_active=1
    """)
    total_products = cursor.fetchone()[0]

    # Total Orders
    cursor.execute("""
        SELECT COUNT(*)
        FROM orders
    """)
    total_orders = cursor.fetchone()[0]

    # Today's Orders
    today = datetime.now().strftime("%Y-%m-%d")

    cursor.execute("""
        SELECT COUNT(*)
        FROM orders
        WHERE date=?
    """,(today,))

    today_orders = cursor.fetchone()[0]

    # Product Wise Summary
    cursor.execute("""
        SELECT
            p.product_name,
            p.unit,
            IFNULL(SUM(oi.quantity),0) AS total_qty
        FROM products p
        LEFT JOIN order_items oi
            ON p.id = oi.product_id
        WHERE p.is_active=1
        GROUP BY p.id
        ORDER BY p.product_name
    """)

    product_summary = cursor.fetchall()

    # Recent Orders
    cursor.execute("""

        SELECT
            o.id,
            o.date,
            GROUP_CONCAT(
                p.product_name || ' : ' ||
                oi.quantity || ' ' ||
                p.unit,
                '|'
            ) AS products

        FROM orders o

        LEFT JOIN order_items oi
            ON o.id=oi.order_id

        LEFT JOIN products p
            ON oi.product_id=p.id

        GROUP BY o.id

        ORDER BY o.date DESC

        LIMIT 10

    """)

    rows = cursor.fetchall()

    recent_orders=[]

    for row in rows:

        products=[]

        if row["products"]:
            products=row["products"].split("|")

        recent_orders.append({

            "id":row["id"],

            "date":row["date"],

            "products":products

        })

    conn.close()

    return render_template(

        "dashboard.html",

        total_products=total_products,

        total_orders=total_orders,

        today_orders=today_orders,

        product_summary=product_summary,

        recent_orders=recent_orders

    )

@app.route("/history")
def history():

    search_date = request.args.get("date")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    query = """
    SELECT
        o.id,
        o.date,
        GROUP_CONCAT(
            p.product_name || ': ' || oi.quantity || ' ' || p.unit,
            '|'
        ) AS items
    FROM orders o
    JOIN order_items oi ON o.id = oi.order_id
    JOIN products p ON p.id = oi.product_id
    """

    if search_date:
        query += " WHERE o.date=?"
        query += " GROUP BY o.id ORDER BY o.date DESC"
        cursor.execute(query, (search_date,))
    else:
        query += " GROUP BY o.id ORDER BY o.date DESC"
        cursor.execute(query)

    rows = cursor.fetchall()

    conn.close()

    orders = []

    for row in rows:

        products = []

        if row["items"]:

            products = row["items"].split("|")

        orders.append({
            "id": row["id"],
            "date": row["date"],
            "products": products
        })

    return render_template(
        "history.html",
        orders=orders
    )
    
@app.route("/delete/<int:id>", methods=["POST"])
def delete(id):

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute(
        "DELETE FROM order_items WHERE order_id=?",
        (id,)
    )

    cursor.execute(
        "DELETE FROM orders WHERE id=?",
        (id,)
    )

    conn.commit()
    conn.close()

    return jsonify({
        "message": "Order Deleted Successfully"
    })

@app.route("/edit/<int:id>", methods=["GET", "POST"])
def edit(id):

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    if request.method == "POST":

        milk = request.form["milk"]
        curd = request.form["curd"]
        paneer = request.form["paneer"]

        cursor.execute("""
        UPDATE orders
        SET milk=?, curd=?, paneer=?
        WHERE id=?
        """, (milk, curd, paneer, id))

        conn.commit()
        conn.close()

        return redirect("/history")

    cursor.execute("SELECT * FROM orders WHERE id=?", (id,))
    row = cursor.fetchone()

    conn.close()

    order = {
        "id": row[0],
        "date": row[1],
        "milk": row[2],
        "curd": row[3],
        "paneer": row[4]
    }

    return render_template("edit.html", order=order)

@app.route("/pdf")
def generate_pdf():

    search_date = request.args.get("date")

    if not search_date:
        return "Please select a date."

    pdf_file = create_pdf(search_date)

    if pdf_file is None:
        return "No order found."

    return send_file(
        pdf_file,
        as_attachment=False
    )
def create_pdf(search_date):

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            p.product_name,
            SUM(oi.quantity),
            p.unit
        FROM orders o
        JOIN order_items oi ON o.id = oi.order_id
        JOIN products p ON p.id = oi.product_id
        WHERE o.date = ?
        GROUP BY p.product_name, p.unit
        ORDER BY p.product_name
    """, (search_date,))

    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return None

    os.makedirs("pdfs", exist_ok=True)

    pdf_file = f"pdfs/Order_{search_date}.pdf"

    c = canvas.Canvas(pdf_file, pagesize=A4)

    width, height = A4

    y = height - 50

    # -------- Title --------
# ---------- Shop Header ----------

    c.setFont("Helvetica-Bold", 18)
    c.drawCentredString(width/2, y, "SADHANA MILK PARLOUR")

    y -= 22

    c.setFont("Helvetica", 10)
    c.drawCentredString(width/2, y, "Vidyanagar, Kothagudem")

    y -= 15

    c.drawCentredString(width/2, y, "Mobile : 9949500060")

    y -= 18

    # Dotted Line
    c.setDash(2,2)
    c.line(40, y, width-40, y)
    c.setDash()

    y -= 25

    # Date
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(width-45, y, f"Date : {search_date}")

    y -= 18

    # Dotted Line
    c.setDash(2,2)
    c.line(40, y, width-40, y)
    c.setDash()

    y -= 20

    # ---------- Table Header ----------

    c.setFont("Helvetica-Bold", 11)

    c.drawString(50, y, "S.No")
    c.drawString(120, y, "Product")
    c.drawRightString(width-50, y, "Quantity")

    y -= 12

    c.setDash(2,2)
    c.line(40, y, width-40, y)
    c.setDash()

    y -= 18

    # ---------- Product List ----------

    c.setFont("Helvetica", 10)

    sno = 1
    total_products = 0

    for product, qty, unit in rows:

        if qty is None or qty <= 0:
            continue

        c.drawString(50, y, str(sno))
        c.drawString(120, y, product)

        if float(qty).is_integer():
            qty = int(qty)

        c.drawRightString(width-50, y, f"{qty} {unit}")

        sno += 1
        total_products += 1

        y -= 18

        if y < 90:

            c.showPage()

            y = height - 50

            c.setFont("Helvetica-Bold", 11)

            c.drawString(50, y, "S.No")
            c.drawString(120, y, "Product")
            c.drawRightString(width-50, y, "Quantity")

            y -= 12

            c.setDash(2,2)
            c.line(40, y, width-40, y)
            c.setDash()

            y -= 18

            c.setFont("Helvetica", 10)

    # Bottom Dotted Line
    c.setDash(2,2)
    c.line(40, y+8, width-40, y+8)
    c.setDash()

    y -= 25

    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(width/2, y, f"Total Products : {total_products}")

    y -= 28

    # Dotted Line
    c.setDash(2,2)
    c.line(40, y, width-40, y)
    c.setDash()

    y -= 18

    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Prepared By :")

    c.setFont("Helvetica", 10)
    c.drawString(135, y, "Sadhana Milk Parlour")

    y -= 35

    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(width/2, y, "THANK YOU")

    y -= 20

    # Final Dotted Line
    c.setDash(2,2)
    c.line(40, y, width-40, y)
    c.setDash()

    c.save()

    return pdf_file
    
@app.route("/download")
def download_pdf():

    search_date = request.args.get("date")

    if not search_date:
        return "Please select a date."

    pdf_file = create_pdf(search_date)

    if pdf_file is None:
        return "No order found."

    return send_file(
        pdf_file,
        as_attachment=True,
        download_name=f"Order_{search_date}.pdf"
    )

@app.route("/preview")
def preview_pdf():

    search_date = request.args.get("date")

    if not search_date:
        return "Please select a date."

    pdf_file = create_pdf(search_date)

    if pdf_file is None:
        return "No order found."

    return send_file(
        pdf_file,
        as_attachment=False
    )

@app.route("/products")
def products():

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id,
               product_name,
               unit
        FROM products
        WHERE is_active = 1
        ORDER BY id
    """)

    products = cursor.fetchall()

    conn.close()

    return render_template(
        "products.html",
        products=products
    )

@app.route("/add_product", methods=["POST"])
def add_product():

    name = request.form["product_name"].strip()
    unit = request.form["unit"].strip()

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:

        # Check if product already exists
        cursor.execute("""
            SELECT id, is_active
            FROM products
            WHERE LOWER(product_name)=LOWER(?)
        """, (name,))

        product = cursor.fetchone()

        if product:

            # If product is active
            if product[1] == 1:
                conn.close()
                return "Product already exists."

            # If product is deleted (inactive), restore it
            cursor.execute("""
                UPDATE products
                SET
                    unit=?,
                    is_active=1
                WHERE id=?
            """, (unit, product[0]))

            conn.commit()
            conn.close()

            return redirect("/products")

        # New Product
        cursor.execute("""
            INSERT INTO products(product_name, unit)
            VALUES(?,?)
        """, (name, unit))

        conn.commit()

    finally:

        conn.close()

    return redirect("/products")
    
@app.route("/edit_product/<int:id>")
def edit_product(id):

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM products WHERE id=?",
        (id,)
    )

    product = cursor.fetchone()

    conn.close()

    return render_template(
        "edit_products.html",
        product=product
    )

@app.route("/update_product/<int:id>", methods=["POST"])
def update_product(id):

    name = request.form["product_name"].strip()
    unit = request.form["unit"].strip()

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Check if another product already has the same name
    print("ID:", id)
    print("Name:", name)
    print("Unit:", unit)

    cursor.execute("""
        SELECT id
        FROM products
        WHERE LOWER(product_name)=LOWER(?)
          AND id != ?
    """, (name, id))

    if cursor.fetchone():
        conn.close()
        return "Product name already exists."

        cursor.execute("""
            SELECT id
            FROM products
            WHERE product_name = ?
            AND id != ?
            """, (name, id))

        duplicate = cursor.fetchone()

        print("Duplicate:", duplicate)

    cursor.execute("""
        UPDATE products
        SET product_name=?,
            unit=?
        WHERE id=?
    """, (name, unit, id))

    conn.commit()
    conn.close()

    return redirect("/products")

@app.route("/delete_product/<int:id>", methods=["POST"])
def delete_product(id):

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE products
        SET is_active = 0
        WHERE id = ?
    """, (id,))

    conn.commit()
    conn.close()

    return redirect("/products")

@app.route("/get_products")
def get_products():

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("""
        SELECT id,
               product_name,
               unit
        FROM products
        WHERE is_active = 1
        ORDER BY id
    """)

    products = []

    for row in cursor.fetchall():
        products.append({
            "id": row["id"],
            "product_name": row["product_name"],
            "unit": row["unit"]
        })

    conn.close()

    return jsonify(products)

create_database()
migrate_old_data()

if __name__ == "__main__":
    app.run(debug=True)