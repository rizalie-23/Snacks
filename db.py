from datetime import date
import hashlib
import os
import secrets
import mysql.connector
from mysql.connector import Error


class TrackerError(Exception):
    """User-friendly validation or database error."""


def _get_db_name():
    return os.getenv("MYSQL_DATABASE", "snack_inventory_db").strip() or "snack_inventory_db"


def get_connection(use_db=True):
    try:
        kwargs = {
            "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
            "port": int(os.getenv("MYSQL_PORT", "3306")),
            "user": os.getenv("MYSQL_USER", "root"),
            "password": os.getenv("MYSQL_PASSWORD", ""),
            "connection_timeout": 5,
        }
        if use_db:
            kwargs["database"] = _get_db_name()
        conn = mysql.connector.connect(**kwargs)
        if conn.is_connected():
            return conn
    except Error as err:
        raise TrackerError(f"MySQL connection failed: {err}") from err
    raise TrackerError("Could not connect to MySQL.")


def _parse_iso_date(value, label, allow_empty=False):
    clean = (value or "").strip()
    if not clean:
        if allow_empty:
            return None
        raise TrackerError(f"{label} is required (YYYY-MM-DD).")
    if len(clean) != 10:
        raise TrackerError(f"{label} must use YYYY-MM-DD format (e.g., 2026-12-15).")
    try:
        return date.fromisoformat(clean)
    except ValueError as err:
        raise TrackerError(f"{label} is not a valid calendar date (YYYY-MM-DD).") from err


def _parse_positive_int(value, label, allow_zero=False):
    try:
        num = int(str(value).strip())
    except (TypeError, ValueError) as err:
        raise TrackerError(f"{label} must be a whole number.") from err
    min_val = 0 if allow_zero else 1
    if num < min_val:
        raise TrackerError(f"{label} must be at least {min_val}.")
    return num


def _parse_price(value, label):
    raw = str(value or "").strip().replace("$", "").replace(",", "")
    try:
        amount = round(float(raw), 2)
    except ValueError as err:
        raise TrackerError(f"{label} must be a valid amount (e.g., 2.50).") from err
    if amount < 0:
        raise TrackerError(f"{label} cannot be negative.")
    return amount


def _hash_password(password, salt_hex=None):
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"{salt.hex()}${digest.hex()}"


def _verify_password(password, stored_hash):
    if not stored_hash or "$" not in stored_hash:
        return False
    salt_hex, expected_hex = stored_hash.split("$", 1)
    computed = _hash_password(password, salt_hex).split("$", 1)[1]
    return secrets.compare_digest(computed, expected_hex)


def init_db():
    safe_db = _get_db_name().replace("`", "``")
    root_conn = get_connection(use_db=False)
    root_cur = root_conn.cursor(buffered=True)
    try:
        root_cur.execute(
            f"CREATE DATABASE IF NOT EXISTS `{safe_db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        root_conn.commit()
    except Error as err:
        raise TrackerError(f"Could not create database: {err.msg}") from err
    finally:
        root_cur.close()
        root_conn.close()

    conn = get_connection(use_db=True)
    cur = conn.cursor(buffered=True)
    try:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INT AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(80) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS suppliers (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                supplier_code VARCHAR(40) NOT NULL,
                company_name VARCHAR(130) NOT NULL,
                category_focus VARCHAR(80) DEFAULT 'General Wholesale',
                contact_person VARCHAR(100) DEFAULT '',
                phone VARCHAR(60) DEFAULT '',
                email VARCHAR(120) DEFAULT '',
                UNIQUE KEY uq_user_supplier_code (user_id, supplier_code),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                supplier_id INT NULL,
                sku_code VARCHAR(40) NOT NULL,
                name VARCHAR(150) NOT NULL,
                category VARCHAR(70) NOT NULL DEFAULT 'Cold Beverages',
                unit_size VARCHAR(50) NOT NULL DEFAULT '330ml Can',
                cost_price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
                sell_price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
                stock_qty INT NOT NULL DEFAULT 0,
                reorder_level INT NOT NULL DEFAULT 5,
                expiry_date DATE NULL,
                UNIQUE KEY uq_user_product_sku (user_id, sku_code),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE SET NULL
            )
        """)
        cur.execute("""
            CREATE TABLE IF NOT EXISTS stock_movements (
                id INT AUTO_INCREMENT PRIMARY KEY,
                user_id INT NOT NULL,
                product_id INT NOT NULL,
                supplier_id INT NULL,
                movement_type ENUM('SALE', 'RESTOCK', 'SPOILAGE') NOT NULL DEFAULT 'SALE',
                qty INT NOT NULL DEFAULT 1,
                unit_price DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
                total_amount DECIMAL(10, 2) NOT NULL DEFAULT 0.00,
                movement_date DATE NOT NULL,
                reference_note VARCHAR(255) DEFAULT '',
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE RESTRICT,
                FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE SET NULL
            )
        """)
        conn.commit()
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Database initialization failed: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def seed_sample_data():
    conn = get_connection()
    cur = conn.cursor(buffered=True)
    try:
        cur.execute("SELECT COUNT(*) FROM users")
        if cur.fetchone()[0] > 0:
            return

        cur.execute(
            "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
            ("pantry", _hash_password("Snack123!")),
        )
        uid = cur.lastrowid

        cur.executemany(
            """
            INSERT INTO suppliers (user_id, supplier_code, company_name, category_focus, contact_person, phone, email)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (uid, "SUP-01", "Metro Beverage Distributors", "Cold & Hot Drinks", "Marco Reyes", "0917-410-2201", "orders@metrobev.example"),
                (uid, "SUP-02", "Golden Crunch Snacks Co.", "Chips & Savory", "Bianca Cruz", "0917-410-2202", "sales@goldencrunch.example"),
                (uid, "SUP-03", "SweetBake & Dairy Supply", "Cookies, Pastries & Chilled", "Rafael Tan", "0917-410-2203", "supply@sweetbake.example"),
            ],
        )
        cur.execute("SELECT id FROM suppliers WHERE user_id = %s ORDER BY id", (uid,))
        s_ids = [r[0] for r in cur.fetchall()]

        cur.execute(
            """
            INSERT INTO products (user_id, supplier_id, sku_code, name, category, unit_size, cost_price, sell_price, stock_qty, reorder_level, expiry_date)
            VALUES
                (%s, %s, 'BEV-101', 'Sparkling Yuzu Citrus Soda', 'Cold Beverages', '330ml Can', 0.85, 1.75, 28, 10, CURDATE() + INTERVAL 120 DAY),
                (%s, %s, 'BEV-102', 'Cold Brew Caramel Latte', 'Hot Drinks & Coffee', '250ml Bottle', 1.40, 2.95, 4, 8, CURDATE() + INTERVAL 9 DAY),
                (%s, %s, 'SNK-201', 'Sea Salt Kettle Potato Chips', 'Chips & Savory', '140g Bag', 1.10, 2.25, 18, 6, CURDATE() + INTERVAL 75 DAY),
                (%s, %s, 'SNK-202', 'Dark Chocolate Oat Cookies', 'Cookies & Sweets', '180g Pack', 1.30, 2.60, 0, 6, CURDATE() + INTERVAL 45 DAY),
                (%s, %s, 'DRY-301', 'Strawberry Greek Yogurt Cup', 'Dairy & Chilled', '150g Cup', 1.05, 2.15, 7, 5, CURDATE() + INTERVAL 5 DAY),
                (%s, %s, 'NRG-401', 'Roasted Almond Trail Mix', 'Energy & Health', '100g Pouch', 1.25, 2.50, 22, 8, CURDATE() + INTERVAL 150 DAY)
            """,
            (
                uid, s_ids[0],
                uid, s_ids[0],
                uid, s_ids[1],
                uid, s_ids[2],
                uid, s_ids[2],
                uid, s_ids[1],
            ),
        )
        cur.execute("SELECT id FROM products WHERE user_id = %s ORDER BY id", (uid,))
        p_ids = [r[0] for r in cur.fetchall()]

        if len(p_ids) >= 3:
            cur.execute(
                """
                INSERT INTO stock_movements (user_id, product_id, supplier_id, movement_type, qty, unit_price, total_amount, movement_date, reference_note)
                VALUES
                    (%s, %s, %s, 'RESTOCK', 30, 0.85, 25.50, CURDATE() - INTERVAL 4 DAY, 'Weekly beverage restock INV-884'),
                    (%s, %s, NULL, 'SALE', 6, 2.25, 13.50, CURDATE() - INTERVAL 1 DAY, 'Afternoon counter sales'),
                    (%s, %s, NULL, 'SPOILAGE', 2, 1.05, 2.10, CURDATE(), 'Damaged seal during chiller transfer')
                """,
                (
                    uid, p_ids[0], s_ids[0],
                    uid, p_ids[2],
                    uid, p_ids[4],
                ),
            )
        conn.commit()
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Could not seed sample data: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def authenticate_user(username, password):
    clean_user = (username or "").strip().lower()
    if not clean_user or not password:
        raise TrackerError("Please enter both username and password.")
    conn = get_connection()
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute("SELECT id, username, password_hash FROM users WHERE LOWER(username) = %s", (clean_user,))
        user = cur.fetchone()
        if not user or not _verify_password(password, user["password_hash"]):
            raise TrackerError("Invalid username or password.")
        return {"id": user["id"], "username": user["username"]}
    except Error as err:
        raise TrackerError(f"Login failed: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def register_user(username, password):
    clean_user = (username or "").strip().lower()
    if len(clean_user) < 3 or " " in clean_user:
        raise TrackerError("Username must be at least 3 characters with no spaces.")
    if len(password or "") < 6:
        raise TrackerError("Password must be at least 6 characters.")

    conn = get_connection()
    cur = conn.cursor(buffered=True)
    try:
        cur.execute(
            "INSERT INTO users (username, password_hash) VALUES (%s, %s)",
            (clean_user, _hash_password(password)),
        )
        conn.commit()
        return {"id": cur.lastrowid, "username": clean_user}
    except mysql.connector.IntegrityError as err:
        conn.rollback()
        if err.errno == 1062:
            raise TrackerError("That username is already taken.") from err
        raise TrackerError(f"Could not create account: {err.msg}") from err
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Could not create account: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def fetch_all(user_id):
    uid = int(user_id)
    conn = get_connection()
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute("""
            SELECT s.id, s.supplier_code, s.company_name, s.category_focus,
                   s.contact_person, s.phone, s.email,
                   COUNT(DISTINCT p.id) AS linked_products,
                   COALESCE(SUM(CASE WHEN m.movement_type = 'RESTOCK' THEN m.total_amount ELSE 0 END), 0) AS total_restocked_value
            FROM suppliers s
            LEFT JOIN products p ON p.supplier_id = s.id AND p.user_id = %s
            LEFT JOIN stock_movements m ON m.supplier_id = s.id AND m.user_id = %s
            WHERE s.user_id = %s
            GROUP BY s.id, s.supplier_code, s.company_name, s.category_focus, s.contact_person, s.phone, s.email
            ORDER BY s.company_name, s.id
        """, (uid, uid, uid))
        suppliers = cur.fetchall()
        for s in suppliers:
            s["linked_products"] = int(s["linked_products"] or 0)
            s["total_restocked_value"] = float(s["total_restocked_value"] or 0.0)

        cur.execute("""
            SELECT p.id, p.supplier_id, p.sku_code, p.name, p.category, p.unit_size,
                   p.cost_price, p.sell_price, p.stock_qty, p.reorder_level,
                   CAST(p.expiry_date AS CHAR) AS expiry_date,
                   COALESCE(s.company_name, 'Unassigned') AS supplier_name,
                   CASE
                       WHEN p.stock_qty <= 0 THEN 'Out of Stock'
                       WHEN p.stock_qty <= p.reorder_level THEN 'Low Stock'
                       ELSE 'In Stock'
                   END AS stock_status,
                   CASE
                       WHEN p.expiry_date IS NULL THEN 'No Expiry'
                       WHEN p.expiry_date < CURDATE() THEN 'Expired'
                       WHEN p.expiry_date <= CURDATE() + INTERVAL 14 DAY THEN 'Expiring Soon'
                       ELSE 'Fresh'
                   END AS expiry_status
            FROM products p
            LEFT JOIN suppliers s ON s.id = p.supplier_id AND s.user_id = %s
            WHERE p.user_id = %s
            ORDER BY (p.expiry_date IS NOT NULL AND p.expiry_date <= CURDATE() + INTERVAL 14 DAY) DESC,
                     (p.stock_qty <= p.reorder_level) DESC,
                     p.name, p.id
        """, (uid, uid))
        products = cur.fetchall()
        for p in products:
            p["cost_price"] = float(p["cost_price"] or 0.0)
            p["sell_price"] = float(p["sell_price"] or 0.0)
            p["stock_qty"] = int(p["stock_qty"] or 0)
            p["reorder_level"] = int(p["reorder_level"] or 0)

        cur.execute("""
            SELECT m.id, m.product_id, m.supplier_id,
                   p.sku_code, p.name AS product_name, p.category, p.unit_size,
                   COALESCE(s.company_name, '—') AS supplier_name,
                   m.movement_type, m.qty, m.unit_price, m.total_amount,
                   CAST(m.movement_date AS CHAR) AS movement_date,
                   m.reference_note
            FROM stock_movements m
            JOIN products p ON p.id = m.product_id AND p.user_id = %s
            LEFT JOIN suppliers s ON s.id = m.supplier_id AND s.user_id = %s
            WHERE m.user_id = %s
            ORDER BY m.movement_date DESC, m.id DESC
        """, (uid, uid, uid))
        movements = cur.fetchall()
        for m in movements:
            m["qty"] = int(m["qty"] or 0)
            m["unit_price"] = float(m["unit_price"] or 0.0)
            m["total_amount"] = float(m["total_amount"] or 0.0)

        return {"suppliers": suppliers, "products": products, "movements": movements}
    except Error as err:
        raise TrackerError(f"Could not load inventory records: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def add_supplier(user_id, supplier_code, company_name, category_focus, contact_person, phone, email):
    clean_code = (supplier_code or "").strip().upper()
    clean_name = (company_name or "").strip()
    if not clean_code or not clean_name:
        raise TrackerError("Supplier code and company name are required.")
    conn = get_connection()
    cur = conn.cursor(buffered=True)
    try:
        cur.execute(
            """
            INSERT INTO suppliers (user_id, supplier_code, company_name, category_focus, contact_person, phone, email)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                int(user_id),
                clean_code,
                clean_name,
                (category_focus or "").strip() or "General Wholesale",
                (contact_person or "").strip(),
                (phone or "").strip(),
                (email or "").strip(),
            ),
        )
        conn.commit()
    except mysql.connector.IntegrityError as err:
        conn.rollback()
        if err.errno == 1062:
            raise TrackerError(f"Supplier code '{clean_code}' already exists.") from err
        raise TrackerError(f"Database error: {err.msg}") from err
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Database error: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def update_supplier(user_id, supplier_id, supplier_code, company_name, category_focus, contact_person, phone, email):
    clean_code = (supplier_code or "").strip().upper()
    clean_name = (company_name or "").strip()
    if not clean_code or not clean_name:
        raise TrackerError("Supplier code and company name are required.")
    conn = get_connection()
    cur = conn.cursor(buffered=True)
    try:
        cur.execute(
            """
            UPDATE suppliers
            SET supplier_code = %s, company_name = %s, category_focus = %s,
                contact_person = %s, phone = %s, email = %s
            WHERE id = %s AND user_id = %s
            """,
            (
                clean_code,
                clean_name,
                (category_focus or "").strip() or "General Wholesale",
                (contact_person or "").strip(),
                (phone or "").strip(),
                (email or "").strip(),
                int(supplier_id),
                int(user_id),
            ),
        )
        if cur.rowcount == 0:
            raise TrackerError("Supplier not found.")
        conn.commit()
    except mysql.connector.IntegrityError as err:
        conn.rollback()
        if err.errno == 1062:
            raise TrackerError(f"Supplier code '{clean_code}' already exists.") from err
        raise TrackerError(f"Database error: {err.msg}") from err
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Database error: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def delete_supplier(user_id, supplier_id):
    uid, sid = int(user_id), int(supplier_id)
    conn = get_connection()
    cur = conn.cursor(buffered=True)
    try:
        cur.execute("SELECT COUNT(*) FROM products WHERE supplier_id = %s AND user_id = %s", (sid, uid))
        if cur.fetchone()[0] > 0:
            raise TrackerError("Cannot delete supplier while products are still assigned to them.")

        cur.execute("DELETE FROM suppliers WHERE id = %s AND user_id = %s", (sid, uid))
        if cur.rowcount == 0:
            raise TrackerError("Supplier not found.")
        conn.commit()
    except TrackerError:
        conn.rollback()
        raise
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Could not delete supplier: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def add_product(
    user_id, supplier_id, sku_code, name, category, unit_size,
    cost_price, sell_price, stock_qty, reorder_level, expiry_date=""
):
    clean_sku = (sku_code or "").strip().upper()
    clean_name = (name or "").strip()
    if not clean_sku or not clean_name:
        raise TrackerError("SKU code and product name are required.")

    cost = _parse_price(cost_price, "Unit cost")
    sell = _parse_price(sell_price, "Selling price")
    qty = _parse_positive_int(stock_qty, "Stock quantity", allow_zero=True)
    reorder = _parse_positive_int(reorder_level, "Reorder level", allow_zero=True)
    exp_dt = _parse_iso_date(expiry_date, "Expiry date", allow_empty=True)
    sid = int(supplier_id) if supplier_id else None

    conn = get_connection()
    cur = conn.cursor(buffered=True)
    try:
        cur.execute(
            """
            INSERT INTO products (
                user_id, supplier_id, sku_code, name, category, unit_size,
                cost_price, sell_price, stock_qty, reorder_level, expiry_date
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                int(user_id),
                sid,
                clean_sku,
                clean_name,
                (category or "").strip() or "Cold Beverages",
                (unit_size or "").strip() or "330ml Can",
                cost,
                sell,
                qty,
                reorder,
                exp_dt.isoformat() if exp_dt else None,
            ),
        )
        conn.commit()
    except mysql.connector.IntegrityError as err:
        conn.rollback()
        if err.errno == 1062:
            raise TrackerError(f"SKU '{clean_sku}' already exists.") from err
        raise TrackerError(f"Database error: {err.msg}") from err
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Database error: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def update_product(
    user_id, product_id, supplier_id, name, category, unit_size,
    cost_price, sell_price, stock_qty, reorder_level, expiry_date=""
):
    uid, pid = int(user_id), int(product_id)
    clean_name = (name or "").strip()
    if not clean_name:
        raise TrackerError("Product name is required.")

    cost = _parse_price(cost_price, "Unit cost")
    sell = _parse_price(sell_price, "Selling price")
    qty = _parse_positive_int(stock_qty, "Stock quantity", allow_zero=True)
    reorder = _parse_positive_int(reorder_level, "Reorder level", allow_zero=True)
    exp_dt = _parse_iso_date(expiry_date, "Expiry date", allow_empty=True)
    sid = int(supplier_id) if supplier_id else None

    conn = get_connection()
    cur = conn.cursor(buffered=True)
    try:
        cur.execute(
            """
            UPDATE products
            SET supplier_id = %s, name = %s, category = %s, unit_size = %s,
                cost_price = %s, sell_price = %s, stock_qty = %s,
                reorder_level = %s, expiry_date = %s
            WHERE id = %s AND user_id = %s
            """,
            (
                sid,
                clean_name,
                (category or "").strip() or "Cold Beverages",
                (unit_size or "").strip() or "330ml Can",
                cost,
                sell,
                qty,
                reorder,
                exp_dt.isoformat() if exp_dt else None,
                pid,
                uid,
            ),
        )
        if cur.rowcount == 0:
            raise TrackerError("Product not found.")
        conn.commit()
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Database error: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def delete_product(user_id, product_id):
    uid, pid = int(user_id), int(product_id)
    conn = get_connection()
    cur = conn.cursor(buffered=True)
    try:
        cur.execute("SELECT COUNT(*) FROM stock_movements WHERE product_id = %s AND user_id = %s", (pid, uid))
        if cur.fetchone()[0] > 0:
            raise TrackerError("Cannot delete product because it has logged stock movement records.")

        cur.execute("DELETE FROM products WHERE id = %s AND user_id = %s", (pid, uid))
        if cur.rowcount == 0:
            raise TrackerError("Product not found.")
        conn.commit()
    except TrackerError:
        conn.rollback()
        raise
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Could not delete product: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def record_stock_movement(
    user_id, product_id, movement_type, qty, movement_date,
    reference_note="", supplier_id=None, new_expiry_date=""
):
    uid = int(user_id)
    pid = int(product_id)
    move_qty = _parse_positive_int(qty, "Quantity")
    m_dt = _parse_iso_date(movement_date, "Movement date")
    if movement_type not in ("SALE", "RESTOCK", "SPOILAGE"):
        raise TrackerError("Movement type must be SALE, RESTOCK, or SPOILAGE.")
    new_exp_dt = _parse_iso_date(new_expiry_date, "New batch expiry date", allow_empty=True)

    conn = get_connection()
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute(
            "SELECT stock_qty, cost_price, sell_price, supplier_id FROM products WHERE id = %s AND user_id = %s FOR UPDATE",
            (pid, uid),
        )
        prod = cur.fetchone()
        if not prod:
            raise TrackerError("Selected snack or beverage item was not found.")

        curr_stock = int(prod["stock_qty"])
        if movement_type in ("SALE", "SPOILAGE"):
            if curr_stock < move_qty:
                raise TrackerError(f"Only {curr_stock} unit(s) available in stock.")
            new_stock = curr_stock - move_qty
            unit_price = round(float(prod["sell_price"] if movement_type == "SALE" else prod["cost_price"]), 2)
            used_supplier_id = None
        else:
            new_stock = curr_stock + move_qty
            unit_price = round(float(prod["cost_price"]), 2)
            used_supplier_id = int(supplier_id) if supplier_id else prod["supplier_id"]

        total_amount = round(unit_price * move_qty, 2)

        if movement_type == "RESTOCK" and new_exp_dt is not None:
            cur.execute(
                "UPDATE products SET stock_qty = %s, expiry_date = %s WHERE id = %s AND user_id = %s",
                (new_stock, new_exp_dt.isoformat(), pid, uid),
            )
        else:
            cur.execute(
                "UPDATE products SET stock_qty = %s WHERE id = %s AND user_id = %s",
                (new_stock, pid, uid),
            )

        cur.execute(
            """
            INSERT INTO stock_movements (
                user_id, product_id, supplier_id, movement_type,
                qty, unit_price, total_amount, movement_date, reference_note
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                uid,
                pid,
                used_supplier_id,
                movement_type,
                move_qty,
                unit_price,
                total_amount,
                m_dt.isoformat(),
                (reference_note or "").strip(),
            ),
        )
        conn.commit()
    except TrackerError:
        conn.rollback()
        raise
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Could not record movement: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def update_movement_note(user_id, movement_id, reference_note):
    uid, mid = int(user_id), int(movement_id)
    conn = get_connection()
    cur = conn.cursor(buffered=True)
    try:
        cur.execute(
            "UPDATE stock_movements SET reference_note = %s WHERE id = %s AND user_id = %s",
            ((reference_note or "").strip(), mid, uid),
        )
        if cur.rowcount == 0:
            raise TrackerError("Movement record not found.")
        conn.commit()
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Could not update note: {err.msg}") from err
    finally:
        cur.close()
        conn.close()


def delete_movement(user_id, movement_id):
    uid, mid = int(user_id), int(movement_id)
    conn = get_connection()
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute(
            "SELECT product_id, movement_type, qty FROM stock_movements WHERE id = %s AND user_id = %s FOR UPDATE",
            (mid, uid),
        )
        mov = cur.fetchone()
        if not mov:
            raise TrackerError("Movement record not found.")

        cur.execute(
            "SELECT stock_qty FROM products WHERE id = %s AND user_id = %s FOR UPDATE",
            (int(mov["product_id"]), uid),
        )
        prod = cur.fetchone()
        if prod:
            curr_stock = int(prod["stock_qty"])
            qty = int(mov["qty"])
            if mov["movement_type"] in ("SALE", "SPOILAGE"):
                reverted_stock = curr_stock + qty
            else:
                if curr_stock < qty:
                    raise TrackerError(
                        f"Cannot reverse this restock because {qty - curr_stock} of its units have already been sold."
                    )
                reverted_stock = curr_stock - qty
            cur.execute(
                "UPDATE products SET stock_qty = %s WHERE id = %s AND user_id = %s",
                (reverted_stock, int(mov["product_id"]), uid),
            )

        cur.execute("DELETE FROM stock_movements WHERE id = %s AND user_id = %s", (mid, uid))
        conn.commit()
    except TrackerError:
        conn.rollback()
        raise
    except Error as err:
        conn.rollback()
        raise TrackerError(f"Could not delete record: {err.msg}") from err
    finally:
        cur.close()
        conn.close()