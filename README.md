# Karavali Karigari — Dakshina Kannada Crafts Marketplace

A full-stack, zero-dependency Python + SQLite web marketplace dedicated exclusively to **100% handmade crafts created by local artisans in Dakshina Kannada district, Karnataka**.

## Features

1. **Handmade Bags Showcase**: Dedicated featured collection of Koraga palm-leaf totes, Moodabidri handloom cotton-jute slings, and Sullia banana-fiber carryalls.
2. **Local Artisans Directory**: Browse verified artisans across Dakshina Kannada taluks and villages (Kinnigoli, Bantwal, Moodabidri, Venur, Puttur, Sullia), view their craft stories, and filter products by artisan.
3. **6 Curated Craft Categories**: `Handmade Bags`, `Baskets`, `Pottery`, `Jewellery`, `Wooden Crafts`, and `Traditional Handicrafts`.
4. **Real-Time Search & Filtering**: Search by product, materials, artisan name, or village, plus category pills, village filter, and price/recency sorting.
5. **Product Details Modal**: High-resolution photo, materials, dimensions, stock, and full artisan seller card with village & contact details.
6. **Shopping Cart**: Slide-over cart drawer persisted in SQLite (`cart_items`) with add, quantity update, and remove controls.
7. **Buy Now (Demo Checkout)**: Instant Buy Now or full cart checkout with simulated payment options (`Demo UPI`, `Demo Cash on Delivery`, `Demo Card`) and SQLite order receipts—no real charges or Shopify/paid services.
8. **Artisan Seller Registration & Craft Upload**: Local Dakshina Kannada artisans can register their profile and upload new handmade products with image file upload and mandatory handmade attestation.
9. **About Us**: Explains our artisan-first, zero-factory-made mission across Tulunadu.
10. **Contact Us**: Dakshina Kannada Artisan Hub contact details and SQLite-backed inquiry form.

## Running Locally

Requires Python 3.10+ (no external packages needed):

```powershell
cd C:\Users\vandi\.gemini\antigravity\scratch\dakshina-kannada-crafts
python server.py
```

Then open **http://127.0.0.1:8000** in your browser.

## Free Deployment on Render

1. Push this folder to a GitHub repository.
2. In Render, click **New + -> Web Service** and connect your repository (or use **Blueprint** with `render.yaml`).
3. Use these settings:
   - **Runtime**: `Python 3`
   - **Instance Type**: `Free`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python server.py`
   - **Health Check Path**: `/api/health`

> **Note on Render Free Tier:** Render's free tier uses an ephemeral filesystem. Seeded artisans and products are created automatically on startup in `crafts.db`, while newly uploaded products/orders persist until the free instance spins down or redeploys.
