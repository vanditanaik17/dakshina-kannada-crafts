"""SQLite database setup, schema, and authentic Dakshina Kannada seed data."""

from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DB_PATH") or (BASE_DIR / "crafts.db"))

ALLOWED_CATEGORIES = [
    "Handmade Bags",
    "Baskets",
    "Pottery",
    "Jewellery",
    "Wooden Crafts",
    "Traditional Handicrafts",
]

DAKSHINA_KANNADA_TALUKS = [
    "Mangaluru",
    "Bantwal",
    "Puttur",
    "Belthangady",
    "Sullia",
    "Moodabidri",
    "Mulki",
    "Ullal",
    "Kadaba",
]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _repair_legacy_image_paths(conn: sqlite3.Connection) -> None:
    """Convert any existing /static/images/... paths in SQLite to root /... paths."""
    conn.execute(
        """
        UPDATE products
        SET image_url = '/' || substr(image_url, length('/static/images/') + 1)
        WHERE image_url LIKE '/static/images/%'
        """
    )
    conn.execute(
        """
        UPDATE artisans
        SET avatar_url = '/' || substr(avatar_url, length('/static/images/') + 1)
        WHERE avatar_url LIKE '/static/images/%'
        """
    )


def init_db() -> None:
    """Create tables if missing and seed initial artisans & crafts on first run."""
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS artisans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                village TEXT NOT NULL,
                taluk TEXT NOT NULL,
                craft_specialty TEXT NOT NULL,
                years_experience INTEGER NOT NULL DEFAULT 5,
                phone TEXT NOT NULL,
                bio TEXT NOT NULL,
                avatar_url TEXT NOT NULL DEFAULT '',
                verified_dk INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                price INTEGER NOT NULL,
                description TEXT NOT NULL,
                materials TEXT NOT NULL,
                dimensions TEXT NOT NULL DEFAULT '',
                image_url TEXT NOT NULL,
                artisan_id INTEGER NOT NULL REFERENCES artisans(id) ON DELETE CASCADE,
                stock INTEGER NOT NULL DEFAULT 5,
                is_featured_bag INTEGER NOT NULL DEFAULT 0,
                handmade_pledge INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS cart_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
                quantity INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                UNIQUE(session_id, product_id)
            );

            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_code TEXT NOT NULL UNIQUE,
                session_id TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                customer_phone TEXT NOT NULL,
                delivery_address TEXT NOT NULL,
                city_pin TEXT NOT NULL,
                payment_method TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                total_amount INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Confirmed (Demo Order)',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                product_id INTEGER NOT NULL,
                product_title TEXT NOT NULL,
                artisan_name TEXT NOT NULL,
                artisan_village TEXT NOT NULL,
                unit_price INTEGER NOT NULL,
                quantity INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS contact_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email_or_phone TEXT NOT NULL,
                subject TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

        existing = conn.execute("SELECT COUNT(*) FROM artisans").fetchone()[0]
        if existing == 0:
            _seed_data(conn)
        else:
            _repair_legacy_image_paths(conn)
        conn.commit()
    finally:
        conn.close()


def _seed_data(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()
    artisans = [
        (
            "Shanta Koraga",
            "Kinnigoli",
            "Mulki",
            "Koraga Palm-Leaf & Cane Basketry & Woven Bags",
            24,
            "+91 94482 11204",
            "Third-generation Koraga weaver from Kinnigoli crafting sturdy reed baskets and eco-friendly palm-leaf bags using forest cane harvested sustainably in Dakshina Kannada.",
            "/baskets.jpg",
            1,
            now,
        ),
        (
            "Meenakshi Acharya",
            "Moodabidri",
            "Moodabidri",
            "Handloom Cotton-Jute Bags & Kasuti Stitching",
            14,
            "+91 98451 67320",
            "Handloom bag maker in Moodabidri weaving coastal khadi cotton, natural jute, and traditional Kasuti geometric motifs into durable everyday bags.",
            "/bag-handloom.jpg",
            1,
            now,
        ),
        (
            "Ramesh Kulal",
            "Bantwal",
            "Bantwal",
            "Coastal Red Terracotta Pottery & Oil Lamps",
            18,
            "+91 94490 38411",
            "Potter from the Netravati riverbank in Bantwal shaping mineral-rich coastal clay on a traditional kick-wheel and firing pots in wood kilns.",
            "/pottery.jpg",
            1,
            now,
        ),
        (
            "Lakshmi Bhat",
            "Puttur",
            "Puttur",
            "Terracotta, Wooden Bead & Brass Temple Jewellery",
            12,
            "+91 97412 55890",
            "Jewellery artisan from Puttur hand-sculpting lightweight terracotta pendants, hand-painting them with natural mineral pigments, and pairing them with antique brass beads.",
            "/jewellery.jpg",
            1,
            now,
        ),
        (
            "Narayana Poojary",
            "Venur",
            "Belthangady",
            "Jackwood & Rosewood Yakshagana Wood Carvings",
            28,
            "+91 94801 72930",
            "Master woodcarver from Venur sculpting Yakshagana masks, temple motifs, and coastal wildlife figures from seasoned local jackwood using hand chisels.",
            "/woodcraft.jpg",
            1,
            now,
        ),
        (
            "Devappa Gowda",
            "Sullia",
            "Sullia",
            "Coconut-Shell Lamps, Banana-Fiber Bags & Areca Crafts",
            16,
            "+91 99018 44125",
            "Rural craft innovator in Sullia transforming fallen arecanut sheaths, coconut shells, and banana stem fiber into warm home lamps, carryalls, and festive toranas.",
            "/handicraft.jpg",
            1,
            now,
        ),
    ]

    conn.executemany(
        """
        INSERT INTO artisans (
            name, village, taluk, craft_specialty, years_experience,
            phone, bio, avatar_url, verified_dk, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        artisans,
    )

    artisan_rows = conn.execute("SELECT id, name FROM artisans").fetchall()
    aid = {row["name"]: row["id"] for row in artisan_rows}

    products = [
        (
            "Kinnigoli Koraga Woven Palm-Leaf Tote",
            "Handmade Bags",
            1250,
            "Hand-braided from sun-cured coastal palm leaf and split cane by Koraga artisans in Kinnigoli. Finished with soft hand-twisted cotton handles and an unbleached cotton inner lining.",
            "Sun-cured wild palm leaf, split cane, organic cotton handles",
            "38 cm x 32 cm x 14 cm",
            "/bag-woven.jpg",
            aid["Shanta Koraga"],
            6,
            1,
            1,
            now,
        ),
        (
            "Karavali Handloom Cotton & Jute Sling Bag",
            "Handmade Bags",
            890,
            "Woven on a wooden pit loom in Moodabidri using natural jute and deep kumkum-dyed cotton yarn. Features a hand-braided shoulder strap, inner pocket, and brass-accented tassel closure.",
            "Handloom cotton, natural jute, antique brass tassel",
            "26 cm x 22 cm x 8 cm",
            "/bag-handloom.jpg",
            aid["Meenakshi Acharya"],
            9,
            1,
            1,
            now,
        ),
        (
            "Sullia Banana-Fiber & Cane Market Bag",
            "Handmade Bags",
            1150,
            "Crafted in Sullia from extracted banana-stem fibers spun into thick twine and reinforced with flexible cane ribs. Breathable, sturdy, and zero plastic—ideal for daily markets or coastal travel.",
            "Spun banana-stem fiber, seasoned cane rim, cotton tape",
            "36 cm x 30 cm x 15 cm",
            "/bag-woven.jpg",
            aid["Devappa Gowda"],
            5,
            1,
            1,
            now,
        ),
        (
            "Moodabidri Kasuti-Stitched Khadi Tote",
            "Handmade Bags",
            980,
            "Heavy-weave unbleached khadi canvas bag embellished with hand-embroidered Karnataka Kasuti temple-border geometric stitches in vermilion and mustard cotton threads.",
            "Unbleached khadi cotton, hand-dyed embroidery thread",
            "35 cm x 38 cm x 10 cm",
            "/bag-handloom.jpg",
            aid["Meenakshi Acharya"],
            7,
            1,
            1,
            now,
        ),
        (
            "Koraga Bamboo & Cane Storage Basket Set",
            "Baskets",
            1100,
            "Nesting pair of handwoven utility baskets shaped from tender Western Ghats bamboo strips and bound with cane fiber. Built to last decades in coastal humidity.",
            "Split bamboo, wild cane binding",
            "Large: 32 cm dia, Medium: 24 cm dia",
            "/baskets.jpg",
            aid["Shanta Koraga"],
            4,
            0,
            1,
            now,
        ),
        (
            "Bantwal Woven Cane Harvest & Fruit Basket",
            "Baskets",
            760,
            "Open-weave shallow basket traditionally used across Tulunadu homes for drying spices, arranging festive fruits, and storing fresh produce.",
            "Seasoned bamboo strips, natural cane rim",
            "34 cm diameter x 11 cm height",
            "/baskets.jpg",
            aid["Shanta Koraga"],
            8,
            0,
            1,
            now,
        ),
        (
            "Bantwal Carved Terracotta Water Matka",
            "Pottery",
            850,
            "Wheel-thrown from Netravati riverside red clay and hand-incised with traditional Tulunadu wave bands. Naturally cools drinking water without any chemical glaze.",
            "Natural coastal red terracotta clay",
            "30 cm height, 6 Litre capacity",
            "/pottery.jpg",
            aid["Ramesh Kulal"],
            5,
            0,
            1,
            now,
        ),
        (
            "Tulunadu Hand-Pinched Clay Deepa Set (6 Pcs)",
            "Pottery",
            420,
            "Set of six traditional carved terracotta oil lamps fired in a slow wood kiln in Bantwal, crafted for Karthika Deepotsava and daily porch lighting.",
            "Wood-fired red clay, natural mineral slip",
            "8 cm diameter each",
            "/pottery.jpg",
            aid["Ramesh Kulal"],
            14,
            0,
            1,
            now,
        ),
        (
            "Puttur Terracotta & Brass Bead Necklace Set",
            "Jewellery",
            680,
            "Hand-moulded clay lotus pendant baked and painted in warm vermilion and turmeric tones, strung with braided cotton cord and antique brass beads, with matching jhumkas.",
            "Baked terracotta clay, mineral pigments, brass beads, cotton cord",
            "Adjustable 46 cm chain + 4 cm earrings",
            "/jewellery.jpg",
            aid["Lakshmi Bhat"],
            6,
            0,
            1,
            now,
        ),
        (
            "Karavali Carved Wood & Brass Jhumka Pair",
            "Jewellery",
            540,
            "Feather-light hand-turned areca wood bells capped with antique brass domes and crimson seed-bead drops, made in Puttur.",
            "Areca palm wood, brass findings, glass seed beads",
            "5.5 cm drop length",
            "/jewellery.jpg",
            aid["Lakshmi Bhat"],
            10,
            0,
            1,
            now,
        ),
        (
            "Venur Hand-Carved Yakshagana Wall Mask",
            "Wooden Crafts",
            2450,
            "Chiseled from a single block of seasoned local jackwood by master carver Narayana Poojary, depicting the expressive crown and face of Yakshagana theatre.",
            "Seasoned Dakshina Kannada jackwood, natural lacquer & mineral colour",
            "28 cm x 20 cm x 9 cm",
            "/woodcraft.jpg",
            aid["Narayana Poojary"],
            3,
            0,
            1,
            now,
        ),
        (
            "Belthangady Jackwood Carved Heritage Elephant",
            "Wooden Crafts",
            1650,
            "Hand-sculpted ceremonial elephant figurine sanded smooth with beeswax and natural oil polish, celebrating coastal temple woodcraft heritage.",
            "Seasoned jackwood, natural beeswax finish",
            "18 cm x 14 cm x 9 cm",
            "/woodcraft.jpg",
            aid["Narayana Poojary"],
            4,
            0,
            1,
            now,
        ),
        (
            "Sullia Carved Coconut-Shell Star Lamp",
            "Traditional Handicrafts",
            790,
            "Upcycled mature coconut shell hand-drilled with star constellations and polished with coconut oil. Projects warm ambient patterns across walls when lit with a warm LED or diya.",
            "Mature coconut shell, coir hanging cord, brass ring",
            "14 cm diameter",
            "/handicraft.jpg",
            aid["Devappa Gowda"],
            7,
            0,
            1,
            now,
        ),
        (
            "Arecanut Sheath & Palm-Leaf Wall Torana",
            "Traditional Handicrafts",
            620,
            "Hand-stitched festive doorway torana fashioned from pressed arecanut leaf sheaths and woven palm-leaf medallions, bringing natural coastal warmth to home entrances.",
            "Pressed arecanut sheath, cured palm leaf, cotton twine",
            "95 cm length",
            "/handicraft.jpg",
            aid["Devappa Gowda"],
            6,
            0,
            1,
            now,
        ),
    ]

    conn.executemany(
        """
        INSERT INTO products (
            title, category, price, description, materials, dimensions,
            image_url, artisan_id, stock, is_featured_bag, handmade_pledge, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        products,
    )
