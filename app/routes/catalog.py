"""Category, product, supplier, and supplier-product master data."""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.repositories.sql import fetch_all, fetch_one, transaction
from app.security import owner_required

catalog_bp = Blueprint("catalog", __name__, url_prefix="/catalog")


def _number(name, label, minimum=0):
    try:
        value = int(request.form.get(name, ""))
    except (TypeError, ValueError):
        raise ValueError(f"{label}은(는) 숫자로 입력해 주세요.")
    if value < minimum:
        raise ValueError(f"{label}은(는) {minimum} 이상이어야 합니다.")
    return value


@catalog_bp.route("/products", methods=["GET", "POST"])
@owner_required
def products():
    if request.method == "POST":
        try:
            name = request.form.get("product_name", "").strip()
            barcode = request.form.get("barcode", "").strip()
            category_id = _number("category_id", "카테고리", 1)
            purchase_price = _number("purchase_price", "매입가")
            sale_price = _number("sale_price", "판매가")
            safety_stock = _number("safety_stock", "안전재고")
            if not name or not barcode:
                raise ValueError("상품명과 바코드를 입력해 주세요.")
            with transaction() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT is_active FROM CATEGORY WHERE category_id=%s", (category_id,))
                    category = cur.fetchone()
                    if not category or not category["is_active"]:
                        raise ValueError("사용 중인 카테고리를 선택해 주세요.")
                    cur.execute(
                        "INSERT INTO PRODUCT (product_name,barcode,category_id,purchase_price,sale_price,safety_stock,expiry_managed) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        (name, barcode, category_id, purchase_price, sale_price, safety_stock,
                         request.form.get("expiry_managed") == "1"),
                    )
            flash("상품을 등록했습니다.", "success")
        except ValueError as exc:
            flash(str(exc), "warning")
        except Exception:
            flash("상품 등록에 실패했습니다. 바코드 중복 또는 카테고리 상태를 확인해 주세요.", "danger")
        return redirect(url_for("catalog.products"))
    query = request.args.get("q", "").strip()
    rows = fetch_all(
        "SELECT p.product_id,p.product_name,p.barcode,c.category_name,p.purchase_price,p.sale_price,p.safety_stock,p.sale_status, "
        "COALESCE(SUM(CASE WHEN l.expiry_date IS NULL OR l.expiry_date>=CURDATE() THEN l.remain_qty ELSE 0 END),0) AS available "
        "FROM PRODUCT p JOIN CATEGORY c ON c.category_id=p.category_id LEFT JOIN STOCK_LOT l ON l.product_id=p.product_id AND l.is_disposed=FALSE "
        "WHERE (%s='' OR p.product_name LIKE %s OR p.barcode LIKE %s) "
        "GROUP BY p.product_id,p.product_name,p.barcode,c.category_name,p.purchase_price,p.sale_price,p.safety_stock,p.sale_status "
        "ORDER BY p.product_name LIMIT 300", (query, f"%{query}%", f"%{query}%"),
    )
    categories = fetch_all("SELECT category_id,category_name FROM CATEGORY WHERE is_active=TRUE ORDER BY category_name")
    all_products = fetch_all("SELECT product_id,product_name FROM PRODUCT ORDER BY product_name")
    return render_template("catalog.html", page="products", title="상품 조회·등록", description="바코드, 가격, 안전재고와 소비기한 관리 여부를 설정합니다.",
        rows=rows, columns=[("product_id","ID"),("product_name","상품명"),("barcode","바코드"),("category_name","카테고리"),("purchase_price","매입가"),("sale_price","판매가"),("available","가용재고"),("safety_stock","안전재고"),("sale_status","판매상태")],
        categories=categories, all_products=all_products, query=query)


@catalog_bp.post("/products/<int:product_id>/update")
@owner_required
def update_product(product_id):
    try:
        purchase_price = _number("purchase_price", "매입가")
        sale_price = _number("sale_price", "판매가")
        safety_stock = _number("safety_stock", "안전재고")
        status = request.form.get("sale_status")
        if status not in ("ON_SALE", "STOPPED"):
            raise ValueError("판매상태가 올바르지 않습니다.")
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT product_id FROM PRODUCT WHERE product_id=%s", (product_id,))
                if not cur.fetchone():
                    raise ValueError("상품을 찾을 수 없습니다.")
                cur.execute("UPDATE PRODUCT SET purchase_price=%s,sale_price=%s,safety_stock=%s,sale_status=%s WHERE product_id=%s",
                            (purchase_price,sale_price,safety_stock,status,product_id))
        flash("상품 정보를 수정했습니다.", "success")
    except ValueError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("catalog.products"))


@catalog_bp.route("/categories", methods=["GET", "POST"])
@owner_required
def categories():
    if request.method == "POST":
        name = request.form.get("category_name", "").strip()
        if not name:
            flash("카테고리명을 입력해 주세요.", "warning")
        else:
            try:
                with transaction() as conn:
                    with conn.cursor() as cur:
                        cur.execute("INSERT INTO CATEGORY (category_name) VALUES (%s)", (name,))
                flash("카테고리를 등록했습니다.", "success")
            except Exception:
                flash("이미 사용 중인 카테고리명이거나 등록할 수 없습니다.", "danger")
        return redirect(url_for("catalog.categories"))
    rows = fetch_all("SELECT category_id,category_name,IF(is_active,'사용','중지') AS state FROM CATEGORY ORDER BY category_name")
    return render_template("catalog.html", page="categories", title="카테고리 관리", description="상품 분류 기준정보를 등록하고 사용 상태를 관리합니다.",
        rows=rows, columns=[("category_id","ID"),("category_name","카테고리명"),("state","상태")])


@catalog_bp.post("/categories/<int:category_id>/toggle")
@owner_required
def toggle_category(category_id):
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE CATEGORY SET is_active=NOT is_active WHERE category_id=%s", (category_id,))
    flash("카테고리 상태를 변경했습니다.", "success")
    return redirect(url_for("catalog.categories"))


@catalog_bp.route("/suppliers", methods=["GET", "POST"])
@owner_required
def suppliers():
    if request.method == "POST":
        name = request.form.get("supplier_name", "").strip()
        phone = request.form.get("phone", "").strip() or None
        contact = request.form.get("contact_name", "").strip() or None
        if not name:
            flash("공급업체명을 입력해 주세요.", "warning")
        else:
            try:
                with transaction() as conn:
                    with conn.cursor() as cur:
                        cur.execute("INSERT INTO SUPPLIER (supplier_name,phone,contact_name) VALUES (%s,%s,%s)", (name,phone,contact))
                flash("공급업체를 등록했습니다.", "success")
            except Exception:
                flash("이미 등록된 공급업체명이거나 등록할 수 없습니다.", "danger")
        return redirect(url_for("catalog.suppliers"))
    rows = fetch_all(
        "SELECT s.supplier_id,s.supplier_name,s.phone,s.contact_name,s.trade_status,COUNT(sp.product_id) AS product_count "
        "FROM SUPPLIER s LEFT JOIN SUPPLIER_PRODUCT sp ON sp.supplier_id=s.supplier_id "
        "GROUP BY s.supplier_id,s.supplier_name,s.phone,s.contact_name,s.trade_status ORDER BY s.supplier_name"
    )
    products = fetch_all("SELECT product_id,product_name FROM PRODUCT WHERE sale_status='ON_SALE' ORDER BY product_name")
    active_suppliers = fetch_all("SELECT supplier_id,supplier_name FROM SUPPLIER WHERE trade_status='ACTIVE' ORDER BY supplier_name")
    return render_template("catalog.html", page="suppliers", title="공급업체 관리", description="거래처와 공급상품별 매입 단가를 관리합니다.",
        rows=rows, columns=[("supplier_id","ID"),("supplier_name","공급업체"),("contact_name","담당자"),("phone","연락처"),("product_count","거래상품 수"),("trade_status","거래상태")],
        products=products, active_suppliers=active_suppliers)


@catalog_bp.post("/suppliers/<int:supplier_id>/toggle")
@owner_required
def toggle_supplier(supplier_id):
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE SUPPLIER SET trade_status=IF(trade_status='ACTIVE','STOPPED','ACTIVE') WHERE supplier_id=%s", (supplier_id,))
    flash("공급업체 거래 상태를 변경했습니다.", "success")
    return redirect(url_for("catalog.suppliers"))


@catalog_bp.post("/supplier-products")
@owner_required
def save_supplier_product():
    try:
        supplier_id = _number("supplier_id", "공급업체", 1)
        product_id = _number("product_id", "상품", 1)
        price = _number("supply_price", "공급가")
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT trade_status FROM SUPPLIER WHERE supplier_id=%s", (supplier_id,))
                supplier = cur.fetchone()
                cur.execute("SELECT sale_status FROM PRODUCT WHERE product_id=%s", (product_id,))
                product = cur.fetchone()
                if not supplier or supplier["trade_status"] != "ACTIVE" or not product or product["sale_status"] != "ON_SALE":
                    raise ValueError("거래 중인 공급업체와 판매 중인 상품을 선택해 주세요.")
                cur.execute("INSERT INTO SUPPLIER_PRODUCT (supplier_id,product_id,supply_price) VALUES (%s,%s,%s) "
                            "ON DUPLICATE KEY UPDATE supply_price=VALUES(supply_price)", (supplier_id,product_id,price))
        flash("공급상품 단가를 저장했습니다.", "success")
    except ValueError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("catalog.suppliers"))
