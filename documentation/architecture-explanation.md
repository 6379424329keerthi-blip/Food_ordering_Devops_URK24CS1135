# Architecture, Working and Viva Notes

## 1. What is monolithic architecture?
The whole application is one program, run as one process and deployed together. All 8 features are in `app.py` and share one database. Features talk through normal Python function calls and database tables, not over a network. Example: `place_order()` calls `cart_rows()` directly.

Say: "My frontend, backend logic and features are one Flask application with one shared SQLite database."

## 2. Parts
- Frontend: Jinja2 HTML templates and CSS. Flask builds the HTML on the server.
- Backend: Flask (`app.py`).
- Database: SQLite file `database/food.db`, tables defined in `schema.sql`.

## 3. How one request works
Browser sends request -> `csrf_protect()` checks POST forms -> Flask route matches the URL -> login/admin check -> validation -> SQL query -> template rendered or redirect -> browser shows page.

## 4. Step by step
| Step | What the user does | What happens in code | Table |
|---|---|---|---|
| Start | Run `python app.py` | `init_db()` creates tables and demo data once | all |
| 1 Register/Login | Fills form | Password is hashed; login stores user id in the session cookie | users |
| 2 Restaurants | Opens home page | `home()` reads restaurants; admin can add | restaurants |
| 3 Menu | Opens a restaurant | `menu()` shows items, description, price; admin can add | menu |
| 4 Cart | Add, update, remove | `cart_add`, `cart_update`; quantity 0 removes | cart |
| 5 Order | Enters address | `place_order()` saves order and items, empties cart in one transaction | orders, order_items |
| 6 Payment | Clicks success or failure | `pay()` sets Pending -> Paid or Failed; can retry | orders |
| 7 Tracking | Opens Orders | `order()` shows status | orders |
| 8 Delivery | Admin assigns person | `deliver()`: Placed -> Preparing -> Out for Delivery -> Delivered | orders |

## 5. Errors handled
| Case | Handling |
|---|---|
| Empty name, bad email, short password | Message shown, nothing saved |
| Duplicate email | UNIQUE constraint; `IntegrityError` is caught |
| Wrong login | One common message, so nobody learns which emails exist |
| Page needs login / admin | Redirect to login / error 403 |
| Seeing another user's order | `get_order()` returns 403 |
| Missing restaurant, item or order | 404 |
| Forged form (CSRF) | Token mismatch gives 400 |
| Quantity not 0-20, bad price | Rejected with a message |
| Items from two restaurants | Blocked |
| Empty cart or no address | Order not placed |
| Paying twice | Blocked |
| Delivering unpaid order, or no delivery person | Blocked |
| Crash during order saving | Transaction rolls back |
| SQL injection | `?` parameters, never string joining of user input |

## 6. Problems you may face
Tell the professor only the ones you really faced. Try causing them yourself to learn them.
| Problem | Cause | Fix |
|---|---|---|
| `No module named flask` | Not installed or venv not active | Activate venv, `pip install -r requirements.txt` |
| `TemplateNotFound` | File not inside `templates/` | Keep folder structure |
| 400 on submitting a form | CSRF token missing or old page | Include `{{token}}`, refresh |
| `no such column` after editing schema | Old `food.db` remains | Delete `database/food.db` and restart (data is lost) |
| `database is locked` | Another program is writing to SQLite | Close DB viewers, keep writes short |
| Port 5000 in use | Another app | `flask --app app run --port 5001` |

## 7. Likely questions
- **Why monolithic?** Small project, one developer, easy to build, test and run.
- **Disadvantages?** One bug can affect everything, the whole app is redeployed for any change, and one feature cannot be scaled alone.
- **How would you make it microservices?** Split into user, restaurant, order, payment and delivery services, each with its own database, talking through REST APIs.
- **Why SQLite?** No server needed. For many users I would use MySQL or PostgreSQL.
- **Why hash passwords?** A leaked database does not reveal them. Hashing is one-way, unlike encryption.
- **What is a session?** A signed cookie that remembers the logged-in user. The user can read it but cannot change it without the secret key. Set `SECRET_KEY` in real use.
- **Why copy name and price into order_items?** Old orders must not change if the menu price changes.
- **Why POST for changes?** GET is only for reading.
- **What is a transaction?** All statements succeed together or none do.
- **What is `login_required`?** A decorator: a function that wraps a route and checks login first.
- **Is payment real?** No. It is simulated; a real one would use a payment gateway and verify its response on the server.

## 8. Limitations
No edit/delete for restaurants and menu, no order cancellation, no real payment, no live auto-refresh, development server only.

## 9. Demo order (about 5 minutes)
1. Run the app and show the diagram.
2. Register a customer, log in.
3. Add food, change quantity, place order.
4. Fail payment once, then pay.
5. Log in as admin (use a private window) and move the order to Delivered.
6. Show the customer's order status, then explain `app.py` section by section.
