/**
 * Karavali Karigari — Dakshina Kannada Crafts Marketplace Frontend
 */

const state = {
  sessionId: getOrCreateCartSession(),
  categories: [],
  taluks: [],
  villages: [],
  artisans: [],
  products: [],
  cart: { items: [], item_count: 0, subtotal: 0 },
  filters: {
    q: "",
    category: "All",
    village: "",
    artisanId: "",
    artisanName: "",
    sort: "popular",
  },
  checkoutMode: "cart", // "cart" | "buy_now"
  buyNowProduct: null,
};

function getOrCreateCartSession() {
  const key = "dk_crafts_session_id";
  let sid = localStorage.getItem(key);
  if (!sid) {
    sid = "dk_" + Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
    localStorage.setItem(key, sid);
  }
  return sid;
}

async function apiFetch(url, options = {}) {
  const headers = new Headers(options.headers || {});
  headers.set("X-Cart-Session", state.sessionId);
  const res = await fetch(url, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

function formatINR(amount) {
  return "₹" + Number(amount || 0).toLocaleString("en-IN");
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text ?? "";
  return div.innerHTML;
}

let toastTimer = null;
function showToast(msg) {
  const el = document.getElementById("toastBanner");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.add("hidden"), 3200);
}

// ---------------- INITIALIZATION ----------------

document.addEventListener("DOMContentLoaded", async () => {
  bindEvents();
  await Promise.all([loadMeta(), loadFeaturedBags(), loadProducts(), loadArtisans(), loadCart(), loadOrdersCount()]);
});

function bindEvents() {
  // Mobile nav toggle
  const menuBtn = document.getElementById("mobileMenuBtn");
  const nav = document.getElementById("mainNav");
  menuBtn.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    menuBtn.setAttribute("aria-expanded", String(open));
  });
  nav.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => nav.classList.remove("open"));
  });

  // Hero search
  document.getElementById("heroSearchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const q = document.getElementById("heroSearchInput").value.trim();
    state.filters.q = q;
    document.getElementById("catalogSearchInput").value = q;
    loadProducts();
    document.getElementById("catalog").scrollIntoView({ behavior: "smooth" });
  });

  // View all bags button
  document.getElementById("viewAllBagsBtn").addEventListener("click", () => {
    setCategoryFilter("Handmade Bags");
    document.getElementById("catalog").scrollIntoView({ behavior: "smooth" });
  });

  // Catalog search & filters
  let searchDebounce = null;
  document.getElementById("catalogSearchInput").addEventListener("input", (e) => {
    clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      state.filters.q = e.target.value.trim();
      loadProducts();
    }, 220);
  });

  document.getElementById("villageFilter").addEventListener("change", (e) => {
    state.filters.village = e.target.value;
    loadProducts();
  });

  document.getElementById("sortSelect").addEventListener("change", (e) => {
    state.filters.sort = e.target.value;
    loadProducts();
  });

  document.getElementById("resetFiltersBtn").addEventListener("click", resetFilters);
  document.getElementById("clearArtisanFilterBtn").addEventListener("click", () => {
    state.filters.artisanId = "";
    state.filters.artisanName = "";
    renderActiveFilterBanner();
    loadProducts();
  });

  // Artisan taluk filter
  document.getElementById("artisanTalukFilter").addEventListener("change", (e) => {
    loadArtisans(e.target.value);
  });

  // Seller tabs
  document.querySelectorAll(".sell-tab").forEach((tab) => {
    tab.addEventListener("click", () => switchSellTab(tab.dataset.tab));
  });

  // Product image preview
  document.getElementById("prodImageFile").addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    const wrap = document.getElementById("prodImagePreviewWrap");
    const img = document.getElementById("prodImagePreview");
    if (!file) {
      wrap.classList.add("hidden");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      img.src = reader.result;
      wrap.classList.remove("hidden");
    };
    reader.readAsDataURL(file);
  });

  // Forms
  document.getElementById("uploadProductForm").addEventListener("submit", handleProductUpload);
  document.getElementById("registerArtisanForm").addEventListener("submit", handleArtisanRegister);
  document.getElementById("contactForm").addEventListener("submit", handleContactSubmit);
  document.getElementById("checkoutForm").addEventListener("submit", handleCheckoutSubmit);

  // Cart drawer & modals
  document.getElementById("openCartBtn").addEventListener("click", openCartDrawer);
  document.getElementById("closeCartBtn").addEventListener("click", closeCartDrawer);
  document.getElementById("cartDrawerBackdrop").addEventListener("click", closeCartDrawer);
  document.getElementById("proceedCheckoutBtn").addEventListener("click", () => {
    closeCartDrawer();
    openCheckoutModal("cart", null);
  });

  document.getElementById("closeProductModal").addEventListener("click", closeProductModal);
  document.getElementById("productModalBackdrop").addEventListener("click", (e) => {
    if (e.target.id === "productModalBackdrop") closeProductModal();
  });

  document.getElementById("closeCheckoutModal").addEventListener("click", closeCheckoutModal);
  document.getElementById("checkoutModalBackdrop").addEventListener("click", (e) => {
    if (e.target.id === "checkoutModalBackdrop") closeCheckoutModal();
  });

  document.getElementById("openOrdersBtn").addEventListener("click", openOrdersModal);
  document.getElementById("closeOrdersModal").addEventListener("click", () => {
    document.getElementById("ordersModalBackdrop").classList.add("hidden");
  });
  document.getElementById("ordersModalBackdrop").addEventListener("click", (e) => {
    if (e.target.id === "ordersModalBackdrop") {
      document.getElementById("ordersModalBackdrop").classList.add("hidden");
    }
  });
}

// ---------------- DATA LOADERS ----------------

async function loadMeta() {
  const meta = await apiFetch("/api/meta");
  state.categories = meta.categories || [];
  state.taluks = meta.taluks || [];
  state.villages = meta.villages || [];

  document.getElementById("statArtisans").textContent = meta.stats?.artisans ?? 0;
  document.getElementById("statVillages").textContent = meta.stats?.villages ?? 0;
  document.getElementById("statProducts").textContent = meta.stats?.products ?? 0;

  renderCategoryBar();
  populateSelects();
}

function renderCategoryBar() {
  const bar = document.getElementById("categoryBar");
  const totalCount = state.categories.reduce((acc, c) => acc + c.count, 0);
  const pills = [
    { name: "All", label: "All Handmade Crafts", count: totalCount },
    ...state.categories.map((c) => ({ name: c.name, label: c.name, count: c.count })),
  ];

  bar.innerHTML = pills
    .map(
      (p) => `
      <button type="button" class="cat-pill ${state.filters.category === p.name ? "active" : ""}" data-category="${escapeHtml(p.name)}">
        <span>${escapeHtml(p.label)}</span>
        <span class="cat-cnt">${p.count}</span>
      </button>
    `
    )
    .join("");

  bar.querySelectorAll(".cat-pill").forEach((btn) => {
    btn.addEventListener("click", () => setCategoryFilter(btn.dataset.category));
  });
}

function populateSelects() {
  const villageSel = document.getElementById("villageFilter");
  const currentVillage = villageSel.value;
  villageSel.innerHTML = `<option value="">All DK Villages</option>` +
    state.villages.map((v) => `<option value="${escapeHtml(v)}">${escapeHtml(v)}</option>`).join("");
  villageSel.value = currentVillage;

  const talukSel = document.getElementById("artisanTalukFilter");
  const currentTaluk = talukSel.value || "All";
  talukSel.innerHTML = `<option value="All">All Dakshina Kannada Taluks</option>` +
    state.taluks.map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)} Taluk</option>`).join("");
  talukSel.value = currentTaluk;

  const artTalukSel = document.getElementById("artTaluk");
  artTalukSel.innerHTML = state.taluks
    .map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`)
    .join("");
}

function setCategoryFilter(category) {
  state.filters.category = category;
  renderCategoryBar();
  loadProducts();
}

function resetFilters() {
  state.filters = {
    q: "",
    category: "All",
    village: "",
    artisanId: "",
    artisanName: "",
    sort: "popular",
  };
  document.getElementById("heroSearchInput").value = "";
  document.getElementById("catalogSearchInput").value = "";
  document.getElementById("villageFilter").value = "";
  document.getElementById("sortSelect").value = "popular";
  renderCategoryBar();
  renderActiveFilterBanner();
  loadProducts();
}

function renderActiveFilterBanner() {
  const banner = document.getElementById("activeFilterBanner");
  const textEl = document.getElementById("activeFilterText");
  if (state.filters.artisanId) {
    textEl.textContent = `Showing handmade crafts by ${state.filters.artisanName}`;
    banner.classList.remove("hidden");
  } else {
    banner.classList.add("hidden");
  }
}

async function loadFeaturedBags() {
  const data = await apiFetch("/api/products?featured_bags=1&sort=popular");
  const bags = data.products || [];
  const grid = document.getElementById("featuredBagsGrid");
  grid.innerHTML = bags.slice(0, 4).map((p) => createProductCardHtml(p)).join("");
  attachProductCardHandlers(grid);
}

async function loadProducts() {
  const params = new URLSearchParams();
  if (state.filters.q) params.set("q", state.filters.q);
  if (state.filters.category && state.filters.category !== "All") {
    params.set("category", state.filters.category);
  }
  if (state.filters.village) params.set("village", state.filters.village);
  if (state.filters.artisanId) params.set("artisan_id", state.filters.artisanId);
  params.set("sort", state.filters.sort);

  const data = await apiFetch(`/api/products?${params.toString()}`);
  state.products = data.products || [];

  const countText = document.getElementById("catalogCountText");
  countText.textContent = `Showing ${state.products.length} handmade ${state.products.length === 1 ? "craft" : "crafts"}`;

  const grid = document.getElementById("catalogGrid");
  if (state.products.length === 0) {
    grid.innerHTML = `
      <div class="empty-state">
        <h3>No matching handmade crafts found</h3>
        <p>Try clearing your search or choosing another Dakshina Kannada village or category.</p>
      </div>
    `;
    return;
  }

  grid.innerHTML = state.products.map((p) => createProductCardHtml(p)).join("");
  attachProductCardHandlers(grid);
}

function createProductCardHtml(p) {
  return `
    <article class="product-card" data-product-id="${p.id}">
      <div class="product-thumb js-open-detail" data-id="${p.id}">
        <img src="${escapeHtml(p.image_url)}" alt="${escapeHtml(p.title)}" loading="lazy" />
        <div class="thumb-badges">
          <span class="cat-badge">${escapeHtml(p.category)}</span>
          <span class="village-badge">${escapeHtml(p.artisan_village)}</span>
        </div>
      </div>
      <div class="product-body">
        <h3 class="product-title js-open-detail" data-id="${p.id}">${escapeHtml(p.title)}</h3>
        <div class="product-artisan">By ${escapeHtml(p.artisan_name)} • ${escapeHtml(p.artisan_village)}</div>
        <p class="product-desc">${escapeHtml(p.description)}</p>
        <div class="product-price-row">
          <span class="price-tag">${formatINR(p.price)}</span>
          <span class="stock-note">${p.stock} handmade in stock</span>
        </div>
        <div class="card-actions">
          <button type="button" class="btn btn-outline btn-sm js-add-cart" data-id="${p.id}">Add to Cart</button>
          <button type="button" class="btn btn-primary btn-sm js-buy-now" data-id="${p.id}">Buy Now</button>
          <button type="button" class="btn btn-ghost btn-sm btn-details js-open-detail" data-id="${p.id}">View Details &amp; Artisan</button>
        </div>
      </div>
    </article>
  `;
}

function attachProductCardHandlers(container) {
  container.querySelectorAll(".js-open-detail").forEach((el) => {
    el.addEventListener("click", () => openProductModal(Number(el.dataset.id)));
  });
  container.querySelectorAll(".js-add-cart").forEach((el) => {
    el.addEventListener("click", () => addToCart(Number(el.dataset.id), 1));
  });
  container.querySelectorAll(".js-buy-now").forEach((el) => {
    el.addEventListener("click", () => startBuyNow(Number(el.dataset.id)));
  });
}

// ---------------- ARTISANS ----------------

async function loadArtisans(taluk = "All") {
  const qs = taluk && taluk !== "All" ? `?taluk=${encodeURIComponent(taluk)}` : "";
  const data = await apiFetch(`/api/artisans${qs}`);
  state.artisans = data.artisans || [];

  // Keep seller dropdown synced with all artisans when loading "All"
  if (taluk === "All") {
    const sel = document.getElementById("prodArtisanSelect");
    const prev = sel.value;
    sel.innerHTML = state.artisans
      .map((a) => `<option value="${a.id}">${escapeHtml(a.name)} (${escapeHtml(a.village)}, ${escapeHtml(a.taluk)})</option>`)
      .join("");
    if (prev && state.artisans.some((a) => String(a.id) === prev)) {
      sel.value = prev;
    }
  }

  const grid = document.getElementById("artisansGrid");
  if (state.artisans.length === 0) {
    grid.innerHTML = `<div class="empty-state"><p>No artisans found in this taluk yet. Register one below!</p></div>`;
    return;
  }

  grid.innerHTML = state.artisans
    .map((a) => {
      const chips = (a.products || [])
        .slice(0, 3)
        .map(
          (prod) =>
            `<button type="button" class="mini-craft-chip js-artisan-product" data-prod-id="${prod.id}">${escapeHtml(prod.title)}</button>`
        )
        .join("");

      return `
      <article class="artisan-card">
        <div class="artisan-top">
          <img class="artisan-avatar" src="${escapeHtml(a.avatar_url || "/static/images/handicraft.jpg")}" alt="${escapeHtml(a.name)}" />
          <div>
            <h3>${escapeHtml(a.name)}</h3>
            <div class="artisan-location">${escapeHtml(a.village)} Village, ${escapeHtml(a.taluk)} Taluk</div>
            <div class="artisan-specialty">${escapeHtml(a.craft_specialty)}</div>
          </div>
        </div>
        <p class="artisan-bio">${escapeHtml(a.bio)}</p>
        ${chips ? `<div class="artisan-products-chips">${chips}</div>` : ""}
        <div class="artisan-footer">
          <span>${a.years_experience} yrs experience • ${a.product_count} crafts</span>
          <button type="button" class="btn btn-outline btn-sm js-filter-artisan" data-id="${a.id}" data-name="${escapeHtml(a.name)}">
            See Crafts
          </button>
        </div>
      </article>
      `;
    })
    .join("");

  grid.querySelectorAll(".js-artisan-product").forEach((btn) => {
    btn.addEventListener("click", () => openProductModal(Number(btn.dataset.prodId)));
  });

  grid.querySelectorAll(".js-filter-artisan").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.filters.artisanId = btn.dataset.id;
      state.filters.artisanName = btn.dataset.name;
      state.filters.category = "All";
      renderCategoryBar();
      renderActiveFilterBanner();
      loadProducts();
      document.getElementById("catalog").scrollIntoView({ behavior: "smooth" });
    });
  });
}

// ---------------- PRODUCT DETAILS MODAL ----------------

async function openProductModal(productId) {
  const data = await apiFetch(`/api/products/${productId}`);
  const p = data.product;
  const more = data.more_by_artisan || [];

  const content = document.getElementById("productModalContent");
  content.innerHTML = `
    <div class="detail-img-wrap">
      <img src="${escapeHtml(p.image_url)}" alt="${escapeHtml(p.title)}" />
    </div>
    <div>
      <div class="detail-meta-pills">
        <span class="cat-badge">${escapeHtml(p.category)}</span>
        <span class="village-badge">Made in ${escapeHtml(p.artisan_village)}, ${escapeHtml(p.artisan_taluk)}</span>
        <span class="no-factory-tag">100% Handmade</span>
      </div>
      <h2 id="modalProductTitle">${escapeHtml(p.title)}</h2>
      <div class="price-tag" style="font-size:1.55rem; margin-bottom:0.6rem;">${formatINR(p.price)}</div>
      <p style="margin:0 0 0.75rem; color:var(--ink);">${escapeHtml(p.description)}</p>
      <div class="detail-specs">
        <div><strong>Materials:</strong> ${escapeHtml(p.materials)}</div>
        ${p.dimensions ? `<div><strong>Dimensions:</strong> ${escapeHtml(p.dimensions)}</div>` : ""}
        <div><strong>Availability:</strong> ${p.stock} handmade pieces ready</div>
      </div>

      <div class="detail-seller-box">
        <h4>Artisan Seller: ${escapeHtml(p.artisan_name)}</h4>
        <div style="font-size:0.84rem; font-weight:600; color:var(--areca); margin-bottom:0.3rem;">
          ${escapeHtml(p.artisan_village)} Village, ${escapeHtml(p.artisan_taluk)} Taluk • ${p.artisan_experience} yrs craft experience
        </div>
        <p style="margin:0 0 0.5rem; font-size:0.85rem; color:var(--muted);">${escapeHtml(p.artisan_bio)}</p>
        <div style="font-size:0.82rem; color:var(--ink);">
          <strong>Artisan Contact:</strong> ${escapeHtml(p.artisan_phone)}
        </div>
      </div>

      <div class="detail-buy-row">
        <button type="button" class="btn btn-outline" id="modalAddCartBtn">Add to Cart</button>
        <button type="button" class="btn btn-primary" id="modalBuyNowBtn">Buy Now (Demo Checkout)</button>
        <button type="button" class="btn btn-ghost" id="modalSeeArtisanBtn">More by ${escapeHtml(p.artisan_name)}</button>
      </div>

      ${
        more.length > 0
          ? `<div style="margin-top:1rem; padding-top:0.8rem; border-top:1px dashed var(--border);">
               <strong style="font-size:0.85rem;">Other crafts by ${escapeHtml(p.artisan_name)}:</strong>
               <div class="artisan-products-chips" style="margin-top:0.45rem;">
                 ${more
                   .map(
                     (m) =>
                       `<button type="button" class="mini-craft-chip js-modal-related" data-id="${m.id}">${escapeHtml(m.title)} (${formatINR(m.price)})</button>`
                   )
                   .join("")}
               </div>
             </div>`
          : ""
      }
    </div>
  `;

  document.getElementById("modalAddCartBtn").addEventListener("click", async () => {
    await addToCart(p.id, 1);
    closeProductModal();
    openCartDrawer();
  });

  document.getElementById("modalBuyNowBtn").addEventListener("click", () => {
    closeProductModal();
    openCheckoutModal("buy_now", p);
  });

  document.getElementById("modalSeeArtisanBtn").addEventListener("click", () => {
    closeProductModal();
    state.filters.artisanId = String(p.artisan_id);
    state.filters.artisanName = p.artisan_name;
    state.filters.category = "All";
    renderCategoryBar();
    renderActiveFilterBanner();
    loadProducts();
    document.getElementById("catalog").scrollIntoView({ behavior: "smooth" });
  });

  content.querySelectorAll(".js-modal-related").forEach((btn) => {
    btn.addEventListener("click", () => openProductModal(Number(btn.dataset.id)));
  });

  document.getElementById("productModalBackdrop").classList.remove("hidden");
}

function closeProductModal() {
  document.getElementById("productModalBackdrop").classList.add("hidden");
}

// ---------------- SHOPPING CART ----------------

async function loadCart() {
  state.cart = await apiFetch("/api/cart");
  renderCart();
}

async function addToCart(productId, quantity = 1) {
  try {
    state.cart = await apiFetch("/api/cart", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ product_id: productId, quantity }),
    });
    renderCart();
    showToast("Added handmade craft to your cart");
  } catch (err) {
    showToast(err.message);
  }
}

async function updateCartQty(productId, quantity) {
  state.cart = await apiFetch("/api/cart", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ product_id: productId, quantity }),
  });
  renderCart();
}

async function removeFromCart(productId) {
  state.cart = await apiFetch(`/api/cart/${productId}`, { method: "DELETE" });
  renderCart();
}

function renderCart() {
  document.getElementById("cartCountBadge").textContent = state.cart.item_count || 0;
  document.getElementById("cartSubtotal").textContent = formatINR(state.cart.subtotal || 0);

  const container = document.getElementById("cartItemsContainer");
  const footer = document.getElementById("cartFooter");

  if (!state.cart.items || state.cart.items.length === 0) {
    container.innerHTML = `
      <div class="empty-state" style="margin-top:1rem;">
        <h4>Your craft cart is empty</h4>
        <p>Explore handmade bags, baskets, pottery, and more from Dakshina Kannada artisans.</p>
      </div>
    `;
    footer.classList.add("hidden");
    return;
  }

  footer.classList.remove("hidden");
  container.innerHTML = state.cart.items
    .map(
      (item) => `
      <div class="cart-item-row">
        <img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.title)}" />
        <div>
          <strong style="font-size:0.94rem;">${escapeHtml(item.title)}</strong>
          <div style="font-size:0.78rem; color:var(--areca); font-weight:600;">
            ${escapeHtml(item.artisan_name)} • ${escapeHtml(item.artisan_village)}
          </div>
          <div style="font-size:0.86rem; font-weight:700; color:var(--kumkum); margin-top:2px;">
            ${formatINR(item.price)} × ${item.quantity} = ${formatINR(item.line_total)}
          </div>
          <div class="cart-qty-controls">
            <button type="button" class="qty-btn js-cart-dec" data-id="${item.product_id}" data-qty="${item.quantity - 1}">−</button>
            <span>${item.quantity}</span>
            <button type="button" class="qty-btn js-cart-inc" data-id="${item.product_id}" data-qty="${item.quantity + 1}">+</button>
            <button type="button" class="remove-link js-cart-rem" data-id="${item.product_id}">Remove</button>
          </div>
        </div>
      </div>
    `
    )
    .join("");

  container.querySelectorAll(".js-cart-dec, .js-cart-inc").forEach((btn) => {
    btn.addEventListener("click", () => updateCartQty(Number(btn.dataset.id), Number(btn.dataset.qty)));
  });
  container.querySelectorAll(".js-cart-rem").forEach((btn) => {
    btn.addEventListener("click", () => removeFromCart(Number(btn.dataset.id)));
  });
}

function openCartDrawer() {
  document.getElementById("cartDrawerBackdrop").classList.remove("hidden");
  document.getElementById("cartDrawer").classList.add("open");
}

function closeCartDrawer() {
  document.getElementById("cartDrawerBackdrop").classList.add("hidden");
  document.getElementById("cartDrawer").classList.remove("open");
}

// ---------------- BUY NOW / DEMO CHECKOUT ----------------

async function startBuyNow(productId) {
  let prod = state.products.find((p) => p.id === productId);
  if (!prod) {
    const res = await apiFetch(`/api/products/${productId}`);
    prod = res.product;
  }
  openCheckoutModal("buy_now", prod);
}

function openCheckoutModal(mode, buyNowProduct) {
  state.checkoutMode = mode;
  state.buyNowProduct = buyNowProduct;

  const formBody = document.getElementById("checkoutModalBody");
  const receiptBody = document.getElementById("checkoutReceiptBody");
  formBody.classList.remove("hidden");
  receiptBody.classList.add("hidden");
  document.getElementById("checkoutStatus").textContent = "";

  const summaryEl = document.getElementById("checkoutItemsSummary");
  const totalEl = document.getElementById("checkoutTotalAmount");

  if (mode === "buy_now" && buyNowProduct) {
    summaryEl.innerHTML = `
      <div><strong>Direct Buy Now:</strong> ${escapeHtml(buyNowProduct.title)}</div>
      <div style="color:var(--muted);">Crafted by ${escapeHtml(buyNowProduct.artisan_name)} (${escapeHtml(buyNowProduct.artisan_village)}) • Qty: 1</div>
    `;
    totalEl.textContent = formatINR(buyNowProduct.price);
  } else {
    const items = state.cart.items || [];
    if (items.length === 0) {
      showToast("Add a handmade product to cart first.");
      return;
    }
    summaryEl.innerHTML = items
      .map(
        (it) =>
          `<div><strong>${escapeHtml(it.title)}</strong> × ${it.quantity} — ${formatINR(it.line_total)} <small>(${escapeHtml(it.artisan_village)})</small></div>`
      )
      .join("");
    totalEl.textContent = formatINR(state.cart.subtotal);
  }

  document.getElementById("checkoutModalBackdrop").classList.remove("hidden");
}

function closeCheckoutModal() {
  document.getElementById("checkoutModalBackdrop").classList.add("hidden");
}

async function handleCheckoutSubmit(e) {
  e.preventDefault();
  const statusEl = document.getElementById("checkoutStatus");
  statusEl.textContent = "Confirming demo order...";
  statusEl.className = "form-status";

  const payload = {
    customer_name: document.getElementById("custName").value.trim(),
    customer_phone: document.getElementById("custPhone").value.trim(),
    delivery_address: document.getElementById("custAddress").value.trim(),
    city_pin: document.getElementById("custCityPin").value.trim(),
    payment_method: document.getElementById("custPaymentMethod").value,
    notes: document.getElementById("custNotes").value.trim(),
  };

  if (state.checkoutMode === "buy_now" && state.buyNowProduct) {
    payload.buy_now_item = { product_id: state.buyNowProduct.id, quantity: 1 };
  }

  try {
    const res = await apiFetch("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    const order = res.order;
    await Promise.all([loadCart(), loadOrdersCount()]);

    document.getElementById("checkoutModalBody").classList.add("hidden");
    const receipt = document.getElementById("checkoutReceiptBody");
    receipt.classList.remove("hidden");
    receipt.innerHTML = `
      <div class="demo-checkout-banner">${escapeHtml(order.demo_notice)}</div>
      <h2>Dhanyavaada, ${escapeHtml(order.customer_name)}!</h2>
      <p>Your demo order has been recorded and routed to the Dakshina Kannada artisan collective.</p>
      <div class="receipt-box">
        <div><strong>Order Code:</strong> ${escapeHtml(order.order_code)}</div>
        <div><strong>Status:</strong> ${escapeHtml(order.status)}</div>
        <div><strong>Payment Method:</strong> ${escapeHtml(order.payment_method)}</div>
        <div><strong>Deliver To:</strong> ${escapeHtml(order.delivery_address)}, ${escapeHtml(order.city_pin)}</div>
        <hr style="border:none; border-top:1px dashed rgba(35,75,54,0.3); margin:0.65rem 0;" />
        ${order.items
          .map(
            (it) =>
              `<div style="margin-bottom:0.35rem;">• ${escapeHtml(it.product_title || it.title)} (×${it.quantity}) — <strong>${escapeHtml(it.artisan_name)}</strong>, ${escapeHtml(it.artisan_village)}</div>`
          )
          .join("")}
        <div style="margin-top:0.75rem; font-size:1.1rem;"><strong>Demo Total: ${formatINR(order.total_amount)}</strong></div>
      </div>
      <button type="button" class="btn btn-primary btn-block" id="doneReceiptBtn">Continue Exploring Crafts</button>
    `;
    document.getElementById("doneReceiptBtn").addEventListener("click", closeCheckoutModal);
    document.getElementById("checkoutForm").reset();
  } catch (err) {
    statusEl.textContent = err.message;
    statusEl.className = "form-status error";
  }
}

async function loadOrdersCount() {
  const data = await apiFetch("/api/orders");
  const orders = data.orders || [];
  document.getElementById("ordersCountBadge").textContent = orders.length;
  return orders;
}

async function openOrdersModal() {
  const orders = await loadOrdersCount();
  const listEl = document.getElementById("ordersHistoryList");
  if (orders.length === 0) {
    listEl.innerHTML = `<div class="empty-state"><p>No demo orders placed yet in this session.</p></div>`;
  } else {
    listEl.innerHTML = orders
      .map(
        (o) => `
      <div class="order-history-card">
        <div style="display:flex; justify-content:space-between; margin-bottom:0.35rem;">
          <strong>${escapeHtml(o.order_code)}</strong>
          <span class="no-factory-tag">${escapeHtml(o.status)}</span>
        </div>
        <div><strong>${escapeHtml(o.customer_name)}</strong> • ${escapeHtml(o.city_pin)}</div>
        <div style="color:var(--muted); margin:0.3rem 0;">
          ${(o.items || []).map((i) => `${escapeHtml(i.product_title)} × ${i.quantity} (${escapeHtml(i.artisan_village)})`).join(", ")}
        </div>
        <div><strong>Total: ${formatINR(o.total_amount)}</strong> • ${escapeHtml(o.payment_method)}</div>
      </div>
    `
      )
      .join("");
  }
  document.getElementById("ordersModalBackdrop").classList.remove("hidden");
}

// ---------------- SELLER REGISTRATION & UPLOAD ----------------

function switchSellTab(paneId) {
  document.querySelectorAll(".sell-tab").forEach((t) => {
    t.classList.toggle("active", t.dataset.tab === paneId);
  });
  document.querySelectorAll(".sell-form").forEach((f) => {
    f.classList.toggle("active", f.dataset.pane === paneId);
  });
}

async function handleArtisanRegister(e) {
  e.preventDefault();
  const statusEl = document.getElementById("registerArtisanStatus");
  statusEl.textContent = "Registering artisan profile...";
  statusEl.className = "form-status";

  const form = e.target;
  const fd = new FormData(form);
  if (!document.getElementById("artResidentConfirm").checked) {
    statusEl.textContent = "Please confirm your workshop is in Dakshina Kannada.";
    statusEl.className = "form-status error";
    return;
  }

  try {
    const res = await apiFetch("/api/artisans", { method: "POST", body: fd });
    statusEl.textContent = res.message;
    statusEl.className = "form-status success";
    form.reset();

    await Promise.all([loadMeta(), loadArtisans("All")]);
    document.getElementById("prodArtisanSelect").value = String(res.artisan.id);
    showToast(`Registered ${res.artisan.name}! You can now upload products.`);
    switchSellTab("uploadProductPane");
  } catch (err) {
    statusEl.textContent = err.message;
    statusEl.className = "form-status error";
  }
}

async function handleProductUpload(e) {
  e.preventDefault();
  const statusEl = document.getElementById("uploadProductStatus");
  statusEl.textContent = "Publishing handmade product...";
  statusEl.className = "form-status";

  const form = e.target;
  const fd = new FormData(form);

  try {
    const res = await apiFetch("/api/products", { method: "POST", body: fd });
    statusEl.textContent = res.message;
    statusEl.className = "form-status success";
    form.reset();
    document.getElementById("prodImagePreviewWrap").classList.add("hidden");

    state.filters.sort = "newest";
    document.getElementById("sortSelect").value = "newest";
    await Promise.all([loadMeta(), loadFeaturedBags(), loadProducts(), loadArtisans("All")]);
    showToast(`Published "${res.product.title}"!`);
  } catch (err) {
    statusEl.textContent = err.message;
    statusEl.className = "form-status error";
  }
}

// ---------------- CONTACT US ----------------

async function handleContactSubmit(e) {
  e.preventDefault();
  const statusEl = document.getElementById("contactStatus");
  statusEl.textContent = "Sending message...";
  statusEl.className = "form-status";

  try {
    const res = await apiFetch("/api/contact", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: document.getElementById("contactName").value.trim(),
        email_or_phone: document.getElementById("contactEmailOrPhone").value.trim(),
        subject: document.getElementById("contactSubject").value,
        message: document.getElementById("contactMessage").value.trim(),
      }),
    });
    statusEl.textContent = res.message;
    statusEl.className = "form-status success";
    e.target.reset();
  } catch (err) {
    statusEl.textContent = err.message;
    statusEl.className = "form-status error";
  }
}
