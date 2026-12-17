import sqlite3

from server import APIError, by_id, choice_field, find_one, integer_field, rows, string_field


PRODUCT_CATEGORIES = ("Kitchen", "Workspace", "Living")
POST_CATEGORIES = ("Design", "Culture", "Technology", "Life")
ORDER_STATES = ("Placed", "Processing", "Shipped", "Delivered")
PRODUCTS = [
    ("Everyday stoneware mug", "A glazed stoneware mug for coffee, tea, and slow mornings.", "Kitchen", 2400, 28, 1),
    ("Softbound notebook", "An A5 notebook with smooth ruled paper and a linen cover.", "Workspace", 1600, 35, 2),
    ("Cedar glass candle", "A warm cedar and amber candle in reusable dark glass.", "Living", 3200, 18, 3),
    ("Ribbed linen towel", "A soft, absorbent tea towel made from washed natural linen.", "Kitchen", 1800, 30, 4),
    ("Oak pencil tray", "A low-profile solid oak tray for pens and everyday essentials.", "Workspace", 2800, 15, 5),
    ("Sculptural bud vase", "A matte ceramic bud vase for a single stem or dried flowers.", "Living", 3600, 12, 6),
]
POSTS = [
    ("The case for a slower inbox",
     "What changes when the inbox becomes a place you visit instead of a place you live?",
     "I used to keep my inbox open alongside everything else. The tab gave each new message the same importance, whether it was an invitation, a question, or a delivery update. Nothing terrible happened. It simply became harder to think for more than a few minutes at a time.\n\nFor a week I tried checking messages at two deliberate points in the day. In the morning I responded to what was blocking someone else. In the afternoon I collected anything that needed more thought. I kept a separate channel open for genuinely urgent work.\n\nThe experiment gave me back something small and useful: the ability to finish a thought before I chose my next one. The best inbox habit might be learning when to close it.",
     "Technology"),
    ("Designing a corner you can actually work in",
     "A few small decisions that make a shared or tiny workspace more comfortable.",
     "Start with the light. Spend one afternoon noticing when the sun hits your screen and where shadows sit when you reach for a notebook. A different chair angle can solve a problem a new lamp cannot.\n\nPick a single landing spot for tools you use every day. Putting them on a shallow tray keeps them available and makes the surface easier to clear.\n\nFinally, test the space with one real task. A comfortable setup is easier to judge after writing, sketching, or assembling something than after arranging it for a photograph.",
     "Design"),
    ("The neighborhood walk as a creative habit",
     "A familiar route can be a good way to notice new things.",
     "Take the same route twice this week at different times of day. Pay attention to what changes: the activity in a front yard, the slope of a shadow, or what is visible through a shop window.\n\nWrite down one detail when you get home. The note can be a sentence, a color, or a question. Over time these small observations become a collection of things you would otherwise have missed.",
     "Life"),
    ("How a shared table changes the conversation",
     "Eating together offers a pause from the pace of a busy week.",
     "A shared meal sets its own pace. Somebody asks for a bowl, someone else remembers a story, and an unfinished conversation has time to find its way back.\n\nThose moments are easier to make when the invitation is simple. An ordinary meal with a little room for one more person is plenty.",
     "Culture"),
]


def seed_content(db, editor):
    db.executemany("INSERT INTO products (name,description,category,price,stock,image) VALUES (?,?,?,?,?,?)", PRODUCTS)
    db.executemany(
        "INSERT INTO posts (title,summary,body,category,user_id) VALUES (?,?,?,?,?)",
        [(*post, editor) for post in reversed(POSTS)],
    )


def require_user(user):
    if user is None:
        raise APIError(401, "Sign in to continue.")
    return user["id"]


def require_admin(user):
    require_user(user)
    if user["role"] != "admin":
        raise APIError(403, "Administrator access is required.")


def shop_routes(db, method, parts, user, data):
    if parts == ["products"] and method == "GET":
        return rows(db, "SELECT * FROM products WHERE active=1 ORDER BY id")
    if parts == ["orders"]:
        owner = require_user(user)
        if method == "GET":
            return order_list(db, owner)
        if method == "POST":
            return 201, create_order(db, owner, data)
    if parts and parts[0] == "admin":
        require_admin(user)
        return shop_admin(db, method, parts[1:], data)
    raise APIError(404, "Endpoint not found.")


def order_list(db, owner=None):
    query = (
        "SELECT orders.*,users.name AS customer FROM orders JOIN users ON users.id=orders.user_id"
    )
    orders = rows(db, query + " ORDER BY orders.id DESC") if owner is None else rows(
        db, query + " WHERE orders.user_id=? ORDER BY orders.id DESC", (owner,),
    )
    for order in orders:
        order["items"] = rows(db, "SELECT * FROM order_items WHERE order_id=? ORDER BY product_id", (order["id"],))
    return orders


def create_order(db, owner, data):
    address = string_field(data, "address", 400)
    request_id = string_field(data, "request_id", 60, False)
    requested = data.get("items")
    if not isinstance(requested, list) or not 1 <= len(requested) <= 50:
        raise APIError(400, "Add between 1 and 50 products to your cart.")
    cart = {}
    for item in requested:
        if not isinstance(item, dict):
            raise APIError(400, "Invalid cart item.")
        product_id = integer_field(item, "id", 1, 10**15)
        quantity = integer_field(item, "quantity", 1, 99)
        if product_id in cart:
            raise APIError(400, "Combine matching items before checkout.")
        cart[product_id] = quantity
    db.execute("BEGIN IMMEDIATE")
    if request_id:
        existing = db.execute(
            "SELECT orders.id,orders.total,orders.status FROM checkout_requests JOIN orders ON orders.id=order_id "
            "WHERE checkout_requests.user_id=? AND request_id=?", (owner, request_id),
        ).fetchone()
        if existing:
            return dict(existing)
    total, items = 0, []
    for product_id, quantity in cart.items():
        product = find_one(db, "SELECT * FROM products WHERE id=? AND active=1", (product_id,))
        result = db.execute("UPDATE products SET stock=stock-? WHERE id=? AND stock>=?",
                            (quantity, product_id, quantity))
        if not result.rowcount:
            raise APIError(409, f"Only {product['stock']} available for {product['name']}.")
        price = product["price"]
        total += price * quantity
        items.append((product_id, product["name"], price, quantity))
    order_id = db.execute(
        "INSERT INTO orders (user_id,total,status,address) VALUES (?,?,?,?)", (owner, total, "Placed", address),
    ).lastrowid
    db.executemany("INSERT INTO order_items VALUES (?,?,?,?,?)", [(order_id, *item) for item in items])
    if request_id:
        db.execute("INSERT INTO checkout_requests VALUES (?,?,?)", (owner, request_id, order_id))
    return {"id": order_id, "total": total, "status": "Placed"}


def shop_admin(db, method, parts, data):
    if parts == ["orders"] and method == "GET":
        return order_list(db)
    if len(parts) == 2 and parts[0] == "orders" and method == "PATCH":
        order_id = by_id(parts[1])
        status = choice_field(data, "status", ORDER_STATES)
        result = db.execute("UPDATE orders SET status=? WHERE id=?", (status, order_id))
        if not result.rowcount:
            raise APIError(404, "Order not found.")
        return {"id": order_id, "status": status}
    if parts == ["products"]:
        if method == "GET":
            return rows(db, "SELECT * FROM products WHERE active=1 ORDER BY id")
        if method == "POST":
            product_id = db.execute(
                "INSERT INTO products (name,description,category,price,stock,image) VALUES (?,?,?,?,?,?)",
                product_fields(data),
            ).lastrowid
            return 201, {"id": product_id}
    if len(parts) == 2 and parts[0] == "products":
        product_id = by_id(parts[1])
        if method == "PUT":
            result = db.execute(
                "UPDATE products SET name=?,description=?,category=?,price=?,stock=?,image=? WHERE id=? AND active=1",
                (*product_fields(data), product_id),
            )
        elif method == "DELETE":
            result = db.execute("UPDATE products SET active=0 WHERE id=? AND active=1", (product_id,))
        else:
            raise APIError(404, "Endpoint not found.")
        if not result.rowcount:
            raise APIError(404, "Product not found.")
        return {"id": product_id}
    raise APIError(404, "Endpoint not found.")


def product_fields(data):
    return (
        string_field(data, "name", 100), string_field(data, "description", 300),
        choice_field(data, "category", PRODUCT_CATEGORIES),
        integer_field(data, "price", 1, 1_000_000), integer_field(data, "stock", 0, 10_000),
        integer_field(data, "image", 1, 6),
    )


POST_QUERY = (
    "SELECT posts.*,users.name AS author, "
    "(SELECT COUNT(*) FROM comments WHERE comments.post_id=posts.id) AS comment_count "
    "FROM posts JOIN users ON users.id=posts.user_id"
)
COMMENT_QUERY = (
    "SELECT comments.*,users.name AS author FROM comments JOIN users ON users.id=comments.user_id "
    "WHERE comments.post_id=?"
)


def blog_routes(db, method, parts, user, data):
    if parts == ["posts"]:
        if method == "GET":
            return rows(db, POST_QUERY + " ORDER BY posts.id DESC")
        if method == "POST":
            owner = require_user(user)
            post_id = db.execute(
                "INSERT INTO posts (title,summary,body,category,user_id) VALUES (?,?,?,?,?)",
                (*post_fields(data), owner),
            ).lastrowid
            return 201, find_one(db, POST_QUERY + " WHERE posts.id=?", (post_id,))
    if len(parts) >= 2 and parts[0] == "posts":
        post_id = by_id(parts[1])
        post = find_one(db, POST_QUERY + " WHERE posts.id=?", (post_id,))
        if len(parts) == 2:
            if method == "GET":
                post["comments"] = rows(db, COMMENT_QUERY + " ORDER BY comments.id", (post_id,))
                return post
            if require_user(user) != post["user_id"]:
                raise APIError(403, "Only the author can change this post.")
            if method == "PUT":
                db.execute("UPDATE posts SET title=?,summary=?,body=?,category=? WHERE id=? AND user_id=?",
                           (*post_fields(data), post_id, user["id"]))
                return find_one(db, POST_QUERY + " WHERE posts.id=?", (post_id,))
            if method == "DELETE":
                db.execute("DELETE FROM posts WHERE id=? AND user_id=?", (post_id, user["id"]))
                return {"deleted": True}
        if len(parts) == 3 and parts[2] == "comments" and method == "POST":
            owner = require_user(user)
            body = string_field(data, "body", 1200)
            try:
                comment_id = db.execute("INSERT INTO comments (post_id,user_id,body) VALUES (?,?,?)",
                                        (post_id, owner, body)).lastrowid
            except sqlite3.IntegrityError:
                raise APIError(404, "Post not found.")
            return 201, find_one(db, COMMENT_QUERY + " AND comments.id=?", (post_id, comment_id))
        if len(parts) == 4 and parts[2] == "comments" and method == "DELETE":
            owner = require_user(user)
            result = db.execute("DELETE FROM comments WHERE id=? AND post_id=? AND user_id=?",
                                (by_id(parts[3]), post_id, owner))
            if not result.rowcount:
                raise APIError(404, "Comment not found.")
            return {"deleted": True}
    raise APIError(404, "Endpoint not found.")


def post_fields(data):
    return (
        string_field(data, "title", 120), string_field(data, "summary", 230),
        string_field(data, "body", 16000), choice_field(data, "category", POST_CATEGORIES),
    )
