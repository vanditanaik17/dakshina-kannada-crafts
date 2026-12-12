from __future__ import annotations

import json
import mimetypes
import os
import re
import sqlite3
import uuid
from email.parser import BytesParser
from email.policy import default as email_default_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import database

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"

CONTENT_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
}


def _normalize_asset_url(url: str | None, fallback: str = "/handicraft.jpg") -> str:
    val = (url or "").strip()
    if not val:
        return fallback
    if val.startswith(("http://", "https://", "data:")):
        return val
    if val.startswith("/static/images/"):
        return "/" + val.removeprefix("/static/images/")
    if val.startswith("/static/"):
        return "/" + val.removeprefix("/static/")
    if not val.startswith("/"):
        return "/" + val
    return val


def _get_cart_summary(conn: sqlite3.Connection, session_id: str) -> dict:
    rows = conn.execute(
        """
        SELECT
            ci.product_id,
            ci.quantity,
            p.title,
            p.price,
            p.image_url,
            p.stock,
            a.name AS artisan_name,
            a.village AS artisan_village
        FROM cart_items ci
        JOIN products p ON p.id = ci.product_id
        JOIN artisans a ON a.id = p.artisan_id
        WHERE ci.session_id = ?
        ORDER BY ci.id ASC
        """,
        (session_id,),
    ).fetchall()

    items = []
    subtotal = 0
    item_count = 0
    for r in rows:
        qty = int(r["quantity"])
        price = int(r["price"])
        line_total = qty * price
        subtotal += line_total
        item_count += qty
        items.append(
            {
                "product_id": int(r["product_id"]),
                "quantity": qty,
                "title": r["title"],
                "price": price,
                "image_url": _normalize_asset_url(r["image_url"], "/handicraft.jpg"),
                "stock": int(r["stock"]),
                "artisan_name": r["artisan_name"],
                "artisan_village": r["artisan_village"],
                "line_total": line_total,
            }
        )

    return {"items": items, "item_count": item_count, "subtotal": subtotal}


class CraftStoreHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args) -> None:
        print(f"[{self.log_date_time_string()}] " + (format % args))

    def _session_id(self) -> str:
        sid = (self.headers.get("X-Cart-Session") or "").strip()
        return sid or "default_session"

    def _send_json(self, payload: dict, status_code: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _read_multipart_form(self) -> tuple[dict[str, str], dict[str, tuple[str, bytes]]]:
        content_type = self.headers.get("Content-Type", "")
        length = int(self.headers.get("Content-Length", "0") or "0")
        body = self.rfile.read(length) if length > 0 else b""
        fields: dict[str, str] = {}
        files: dict[str, tuple[str, bytes]] = {}

        if not content_type or not body:
            return fields, files

        header_blob = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
        msg = BytesParser(policy=email_default_policy).parsebytes(header_blob + body)

        if msg.is_multipart():
            for part in msg.iter_parts():
                disposition = part.get_content_disposition()
                if disposition != "form-data":
                    continue
                name = part.get_param("name", header="content-disposition")
                if not name:
                    continue
                filename = part.get_filename()
                payload = part.get_payload(decode=True) or b""
                if filename:
                    files[str(name)] = (str(filename), payload)
                else:
                    charset = part.get_content_charset() or "utf-8"
                    fields[str(name)] = payload.decode(charset, errors="replace")

        return fields, files

    def _save_upload(self, filename: str, data: bytes, prefix: str) -> str | None:
        if not filename or not data:
            return None
        ext = Path(filename).suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
            ext = ".jpg"
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        safe_name = f"{prefix}_{uuid.uuid4().hex[:10]}{ext}"
        dest = UPLOAD_DIR / safe_name
        dest.write_bytes(data)
        return f"/uploads/{safe_name}"

    def _serve_file(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self._send_json({"error": "File not found"}, 404)
            return
        ext = file_path.suffix.lower()
        ctype = CONTENT_TYPES.get(ext) or mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        if path == "/api/meta":
            self._handle_get_meta()
            return
        if path == "/api/products":
            self._handle_list_products(query)
            return
        m = re.fullmatch(r"/api/products/(\d+)", path)
        if m:
            self._handle_get_product(int(m.group(1)))
            return
        if path == "/api/artisans":
            self._handle_list_artisans(query)
            return
        if path == "/api/cart":
            conn = database.get_connection()
            try:
                self._send_json(_get_cart_summary(conn, self._session_id()))
            finally:
                conn.close()
            return
        if path == "/api/orders":
            self._handle_list_orders()
            return

        # Serve uploaded files if present
        if path.startswith("/uploads/"):
            rel = path.removeprefix("/uploads/")
            candidate = (UPLOAD_DIR / rel).resolve()
            if UPLOAD_DIR.resolve() in candidate.parents:
                self._serve_file(candidate)
                return

        # Serve static files from BASE_DIR
        rel_path = "index.html" if path == "/" else path.lstrip("/")
        target = (BASE_DIR / rel_path).resolve()
        if BASE_DIR.resolve() == target or BASE_DIR.resolve() in target.parents:
            if target.exists() and target.is_file():
                self._serve_file(target)
                return

        self._send_json({"error": "Not found"}, 404)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        try:
            if path == "/api/artisans":
                self._handle_create_artisan()
            elif path == "/api/products":
                self._handle_create_product()
            elif path == "/api/cart":
                self._handle_add_to_cart()
            elif path == "/api/orders":
                self._handle_create_order()
            elif path == "/api/contact":
                self._handle_contact()
            else:
                self._send_json({"error": "Endpoint not found"}, 404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, 400)

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        if unquote(parsed.path) == "/api/cart":
            try:
                body = self._read_json_body()
                product_id = int(body.get("product_id"))
                quantity = int(body.get("quantity", 1))
                sid = self._session_id()
                conn = database.get_connection()
                try:
                    if quantity <= 0:
                        conn.execute(
                            "DELETE FROM cart_items WHERE session_id = ? AND product_id = ?",
                            (sid, product_id),
                        )
                    else:
                        prod = conn.execute("SELECT stock FROM products WHERE id = ?", (product_id,)).fetchone()
                        if not prod:
                            self._send_json({"error": "Product not found"}, 404)
                            return
                        qty = min(quantity, int(prod["stock"]))
                        conn.execute(
                            "UPDATE cart_items SET quantity = ? WHERE session_id = ? AND product_id = ?",
                            (qty, sid, product_id),
                        )
                    conn.commit()
                    self._send_json(_get_cart_summary(conn, sid))
                finally:
                    conn.close()
            except Exception as exc:
                self._send_json({"error": str(exc)}, 400)
            return
        self._send_json({"error": "Endpoint not found"}, 404)

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        m = re.fullmatch(r"/api/cart/(\d+)", unquote(parsed.path))
        if m:
            product_id = int(m.group(1))
            sid = self._session_id()
            conn = database.get_connection()
            try:
                conn.execute(
                    "DELETE FROM cart_items WHERE session_id = ? AND product_id = ?",
                    (sid, product_id),
                )
                conn.commit()
                self._send_json(_get_cart_summary(conn, sid))
            finally:
                conn.close()
            return
        self._send_json({"error": "Endpoint not found"}, 404)

    def _handle_get_meta(self) -> None:
        conn = database.get_connection()
        try:
            count_map = {
                r["category"]: int(r["cnt"])
                for r in conn.execute("SELECT category, COUNT(*) AS cnt FROM products GROUP BY category").fetchall()
            }
            categories = [{"name": c, "count": count_map.get(c, 0)} for c in database.ALLOWED_CATEGORIES]
            villages = [
                r["village"]
                for r in conn.execute("SELECT DISTINCT village FROM artisans ORDER BY village ASC").fetchall()
            ]
            artisan_count = int(conn.execute("SELECT COUNT(*) FROM artisans").fetchone()[0])
            product_count = int(conn.execute("SELECT COUNT(*) FROM products").fetchone()[0])
            self._send_json(
                {
                    "categories": categories,
                    "taluks": database.DAKSHINA_KANNADA_TALUKS,
                    "villages": villages,
                    "stats": {
                        "artisans": artisan_count,
                        "villages": len(villages),
                        "products": product_count,
                    },
                }
            )
        finally:
            conn.close()

    def _handle_list_products(self, query: dict[str, list[str]]) -> None:
        q = (query.get("q", [""])[0] or "").strip().lower()
        category = (query.get("category", [""])[0] or "").strip()
        village = (query.get("village", [""])[0] or "").strip()
        artisan_id = (query.get("artisan_id", [""])[0] or "").strip()
        featured_bags = (query.get("featured_bags", [""])[0] or "").strip()
        sort = (query.get("sort", ["popular"])[0] or "popular").strip()

        sql = """
            SELECT
                p.*,
                a.name AS artisan_name,
                a.village AS artisan_village,
                a.taluk AS artisan_taluk,
                a.years_experience AS artisan_experience,
                a.bio AS artisan_bio,
                a.phone AS artisan_phone
            FROM products p
            JOIN artisans a ON a.id = p.artisan_id
            WHERE 1=1
        """
        params: list = []

        if featured_bags in {"1", "true", "yes"}:
            sql += " AND p.is_featured_bag = 1"
        if category and category != "All":
            sql += " AND p.category = ?"
            params.append(category)
        if village:
            sql += " AND a.village = ?"
            params.append(village)
        if artisan_id.isdigit():
            sql += " AND p.artisan_id = ?"
            params.append(int(artisan_id))
        if q:
            like = f"%{q}%"
            sql += """
                AND (
                    LOWER(p.title) LIKE ?
                    OR LOWER(p.description) LIKE ?
                    OR LOWER(p.materials) LIKE ?
                    OR LOWER(p.category) LIKE ?
                    OR LOWER(a.name) LIKE ?
                    OR LOWER(a.village) LIKE ?
                    OR LOWER(a.taluk) LIKE ?
                )
            """
            params.extend([like] * 7)

        order_map = {
            "newest": "p.id DESC",
            "price_asc": "p.price ASC, p.id ASC",
            "price_desc": "p.price DESC, p.id ASC",
            "popular": "p.is_featured_bag DESC, p.id ASC",
        }
        sql += " ORDER BY " + order_map.get(sort, "p.is_featured_bag DESC, p.id ASC")

        conn = database.get_connection()
        try:
            rows = conn.execute(sql, params).fetchall()
            products = []
            for r in rows:
                d = dict(r)
                d["image_url"] = _normalize_asset_url(d.get("image_url"), "/handicraft.jpg")
                products.append(d)
            self._send_json({"products": products})
        finally:
            conn.close()

    def _handle_get_product(self, product_id: int) -> None:
        conn = database.get_connection()
        try:
            row = conn.execute(
                """
                SELECT
                    p.*,
                    a.name AS artisan_name,
                    a.village AS artisan_village,
                    a.taluk AS artisan_taluk,
                    a.years_experience AS artisan_experience,
                    a.bio AS artisan_bio,
                    a.phone AS artisan_phone
                FROM products p
                JOIN artisans a ON a.id = p.artisan_id
                WHERE p.id = ?
                """,
                (product_id,),
            ).fetchone()
            if not row:
                self._send_json({"error": "Product not found"}, 404)
                return

            product = dict(row)
            product["image_url"] = _normalize_asset_url(product.get("image_url"), "/handicraft.jpg")

            more_rows = conn.execute(
                "SELECT id, title, price FROM products WHERE artisan_id = ? AND id != ? ORDER BY id DESC LIMIT 4",
                (product["artisan_id"], product_id),
            ).fetchall()
            more_by_artisan = [dict(m) for m in more_rows]

            self._send_json({"product": product, "more_by_artisan": more_by_artisan})
        finally:
            conn.close()

    def _handle_list_artisans(self, query: dict[str, list[str]]) -> None:
        taluk = (query.get("taluk", ["All"])[0] or "All").strip()
        conn = database.get_connection()
        try:
            if taluk and taluk != "All":
                rows = conn.execute(
                    "SELECT * FROM artisans WHERE taluk = ? ORDER BY id ASC",
                    (taluk,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM artisans ORDER BY id ASC").fetchall()

            artisans = []
            for r in rows:
                a = dict(r)
                a["avatar_url"] = _normalize_asset_url(a.get("avatar_url"), "/handicraft.jpg")
                prods = conn.execute(
                    "SELECT id, title, price FROM products WHERE artisan_id = ? ORDER BY id DESC",
                    (a["id"],),
                ).fetchall()
                a["products"] = [dict(p) for p in prods]
                a["product_count"] = len(a["products"])
                artisans.append(a)

            self._send_json({"artisans": artisans})
        finally:
            conn.close()

    def _handle_create_artisan(self) -> None:
        fields, files = self._read_multipart_form()
        name = (fields.get("name") or "").strip()
        village = (fields.get("village") or "").strip()
        taluk = (fields.get("taluk") or "").strip()
        craft_specialty = (fields.get("craft_specialty") or "").strip()
        phone = (fields.get("phone") or "").strip()
        bio = (fields.get("bio") or "").strip()
        years_experience = int(fields.get("years_experience") or 5)

        if not all([name, village, taluk, craft_specialty, phone, bio]):
            self._send_json({"error": "Please fill in all required artisan fields."}, 400)
            return

        avatar_url = "/handicraft.jpg"
        if "avatar" in files:
            saved = self._save_upload(files["avatar"][0], files["avatar"][1], "artisan")
            if saved:
                avatar_url = saved

        now = database.utc_now_iso()
        conn = database.get_connection()
        try:
            cur = conn.execute(
                """
                INSERT INTO artisans (
                    name, village, taluk, craft_specialty, years_experience,
                    phone, bio, avatar_url, verified_dk, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (name, village, taluk, craft_specialty, years_experience, phone, bio, avatar_url, now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM artisans WHERE id = ?", (cur.lastrowid,)).fetchone()
            artisan = dict(row)
            artisan["products"] = []
            artisan["product_count"] = 0
            self._send_json(
                {"message": f"Artisan profile registered for {name} ({village}).", "artisan": artisan},
                201,
            )
        finally:
            conn.close()

    def _handle_create_product(self) -> None:
        fields, files = self._read_multipart_form()
        artisan_id = int(fields.get("artisan_id") or 0)
        category = (fields.get("category") or "Traditional Handicrafts").strip()
        title = (fields.get("title") or "").strip()
        price = int(fields.get("price") or 0)
        materials = (fields.get("materials") or "").strip()
        dimensions = (fields.get("dimensions") or "").strip()
        stock = max(1, int(fields.get("stock") or 5))
        description = (fields.get("description") or "").strip()

        if not title or price <= 0 or not materials or not description or artisan_id <= 0:
            self._send_json({"error": "Please complete all required product fields."}, 400)
            return

        default_img_by_cat = {
            "Handmade Bags": "/bag-woven.jpg",
            "Baskets": "/baskets.jpg",
            "Pottery": "/pottery.jpg",
            "Jewellery": "/jewellery.jpg",
            "Wooden Crafts": "/woodcraft.jpg",
            "Traditional Handicrafts": "/handicraft.jpg",
        }
        image_url = default_img_by_cat.get(category, "/handicraft.jpg")
        if "image" in files:
            saved = self._save_upload(files["image"][0], files["image"][1], "craft")
            if saved:
                image_url = saved

        is_featured_bag = 1 if category == "Handmade Bags" else 0
        now = database.utc_now_iso()
        conn = database.get_connection()
        try:
            artisan = conn.execute("SELECT * FROM artisans WHERE id = ?", (artisan_id,)).fetchone()
            if not artisan:
                self._send_json({"error": "Selected artisan was not found."}, 400)
                return

            cur = conn.execute(
                """
                INSERT INTO products (
                    title, category, price, description, materials, dimensions,
                    image_url, artisan_id, stock, is_featured_bag, handmade_pledge, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    title,
                    category,
                    price,
                    description,
                    materials,
                    dimensions,
                    image_url,
                    artisan_id,
                    stock,
                    is_featured_bag,
                    now,
                ),
            )
            conn.commit()
            prod_row = conn.execute("SELECT * FROM products WHERE id = ?", (cur.lastrowid,)).fetchone()
            product = dict(prod_row)
            product["artisan_name"] = artisan["name"]
            product["artisan_village"] = artisan["village"]
            self._send_json(
                {"message": f"Published '{title}' from {artisan['village']}.", "product": product},
                201,
            )
        finally:
            conn.close()

    def _handle_add_to_cart(self) -> None:
        body = self._read_json_body()
        product_id = int(body.get("product_id") or 0)
        qty = max(1, int(body.get("quantity") or 1))
        sid = self._session_id()
        now = database.utc_now_iso()

        conn = database.get_connection()
        try:
            prod = conn.execute("SELECT id, stock FROM products WHERE id = ?", (product_id,)).fetchone()
            if not prod:
                self._send_json({"error": "Product not found"}, 404)
                return
            existing = conn.execute(
                "SELECT quantity FROM cart_items WHERE session_id = ? AND product_id = ?",
                (sid, product_id),
            ).fetchone()
            new_qty = min(int(prod["stock"]), (int(existing["quantity"]) if existing else 0) + qty)
            conn.execute(
                """
                INSERT INTO cart_items (session_id, product_id, quantity, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(session_id, product_id) DO UPDATE SET quantity = excluded.quantity
                """,
                (sid, product_id, new_qty, now),
            )
            conn.commit()
            self._send_json(_get_cart_summary(conn, sid))
        finally:
            conn.close()

    def _handle_create_order(self) -> None:
        body = self._read_json_body()
        customer_name = (body.get("customer_name") or "").strip()
        customer_phone = (body.get("customer_phone") or "").strip()
        delivery_address = (body.get("delivery_address") or "").strip()
        city_pin = (body.get("city_pin") or "").strip()
        payment_method = (body.get("payment_method") or "Demo UPI (Simulated)").strip()
        notes = (body.get("notes") or "").strip()
        buy_now_item = body.get("buy_now_item")
        sid = self._session_id()

        if not all([customer_name, customer_phone, delivery_address, city_pin]):
            self._send_json({"error": "Please fill in all required delivery details."}, 400)
            return

        conn = database.get_connection()
        try:
            line_items = []
            if isinstance(buy_now_item, dict) and buy_now_item.get("product_id"):
                pid = int(buy_now_item["product_id"])
                qty = max(1, int(buy_now_item.get("quantity") or 1))
                row = conn.execute(
                    """
                    SELECT p.id, p.title, p.price, a.name AS artisan_name, a.village AS artisan_village
                    FROM products p
                    JOIN artisans a ON a.id = p.artisan_id
                    WHERE p.id = ?
                    """,
                    (pid,),
                ).fetchone()
                if not row:
                    self._send_json({"error": "Selected product not found."}, 404)
                    return
                line_items.append(
                    {
                        "product_id": int(row["id"]),
                        "product_title": row["title"],
                        "artisan_name": row["artisan_name"],
                        "artisan_village": row["artisan_village"],
                        "unit_price": int(row["price"]),
                        "quantity": qty,
                    }
                )
            else:
                cart = _get_cart_summary(conn, sid)
                for it in cart["items"]:
                    line_items.append(
                        {
                            "product_id": it["product_id"],
                            "product_title": it["title"],
                            "artisan_name": it["artisan_name"],
                            "artisan_village": it["artisan_village"],
                            "unit_price": it["price"],
                            "quantity": it["quantity"],
                        }
                    )

            if not line_items:
                self._send_json({"error": "Your cart is empty."}, 400)
                return

            total_amount = sum(item["unit_price"] * item["quantity"] for item in line_items)
            order_code = f"KK-{uuid.uuid4().hex[:6].upper()}"
            now = database.utc_now_iso()

            cur = conn.execute(
                """
                INSERT INTO orders (
                    order_code, session_id, customer_name, customer_phone,
                    delivery_address, city_pin, payment_method, notes,
                    total_amount, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed (Demo Order)', ?)
                """,
                (
                    order_code,
                    sid,
                    customer_name,
                    customer_phone,
                    delivery_address,
                    city_pin,
                    payment_method,
                    notes,
                    total_amount,
                    now,
                ),
            )
            order_id = cur.lastrowid

            for item in line_items:
                conn.execute(
                    """
                    INSERT INTO order_items (
                        order_id, product_id, product_title, artisan_name,
                        artisan_village, unit_price, quantity
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order_id,
                        item["product_id"],
                        item["product_title"],
                        item["artisan_name"],
                        item["artisan_village"],
                        item["unit_price"],
                        item["quantity"],
                    ),
                )

            if not buy_now_item:
                conn.execute("DELETE FROM cart_items WHERE session_id = ?", (sid,))

            conn.commit()
            order_dict = {
                "order_code": order_code,
                "status": "Confirmed (Demo Order)",
                "customer_name": customer_name,
                "customer_phone": customer_phone,
                "delivery_address": delivery_address,
                "city_pin": city_pin,
                "payment_method": payment_method,
                "total_amount": total_amount,
                "items": line_items,
                "demo_notice": "Demo order recorded locally — no real payment was processed.",
            }
            self._send_json({"order": order_dict}, 201)
        finally:
            conn.close()

    def _handle_list_orders(self) -> None:
        conn = database.get_connection()
        try:
            order_rows = conn.execute("SELECT * FROM orders ORDER BY id DESC LIMIT 25").fetchall()
            orders = []
            for o in order_rows:
                od = dict(o)
                items = conn.execute(
                    "SELECT * FROM order_items WHERE order_id = ? ORDER BY id ASC",
                    (od["id"],),
                ).fetchall()
                od["items"] = [dict(i) for i in items]
                orders.append(od)
            self._send_json({"orders": orders})
        finally:
            conn.close()

    def _handle_contact(self) -> None:
        body = self._read_json_body()
        name = (body.get("name") or "").strip()
        email_or_phone = (body.get("email_or_phone") or "").strip()
        subject = (body.get("subject") or "Product Inquiry").strip()
        message = (body.get("message") or "").strip()

        if not name or not email_or_phone or not message:
            self._send_json({"error": "Please fill in your name, contact info, and message."}, 400)
            return

        conn = database.get_connection()
        try:
            conn.execute(
                """
                INSERT INTO contact_messages (name, email_or_phone, subject, message, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, email_or_phone, subject, message, database.utc_now_iso()),
            )
            conn.commit()
            self._send_json({"message": "Namaskara! Your message has been received by the Dakshina Kannada craft team."})
        finally:
            conn.close()


def main() -> None:
    database.init_db()
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), CraftStoreHandler)
    print(f"Serving Karavali Karigari on http://0.0.0.0:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
