"""Purchase orders and receipt workflows."""

from datetime import date

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.repositories.sql import fetch_all, fetch_one, transaction
from app.security import login_required, owner_required
from app.services.operations import BusinessError, create_purchase_order, record_receipt

purchasing_bp = Blueprint("purchasing", __name__, url_prefix="/purchasing")


def _parse_lines(raw: str, expected_columns: int):
    lines = []
    for line_no, raw_line in enumerate(raw.splitlines(), 1):
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        parts = [part.strip() for part in raw_line.split(",")]
        if len(parts) != expected_columns:
            raise ValueError(f"{line_no}번째 줄의 입력 형식이 올바르지 않습니다.")
        lines.append(parts)
    return lines


def _parse_order_lines(raw):
    parsed = []
    for parts in _parse_lines(raw, 2):
        try:
            parsed.append((int(parts[0]), int(parts[1])))
        except ValueError:
            raise ValueError("발주 입력은 상품ID,수량 형식의 숫자로 작성해 주세요.")
    return parsed


def _parse_receipt_lines(raw, receipt_type):
    parsed = []
    for parts in _parse_lines(raw, 4):
        try:
            if receipt_type == "PO":
                key, qty, damaged = int(parts[0]), int(parts[1]), int(parts[2])
                expiry = None if parts[3] in ("", "-") else date.fromisoformat(parts[3]).isoformat()
                parsed.append({"po_detail_id": key, "received_qty": qty, "damaged_qty": damaged, "expiry_date": expiry})
            else:
                key, qty, damaged = int(parts[0]), int(parts[1]), int(parts[2])
                expiry = None if parts[3] in ("", "-") else date.fromisoformat(parts[3]).isoformat()
                parsed.append({"product_id": key, "received_qty": qty, "damaged_qty": damaged, "expiry_date": expiry})
        except ValueError:
            raise ValueError("입고 입력 형식을 확인해 주세요. 수량은 숫자, 소비기한은 YYYY-MM-DD 또는 -로 입력합니다.")
    return parsed


@purchasing_bp.route("/orders", methods=["GET", "POST"])
@owner_required
def orders():
    if request.method == "POST":
        try:
            supplier_id = int(request.form.get("supplier_id", ""))
            po_date = date.fromisoformat(request.form.get("po_date") or date.today().isoformat()).isoformat()
            items = _parse_order_lines(request.form.get("items", ""))
            po_id = create_purchase_order(g.user["emp_id"], supplier_id, po_date, items)
            flash(f"발주서 #{po_id}를 임시저장했습니다. 점주 승인 후 입고할 수 있습니다.", "success")
        except (ValueError, BusinessError) as exc:
            flash(str(exc), "warning")
        return redirect(url_for("purchasing.orders"))
    rows = fetch_all(
        "SELECT po.po_id,po.po_date,s.supplier_name,po.status,po.total_amount,po.created_by, "
        "e.emp_name AS creator,COUNT(d.po_detail_id) AS line_count,COALESCE(SUM(d.received_qty),0) AS received_qty "
        "FROM PURCHASE_ORDER po JOIN SUPPLIER s ON s.supplier_id=po.supplier_id JOIN EMPLOYEE e ON e.emp_id=po.created_by "
        "LEFT JOIN PO_DETAIL d ON d.po_id=po.po_id GROUP BY po.po_id,po.po_date,s.supplier_name,po.status,po.total_amount,po.created_by,e.emp_name "
        "ORDER BY po.po_id DESC LIMIT 200"
    )
    suppliers = fetch_all("SELECT supplier_id,supplier_name FROM SUPPLIER WHERE trade_status='ACTIVE' ORDER BY supplier_name")
    products = fetch_all(
        "SELECT sp.supplier_id,p.product_id,p.product_name,sp.supply_price FROM SUPPLIER_PRODUCT sp "
        "JOIN PRODUCT p ON p.product_id=sp.product_id WHERE p.sale_status='ON_SALE' ORDER BY sp.supplier_id,p.product_name"
    )
    return render_template("purchasing.html", page="orders", rows=rows, suppliers=suppliers, products=products,
                           today=date.today().isoformat())


@purchasing_bp.get("/receipts")
@login_required
def receipts():
    pending_orders = fetch_all(
        "SELECT po.po_id,po.po_date,po.status,s.supplier_name,COUNT(d.po_detail_id) AS line_count, "
        "COALESCE(SUM(d.order_qty-d.received_qty),0) AS pending_qty "
        "FROM PURCHASE_ORDER po JOIN SUPPLIER s ON s.supplier_id=po.supplier_id "
        "JOIN PO_DETAIL d ON d.po_id=po.po_id WHERE po.status IN ('APPROVED','PARTIAL') "
        "GROUP BY po.po_id,po.po_date,po.status,s.supplier_name ORDER BY po.po_date,po.po_id LIMIT 200"
    )
    rows = fetch_all(
        "SELECT r.receipt_id,r.receipt_type,r.po_id,r.received_at,e.emp_name,s.supplier_name, "
        "COUNT(d.receipt_detail_id) AS line_count,COALESCE(SUM(d.received_qty),0) AS received_qty, "
        "COALESCE(SUM(d.damaged_qty),0) AS damaged_qty "
        "FROM RECEIPT r JOIN EMPLOYEE e ON e.emp_id=r.received_by LEFT JOIN SUPPLIER s ON s.supplier_id=r.supplier_id "
        "LEFT JOIN RECEIPT_DETAIL d ON d.receipt_id=r.receipt_id "
        "GROUP BY r.receipt_id,r.receipt_type,r.po_id,r.received_at,e.emp_name,s.supplier_name "
        "ORDER BY r.received_at DESC,r.receipt_id DESC LIMIT 300"
    )
    return render_template("purchasing.html", page="receipts", rows=rows, pending_orders=pending_orders)


@purchasing_bp.get("/orders/<int:po_id>")
@owner_required
def order_detail(po_id):
    order = fetch_one(
        "SELECT po.*,s.supplier_name,e.emp_name AS creator,a.emp_name AS approver "
        "FROM PURCHASE_ORDER po JOIN SUPPLIER s ON s.supplier_id=po.supplier_id "
        "JOIN EMPLOYEE e ON e.emp_id=po.created_by LEFT JOIN EMPLOYEE a ON a.emp_id=po.approved_by WHERE po.po_id=%s", (po_id,)
    )
    if not order:
        return render_template("error.html", code=404, message="발주서를 찾을 수 없습니다."), 404
    details = fetch_all(
        "SELECT d.po_detail_id,d.product_id,p.product_name,d.order_qty,d.received_qty,d.supply_price,d.amount "
        "FROM PO_DETAIL d JOIN PRODUCT p ON p.product_id=d.product_id WHERE d.po_id=%s ORDER BY p.product_name", (po_id,)
    )
    return render_template("purchase_detail.html", order=order, details=details)


@purchasing_bp.post("/orders/<int:po_id>/approve")
@owner_required
def approve_order(po_id):
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE PURCHASE_ORDER SET status='APPROVED',approved_by=%s,approved_at=NOW() WHERE po_id=%s AND status='DRAFT'",
                        (g_user_id(), po_id))
            changed = cur.rowcount
    flash("발주서를 승인했습니다." if changed else "임시저장 상태의 발주서만 승인할 수 있습니다.", "success" if changed else "warning")
    return redirect(url_for("purchasing.order_detail", po_id=po_id))


def g_user_id():
    from flask import g
    return g.user["emp_id"]


@purchasing_bp.post("/orders/<int:po_id>/cancel")
@owner_required
def cancel_order(po_id):
    reason = request.form.get("cancel_reason", "").strip()
    try:
        if not reason:
            raise BusinessError("발주 취소 사유를 입력해 주세요.")
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT status FROM PURCHASE_ORDER WHERE po_id=%s FOR UPDATE", (po_id,))
                order = cur.fetchone()
                cur.execute("SELECT COALESCE(SUM(received_qty),0) AS qty FROM PO_DETAIL WHERE po_id=%s", (po_id,))
                received = cur.fetchone()["qty"]
                if not order or order["status"] not in ("DRAFT", "APPROVED") or received:
                    raise BusinessError("입고가 시작되지 않은 임시저장·승인 발주서만 취소할 수 있습니다.")
                cur.execute("UPDATE PURCHASE_ORDER SET status='CANCELED',canceled_by=%s,canceled_at=NOW(),cancel_reason=%s WHERE po_id=%s",
                            (g_user_id(), reason, po_id))
        flash("발주서를 취소했습니다.", "success")
    except BusinessError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("purchasing.order_detail", po_id=po_id))


@purchasing_bp.route("/orders/<int:po_id>/receive", methods=["GET", "POST"])
@login_required
def receive_po(po_id):
    if request.method == "POST":
        try:
            lines = _parse_receipt_lines(request.form.get("items", ""), "PO")
            receipt_id = record_receipt(g.user["emp_id"], "PO", lines, po_id=po_id)
            flash(f"입고 #{receipt_id}를 저장하고 LOT 재고를 반영했습니다.", "success")
            if g.user["role"] == "OWNER":
                return redirect(url_for("purchasing.order_detail", po_id=po_id))
            return redirect(url_for("purchasing.receipts"))
        except (ValueError, BusinessError) as exc:
            flash(str(exc), "warning")
    order = fetch_one("SELECT po_id,status FROM PURCHASE_ORDER WHERE po_id=%s", (po_id,))
    if not order:
        return render_template("error.html", code=404, message="발주서를 찾을 수 없습니다."), 404
    if order["status"] not in ("APPROVED", "PARTIAL"):
        flash("승인되었거나 일부 입고된 발주서만 입고할 수 있습니다.", "warning")
        return redirect(url_for("purchasing.receipts" if g.user["role"] != "OWNER" else "purchasing.orders"))
    details = fetch_all(
        "SELECT d.po_detail_id,p.product_name,d.order_qty,d.received_qty,d.order_qty-d.received_qty AS pending "
        "FROM PO_DETAIL d JOIN PRODUCT p ON p.product_id=d.product_id WHERE d.po_id=%s ORDER BY d.po_detail_id", (po_id,)
    )
    return render_template("purchasing.html", page="receive_po", po=order, receipt_details=details)


@purchasing_bp.route("/receive", methods=["GET", "POST"])
@login_required
def receive_direct():
    receipt_type = request.values.get("receipt_type", "DIRECT")
    if receipt_type not in ("DIRECT", "INITIAL"):
        receipt_type = "DIRECT"
    if request.method == "POST":
        try:
            supplier_id = int(request.form.get("supplier_id")) if receipt_type == "DIRECT" else None
            lines = _parse_receipt_lines(request.form.get("items", ""), receipt_type)
            receipt_id = record_receipt(g.user["emp_id"], receipt_type, lines, supplier_id=supplier_id)
            flash(f"입고 #{receipt_id}를 기록했습니다.", "success")
            return redirect(url_for("purchasing.orders" if g.user["role"] == "OWNER" else "purchasing.receipts"))
        except (ValueError, BusinessError) as exc:
            flash(str(exc), "warning")
    suppliers = fetch_all("SELECT supplier_id,supplier_name FROM SUPPLIER WHERE trade_status='ACTIVE' ORDER BY supplier_name")
    products = fetch_all("SELECT product_id,product_name FROM PRODUCT WHERE sale_status='ON_SALE' ORDER BY product_name")
    return render_template("purchasing.html", page="receive_direct", receipt_type=receipt_type,
                           suppliers=suppliers, products=products)
