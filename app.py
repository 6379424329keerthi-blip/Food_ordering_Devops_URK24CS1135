import os, sqlite3, secrets
from functools import wraps
from flask import Flask, g, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-key")
DB = os.path.join(app.root_path, "database", "food.db")

# ---------- Database (shared by all features) ----------
def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(_):
    if "db" in g:
        g.db.close()

def init_db():
    con = sqlite3.connect(DB)
    with open(os.path.join(app.root_path, "database", "schema.sql")) as f:
        con.executescript(f.read())
    if not con.execute("SELECT 1 FROM users").fetchone():
        con.execute("INSERT INTO users(name,email,password,is_admin) VALUES(?,?,?,1)",
                    ("Admin", "admin@food.com", generate_password_hash("admin123")))
        con.execute("INSERT INTO restaurants(name,address) VALUES('Annapoorna','RS Puram')")
        con.executemany("INSERT INTO menu(restaurant_id,name,description,price) VALUES(1,?,?,?)",
                        [("Masala Dosa", "Crisp dosa with potato filling", 90),
                         ("Filter Coffee", "South Indian coffee", 35)])
    con.commit()
    con.close()

# ---------- Security helpers ----------
def login_required(view):
    @wraps(view)
    def wrapped(*a, **k):
        if "uid" not in session:
            flash("Please log in first.")
            return redirect(url_for("login"))
        return view(*a, **k)
    return wrapped

def admin_required(view):
    @wraps(view)
    def wrapped(*a, **k):
        if not session.get("admin"):
            abort(403)
        return view(*a, **k)
    return login_required(wrapped)

@app.before_request
def csrf_protect():
    session.setdefault("csrf", secrets.token_hex(16))
    if request.method == "POST" and request.form.get("csrf") != session["csrf"]:
        abort(400)

# ---------- 1. User management ----------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        f = {k: request.form.get(k, "").strip() for k in ("name", "email", "password", "phone", "address")}
        if not f["name"] or "@" not in f["email"] or len(f["password"]) < 6:
            flash("Enter a name, a valid email and a password of 6+ characters.")
        else:
            try:
                db().execute("INSERT INTO users(name,email,password,phone,address) VALUES(?,?,?,?,?)",
                             (f["name"], f["email"].lower(), generate_password_hash(f["password"]), f["phone"], f["address"]))
                db().commit()
                flash("Registered. Please log in.")
                return redirect(url_for("login"))
            except sqlite3.IntegrityError:
                flash("That email is already registered.")
    return render_template("auth.html", mode="register", user=None)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE email=?", (request.form.get("email", "").lower().strip(),)).fetchone()
        if u and check_password_hash(u["password"], request.form.get("password", "")):
            session.clear()
            session.update(uid=u["id"], admin=bool(u["is_admin"]))
            return redirect(url_for("home"))
        flash("Wrong email or password.")
    return render_template("auth.html", mode="login", user=None)

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if name:
            db().execute("UPDATE users SET name=?,phone=?,address=? WHERE id=?",
                         (name, request.form.get("phone"), request.form.get("address"), session["uid"]))
            db().commit()
            flash("Profile saved.")
        else:
            flash("Name cannot be empty.")
    u = db().execute("SELECT * FROM users WHERE id=?", (session["uid"],)).fetchone()
    return render_template("auth.html", mode="profile", user=u)

# ---------- 2 & 3. Restaurants and menu ----------
@app.route("/")
def home():
    rows = db().execute("SELECT * FROM restaurants").fetchall()
    return render_template("home.html", restaurants=rows)

@app.route("/restaurant/<int:rid>")
def menu(rid):
    r = db().execute("SELECT * FROM restaurants WHERE id=?", (rid,)).fetchone() or abort(404)
    items = db().execute("SELECT * FROM menu WHERE restaurant_id=?", (rid,)).fetchall()
    return render_template("menu.html", r=r, items=items)

@app.route("/admin/restaurant", methods=["POST"])
@admin_required
def add_restaurant():
    name, address = request.form.get("name", "").strip(), request.form.get("address", "").strip()
    if name and address:
        db().execute("INSERT INTO restaurants(name,address) VALUES(?,?)", (name, address))
        db().commit()
    else:
        flash("Name and address are required.")
    return redirect(url_for("home"))

@app.route("/admin/menu/<int:rid>", methods=["POST"])
@admin_required
def add_item(rid):
    db().execute("SELECT 1 FROM restaurants WHERE id=?", (rid,)).fetchone() or abort(404)
    name = request.form.get("name", "").strip()
    price = request.form.get("price", type=float)
    if name and price and 0 < price < 100000:
        db().execute("INSERT INTO menu(restaurant_id,name,description,price) VALUES(?,?,?,?)",
                     (rid, name, request.form.get("description", ""), price))
        db().commit()
    else:
        flash("Enter a name and a positive price.")
    return redirect(url_for("menu", rid=rid))

# ---------- 4. Shopping cart ----------
def cart_rows():
    return db().execute("""SELECT m.id, m.name, m.price, m.restaurant_id, c.qty, m.price*c.qty AS total
        FROM cart c JOIN menu m ON m.id=c.item_id WHERE c.user_id=?""", (session["uid"],)).fetchall()

@app.route("/cart")
@login_required
def cart():
    rows = cart_rows()
    return render_template("cart.html", rows=rows, total=sum(r["total"] for r in rows))

@app.route("/cart/add/<int:item_id>", methods=["POST"])
@login_required
def cart_add(item_id):
    item = db().execute("SELECT * FROM menu WHERE id=?", (item_id,)).fetchone() or abort(404)
    if any(r["restaurant_id"] != item["restaurant_id"] for r in cart_rows()):
        flash("Your cart has another restaurant's food. Empty it first.")
    else:
        db().execute("""INSERT INTO cart(user_id,item_id,qty) VALUES(?,?,1)
            ON CONFLICT(user_id,item_id) DO UPDATE SET qty=MIN(qty+1,20)""", (session["uid"], item_id))
        db().commit()
        flash(f"{item['name']} added to cart.")
    return redirect(url_for("menu", rid=item["restaurant_id"]))

@app.route("/cart/update/<int:item_id>", methods=["POST"])
@login_required
def cart_update(item_id):
    qty = request.form.get("qty", type=int)
    if qty is None or not 0 <= qty <= 20:
        flash("Quantity must be 0 to 20.")
    else:
        if qty == 0:
            db().execute("DELETE FROM cart WHERE user_id=? AND item_id=?", (session["uid"], item_id))
        else:
            db().execute("UPDATE cart SET qty=? WHERE user_id=? AND item_id=?", (qty, session["uid"], item_id))
        db().commit()
    return redirect(url_for("cart"))

# ---------- 5. Order management ----------
def get_order(oid):
    o = db().execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone() or abort(404)
    if o["user_id"] != session["uid"] and not session.get("admin"):
        abort(403)
    return o

@app.route("/order/place", methods=["POST"])
@login_required
def place_order():
    address = request.form.get("address", "").strip()
    rows = cart_rows()
    if not rows or not address:
        flash("Add food to the cart and enter a delivery address.")
        return redirect(url_for("cart"))
    with db() as con:  # one transaction: all saved, or nothing
        oid = con.execute("INSERT INTO orders(user_id,address,total) VALUES(?,?,?)",
                          (session["uid"], address, sum(r["total"] for r in rows))).lastrowid
        con.executemany("INSERT INTO order_items(order_id,name,price,qty) VALUES(?,?,?,?)",
                        [(oid, r["name"], r["price"], r["qty"]) for r in rows])
        con.execute("DELETE FROM cart WHERE user_id=?", (session["uid"],))
    return redirect(url_for("order", oid=oid))

# ---------- 7. Order tracking ----------
@app.route("/orders")
@login_required
def orders():
    sql = "SELECT * FROM orders" + ("" if session["admin"] else " WHERE user_id=?") + " ORDER BY id DESC"
    rows = db().execute(sql, () if session["admin"] else (session["uid"],)).fetchall()
    return render_template("orders.html", orders=rows)

@app.route("/order/<int:oid>")
@login_required
def order(oid):
    o = get_order(oid)
    items = db().execute("SELECT * FROM order_items WHERE order_id=?", (oid,)).fetchall()
    return render_template("order.html", o=o, items=items)

# ---------- 6. Simulated payment ----------
@app.route("/order/<int:oid>/pay", methods=["POST"])
@login_required
def pay(oid):
    o = get_order(oid)
    result = request.form.get("result")
    if o["payment"] == "Paid":
        flash("This order is already paid.")
    elif result in ("success", "fail"):
        status = "Paid" if result == "success" else "Failed"
        db().execute("UPDATE orders SET payment=? WHERE id=?", (status, oid))
        db().commit()
        flash(f"Payment status: {status}")
    return redirect(url_for("order", oid=oid))

# ---------- 8. Delivery management ----------
NEXT = {"Placed": "Preparing", "Preparing": "Out for Delivery", "Out for Delivery": "Delivered"}

@app.route("/order/<int:oid>/deliver", methods=["POST"])
@admin_required
def deliver(oid):
    o = get_order(oid)
    agent = request.form.get("agent", "").strip() or o["agent"]
    phone = request.form.get("phone", "").strip() or o["agent_phone"]
    new = NEXT.get(o["status"])
    if o["payment"] != "Paid":
        flash("Payment is not complete.")
    elif not new:
        flash("Order is already delivered.")
    elif new == "Out for Delivery" and not (agent and phone):
        flash("Assign a delivery person and phone first.")
    else:
        db().execute("UPDATE orders SET status=?,agent=?,agent_phone=? WHERE id=?", (new, agent, phone, oid))
        db().commit()
    return redirect(url_for("order", oid=oid))

@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(500)
def error_page(e):
    return render_template("error.html", e=e), e.code

init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
