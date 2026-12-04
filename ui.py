import csv
from datetime import date, timedelta
import re
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import db

# --- Crisp Pantry & Café Palette ---
ESPRESSO_BAR = "#1C1917"       # Rich dark roast header & left card
ESPRESSO_HOVER = "#292524"     # Warm charcoal hover
AMBER_PRIMARY = "#D97706"      # Warm tangerine-amber primary action
AMBER_HOVER = "#B45309"        # Deep burnt amber hover
AMBER_SOFT = "#FEF3C7"         # Soft honey-cream highlight
COBALT_RESTOCK = "#1D4ED8"     # Crisp royal blue for incoming restocks
COBALT_HOVER = "#1E40AF"

PAGE_BG = "#FAF8F5"            # Warm oat-cream canvas
WHITE = "#FFFFFF"              # Pure card surface
ZEBRA_ROW = "#F7F5F0"          # Subtle warm alternating table row
TABLE_HEAD_BG = "#F0ECE4"      # Warm stone table header
INPUT_BG = "#FAF9F6"           # Soft off-white input fill
INK = "#1C1917"                # High-contrast dark roast text
MUTED = "#6B645E"              # Warm stone secondary text
LINE = "#E5DFD5"               # Soft 1px stone border

ALERT_BG = "#FEF2F2"           # Soft rose alert background
ALERT_BORDER = "#FECACA"       # Soft rose border
ALERT_RED = "#DC2626"          # Crimson for expired / out-of-stock / spoilage
SUCCESS_GREEN = "#15803D"      # Fresh mint-forest green for sales / in-stock
WARN_BG = "#FFFBEB"            # Warm amber tint for expiring soon / low stock
WARN_AMBER = "#B45309"         # Deep ochre warning text

CATEGORY_PREFIX = {
    "Cold Beverages": "BEV",
    "Hot Drinks & Coffee": "HOT",
    "Chips & Savory": "SNK",
    "Cookies & Sweets": "SWT",
    "Dairy & Chilled": "DRY",
    "Energy & Health": "NRG",
}

CATEGORIES = list(CATEGORY_PREFIX.keys())
PACK_SIZES = [
    "250ml Bottle",
    "330ml Can",
    "500ml Bottle",
    "1L Carton",
    "100g Pouch",
    "140g Bag",
    "180g Pack",
    "150g Cup",
    "Box of 12",
    "Single Piece",
]


def _suggest_next_code(existing_codes, prefix, start_num=101, pad=3):
    max_num = start_num - 1
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)$", re.IGNORECASE)
    for code in existing_codes:
        m = pattern.match((code or "").strip())
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"{prefix}-{max_num + 1:0{pad}d}"


def _format_contact_pair(phone, email):
    parts = [p.strip() for p in (phone, email) if (p or "").strip()]
    return " · ".join(parts) if parts else "—"


def apply_styles(root):
    try:
        root.title("PantryPulse — Snacks & Beverages Inventory")
    except tk.TclError:
        pass

    style = ttk.Style(root)
    style.theme_use("clam")

    root.option_add("*TCombobox*Listbox.background", WHITE)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", AMBER_PRIMARY)
    root.option_add("*TCombobox*Listbox.selectForeground", WHITE)

    style.configure(
        "TButton",
        font=("Segoe UI", 9),
        padding=(12, 7),
        background=WHITE,
        foreground=INK,
        bordercolor=LINE,
        borderwidth=1,
        relief="solid",
    )
    style.map("TButton", background=[("active", ZEBRA_ROW)])

    style.configure(
        "Primary.TButton",
        font=("Segoe UI Semibold", 9),
        padding=(14, 7),
        background=AMBER_PRIMARY,
        foreground=WHITE,
        borderwidth=0,
    )
    style.map("Primary.TButton", background=[("active", AMBER_HOVER)])

    style.configure(
        "Restock.TButton",
        font=("Segoe UI Semibold", 9),
        padding=(14, 7),
        background=COBALT_RESTOCK,
        foreground=WHITE,
        borderwidth=0,
    )
    style.map("Restock.TButton", background=[("active", COBALT_HOVER)])

    style.configure(
        "Danger.TButton",
        font=("Segoe UI Semibold", 9),
        padding=(12, 7),
        background=WHITE,
        foreground=ALERT_RED,
        bordercolor=ALERT_BORDER,
        borderwidth=1,
        relief="solid",
    )
    style.map("Danger.TButton", background=[("active", ALERT_BG)])

    style.configure(
        "TCombobox",
        font=("Segoe UI", 9),
        padding=5,
        fieldbackground=WHITE,
        background=TABLE_HEAD_BG,
        foreground=INK,
        bordercolor=LINE,
        arrowcolor=INK,
    )
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", WHITE)],
        selectbackground=[("readonly", WHITE)],
        selectforeground=[("readonly", INK)],
    )

    style.configure(
        "TEntry",
        fieldbackground=WHITE,
        foreground=INK,
        bordercolor=LINE,
        insertcolor=INK,
        padding=5,
    )

    style.configure(
        "Treeview",
        rowheight=34,
        font=("Segoe UI", 9),
        background=WHITE,
        fieldbackground=WHITE,
        foreground=INK,
        borderwidth=0,
    )
    style.map(
        "Treeview",
        background=[("selected", ESPRESSO_BAR)],
        foreground=[("selected", WHITE)],
    )
    style.configure(
        "Treeview.Heading",
        font=("Segoe UI Semibold", 9),
        background=TABLE_HEAD_BG,
        foreground=INK,
        relief="flat",
    )
    style.map("Treeview.Heading", background=[("active", LINE)])


def open_product_modal(parent, app, edit_product=None):
    win = tk.Toplevel(parent)
    win.title("Edit Snack / Beverage" if edit_product else "Add Snack / Beverage")
    win.configure(bg=WHITE)
    win.resizable(False, False)
    win.transient(parent)
    win.grab_set()

    frame = tk.Frame(win, bg=WHITE, padx=24, pady=20)
    frame.pack(fill="both", expand=True)
    tk.Label(
        frame,
        text="Edit Product Details" if edit_product else "Add Snack or Beverage Item",
        bg=WHITE, fg=INK, font=("Segoe UI Bold", 14),
    ).pack(anchor="w", pady=(0, 10))

    sku_e = ttk.Entry(frame, width=42)
    name_e = ttk.Entry(frame, width=42)
    cat_cb = ttk.Combobox(frame, values=CATEGORIES, state="readonly", width=40)
    size_cb = ttk.Combobox(frame, values=PACK_SIZES, width=40)

    sup_map = {"Unassigned": None}
    for s in app.data.get("suppliers", []):
        sup_map[f"{s['supplier_code']} — {s['company_name']}"] = s["id"]
    sup_cb = ttk.Combobox(frame, values=list(sup_map.keys()), state="readonly", width=40)

    cost_e = ttk.Entry(frame, width=42)
    sell_e = ttk.Entry(frame, width=42)
    stock_e = ttk.Entry(frame, width=42)
    reorder_e = ttk.Entry(frame, width=42)
    expiry_e = ttk.Entry(frame, width=42)

    existing_skus = [p["sku_code"] for p in app.data.get("products", [])]

    if edit_product:
        sku_e.insert(0, edit_product["sku_code"])
        sku_e.config(state="disabled")
        name_e.insert(0, edit_product["name"])
        cat_cb.set(edit_product["category"])
        size_cb.set(edit_product["unit_size"])
        selected_sup = "Unassigned"
        for lbl, sid in sup_map.items():
            if sid == edit_product.get("supplier_id"):
                selected_sup = lbl
                break
        sup_cb.set(selected_sup)
        cost_e.insert(0, f"{edit_product['cost_price']:.2f}")
        sell_e.insert(0, f"{edit_product['sell_price']:.2f}")
        stock_e.insert(0, str(edit_product["stock_qty"]))
        reorder_e.insert(0, str(edit_product["reorder_level"]))
        expiry_e.insert(0, edit_product.get("expiry_date") or "")
    else:
        cat_cb.set("Cold Beverages")
        sku_e.insert(0, _suggest_next_code(existing_skus, "BEV", 101, 3))
        size_cb.set("330ml Can")
        sup_cb.set(next(iter(sup_map)))
        cost_e.insert(0, "1.00")
        sell_e.insert(0, "2.00")
        stock_e.insert(0, "15")
        reorder_e.insert(0, "5")
        expiry_e.insert(0, (date.today() + timedelta(days=90)).isoformat())

        def on_cat_change(_=None):
            curr = sku_e.get().strip().upper()
            known_prefixes = tuple(f"{p}-" for p in CATEGORY_PREFIX.values())
            if not curr or curr.startswith(known_prefixes):
                prefix = CATEGORY_PREFIX.get(cat_cb.get(), "ITM")
                start_map = {"BEV": 101, "HOT": 151, "SNK": 201, "SWT": 251, "DRY": 301, "NRG": 401}
                sku_e.delete(0, "end")
                sku_e.insert(0, _suggest_next_code(existing_skus, prefix, start_map.get(prefix, 101), 3))

        cat_cb.bind("<<ComboboxSelected>>", on_cat_change)

    for lbl, w in [
        ("SKU / Barcode", sku_e),
        ("Product Name", name_e),
        ("Category", cat_cb),
        ("Pack / Bottle Size", size_cb),
        ("Primary Supplier", sup_cb),
        ("Unit Cost ($)", cost_e),
        ("Selling Price ($)", sell_e),
        ("Current Stock Qty", stock_e),
        ("Low-Stock Alert Threshold", reorder_e),
        ("Expiry Date (YYYY-MM-DD, optional)", expiry_e),
    ]:
        tk.Label(frame, text=lbl, bg=WHITE, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(3, 1))
        w.pack(fill="x", pady=(0, 3))

    def save(_=None):
        try:
            uid = app.current_user["id"]
            sid = sup_map[sup_cb.get()]
            if edit_product:
                db.update_product(
                    uid, edit_product["id"], sid, name_e.get(), cat_cb.get(),
                    size_cb.get(), cost_e.get(), sell_e.get(), stock_e.get(),
                    reorder_e.get(), expiry_e.get(),
                )
                msg = f"Updated '{name_e.get().strip()}'."
            else:
                db.add_product(
                    uid, sid, sku_e.get(), name_e.get(), cat_cb.get(),
                    size_cb.get(), cost_e.get(), sell_e.get(), stock_e.get(),
                    reorder_e.get(), expiry_e.get(),
                )
                msg = f"Added '{name_e.get().strip()}' to pantry catalog."
            win.destroy()
            app.refresh_data(flash_msg=msg, flash_kind="success")
        except db.TrackerError as err:
            messagebox.showerror("Error", str(err), parent=win)

    btns = tk.Frame(frame, bg=WHITE)
    btns.pack(fill="x", pady=(10, 0))
    ttk.Button(btns, text="Save Item", style="Primary.TButton", command=save).pack(side="right")
    ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right", padx=8)

    win.bind("<Return>", save)
    win.bind("<Escape>", lambda _e: win.destroy())
    name_e.focus_set()


def open_supplier_modal(parent, app, edit_supplier=None):
    win = tk.Toplevel(parent)
    win.title("Edit Supplier" if edit_supplier else "Add Supplier")
    win.configure(bg=WHITE)
    win.resizable(False, False)
    win.transient(parent)
    win.grab_set()

    frame = tk.Frame(win, bg=WHITE, padx=24, pady=20)
    frame.pack(fill="both", expand=True)
    tk.Label(
        frame,
        text="Edit Vendor Details" if edit_supplier else "Register New Supplier",
        bg=WHITE, fg=INK, font=("Segoe UI Bold", 14),
    ).pack(anchor="w", pady=(0, 10))

    code_e = ttk.Entry(frame, width=40)
    name_e = ttk.Entry(frame, width=40)
    focus_cb = ttk.Combobox(
        frame,
        values=["Cold & Hot Drinks", "Chips & Savory", "Cookies, Pastries & Chilled", "Dairy & Fresh", "General Wholesale"],
        width=38,
    )
    contact_e = ttk.Entry(frame, width=40)
    phone_e = ttk.Entry(frame, width=40)
    email_e = ttk.Entry(frame, width=40)

    if edit_supplier:
        code_e.insert(0, edit_supplier["supplier_code"])
        name_e.insert(0, edit_supplier["company_name"])
        focus_cb.set(edit_supplier["category_focus"])
        contact_e.insert(0, edit_supplier.get("contact_person") or "")
        phone_e.insert(0, edit_supplier.get("phone") or "")
        email_e.insert(0, edit_supplier.get("email") or "")
    else:
        existing_codes = [s["supplier_code"] for s in app.data.get("suppliers", [])]
        code_e.insert(0, _suggest_next_code(existing_codes, "SUP", 1, 2))
        focus_cb.set("General Wholesale")

    for lbl, w in [
        ("Supplier Code", code_e),
        ("Company Name", name_e),
        ("Product Specialty", focus_cb),
        ("Account Representative", contact_e),
        ("Phone Number", phone_e),
        ("Email Address", email_e),
    ]:
        tk.Label(frame, text=lbl, bg=WHITE, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(4, 1))
        w.pack(fill="x", pady=(0, 4))

    def save(_=None):
        try:
            uid = app.current_user["id"]
            if edit_supplier:
                db.update_supplier(
                    uid, edit_supplier["id"], code_e.get(), name_e.get(),
                    focus_cb.get(), contact_e.get(), phone_e.get(), email_e.get(),
                )
                msg = f"Updated supplier '{name_e.get().strip()}'."
            else:
                db.add_supplier(
                    uid, code_e.get(), name_e.get(),
                    focus_cb.get(), contact_e.get(), phone_e.get(), email_e.get(),
                )
                msg = f"Added supplier '{name_e.get().strip()}'."
            win.destroy()
            app.refresh_data(flash_msg=msg, flash_kind="success")
        except db.TrackerError as err:
            messagebox.showerror("Error", str(err), parent=win)

    btns = tk.Frame(frame, bg=WHITE)
    btns.pack(fill="x", pady=(10, 0))
    ttk.Button(btns, text="Save Supplier", style="Primary.TButton", command=save).pack(side="right")
    ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right", padx=8)

    win.bind("<Return>", save)
    win.bind("<Escape>", lambda _e: win.destroy())
    name_e.focus_set()


def open_movement_modal(parent, app, default_type="SALE", preselect_product_id=None):
    products = app.data.get("products", [])
    if not products:
        messagebox.showinfo("No Products", "Add a snack or beverage item first.")
        return

    win = tk.Toplevel(parent)
    win.title("Record Stock Movement")
    win.configure(bg=WHITE)
    win.resizable(False, False)
    win.transient(parent)
    win.grab_set()

    frame = tk.Frame(win, bg=WHITE, padx=24, pady=20)
    frame.pack(fill="both", expand=True)

    title_lbl = tk.Label(frame, text="Record Stock Movement", bg=WHITE, fg=INK, font=("Segoe UI Bold", 14))
    title_lbl.pack(anchor="w", pady=(0, 10))

    type_cb = ttk.Combobox(frame, values=["SALE", "RESTOCK", "SPOILAGE"], state="readonly", width=46)
    type_cb.set(default_type if default_type in ("SALE", "RESTOCK", "SPOILAGE") else "SALE")

    p_map = {
        f"{p['sku_code']} — {p['name']} ({p['unit_size']}) · Stock: {p['stock_qty']} · Sell ${p['sell_price']:.2f}": p
        for p in products
    }
    p_cb = ttk.Combobox(frame, values=list(p_map.keys()), state="readonly", width=46)
    selected_lbl = next(iter(p_map))
    if preselect_product_id is not None:
        for lbl, p_obj in p_map.items():
            if p_obj["id"] == preselect_product_id:
                selected_lbl = lbl
                break
    p_cb.set(selected_lbl)

    sup_map = {"Default Product Supplier": None}
    for s in app.data.get("suppliers", []):
        sup_map[f"{s['supplier_code']} — {s['company_name']}"] = s["id"]
    sup_cb = ttk.Combobox(frame, values=list(sup_map.keys()), state="readonly", width=46)
    sup_cb.set("Default Product Supplier")

    qty_e = ttk.Entry(frame, width=48)
    qty_e.insert(0, "1")

    date_e = ttk.Entry(frame, width=48)
    date_e.insert(0, date.today().isoformat())

    new_exp_e = ttk.Entry(frame, width=48)
    note_e = ttk.Entry(frame, width=48)

    summary_lbl = tk.Label(
        frame, text="Total Value: $0.00",
        bg=AMBER_SOFT, fg=INK, font=("Segoe UI Bold", 10), padx=10, pady=7, anchor="w",
    )

    sup_lbl = tk.Label(frame, text="Supplier (for Restock)", bg=WHITE, fg=MUTED, font=("Segoe UI Semibold", 8))
    exp_lbl = tk.Label(frame, text="New Batch Expiry Date (optional, YYYY-MM-DD)", bg=WHITE, fg=MUTED, font=("Segoe UI Semibold", 8))

    def refresh_preview(*_):
        m_type = type_cb.get()
        p_obj = p_map.get(p_cb.get())
        if m_type == "RESTOCK":
            sup_cb.config(state="readonly")
            new_exp_e.config(state="normal")
        else:
            sup_cb.config(state="disabled")
            new_exp_e.config(state="disabled")

        if not p_obj:
            return
        try:
            q = max(0, int(qty_e.get().strip()))
        except ValueError:
            q = 0
        unit_p = p_obj["sell_price"] if m_type == "SALE" else p_obj["cost_price"]
        label_prefix = "Sale Revenue" if m_type == "SALE" else ("Restock Cost" if m_type == "RESTOCK" else "Spoilage Loss")
        summary_lbl.config(text=f"{label_prefix}: ${unit_p * q:,.2f}  ({q} × ${unit_p:,.2f})")

    for lbl, w in [
        ("Movement Type", type_cb),
        ("Snack / Beverage Item", p_cb),
        ("Quantity (Units / Packs)", qty_e),
        ("Transaction Date (YYYY-MM-DD)", date_e),
    ]:
        tk.Label(frame, text=lbl, bg=WHITE, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(3, 1))
        w.pack(fill="x", pady=(0, 4))

    sup_lbl.pack(anchor="w", pady=(3, 1))
    sup_cb.pack(fill="x", pady=(0, 4))

    exp_lbl.pack(anchor="w", pady=(3, 1))
    new_exp_e.pack(fill="x", pady=(0, 4))

    tk.Label(frame, text="Reference / Invoice / Reason Note", bg=WHITE, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(3, 1))
    note_e.pack(fill="x", pady=(0, 6))

    summary_lbl.pack(fill="x", pady=(4, 4))

    type_cb.bind("<<ComboboxSelected>>", refresh_preview)
    p_cb.bind("<<ComboboxSelected>>", refresh_preview)
    qty_e.bind("<KeyRelease>", refresh_preview)
    refresh_preview()

    def save(_=None):
        try:
            p_obj = p_map[p_cb.get()]
            m_type = type_cb.get()
            db.record_stock_movement(
                app.current_user["id"],
                p_obj["id"],
                m_type,
                qty_e.get(),
                date_e.get(),
                note_e.get(),
                supplier_id=sup_map[sup_cb.get()],
                new_expiry_date=new_exp_e.get() if m_type == "RESTOCK" else "",
            )
            win.destroy()
            app.refresh_data(
                flash_msg=f"Logged {m_type} ({qty_e.get().strip()}x {p_obj['name']}).",
                flash_kind="success",
            )
        except db.TrackerError as err:
            messagebox.showerror("Error", str(err), parent=win)

    btns = tk.Frame(frame, bg=WHITE)
    btns.pack(fill="x", pady=(10, 0))
    ttk.Button(btns, text="Confirm Entry", style="Primary.TButton", command=save).pack(side="right")
    ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right", padx=8)

    win.bind("<Return>", save)
    win.bind("<Escape>", lambda _e: win.destroy())
    qty_e.focus_set()


def open_edit_movement_note_modal(parent, app, mov):
    win = tk.Toplevel(parent)
    win.title(f"Edit Movement #{mov['id']} Note")
    win.configure(bg=WHITE)
    win.resizable(False, False)
    win.transient(parent)
    win.grab_set()

    frame = tk.Frame(win, bg=WHITE, padx=24, pady=20)
    frame.pack(fill="both", expand=True)
    tk.Label(
        frame, text=f"{mov['movement_type']} — {mov['product_name']}",
        bg=WHITE, fg=INK, font=("Segoe UI Bold", 14),
    ).pack(anchor="w", pady=(0, 4))
    tk.Label(
        frame,
        text=f"Date: {mov['movement_date']} · Qty: {mov['qty']} · Total: ${mov['total_amount']:,.2f}",
        bg=WHITE, fg=MUTED, font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(0, 10))

    note_e = ttk.Entry(frame, width=44)
    note_e.insert(0, mov.get("reference_note") or "")
    tk.Label(frame, text="Reference / Note", bg=WHITE, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(anchor="w", pady=(2, 2))
    note_e.pack(fill="x", pady=(0, 8))

    def save(_=None):
        try:
            db.update_movement_note(app.current_user["id"], mov["id"], note_e.get())
            win.destroy()
            app.refresh_data(flash_msg=f"Updated note for movement #{mov['id']}.", flash_kind="success")
        except db.TrackerError as err:
            messagebox.showerror("Error", str(err), parent=win)

    btns = tk.Frame(frame, bg=WHITE)
    btns.pack(fill="x", pady=(8, 0))
    ttk.Button(btns, text="Save Note", style="Primary.TButton", command=save).pack(side="right")
    ttk.Button(btns, text="Cancel", command=win.destroy).pack(side="right", padx=8)

    win.bind("<Return>", save)
    win.bind("<Escape>", lambda _e: win.destroy())
    note_e.focus_set()


class AuthView(tk.Frame):
    """Asymmetric dark-roast brand card + crisp white login panel."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=PAGE_BG)
        self.app = app
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_ui()

    def cleanup(self):
        pass

    def _build_ui(self):
        shell = tk.Frame(self, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        shell.place(relx=0.5, rely=0.5, anchor="center", width=840, height=490)
        shell.grid_columnconfigure(0, weight=46, uniform="authcols")
        shell.grid_columnconfigure(1, weight=54, uniform="authcols")
        shell.grid_rowconfigure(0, weight=1)

        # Left Dark Brand & Feature Summary Column
        left = tk.Frame(shell, bg=ESPRESSO_BAR, padx=34, pady=36)
        left.grid(row=0, column=0, sticky="nsew")
        left.grid_columnconfigure(0, weight=1)

        tag = tk.Label(
            left, text="SNACK & BEVERAGE OPS", bg=AMBER_PRIMARY, fg=WHITE,
            font=("Segoe UI Bold", 8), padx=10, pady=4,
        )
        tag.grid(row=0, column=0, sticky="w", pady=(0, 18))

        tk.Label(
            left, text="PantryPulse", bg=ESPRESSO_BAR, fg=WHITE, font=("Segoe UI Bold", 24)
        ).grid(row=1, column=0, sticky="w")

        tk.Label(
            left,
            text="Real-time stock control, batch expiry monitoring, and daily sales tracking for snack bars & beverage counters.",
            bg=ESPRESSO_BAR, fg="#D6D3D1", font=("Segoe UI", 9),
            wraplength=300, justify="left",
        ).grid(row=2, column=0, sticky="w", pady=(8, 26))

        highlights = [
            ("Expiry Watch", "Automatic 14-day freshness & spoilage alerts"),
            ("3-Way Movements", "Log counter sales, supplier restocks & write-offs"),
            ("Vendor Directory", "Track wholesale drink & snack distributors"),
        ]
        for idx, (h_title, h_desc) in enumerate(highlights, start=3):
            item = tk.Frame(left, bg=ESPRESSO_HOVER, padx=12, pady=9)
            item.grid(row=idx, column=0, sticky="ew", pady=(0, 8))
            tk.Label(item, text=h_title, bg=ESPRESSO_HOVER, fg=AMBER_SOFT, font=("Segoe UI Semibold", 9)).pack(anchor="w")
            tk.Label(item, text=h_desc, bg=ESPRESSO_HOVER, fg="#A8A29E", font=("Segoe UI", 8)).pack(anchor="w")

        # Right Clean Form Column
        right = tk.Frame(shell, bg=WHITE, padx=40, pady=36)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)

        is_signup = tk.BooleanVar(value=False)
        show_pw_var = tk.BooleanVar(value=False)

        heading_lbl = tk.Label(right, text="Welcome Back", bg=WHITE, fg=INK, font=("Segoe UI Bold", 18))
        heading_lbl.grid(row=0, column=0, sticky="w")

        sub_lbl = tk.Label(
            right, text="Sign in to access your pantry inventory", bg=WHITE, fg=MUTED, font=("Segoe UI", 9)
        )
        sub_lbl.grid(row=1, column=0, sticky="w", pady=(2, 18))

        # Mode Switcher
        switch_bar = tk.Frame(right, bg=TABLE_HEAD_BG, padx=3, pady=3)
        switch_bar.grid(row=2, column=0, sticky="ew", pady=(0, 18))
        switch_bar.grid_columnconfigure(0, weight=1, uniform="sw")
        switch_bar.grid_columnconfigure(1, weight=1, uniform="sw")

        login_tab = tk.Button(
            switch_bar, text="Staff Sign In", relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI Semibold", 9), pady=6,
        )
        login_tab.grid(row=0, column=0, sticky="ew")

        reg_tab = tk.Button(
            switch_bar, text="New Account", relief="flat", bd=0, cursor="hand2",
            font=("Segoe UI Semibold", 9), pady=6,
        )
        reg_tab.grid(row=0, column=1, sticky="ew")

        tk.Label(right, text="USERNAME", bg=WHITE, fg=MUTED, font=("Segoe UI Semibold", 8)).grid(
            row=3, column=0, sticky="w", pady=(0, 4)
        )
        user_entry = tk.Entry(
            right, font=("Segoe UI", 10), bg=INPUT_BG, fg=INK,
            insertbackground=INK, relief="solid", bd=1,
            highlightthickness=1, highlightbackground=LINE, highlightcolor=AMBER_PRIMARY,
        )
        user_entry.grid(row=4, column=0, sticky="ew", ipady=7, pady=(0, 14))

        pw_top = tk.Frame(right, bg=WHITE)
        pw_top.grid(row=5, column=0, sticky="ew", pady=(0, 4))
        tk.Label(pw_top, text="PASSWORD", bg=WHITE, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(side="left")

        def toggle_pw():
            pw_entry.config(show="" if show_pw_var.get() else "•")

        tk.Checkbutton(
            pw_top,
            text="Show",
            variable=show_pw_var,
            command=toggle_pw,
            bg=WHITE,
            fg=MUTED,
            activebackground=WHITE,
            activeforeground=INK,
            font=("Segoe UI", 8),
            bd=0,
            highlightthickness=0,
            cursor="hand2",
        ).pack(side="right")

        pw_entry = tk.Entry(
            right, font=("Segoe UI", 10), bg=INPUT_BG, fg=INK,
            insertbackground=INK, relief="solid", bd=1, show="•",
            highlightthickness=1, highlightbackground=LINE, highlightcolor=AMBER_PRIMARY,
        )
        pw_entry.grid(row=6, column=0, sticky="ew", ipady=7, pady=(0, 10))

        error_lbl = tk.Label(
            right, text="", bg=WHITE, fg=ALERT_RED,
            font=("Segoe UI Semibold", 9), wraplength=350, justify="left",
        )
        error_lbl.grid(row=7, column=0, sticky="w", pady=(0, 8))

        def submit_auth(_=None):
            if not self.app.db_ready:
                self.app.prepare_database()
            if not self.app.db_ready:
                error_lbl.config(text=f"MySQL unavailable: {self.app.db_error}")
                return
            try:
                user = (
                    db.register_user(user_entry.get(), pw_entry.get())
                    if is_signup.get()
                    else db.authenticate_user(user_entry.get(), pw_entry.get())
                )
                self.app.on_authenticated(user)
            except db.TrackerError as err:
                error_lbl.config(text=str(err))

        submit_btn = tk.Button(
            right,
            text="Sign In",
            bg=AMBER_PRIMARY,
            fg=WHITE,
            activebackground=AMBER_HOVER,
            activeforeground=WHITE,
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Segoe UI Bold", 10),
            pady=10,
            command=submit_auth,
        )
        submit_btn.grid(row=8, column=0, sticky="ew", pady=(2, 14))

        def set_mode(signup_mode):
            is_signup.set(signup_mode)
            error_lbl.config(text="")
            user_entry.delete(0, "end")
            pw_entry.delete(0, "end")
            if signup_mode:
                heading_lbl.config(text="Create Staff Login")
                sub_lbl.config(text="Set up a new inventory operator account")
                login_tab.config(bg=TABLE_HEAD_BG, fg=MUTED)
                reg_tab.config(bg=WHITE, fg=INK)
                submit_btn.config(text="Create Account")
            else:
                heading_lbl.config(text="Welcome Back")
                sub_lbl.config(text="Sign in to access your pantry inventory")
                login_tab.config(bg=WHITE, fg=INK)
                reg_tab.config(bg=TABLE_HEAD_BG, fg=MUTED)
                submit_btn.config(text="Sign In")
                user_entry.insert(0, "pantry")
                pw_entry.insert(0, "Snack123!")
            user_entry.focus_set()

        login_tab.config(command=lambda: set_mode(False))
        reg_tab.config(command=lambda: set_mode(True))
        set_mode(False)

        hint = tk.Frame(right, bg=ZEBRA_ROW, highlightbackground=LINE, highlightthickness=1, padx=10, pady=7)
        hint.grid(row=9, column=0, sticky="ew")
        tk.Label(
            hint, text="Demo Credentials:  pantry  /  Snack123!",
            bg=ZEBRA_ROW, fg=MUTED, font=("Segoe UI", 8),
        ).pack(side="left")

        pw_entry.bind("<Return>", submit_auth)
        user_entry.bind("<Return>", submit_auth)

        if not self.app.db_ready and self.app.db_error:
            error_lbl.config(text=f"MySQL not connected yet: {self.app.db_error}")


class DashboardView(tk.Frame):
    """Top header + 4 accent KPI cards + full-width tabbed tables + modal action toolbar."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=PAGE_BG)
        self.app = app
        self.active_tab = "products"
        self.search_var = tk.StringVar()
        self.product_filter_var = tk.StringVar(value="All Items")
        self.movement_filter_var = tk.StringVar(value="All Movements")
        self.supplier_filter_var = tk.StringVar(value="All Suppliers")
        self._search_trace_id = None
        self._status_reset_id = None
        self._selected_product_id = None
        self._active_export_fn = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        self._build_header()
        self._build_kpi_cards()
        self._build_alert_strip()
        self._build_main_panel()
        self.refresh_data()

    def cleanup(self):
        if self._search_trace_id is not None:
            try:
                self.search_var.trace_remove("write", self._search_trace_id)
            except tk.TclError:
                pass
            self._search_trace_id = None
        if self._status_reset_id is not None:
            try:
                self.after_cancel(self._status_reset_id)
            except tk.TclError:
                pass
            self._status_reset_id = None

    def flash_status(self, message, kind="success", duration_ms=4000):
        if self._status_reset_id is not None:
            try:
                self.after_cancel(self._status_reset_id)
            except tk.TclError:
                pass
            self._status_reset_id = None

        color_map = {"success": SUCCESS_GREEN, "error": ALERT_RED, "info": AMBER_PRIMARY}
        self.status_var.set(message)
        self.status_lbl.config(fg=color_map.get(kind, MUTED), font=("Segoe UI Semibold", 9))

        def reset():
            self._status_reset_id = None
            if not self.winfo_exists():
                return
            uname = self.app.current_user["username"] if self.app.current_user else "pantry"
            self.status_var.set(f"Connected to MySQL · Signed in as @{uname}")
            self.status_lbl.config(fg=MUTED, font=("Segoe UI", 9))

        self._status_reset_id = self.after(duration_ms, reset)

    def _build_header(self):
        top = tk.Frame(self, bg=ESPRESSO_BAR, height=58)
        top.grid(row=0, column=0, sticky="ew")
        top.grid_propagate(False)
        top.grid_columnconfigure(1, weight=1)

        brand = tk.Frame(top, bg=ESPRESSO_BAR)
        brand.grid(row=0, column=0, sticky="w", padx=(24, 24), pady=12)
        tk.Label(
            brand, text="PANTRYPULSE", bg=AMBER_PRIMARY, fg=WHITE,
            font=("Segoe UI Bold", 10), padx=9, pady=3,
        ).pack(side="left")
        tk.Label(
            brand, text="Snacks & Beverages", bg=ESPRESSO_BAR, fg="#E7E5E4",
            font=("Segoe UI Semibold", 11), padx=10,
        ).pack(side="left")

        tabs = tk.Frame(top, bg=ESPRESSO_BAR)
        tabs.grid(row=0, column=1, sticky="w", pady=10)

        self.nav_buttons = {}
        for key, label in [
            ("products", "Snacks & Drinks"),
            ("movements", "Sales & Restocks"),
            ("suppliers", "Suppliers"),
        ]:
            btn = tk.Button(
                tabs,
                text=label,
                font=("Segoe UI Semibold", 9),
                relief="flat",
                bd=0,
                cursor="hand2",
                padx=15,
                pady=7,
                command=lambda k=key: self.switch_tab(k),
            )
            btn.pack(side="left", padx=(0, 6))
            self.nav_buttons[key] = btn

        actions = tk.Frame(top, bg=ESPRESSO_BAR)
        actions.grid(row=0, column=2, sticky="e", padx=(12, 24), pady=12)

        tk.Button(
            actions,
            text="+ Log Sale",
            bg=AMBER_PRIMARY,
            fg=WHITE,
            activebackground=AMBER_HOVER,
            activeforeground=WHITE,
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Segoe UI Bold", 8),
            padx=12,
            pady=5,
            command=lambda: open_movement_modal(self.app, self.app, "SALE", self._selected_product_id),
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            actions,
            text="+ Restock",
            bg=COBALT_RESTOCK,
            fg=WHITE,
            activebackground=COBALT_HOVER,
            activeforeground=WHITE,
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Segoe UI Bold", 8),
            padx=12,
            pady=5,
            command=lambda: open_movement_modal(self.app, self.app, "RESTOCK", self._selected_product_id),
        ).pack(side="left", padx=(0, 10))

        tk.Button(
            actions,
            text="CSV",
            bg=ESPRESSO_HOVER,
            fg=WHITE,
            activebackground="#44403C",
            activeforeground=WHITE,
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Segoe UI Semibold", 8),
            padx=9,
            pady=5,
            command=self._trigger_export,
        ).pack(side="left", padx=(0, 6))

        tk.Button(
            actions,
            text="Sign Out",
            bg=ALERT_RED,
            fg=WHITE,
            activebackground="#B91C1C",
            activeforeground=WHITE,
            relief="flat",
            bd=0,
            cursor="hand2",
            font=("Segoe UI Semibold", 8),
            padx=10,
            pady=5,
            command=self.app.show_auth_screen,
        ).pack(side="left")

    def _build_kpi_cards(self):
        row = tk.Frame(self, bg=PAGE_BG, padx=24, pady=14)
        row.grid(row=1, column=0, sticky="ew")

        self.kpi_vars = {}
        cards = [
            ("total_units", "UNITS ON HAND", INK, AMBER_PRIMARY),
            ("expiring_items", "EXPIRING / EXPIRED", ALERT_RED, ALERT_RED),
            ("low_stock", "LOW / OUT OF STOCK", WARN_AMBER, COBALT_RESTOCK),
            ("sales_revenue", "GROSS SNACK SALES", SUCCESS_GREEN, SUCCESS_GREEN),
        ]
        for idx, (key, title, val_col, bar_col) in enumerate(cards):
            row.grid_columnconfigure(idx, weight=1, uniform="kpi")
            card = tk.Frame(row, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
            card.grid(row=0, column=idx, sticky="ew", padx=(0 if idx == 0 else 6, 0 if idx == 3 else 6))
            tk.Frame(card, bg=bar_col, height=3).pack(fill="x")
            tk.Label(card, text=title, bg=WHITE, fg=MUTED, font=("Segoe UI Semibold", 8)).pack(
                anchor="w", padx=14, pady=(8, 2)
            )
            var = tk.StringVar(value="0")
            self.kpi_vars[key] = var
            tk.Label(card, textvariable=var, bg=WHITE, fg=val_col, font=("Segoe UI Bold", 17)).pack(
                anchor="w", padx=14, pady=(0, 10)
            )

    def _build_alert_strip(self):
        wrap = tk.Frame(self, bg=PAGE_BG, padx=24)
        wrap.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        wrap.grid_columnconfigure(0, weight=1)

        self.alert_frame = tk.Frame(
            wrap, bg=WARN_BG, highlightbackground=AMBER_PRIMARY, highlightthickness=1, padx=14, pady=8
        )
        self.alert_frame.grid(row=0, column=0, sticky="ew")
        self.alert_var = tk.StringVar(value="Checking shelf-life and stock levels...")
        self.alert_lbl = tk.Label(
            self.alert_frame, textvariable=self.alert_var, bg=WARN_BG, fg=WARN_AMBER,
            font=("Segoe UI Semibold", 9), anchor="w",
        )
        self.alert_lbl.pack(fill="x")

    def _build_main_panel(self):
        panel = tk.Frame(self, bg=PAGE_BG, padx=24)
        panel.grid(row=3, column=0, sticky="nsew")
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(0, weight=1)

        self.content = tk.Frame(panel, bg=PAGE_BG)
        self.content.grid(row=0, column=0, sticky="nsew")
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(0, weight=1)

        footer = tk.Frame(self, bg=WHITE, highlightbackground=LINE, highlightthickness=1, padx=24, pady=6)
        footer.grid(row=4, column=0, sticky="ew", pady=(10, 0))
        self.status_var = tk.StringVar(value="Ready.")
        self.status_lbl = tk.Label(
            footer, textvariable=self.status_var, bg=WHITE, fg=MUTED, font=("Segoe UI", 9), anchor="w"
        )
        self.status_lbl.pack(side="left")

        ttk.Button(footer, text="Refresh Data", command=self.refresh_data).pack(side="right")

    def _trigger_export(self):
        if callable(self._active_export_fn):
            self._active_export_fn()

    def _export_rows_to_csv(self, default_name, headers, rows):
        if not rows:
            messagebox.showinfo("Nothing to Export", "There are no visible rows to export.")
            return
        path = filedialog.asksaveasfilename(
            parent=self.app,
            title="Export Table to CSV",
            defaultextension=".csv",
            initialfile=f"{default_name}_{date.today().isoformat()}.csv",
            filetypes=[("CSV Spreadsheet", "*.csv"), ("All Files", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(headers)
                writer.writerows(rows)
            self.flash_status(f"Exported {len(rows)} row(s) to CSV.", kind="success")
        except OSError as err:
            messagebox.showerror("Export Failed", str(err), parent=self.app)

    def refresh_data(self, flash_msg=None, flash_kind="success"):
        if not self.app.current_user:
            return
        try:
            self.app.data = db.fetch_all(self.app.current_user["id"])
            products = self.app.data["products"]
            movements = self.app.data["movements"]

            total_units = sum(int(p["stock_qty"]) for p in products)
            exp_list = [p for p in products if p["expiry_status"] in ("Expired", "Expiring Soon")]
            low_list = [p for p in products if p["stock_status"] in ("Low Stock", "Out of Stock")]
            sales_rev = sum(m["total_amount"] for m in movements if m["movement_type"] == "SALE")

            self.kpi_vars["total_units"].set(str(total_units))
            self.kpi_vars["expiring_items"].set(str(len(exp_list)))
            self.kpi_vars["low_stock"].set(str(len(low_list)))
            self.kpi_vars["sales_revenue"].set(f"${sales_rev:,.2f}")

            alerts = []
            for p in exp_list[:3]:
                alerts.append(f"{p['name']} [{p['sku_code']}] ({p['expiry_status']}: {p['expiry_date']})")
            for p in low_list[:3]:
                alerts.append(f"{p['name']} [{p['sku_code']}] ({p['stock_qty']} left)")

            if alerts:
                self.alert_frame.config(bg=ALERT_BG, highlightbackground=ALERT_BORDER)
                self.alert_lbl.config(bg=ALERT_BG, fg=ALERT_RED)
                self.alert_var.set("Attention Needed:  " + "   •   ".join(alerts))
            else:
                self.alert_frame.config(bg=WHITE, highlightbackground=LINE)
                self.alert_lbl.config(bg=WHITE, fg=SUCCESS_GREEN)
                self.alert_var.set("All snacks and beverages are fresh and adequately stocked.")

            self.switch_tab(self.active_tab, preserve_filters=True)
            if flash_msg:
                self.flash_status(flash_msg, kind=flash_kind)
            elif self._status_reset_id is None:
                self.status_var.set(f"Connected to MySQL · Signed in as @{self.app.current_user['username']}")
                self.status_lbl.config(fg=MUTED, font=("Segoe UI", 9))
        except db.TrackerError as err:
            self.status_var.set(str(err))
            self.status_lbl.config(fg=ALERT_RED)

    def switch_tab(self, tab_key, preserve_filters=False):
        self.cleanup()
        self._selected_product_id = None
        if not preserve_filters:
            self.search_var.set("")
            self.product_filter_var.set("All Items")
            self.movement_filter_var.set("All Movements")
            self.supplier_filter_var.set("All Suppliers")
        self.active_tab = tab_key

        for k, btn in self.nav_buttons.items():
            if k == tab_key:
                btn.config(bg=AMBER_PRIMARY, fg=WHITE, activebackground=AMBER_HOVER, activeforeground=WHITE)
            else:
                btn.config(bg=ESPRESSO_BAR, fg="#D6D3D1", activebackground=ESPRESSO_HOVER, activeforeground=WHITE)

        for w in self.content.winfo_children():
            w.destroy()

        if tab_key == "products":
            self._render_products_tab()
        elif tab_key == "movements":
            self._render_movements_tab()
        elif tab_key == "suppliers":
            self._render_suppliers_tab()

    def _make_table(self, parent, cols, headings, col_specs=None, numeric_cols=()):
        container = tk.Frame(parent, bg=WHITE)
        container.grid_columnconfigure(0, weight=1)
        container.grid_rowconfigure(0, weight=1)

        tree = ttk.Treeview(container, columns=cols, show="headings", selectmode="browse")
        vsb = ttk.Scrollbar(container, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=vsb.set)

        tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")

        tree.tag_configure("odd", background=ZEBRA_ROW)
        tree.tag_configure("even", background=WHITE)

        sort_state = {"col": None, "reverse": False}

        def sort_by(col_id):
            reverse = (sort_state["col"] == col_id) and (not sort_state["reverse"])
            sort_state["col"] = col_id
            sort_state["reverse"] = reverse

            items = [(tree.set(iid, col_id), iid) for iid in tree.get_children("")]

            def key_fn(pair):
                raw = (pair[0] or "").strip()
                if col_id in numeric_cols:
                    cleaned = raw.replace("$", "").replace(",", "")
                    try:
                        return (0, float(cleaned))
                    except ValueError:
                        return (1, 0.0)
                return (0, raw.lower())

            items.sort(key=key_fn, reverse=reverse)
            for index, (_val, iid) in enumerate(items):
                tree.move(iid, "", index)
                existing_tags = [t for t in tree.item(iid, "tags") if t not in ("odd", "even")]
                zebra = "odd" if index % 2 else "even"
                tree.item(iid, tags=tuple([zebra] + existing_tags))

            for c_name, h_label in zip(cols, headings):
                arrow = (" ▼" if reverse else " ▲") if c_name == col_id else ""
                tree.heading(c_name, text=f"{h_label}{arrow}")

        for idx, (c, h) in enumerate(zip(cols, headings)):
            if col_specs and idx < len(col_specs):
                width, minwidth, stretch, anchor = col_specs[idx]
            else:
                width, minwidth, stretch, anchor = (120, 60, True, "w")
            tree.heading(c, text=h, anchor=anchor, command=lambda col_name=c: sort_by(col_name))
            tree.column(c, width=width, minwidth=minwidth, stretch=stretch, anchor=anchor)

        tree.container = container
        return tree

    # ------------------------------------------------------------------
    # TAB 1: SNACKS & BEVERAGES CATALOG
    # ------------------------------------------------------------------
    def _render_products_tab(self):
        products = self.app.data["products"]
        card = tk.Frame(self.content, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        card.grid(row=0, column=0, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, weight=1)

        toolbar = tk.Frame(card, bg=WHITE, padx=16, pady=12)
        toolbar.grid(row=0, column=0, sticky="ew")
        toolbar.grid_columnconfigure(1, weight=1)

        tk.Label(toolbar, text="Snacks & Beverages Catalog", bg=WHITE, fg=INK, font=("Segoe UI Bold", 12)).grid(
            row=0, column=0, sticky="w", padx=(0, 14)
        )
        search_e = tk.Entry(
            toolbar, textvariable=self.search_var, font=("Segoe UI", 9),
            bg=INPUT_BG, fg=INK, insertbackground=INK, relief="solid", bd=1,
        )
        search_e.grid(row=0, column=1, sticky="ew", ipady=4, padx=(0, 8))

        filter_cb = ttk.Combobox(
            toolbar,
            textvariable=self.product_filter_var,
            values=["All Items", "In Stock", "Low Stock", "Out of Stock", "Expiring Soon", "Expired"] + CATEGORIES,
            state="readonly",
            width=18,
        )
        filter_cb.grid(row=0, column=2, padx=(0, 8))

        ttk.Button(
            toolbar,
            text="+ Add Snack / Drink",
            style="Primary.TButton",
            command=lambda: open_product_modal(self.app, self.app),
        ).grid(row=0, column=3)

        tk.Frame(card, bg=LINE, height=1).grid(row=1, column=0, sticky="ew")

        cols = (
            "id", "sku_code", "name", "category", "unit_size",
            "cost_price", "sell_price", "stock_qty", "stock_status", "expiry_date", "expiry_status",
        )
        headings = [
            "#", "SKU", "Product Name", "Category", "Pack Size",
            "Cost", "Sell Price", "Stock", "Stock Status", "Expiry Date", "Freshness",
        ]
        col_specs = [
            (38, 32, False, "w"),
            (80, 70, False, "w"),
            (205, 135, True, "w"),
            (125, 95, False, "w"),
            (95, 75, False, "w"),
            (68, 58, False, "e"),
            (76, 65, False, "e"),
            (58, 48, False, "center"),
            (95, 80, False, "w"),
            (92, 82, False, "w"),
            (98, 82, False, "w"),
        ]
        tree = self._make_table(
            card, cols, headings, col_specs=col_specs,
            numeric_cols=("id", "cost_price", "sell_price", "stock_qty"),
        )
        tree.tag_configure("danger", background=ALERT_BG, foreground=ALERT_RED)
        tree.tag_configure("warn", background=WARN_BG, foreground=WARN_AMBER)
        tree.tag_configure("ok", foreground=SUCCESS_GREEN)
        tree.container.grid(row=2, column=0, sticky="nsew")

        def on_select(_=None):
            sel = tree.selection()
            self._selected_product_id = int(sel[0]) if sel else None

        tree.bind("<<TreeviewSelect>>", on_select)

        visible_rows_cache = []

        def populate(*_):
            if not tree.winfo_exists():
                return
            try:
                visible_rows_cache.clear()
                q = self.search_var.get().strip().lower()
                flt = self.product_filter_var.get()
                for row in tree.get_children():
                    tree.delete(row)
                idx = 0
                for p in products:
                    if flt in ("In Stock", "Low Stock", "Out of Stock") and p["stock_status"] != flt:
                        continue
                    if flt in ("Expiring Soon", "Expired") and p["expiry_status"] != flt:
                        continue
                    if flt in CATEGORIES and p["category"] != flt:
                        continue
                    hay = (
                        f"{p['sku_code']} {p['name']} {p['category']} {p['unit_size']} "
                        f"{p['supplier_name']} {p['stock_status']} {p['expiry_status']}"
                    ).lower()
                    if q and q not in hay:
                        continue

                    row_tags = ["odd" if idx % 2 else "even"]
                    if p["stock_status"] == "Out of Stock" or p["expiry_status"] == "Expired":
                        row_tags.append("danger")
                    elif p["stock_status"] == "Low Stock" or p["expiry_status"] == "Expiring Soon":
                        row_tags.append("warn")
                    else:
                        row_tags.append("ok")

                    vals = [
                        p["id"],
                        p["sku_code"],
                        p["name"],
                        p["category"],
                        p["unit_size"],
                        f"${p['cost_price']:,.2f}",
                        f"${p['sell_price']:,.2f}",
                        p["stock_qty"],
                        p["stock_status"],
                        p.get("expiry_date") or "—",
                        p["expiry_status"],
                    ]
                    tree.insert("", "end", iid=str(p["id"]), tags=tuple(row_tags), values=vals)
                    visible_rows_cache.append(vals)
                    idx += 1
            except tk.TclError:
                pass

        self._active_export_fn = lambda: self._export_rows_to_csv("pantrypulse_catalog", headings, visible_rows_cache)
        self._search_trace_id = self.search_var.trace_add("write", populate)
        filter_cb.bind("<<ComboboxSelected>>", populate)
        populate()

        bar = tk.Frame(card, bg=ZEBRA_ROW, highlightbackground=LINE, highlightthickness=1, padx=14, pady=9)
        bar.grid(row=3, column=0, sticky="ew")

        def get_sel():
            sel = tree.selection()
            if not sel:
                messagebox.showinfo("Select Item", "Select a snack or beverage row first.")
                return None
            return next((x for x in products if str(x["id"]) == sel[0]), None)

        def on_sale():
            item = get_sel()
            open_movement_modal(self.app, self.app, "SALE", item["id"] if item else None)

        def on_restock():
            item = get_sel()
            open_movement_modal(self.app, self.app, "RESTOCK", item["id"] if item else None)

        def on_edit():
            item = get_sel()
            if item:
                open_product_modal(self.app, self.app, edit_product=item)

        def on_del():
            item = get_sel()
            if item and messagebox.askyesno("Delete Item", f"Delete '{item['name']}' from catalog?"):
                try:
                    db.delete_product(self.app.current_user["id"], item["id"])
                    self.refresh_data(flash_msg=f"Deleted '{item['name']}'.", flash_kind="info")
                except db.TrackerError as err:
                    messagebox.showerror("Error", str(err))

        tree.bind("<Double-1>", lambda _e: on_edit())
        ttk.Button(bar, text="Record Sale", style="Primary.TButton", command=on_sale).pack(side="left")
        ttk.Button(bar, text="Restock Batch", style="Restock.TButton", command=on_restock).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Edit Item", command=on_edit).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="Delete", style="Danger.TButton", command=on_del).pack(side="right")

    # ------------------------------------------------------------------
    # TAB 2: SALES, RESTOCKS & SPOILAGE LEDGER
    # ------------------------------------------------------------------
    def _render_movements_tab(self):
        movements = self.app.data["movements"]
        card = tk.Frame(self.content, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        card.grid(row=0, column=0, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, weight=1)

        toolbar = tk.Frame(card, bg=WHITE, padx=16, pady=12)
        toolbar.grid(row=0, column=0, sticky="ew")
        toolbar.grid_columnconfigure(1, weight=1)

        tk.Label(toolbar, text="Sales, Restocks & Spoilage Log", bg=WHITE, fg=INK, font=("Segoe UI Bold", 12)).grid(
            row=0, column=0, sticky="w", padx=(0, 14)
        )
        search_e = tk.Entry(
            toolbar, textvariable=self.search_var, font=("Segoe UI", 9),
            bg=INPUT_BG, fg=INK, insertbackground=INK, relief="solid", bd=1,
        )
        search_e.grid(row=0, column=1, sticky="ew", ipady=4, padx=(0, 8))

        filter_cb = ttk.Combobox(
            toolbar,
            textvariable=self.movement_filter_var,
            values=["All Movements", "SALE", "RESTOCK", "SPOILAGE"],
            state="readonly",
            width=18,
        )
        filter_cb.grid(row=0, column=2, padx=(0, 8))

        ttk.Button(
            toolbar,
            text="+ New Entry",
            style="Primary.TButton",
            command=lambda: open_movement_modal(self.app, self.app, "SALE"),
        ).grid(row=0, column=3)

        tk.Frame(card, bg=LINE, height=1).grid(row=1, column=0, sticky="ew")

        cols = (
            "id", "movement_date", "movement_type", "product", "supplier",
            "qty", "unit_price", "total_amount", "reference_note",
        )
        headings = [
            "#", "Date", "Type", "Snack / Beverage [SKU]", "Supplier",
            "Qty", "Unit Price", "Total", "Reference / Notes",
        ]
        col_specs = [
            (38, 32, False, "w"),
            (92, 82, False, "w"),
            (88, 76, False, "w"),
            (225, 145, True, "w"),
            (155, 105, True, "w"),
            (55, 45, False, "center"),
            (80, 70, False, "e"),
            (85, 75, False, "e"),
            (190, 120, True, "w"),
        ]
        tree = self._make_table(
            card, cols, headings, col_specs=col_specs,
            numeric_cols=("id", "qty", "unit_price", "total_amount"),
        )
        tree.tag_configure("sale", foreground=SUCCESS_GREEN)
        tree.tag_configure("restock", foreground=COBALT_RESTOCK)
        tree.tag_configure("spoilage", background=ALERT_BG, foreground=ALERT_RED)
        tree.container.grid(row=2, column=0, sticky="nsew")

        visible_rows_cache = []

        def populate(*_):
            if not tree.winfo_exists():
                return
            try:
                visible_rows_cache.clear()
                q = self.search_var.get().strip().lower()
                flt = self.movement_filter_var.get()
                for row in tree.get_children():
                    tree.delete(row)
                idx = 0
                for m in movements:
                    if flt != "All Movements" and m["movement_type"] != flt:
                        continue
                    hay = (
                        f"{m['sku_code']} {m['product_name']} {m['movement_type']} "
                        f"{m['supplier_name']} {m.get('reference_note') or ''}"
                    ).lower()
                    if q and q not in hay:
                        continue

                    row_tags = ["odd" if idx % 2 else "even"]
                    if m["movement_type"] == "SALE":
                        row_tags.append("sale")
                    elif m["movement_type"] == "RESTOCK":
                        row_tags.append("restock")
                    else:
                        row_tags.append("spoilage")

                    vals = [
                        m["id"],
                        m["movement_date"],
                        m["movement_type"],
                        f"{m['product_name']} [{m['sku_code']}]",
                        m["supplier_name"],
                        m["qty"],
                        f"${m['unit_price']:,.2f}",
                        f"${m['total_amount']:,.2f}",
                        m.get("reference_note") or "—",
                    ]
                    tree.insert("", "end", iid=str(m["id"]), tags=tuple(row_tags), values=vals)
                    visible_rows_cache.append(vals)
                    idx += 1
            except tk.TclError:
                pass

        self._active_export_fn = lambda: self._export_rows_to_csv("pantrypulse_movements", headings, visible_rows_cache)
        self._search_trace_id = self.search_var.trace_add("write", populate)
        filter_cb.bind("<<ComboboxSelected>>", populate)
        populate()

        bar = tk.Frame(card, bg=ZEBRA_ROW, highlightbackground=LINE, highlightthickness=1, padx=14, pady=9)
        bar.grid(row=3, column=0, sticky="ew")

        def get_sel():
            sel = tree.selection()
            if not sel:
                messagebox.showinfo("Select Record", "Select a stock movement row first.")
                return None
            return next((x for x in movements if str(x["id"]) == sel[0]), None)

        def on_edit():
            mov = get_sel()
            if mov:
                open_edit_movement_note_modal(self.app, self.app, mov)

        def on_del():
            mov = get_sel()
            if mov and messagebox.askyesno(
                "Reverse & Delete Entry",
                f"Delete {mov['movement_type']} #{mov['id']} and reverse its stock adjustment?",
            ):
                try:
                    db.delete_movement(self.app.current_user["id"], mov["id"])
                    self.refresh_data(flash_msg=f"Reversed & deleted movement #{mov['id']}.", flash_kind="info")
                except db.TrackerError as err:
                    messagebox.showerror("Error", str(err))

        tree.bind("<Double-1>", lambda _e: on_edit())
        ttk.Button(bar, text="Edit Note", command=on_edit).pack(side="left")
        ttk.Button(bar, text="Reverse & Delete", style="Danger.TButton", command=on_del).pack(side="right")

    # ------------------------------------------------------------------
    # TAB 3: SUPPLIERS & DISTRIBUTORS
    # ------------------------------------------------------------------
    def _render_suppliers_tab(self):
        suppliers = self.app.data["suppliers"]
        card = tk.Frame(self.content, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        card.grid(row=0, column=0, sticky="nsew")
        card.grid_columnconfigure(0, weight=1)
        card.grid_rowconfigure(2, weight=1)

        toolbar = tk.Frame(card, bg=WHITE, padx=16, pady=12)
        toolbar.grid(row=0, column=0, sticky="ew")
        toolbar.grid_columnconfigure(1, weight=1)

        tk.Label(toolbar, text="Snack & Beverage Suppliers", bg=WHITE, fg=INK, font=("Segoe UI Bold", 12)).grid(
            row=0, column=0, sticky="w", padx=(0, 14)
        )
        search_e = tk.Entry(
            toolbar, textvariable=self.search_var, font=("Segoe UI", 9),
            bg=INPUT_BG, fg=INK, insertbackground=INK, relief="solid", bd=1,
        )
        search_e.grid(row=0, column=1, sticky="ew", ipady=4, padx=(0, 8))

        filter_cb = ttk.Combobox(
            toolbar,
            textvariable=self.supplier_filter_var,
            values=["All Suppliers", "With Active Items", "No Items Assigned"],
            state="readonly",
            width=18,
        )
        filter_cb.grid(row=0, column=2, padx=(0, 8))

        ttk.Button(
            toolbar,
            text="+ Add Supplier",
            style="Primary.TButton",
            command=lambda: open_supplier_modal(self.app, self.app),
        ).grid(row=0, column=3)

        tk.Frame(card, bg=LINE, height=1).grid(row=1, column=0, sticky="ew")

        cols = (
            "id", "supplier_code", "company_name", "category_focus",
            "contact_person", "contact_info", "linked_products", "total_restocked_value",
        )
        headings = [
            "#", "Code", "Supplier Company", "Specialty",
            "Account Rep", "Phone / Email", "Items", "Total Restocked",
        ]
        col_specs = [
            (38, 32, False, "w"),
            (80, 70, False, "w"),
            (205, 140, True, "w"),
            (150, 105, True, "w"),
            (130, 95, False, "w"),
            (185, 125, True, "w"),
            (60, 48, False, "center"),
            (110, 85, False, "e"),
        ]
        tree = self._make_table(
            card, cols, headings, col_specs=col_specs,
            numeric_cols=("id", "linked_products", "total_restocked_value"),
        )
        tree.container.grid(row=2, column=0, sticky="nsew")

        visible_rows_cache = []

        def populate(*_):
            if not tree.winfo_exists():
                return
            try:
                visible_rows_cache.clear()
                q = self.search_var.get().strip().lower()
                flt = self.supplier_filter_var.get()
                for row in tree.get_children():
                    tree.delete(row)
                idx = 0
                for s in suppliers:
                    linked = int(s["linked_products"] or 0)
                    if flt == "With Active Items" and linked <= 0:
                        continue
                    if flt == "No Items Assigned" and linked > 0:
                        continue
                    c_pair = _format_contact_pair(s.get("phone"), s.get("email"))
                    hay = (
                        f"{s['supplier_code']} {s['company_name']} {s['category_focus']} "
                        f"{s.get('contact_person') or ''} {c_pair}"
                    ).lower()
                    if q and q not in hay:
                        continue

                    row_tags = ["odd" if idx % 2 else "even"]
                    vals = [
                        s["id"],
                        s["supplier_code"],
                        s["company_name"],
                        s["category_focus"],
                        s.get("contact_person") or "—",
                        c_pair,
                        linked,
                        f"${s['total_restocked_value']:,.2f}",
                    ]
                    tree.insert("", "end", iid=str(s["id"]), tags=tuple(row_tags), values=vals)
                    visible_rows_cache.append(vals)
                    idx += 1
            except tk.TclError:
                pass

        self._active_export_fn = lambda: self._export_rows_to_csv("pantrypulse_suppliers", headings, visible_rows_cache)
        self._search_trace_id = self.search_var.trace_add("write", populate)
        filter_cb.bind("<<ComboboxSelected>>", populate)
        populate()

        bar = tk.Frame(card, bg=ZEBRA_ROW, highlightbackground=LINE, highlightthickness=1, padx=14, pady=9)
        bar.grid(row=3, column=0, sticky="ew")

        def get_sel():
            sel = tree.selection()
            if not sel:
                messagebox.showinfo("Select Supplier", "Select a supplier row first.")
                return None
            return next((x for x in suppliers if str(x["id"]) == sel[0]), None)

        def on_edit():
            sup = get_sel()
            if sup:
                open_supplier_modal(self.app, self.app, edit_supplier=sup)

        def on_del():
            sup = get_sel()
            if sup and messagebox.askyesno("Delete Supplier", f"Delete supplier '{sup['company_name']}'?"):
                try:
                    db.delete_supplier(self.app.current_user["id"], sup["id"])
                    self.refresh_data(flash_msg=f"Deleted supplier '{sup['company_name']}'.", flash_kind="info")
                except db.TrackerError as err:
                    messagebox.showerror("Error", str(err))

        tree.bind("<Double-1>", lambda _e: on_edit())
        ttk.Button(bar, text="Edit Supplier", style="Primary.TButton", command=on_edit).pack(side="left")
        ttk.Button(bar, text="Delete", style="Danger.TButton", command=on_del).pack(side="right")