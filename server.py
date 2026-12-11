"""Dakshina Kannada Crafts Marketplace — Python Stdlib + SQLite Backend Server."""

from __future__ import annotations

import json
import mimetypes
import os
import re
import secrets
import sqlite3
from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from database import (
    ALLOWED_CATEGORIES,
    DAKSHINA_KANNADA_TALUKS,
    get_connection,
    init_db,
    utc_now_iso,
)

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
UPLOADS_DIR = STATIC_DIR / "uploads"
MAX_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

CATEGORY_FALLBACK_IMAGE = {
    "Handmade Bags": "/static/images/bag-woven.jpg",
    "Baskets": "/static/images/baskets.jpg",
    "Pottery": "/static/images/pottery.jpg",
    "Jewellery": "/static/images/jewellery.jpg",
    "Wooden Crafts": "/static/images/woodcraft.jpg",
    "Traditional Handicrafts": "/static/images/handicraft.jpg",
}


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {k: row[k] for k in row.keys()}


def parse_multipart_form(content_type: str, body: bytes) -> tuple[dict[str, str], dict[str, tuple[str, bytes]]]:
    """Parse multipart/form-data without deprecated cgi module."""
    header_bytes = (
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
    )
    msg = BytesParser(policy=email_policy).parsebytes(header_bytes + body)
    fields: dict[str, str] = {}
    files: dict[str, tuple[str, bytes]] = {}
    if not msg.is_multipart():
        return fields, files
    for part in msg.iter_parts():
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        filename = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if filename is not None and filename != "":
            files[name] = (filename, payload)
        else:
            charset = part.get_content_charset() or "utf-8"
            fields[name] = payload.decode(charset, errors="replace")
    return fields, files


def save_uploaded_image(filename: str, data: bytes) -> str:
    """Validate and save an uploaded image into static/uploads/."""
    if not data:
        raise ValueError("Uploaded image file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Image exceeds 8 MB size limit.")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise ValueError("Only JPG, PNG, WEBP, or GIF images are allowed.")
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = f"craft_{secrets.token_hex(8)}{ext}"
    target = UPLOADS_DIR / safe_name
    target.write_bytes(data)
    return f"/static/uploads/{safe_name}"


class CraftsHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output clean and flushed for Render logs
        print(f"[DK-Crafts] {self.address_string()} - {format % args}", flush=True)

    def _send_json(self, status: int, payload: Any, head_only: bool = False) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not head_only:
            self.wfile.write(raw)

    def _send_file(self, file_path: Path, head_only: bool = False) -> None:
        if not file_path.is_file():
            self._send_json(404, {"error": "File not found"}, head_only=head_only)
            return
        mime, _ = mimetypes.guess_type(str(file_path))
        if not mime:
            mime = "application/octet-stream"
        if mime.startswith("text/") or mime == "application/javascript":
            mime = f"{mime}; charset=utf-8"
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=60" if "/images/" in str(file_path).replace("\\", "/") else "no-cache")
        self.end_headers()
        if not head_only:
            self.wfile.write(data)

    def _read_body(self) -> bytes:
        length_hdr = self.headers.get("Content-Length")
        if not length_hdr:
            return b""
        length = int(length_hdr)
        if length > MAX_UPLOAD_BYTES + 1024 * 1024:
            raise ValueError("Request payload too large.")
        return self.rfile.read(length)

    def _read_json(self) -> dict[str, Any]:
        raw = self._read_body()
        if not raw:
            return {}
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Expected JSON object.")
        return data

    def _get_session_id(self, query: dict[str, list[str]] | None = None) -> str:
        sid = self.headers.get("X-Cart-Session", "").strip()
        if not sid and query and "session_id" in query:
            sid = query["session_id"][0].strip()
        if not sid:
            sid = "guest-default"
        return re.sub(r"[^a-zA-Z0-9_-]", "", sid)[:64] or "guest-default"

    # ---------------- HTTP METHODS ----------------

    def do_HEAD(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path in ("/", "/index.html"):
            self._send_file(STATIC_DIR / "index.html", head_only=True)
            return
        if path == "/api/health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "marketplace": "Dakshina Kannada Crafts",
                    "handmade_only": True,
                },
                head_only=True,
            )
            return
        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            target = (STATIC_DIR / rel).resolve()
            if not target.is_relative_to(STATIC_DIR.resolve()):
                self._send_json(403, {"error": "Forbidden"}, head_only=True)
                return
            self._send_file(target, head_only=True)
            return
        self._send_json(404, {"error": "Not found"}, head_only=True)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            self._send_file(STATIC_DIR / "index.html")
            return

        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            target = (STATIC_DIR / rel).resolve()
            if not target.is_relative_to(STATIC_DIR.resolve()):
                self._send_json(403, {"error": "Forbidden"})
                return
            self._send_file(target)
            return

        if path == "/api/health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "marketplace": "Dakshina Kannada Crafts",
                    "handmade_only": True,
                },
            )
            return

        if path == "/api/meta":
            self._handle_meta()
            return

        if path == "/api/products":
            self._handle_list_products(query)
            return

        m_prod = re.fullmatch(r"/api/products/(\d+)", path)
        if m_prod:
            self._handle_get_product(int(m_prod.group(1)))
            return

        if path == "/api/artisans":
            self._handle_list_artisans(query)
            return

        m_art = re.fullmatch(r"/api/artisans/(\d+)", path)
        if m_art:
            self._handle_get_artisan(int(m_art.group(1)))
            return

        if path == "/api/cart":
            self._handle_get_cart(self._get_session_id(query))
            return

        if path == "/api/orders":
            self._handle_list_orders(self._get_session_id(query))
            return

        self._send_json(404, {"error": "Endpoint not found"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        try:
            if path == "/api/products":
                self._handle_create_product()
                return
            if path == "/api/artisans":
                self._handle_create_artisan()
                return
            if path == "/api/cart":
                self._handle_add_cart()
                return
            if path == "/api/orders":
                self._handle_create_order()
                return
            if path == "/api/contact":
                self._handle_contact()
                return
            self._send_json(404, {"error": "Endpoint not found"})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
        except Exception as exc:
            self._send_json(500, {"error": f"Server error: {exc}"})

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        try:
            if path == "/api/cart":
                self._handle_update_cart()
                return
            self._send_json(404, {"error": "Endpoint not found"})
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)
        sid = self._get_session_id(query)

        if path == "/api/cart":
            conn = get_connection()
            try:
                conn.execute("DELETE FROM cart_items WHERE session_id = ?", (sid,))
                conn.commit()
            finally:
                conn.close()
            self._handle_get_cart(sid)
            return

        m_cart = re.fullmatch(r"/api/cart/(\d+)", path)
        if m_cart:
            pid = int(m_cart.group(1))
            conn = get_connection()
            try:
                conn.execute(
                    "DELETE FROM cart_items WHERE session_id = ? AND product_id = ?",
                    (sid, pid),
                )
                conn.commit()
            finally:
                conn.close()
            self._handle_get_cart(sid)
            return

        self._send_json(404, {"error": "Endpoint not found"})

    # ---------------- HANDLERS ----------------

    def _handle_meta(self) -> None:
        conn = get_connection()
        try:
            p_count = conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]
            a_count = conn.execute("SELECT COUNT(*) FROM artisans").fetchone()[0]
            v_count = conn.execute("SELECT COUNT(DISTINCT village) FROM artisans").fetchone()[0]
            o_count = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            cat_rows = conn.execute(
                "SELECT category, COUNT(*) AS cnt FROM products GROUP BY category"
            ).fetchall()
            counts_by_cat = {r["category"]: r["cnt"] for r in cat_rows}
            villages = [
                r["village"]
                for r in conn.execute(
                    "SELECT DISTINCT village FROM artisans ORDER BY village"
                ).fetchall()
            ]
        finally:
            conn.close()

        self._send_json(
            200,
            {
                "categories": [
                    {"name": c, "count": counts_by_cat.get(c, 0)}
                    for c in ALLOWED_CATEGORIES
                ],
                "taluks": DAKSHINA_KANNADA_TALUKS,
                "villages": villages,
                "stats": {
                    "products": p_count,
                    "artisans": a_count,
                    "villages": v_count,
                    "orders": o_count,
                },
            },
        )

    def _handle_list_products(self, query: dict[str, list[str]]) -> None:
        q = query.get("q", [""])[0].strip()
        category = query.get("category", [""])[0].strip()
        artisan_id = query.get("artisan_id", [""])[0].strip()
        village = query.get("village", [""])[0].strip()
        featured_bags = query.get("featured_bags", [""])[0].strip()
        sort = query.get("sort", ["newest"])[0].strip()

        sql = """
            SELECT
                p.*,
                a.name AS artisan_name,
                a.village AS artisan_village,
                a.taluk AS artisan_taluk,
                a.craft_specialty AS artisan_craft,
                a.years_experience AS artisan_experience,
                a.phone AS artisan_phone,
                a.bio AS artisan_bio
            FROM products p
            JOIN artisans a ON p.artisan_id = a.id
            WHERE p.handmade_pledge = 1
        """
        params: list[Any] = []

        if q:
            like = f"%{q}%"
            sql += """
                AND (
                    p.title LIKE ?
                    OR p.description LIKE ?
                    OR p.materials LIKE ?
                    OR p.category LIKE ?
                    OR a.name LIKE ?
                    OR a.village LIKE ?
                    OR a.taluk LIKE ?
                )
            """
            params.extend([like] * 7)

        if category and category != "All":
            sql += " AND p.category = ?"
            params.append(category)

        if artisan_id.isdigit():
            sql += " AND p.artisan_id = ?"
            params.append(int(artisan_id))

        if village:
            sql += " AND (a.village = ? OR a.taluk = ?)"
            params.extend([village, village])

        if featured_bags in ("1", "true"):
            sql += " AND p.category = 'Handmade Bags'"

        order_map = {
            "price_asc": "p.price ASC, p.id DESC",
            "price_desc": "p.price DESC, p.id DESC",
            "popular": "p.is_featured_bag DESC, p.id ASC",
            "newest": "p.id DESC",
        }
        sql += f" ORDER BY {order_map.get(sort, 'p.id DESC')}"

        conn = get_connection()
        try:
            rows = conn.execute(sql, params).fetchall()
            products = [row_to_dict(r) for r in rows]
        finally:
            conn.close()

        self._send_json(200, {"products": products, "total": len(products)})

    def _handle_get_product(self, product_id: int) -> None:
        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT
                    p.*,
                    a.name AS artisan_name,
                    a.village AS artisan_village,
                    a.taluk AS artisan_taluk,
                    a.craft_specialty AS artisan_craft,
                    a.years_experience AS artisan_experience,
                    a.phone AS artisan_phone,
                    a.bio AS artisan_bio,
                    a.avatar_url AS artisan_avatar
                FROM products p
                JOIN artisans a ON p.artisan_id = a.id
                WHERE p.id = ?
                """,
                (product_id,),
            ).fetchone()
            if not row:
                self._send_json(404, {"error": "Product not found"})
                return
            product = row_to_dict(row)
            related = [
                row_to_dict(r)
                for r in conn.execute(
                    """
                    SELECT p.*, a.name AS artisan_name, a.village AS artisan_village
                    FROM products p
                    JOIN artisans a ON p.artisan_id = a.id
                    WHERE p.artisan_id = ? AND p.id != ?
                    ORDER BY p.id DESC LIMIT 4
                    """,
                    (product["artisan_id"], product_id),
                ).fetchall()
            ]
        finally:
            conn.close()

        self._send_json(200, {"product": product, "more_by_artisan": related})

    def _handle_create_product(self) -> None:
        content_type = self.headers.get("Content-Type", "")
        raw_body = self._read_body()

        if "multipart/form-data" in content_type:
            fields, files = parse_multipart_form(content_type, raw_body)
            image_url = ""
            if "image" in files:
                fname, fdata = files["image"]
                image_url = save_uploaded_image(fname, fdata)
        else:
            fields = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            image_url = str(fields.get("image_url", "")).strip()

        title = str(fields.get("title", "")).strip()
        category = str(fields.get("category", "")).strip()
        price_raw = str(fields.get("price", "")).strip()
        description = str(fields.get("description", "")).strip()
        materials = str(fields.get("materials", "")).strip()
        dimensions = str(fields.get("dimensions", "")).strip()
        artisan_id_raw = str(fields.get("artisan_id", "")).strip()
        stock_raw = str(fields.get("stock", "5")).strip()
        pledge_raw = str(fields.get("handmade_pledge", "")).strip().lower()

        if pledge_raw not in ("1", "true", "yes", "on"):
            raise ValueError(
                "Handmade attestation required: only 100% handmade Dakshina Kannada items are allowed (no factory-made products)."
            )
        if len(title) < 3:
            raise ValueError("Product title must be at least 3 characters.")
        if category not in ALLOWED_CATEGORIES:
            raise ValueError(f"Category must be one of: {', '.join(ALLOWED_CATEGORIES)}")
        try:
            price = int(float(price_raw))
        except ValueError as exc:
            raise ValueError("Price must be a valid whole number in INR.") from exc
        if price < 20 or price > 200000:
            raise ValueError("Price must be between ₹20 and ₹2,00,000.")
        if len(description) < 10:
            raise ValueError("Please provide a descriptive craft story (at least 10 characters).")
        if len(materials) < 3:
            raise ValueError("Please list the natural/traditional materials used.")
        if not artisan_id_raw.isdigit():
            raise ValueError("Please select a registered Dakshina Kannada artisan.")
        artisan_id = int(artisan_id_raw)
        stock = int(stock_raw) if stock_raw.isdigit() and int(stock_raw) > 0 else 5

        if not image_url:
            image_url = CATEGORY_FALLBACK_IMAGE[category]

        conn = get_connection()
        try:
            artisan = conn.execute(
                "SELECT id, name, village FROM artisans WHERE id = ?",
                (artisan_id,),
            ).fetchone()
            if not artisan:
                raise ValueError("Selected artisan was not found.")

            is_bag = 1 if category == "Handmade Bags" else 0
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
                    is_bag,
                    utc_now_iso(),
                ),
            )
            conn.commit()
            new_id = cur.lastrowid
            created = conn.execute(
                """
                SELECT p.*, a.name AS artisan_name, a.village AS artisan_village,
                       a.taluk AS artisan_taluk, a.craft_specialty AS artisan_craft,
                       a.phone AS artisan_phone, a.bio AS artisan_bio
                FROM products p
                JOIN artisans a ON p.artisan_id = a.id
                WHERE p.id = ?
                """,
                (new_id,),
            ).fetchone()
        finally:
            conn.close()

        self._send_json(201, {"product": row_to_dict(created), "message": "Handmade product published!"})

    def _handle_list_artisans(self, query: dict[str, list[str]]) -> None:
        q = query.get("q", [""])[0].strip()
        taluk = query.get("taluk", [""])[0].strip()

        sql = """
            SELECT
                a.*,
                COUNT(p.id) AS product_count
            FROM artisans a
            LEFT JOIN products p ON p.artisan_id = a.id
            WHERE 1=1
        """
        params: list[Any] = []
        if q:
            like = f"%{q}%"
            sql += " AND (a.name LIKE ? OR a.village LIKE ? OR a.taluk LIKE ? OR a.craft_specialty LIKE ?)"
            params.extend([like] * 4)
        if taluk and taluk != "All":
            sql += " AND a.taluk = ?"
            params.append(taluk)
        sql += " GROUP BY a.id ORDER BY a.id ASC"

        conn = get_connection()
        try:
            artisans = [row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
            for art in artisans:
                prods = conn.execute(
                    "SELECT id, title, category, price, image_url FROM products WHERE artisan_id = ? ORDER BY id DESC",
                    (art["id"],),
                ).fetchall()
                art["products"] = [row_to_dict(p) for p in prods]
        finally:
            conn.close()

        self._send_json(200, {"artisans": artisans, "total": len(artisans)})

    def _handle_get_artisan(self, artisan_id: int) -> None:
        conn = get_connection()
        try:
            art = row_to_dict(
                conn.execute("SELECT * FROM artisans WHERE id = ?", (artisan_id,)).fetchone()
            )
            if not art:
                self._send_json(404, {"error": "Artisan not found"})
                return
            prods = [
                row_to_dict(p)
                for p in conn.execute(
                    """
                    SELECT p.*, a.name AS artisan_name, a.village AS artisan_village, a.taluk AS artisan_taluk
                    FROM products p JOIN artisans a ON p.artisan_id = a.id
                    WHERE p.artisan_id = ? ORDER BY p.id DESC
                    """,
                    (artisan_id,),
                ).fetchall()
            ]
            art["products"] = prods
        finally:
            conn.close()
        self._send_json(200, {"artisan": art})

    def _handle_create_artisan(self) -> None:
        content_type = self.headers.get("Content-Type", "")
        raw_body = self._read_body()
        if "multipart/form-data" in content_type:
            fields, files = parse_multipart_form(content_type, raw_body)
            avatar_url = ""
            if "avatar" in files:
                fname, fdata = files["avatar"]
                avatar_url = save_uploaded_image(fname, fdata)
        else:
            fields = json.loads(raw_body.decode("utf-8")) if raw_body else {}
            avatar_url = str(fields.get("avatar_url", "")).strip()

        name = str(fields.get("name", "")).strip()
        village = str(fields.get("village", "")).strip()
        taluk = str(fields.get("taluk", "")).strip()
        craft_specialty = str(fields.get("craft_specialty", "")).strip()
        years_raw = str(fields.get("years_experience", "5")).strip()
        phone = str(fields.get("phone", "")).strip()
        bio = str(fields.get("bio", "")).strip()
        dk_confirm = str(fields.get("dk_resident_confirm", "true")).strip().lower()

        if dk_confirm not in ("1", "true", "yes", "on"):
            raise ValueError("Seller must be a local artisan based in Dakshina Kannada district.")
        if len(name) < 2:
            raise ValueError("Artisan name is required.")
        if len(village) < 2:
            raise ValueError("Village / town name in Dakshina Kannada is required.")
        if taluk not in DAKSHINA_KANNADA_TALUKS:
            raise ValueError(f"Taluk must be within Dakshina Kannada: {', '.join(DAKSHINA_KANNADA_TALUKS)}")
        if len(craft_specialty) < 3:
            raise ValueError("Please specify your handmade craft specialty.")
        if len(phone) < 7:
            raise ValueError("Please enter a valid contact phone number.")
        if len(bio) < 10:
            raise ValueError("Please share a short bio about your craft tradition (at least 10 characters).")

        years_exp = int(years_raw) if years_raw.isdigit() else 5
        if not avatar_url:
            avatar_url = "/static/images/handicraft.jpg"

        conn = get_connection()
        try:
            cur = conn.execute(
                """
                INSERT INTO artisans (
                    name, village, taluk, craft_specialty, years_experience,
                    phone, bio, avatar_url, verified_dk, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (name, village, taluk, craft_specialty, years_exp, phone, bio, avatar_url, utc_now_iso()),
            )
            conn.commit()
            created = row_to_dict(
                conn.execute("SELECT * FROM artisans WHERE id = ?", (cur.lastrowid,)).fetchone()
            )
            created["product_count"] = 0
            created["products"] = []
        finally:
            conn.close()

        self._send_json(201, {"artisan": created, "message": f"Welcome, {name}! Your Dakshina Kannada artisan profile is active."})

    def _build_cart_payload(self, conn: sqlite3.Connection, sid: str) -> dict[str, Any]:
        rows = conn.execute(
            """
            SELECT
                c.product_id,
                c.quantity,
                p.title,
                p.category,
                p.price,
                p.image_url,
                p.stock,
                a.name AS artisan_name,
                a.village AS artisan_village,
                a.taluk AS artisan_taluk
            FROM cart_items c
            JOIN products p ON c.product_id = p.id
            JOIN artisans a ON p.artisan_id = a.id
            WHERE c.session_id = ?
            ORDER BY c.id DESC
            """,
            (sid,),
        ).fetchall()
        items = []
        subtotal = 0
        count = 0
        for r in rows:
            d = row_to_dict(r)
            d["line_total"] = d["price"] * d["quantity"]
            subtotal += d["line_total"]
            count += d["quantity"]
            items.append(d)
        return {
            "session_id": sid,
            "items": items,
            "item_count": count,
            "subtotal": subtotal,
        }

    def _handle_get_cart(self, sid: str) -> None:
        conn = get_connection()
        try:
            payload = self._build_cart_payload(conn, sid)
        finally:
            conn.close()
        self._send_json(200, payload)

    def _handle_add_cart(self) -> None:
        sid = self._get_session_id()
        data = self._read_json()
        product_id = data.get("product_id")
        qty = int(data.get("quantity", 1))
        if not isinstance(product_id, int) and not str(product_id).isdigit():
            raise ValueError("Valid product_id is required.")
        product_id = int(product_id)
        if qty < 1:
            qty = 1

        conn = get_connection()
        try:
            prod = conn.execute("SELECT id, stock FROM products WHERE id = ?", (product_id,)).fetchone()
            if not prod:
                raise ValueError("Product not found.")
            existing = conn.execute(
                "SELECT quantity FROM cart_items WHERE session_id = ? AND product_id = ?",
                (sid, product_id),
            ).fetchone()
            if existing:
                new_qty = min(existing["quantity"] + qty, max(prod["stock"], 20))
                conn.execute(
                    "UPDATE cart_items SET quantity = ? WHERE session_id = ? AND product_id = ?",
                    (new_qty, sid, product_id),
                )
            else:
                conn.execute(
                    "INSERT INTO cart_items (session_id, product_id, quantity, created_at) VALUES (?, ?, ?, ?)",
                    (sid, product_id, qty, utc_now_iso()),
                )
            conn.commit()
            payload = self._build_cart_payload(conn, sid)
        finally:
            conn.close()
        self._send_json(200, payload)

    def _handle_update_cart(self) -> None:
        sid = self._get_session_id()
        data = self._read_json()
        product_id = int(data.get("product_id", 0))
        qty = int(data.get("quantity", 0))
        if product_id <= 0:
            raise ValueError("Valid product_id is required.")

        conn = get_connection()
        try:
            if qty <= 0:
                conn.execute(
                    "DELETE FROM cart_items WHERE session_id = ? AND product_id = ?",
                    (sid, product_id),
                )
            else:
                conn.execute(
                    "UPDATE cart_items SET quantity = ? WHERE session_id = ? AND product_id = ?",
                    (min(qty, 25), sid, product_id),
                )
            conn.commit()
            payload = self._build_cart_payload(conn, sid)
        finally:
            conn.close()
        self._send_json(200, payload)

    def _handle_create_order(self) -> None:
        sid = self._get_session_id()
        data = self._read_json()

        customer_name = str(data.get("customer_name", "")).strip()
        customer_phone = str(data.get("customer_phone", "")).strip()
        delivery_address = str(data.get("delivery_address", "")).strip()
        city_pin = str(data.get("city_pin", "")).strip()
        payment_method = str(data.get("payment_method", "Demo UPI (No Real Charge)")).strip()
        notes = str(data.get("notes", "")).strip()
        buy_now_item = data.get("buy_now_item")

        if len(customer_name) < 2:
            raise ValueError("Please enter your full name.")
        if len(customer_phone) < 7:
            raise ValueError("Please enter a valid phone number.")
        if len(delivery_address) < 5:
            raise ValueError("Please enter your delivery address.")
        if len(city_pin) < 3:
            raise ValueError("Please enter city & PIN code.")

        conn = get_connection()
        try:
            items_to_order: list[dict[str, Any]] = []
            using_cart = False

            if isinstance(buy_now_item, dict) and buy_now_item.get("product_id"):
                pid = int(buy_now_item["product_id"])
                qty = max(1, int(buy_now_item.get("quantity", 1)))
                row = conn.execute(
                    """
                    SELECT p.id AS product_id, p.title, p.price, a.name AS artisan_name, a.village AS artisan_village
                    FROM products p JOIN artisans a ON p.artisan_id = a.id
                    WHERE p.id = ?
                    """,
                    (pid,),
                ).fetchone()
                if not row:
                    raise ValueError("Selected product was not found.")
                d = row_to_dict(row)
                d["quantity"] = qty
                items_to_order.append(d)
            else:
                using_cart = True
                cart_rows = conn.execute(
                    """
                    SELECT c.product_id, c.quantity, p.title, p.price, a.name AS artisan_name, a.village AS artisan_village
                    FROM cart_items c
                    JOIN products p ON c.product_id = p.id
                    JOIN artisans a ON p.artisan_id = a.id
                    WHERE c.session_id = ?
                    """,
                    (sid,),
                ).fetchall()
                items_to_order = [row_to_dict(r) for r in cart_rows]

            if not items_to_order:
                raise ValueError("Your cart is empty. Add a handmade item first.")

            total_amount = sum(it["price"] * it["quantity"] for it in items_to_order)
            order_code = f"DK-{secrets.token_hex(3).upper()}"
            now = utc_now_iso()

            cur = conn.execute(
                """
                INSERT INTO orders (
                    order_code, session_id, customer_name, customer_phone,
                    delivery_address, city_pin, payment_method, notes,
                    total_amount, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed (Demo Checkout)', ?)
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

            for it in items_to_order:
                conn.execute(
                    """
                    INSERT INTO order_items (
                        order_id, product_id, product_title, artisan_name,
                        artisan_village, unit_price, quantity
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order_id,
                        it["product_id"],
                        it["title"],
                        it["artisan_name"],
                        it["artisan_village"],
                        it["price"],
                        it["quantity"],
                    ),
                )

            if using_cart:
                conn.execute("DELETE FROM cart_items WHERE session_id = ?", (sid,))

            conn.commit()
        finally:
            conn.close()

        self._send_json(
            201,
            {
                "order": {
                    "order_code": order_code,
                    "customer_name": customer_name,
                    "delivery_address": delivery_address,
                    "city_pin": city_pin,
                    "payment_method": payment_method,
                    "total_amount": total_amount,
                    "status": "Confirmed (Demo Checkout)",
                    "items": items_to_order,
                    "created_at": now,
                    "demo_notice": "Demo Checkout — No real payment was charged.",
                }
            },
        )

    def _handle_list_orders(self, sid: str) -> None:
        conn = get_connection()
        try:
            orders = [
                row_to_dict(r)
                for r in conn.execute(
                    "SELECT * FROM orders WHERE session_id = ? ORDER BY id DESC LIMIT 10",
                    (sid,),
                ).fetchall()
            ]
            for o in orders:
                o["items"] = [
                    row_to_dict(ir)
                    for ir in conn.execute(
                        "SELECT * FROM order_items WHERE order_id = ?", (o["id"],)
                    ).fetchall()
                ]
        finally:
            conn.close()
        self._send_json(200, {"orders": orders})

    def _handle_contact(self) -> None:
        data = self._read_json()
        name = str(data.get("name", "")).strip()
        contact = str(data.get("email_or_phone", "")).strip()
        subject = str(data.get("subject", "General Craft Inquiry")).strip()
        message = str(data.get("message", "")).strip()

        if len(name) < 2:
            raise ValueError("Please enter your name.")
        if len(contact) < 4:
            raise ValueError("Please enter an email or phone number.")
        if len(message) < 5:
            raise ValueError("Please enter your message.")

        conn = get_connection()
        try:
            conn.execute(
                "INSERT INTO contact_messages (name, email_or_phone, subject, message, created_at) VALUES (?, ?, ?, ?, ?)",
                (name, contact, subject, message, utc_now_iso()),
            )
            conn.commit()
        finally:
            conn.close()

        self._send_json(
            201,
            {"message": "Dhanyavaada! Your message has been received by the Dakshina Kannada Craft Collective."},
        )


def run_server(host: str = "0.0.0.0", port: int = 8000) -> None:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    server = ThreadingHTTPServer((host, port), CraftsHandler)
    print(f"Dakshina Kannada Crafts running at http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...", flush=True)
        server.server_close()


if __name__ == "__main__":
    host_env = os.environ.get("HOST") or "0.0.0.0"
    port_env = int(os.environ.get("PORT") or "8000")
    run_server(host=host_env, port=port_env)
