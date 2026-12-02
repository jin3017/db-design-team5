"""POS style sale entry with FEFO inventory deduction."""

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from app.repositories.sql import fetch_all, fetch_one
from app.security import login_required
from app.services.operations import BusinessError, complete_sale

sales_bp = Blueprint("sales", __name__, url_prefix="/sales")


def _lookup_product(lookup: str, value):
    conditions = {
        "barcode": "BINARY p.barcode = BINARY %s",
        "product_id": "p.product_id = %s",
    }
    condition = conditions.get(lookup)
    if not condition:
        raise ValueError("상품 조회 조건이 올바르지 않습니다.")
    return fetch_one(
        "SELECT p.product_id,p.product_name,p.barcode,p.sale_status, "
        "COALESCE(SUM(CASE WHEN l.expiry_date IS NULL OR l.expiry_date>=CURDATE() "
        "THEN l.remain_qty ELSE 0 END),0) AS available "
        "FROM PRODUCT p LEFT JOIN STOCK_LOT l ON l.product_id=p.product_id "
        "AND l.is_disposed=FALSE AND l.remain_qty>0 "
        f"WHERE {condition} GROUP BY p.product_id,p.product_name,p.barcode,p.sale_status",
        (value,),
    )


def _add_product_to_cart(product, qty: int) -> str | None:
    if not product:
        return "등록된 상품을 찾을 수 없습니다. 바코드 또는 상품을 확인해 주세요."
    if product["sale_status"] != "ON_SALE":
        return "판매 중지된 상품입니다."
    available = int(product["available"] or 0)
    if available < 1:
        return "판매 가능한 재고가 없습니다."

    cart = session.get("sale_cart", {})
    key = str(product["product_id"])
    current_qty = int(cart.get(key, 0))
    if current_qty + qty > available:
        return f"판매 가능한 재고는 {available}개입니다. 장바구니 수량을 확인해 주세요."

    cart[key] = current_qty + qty
    session["sale_cart"] = cart
    return None


def _cart_rows():
    cart = session.get("sale_cart", {})
    if not cart:
        return [], 0
    ids = [int(key) for key in cart]
    placeholders = ",".join(["%s"] * len(ids))
    products = fetch_all(
        f"SELECT product_id,product_name,barcode,sale_price FROM PRODUCT WHERE product_id IN ({placeholders})",
        tuple(ids),
    )
    result = []
    total = 0
    by_id = {row["product_id"]: row for row in products}
    for product_id in ids:
        product = by_id.get(product_id)
        if not product:
            continue
        qty = int(cart[str(product_id)])
        amount = qty * int(product["sale_price"])
        result.append({**product, "qty": qty, "amount": amount})
        total += amount
    return result, total


@sales_bp.get("/")
@login_required
def index():
    query = request.args.get("q", "").strip()
    products = fetch_all(
        "SELECT p.product_id,p.product_name,p.barcode,p.sale_price, "
        "COALESCE(SUM(CASE WHEN l.expiry_date IS NULL OR l.expiry_date>=CURDATE() THEN l.remain_qty ELSE 0 END),0) AS available "
        "FROM PRODUCT p LEFT JOIN STOCK_LOT l ON l.product_id=p.product_id AND l.is_disposed=FALSE "
        "WHERE p.sale_status='ON_SALE' AND (%s='' OR p.product_name LIKE %s OR p.barcode LIKE %s) "
        "GROUP BY p.product_id,p.product_name,p.barcode,p.sale_price ORDER BY p.product_name LIMIT 300",
        (query, f"%{query}%", f"%{query}%"),
    )
    cart_rows, total = _cart_rows()
    return render_template("sales.html", products=products, cart_rows=cart_rows, total=total, query=query)


@sales_bp.post("/cart/add")
@login_required
def add_to_cart():
    try:
        product_id = int(request.form.get("product_id", ""))
        qty = int(request.form.get("qty", "1"))
        if qty < 1:
            raise ValueError("수량은 1개 이상이어야 합니다.")
        product = _lookup_product("product_id", product_id)
        error = _add_product_to_cart(product, qty)
        if error:
            flash(error, "warning")
        else:
            flash(f"{product['product_name']} {qty}개를 판매 목록에 담았습니다.", "success")
    except ValueError as exc:
        flash(str(exc) or "상품과 수량을 확인해 주세요.", "warning")
    return redirect(url_for("sales.index"))


@sales_bp.post("/scan")
@login_required
def scan_barcode():
    barcode = request.form.get("barcode", "").strip()
    if not barcode:
        flash("바코드를 입력해 주세요.", "warning")
        return redirect(url_for("sales.index"))

    product = _lookup_product("barcode", barcode)
    error = _add_product_to_cart(product, 1)
    if error:
        flash(error, "warning")
    else:
        flash(f"{product['product_name']} 1개를 판매 목록에 담았습니다.", "success")
    return redirect(url_for("sales.index"))


@sales_bp.post("/cart/remove/<int:product_id>")
@login_required
def remove_from_cart(product_id):
    cart = session.get("sale_cart", {})
    cart.pop(str(product_id), None)
    session["sale_cart"] = cart
    return redirect(url_for("sales.index"))


@sales_bp.post("/checkout")
@login_required
def checkout():
    try:
        cart = {int(key): int(value) for key, value in session.get("sale_cart", {}).items()}
        sale_id = complete_sale(g.user["emp_id"], cart)
        session.pop("sale_cart", None)
        flash(f"판매 #{sale_id}를 저장했습니다. 재고는 소비기한 우선(FEFO)으로 차감했습니다.", "success")
    except (ValueError, BusinessError) as exc:
        flash(str(exc), "warning")
    return redirect(url_for("sales.index"))
