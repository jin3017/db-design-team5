"""Supplier return requests, owner decisions, and completed stock deduction."""

from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from app.repositories.sql import fetch_all, fetch_one, transaction
from app.security import owner_required
from app.services.operations import BusinessError, complete_supplier_return

returns_bp = Blueprint("returns", __name__, url_prefix="/returns")


@returns_bp.get("/")
@owner_required
def index():
    rows = fetch_all(
        "SELECT r.return_id,r.requested_by,r.return_qty,r.reason_type,r.status,r.requested_at,r.decided_at,r.completed_at, "
        "s.supplier_name,p.product_name,l.lot_id,e.emp_name AS requester,d.emp_name AS decider "
        "FROM RETURN_ORDER r JOIN SUPPLIER s ON s.supplier_id=r.supplier_id JOIN PRODUCT p ON p.product_id=r.product_id "
        "LEFT JOIN STOCK_LOT l ON l.lot_id=r.lot_id JOIN EMPLOYEE e ON e.emp_id=r.requested_by "
        "LEFT JOIN EMPLOYEE d ON d.emp_id=r.decided_by ORDER BY r.return_id DESC LIMIT 300"
    )
    suppliers = fetch_all("SELECT supplier_id,supplier_name FROM SUPPLIER WHERE trade_status='ACTIVE' ORDER BY supplier_name")
    products = fetch_all(
        "SELECT sp.supplier_id,p.product_id,p.product_name FROM SUPPLIER_PRODUCT sp JOIN SUPPLIER s ON s.supplier_id=sp.supplier_id "
        "JOIN PRODUCT p ON p.product_id=sp.product_id WHERE s.trade_status='ACTIVE' ORDER BY s.supplier_name,p.product_name"
    )
    lots = fetch_all(
        "SELECT l.lot_id,l.product_id,p.product_name,l.remain_qty,l.expiry_date FROM STOCK_LOT l JOIN PRODUCT p ON p.product_id=l.product_id "
        "WHERE l.remain_qty>0 AND l.is_disposed=FALSE ORDER BY p.product_name,l.expiry_date"
    )
    purchase_orders = fetch_all("SELECT po_id,supplier_id FROM PURCHASE_ORDER WHERE status IN ('APPROVED','PARTIAL','DONE') ORDER BY po_id DESC LIMIT 300")
    return render_template("returns.html", rows=rows, suppliers=suppliers, products=products, lots=lots, purchase_orders=purchase_orders)


@returns_bp.post("/request")
@owner_required
def create_request():
    try:
        supplier_id = int(request.form.get("supplier_id", ""))
        product_id = int(request.form.get("product_id", ""))
        lot_id = int(request.form.get("lot_id", ""))
        qty = int(request.form.get("return_qty", ""))
        po_id = int(request.form.get("po_id")) if request.form.get("po_id") else None
        reason = request.form.get("reason_type", "")
        if qty < 1 or reason not in ("DEFECT", "WRONG"):
            raise BusinessError("반품수량과 반품 사유를 확인해 주세요.")
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM SUPPLIER_PRODUCT WHERE supplier_id=%s AND product_id=%s", (supplier_id, product_id))
                if not cur.fetchone():
                    raise BusinessError("해당 공급업체와 상품의 거래 관계가 없습니다.")
                cur.execute("SELECT product_id,remain_qty FROM STOCK_LOT WHERE lot_id=%s FOR UPDATE", (lot_id,))
                lot = cur.fetchone()
                if not lot or lot["product_id"] != product_id or qty > lot["remain_qty"]:
                    raise BusinessError("선택한 LOT의 상품 또는 현재 재고 수량을 확인해 주세요.")
                if po_id:
                    cur.execute(
                        "SELECT 1 FROM PURCHASE_ORDER po JOIN PO_DETAIL d ON d.po_id=po.po_id "
                        "WHERE po.po_id=%s AND po.supplier_id=%s AND d.product_id=%s",
                        (po_id,supplier_id,product_id),
                    )
                    if not cur.fetchone():
                        raise BusinessError("선택한 발주서에 해당 공급업체·상품 내역이 없습니다.")
                cur.execute(
                    "INSERT INTO RETURN_ORDER (supplier_id,product_id,lot_id,po_id,return_qty,reason_type,status,requested_by,requested_at) "
                    "VALUES (%s,%s,%s,%s,%s,%s,'REQUESTED',%s,NOW())",
                    (supplier_id,product_id,lot_id,po_id,qty,reason,g.user["emp_id"]),
                )
                return_id = cur.lastrowid
        flash(f"반품 요청 #{return_id}를 등록했습니다. 점주 승인 후 완료 처리할 수 있습니다.", "success")
    except (ValueError, BusinessError) as exc:
        flash(str(exc), "warning")
    return redirect(url_for("returns.index"))


@returns_bp.post("/<int:return_id>/approve")
@owner_required
def approve(return_id):
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE RETURN_ORDER SET status='APPROVED',decided_by=%s,decided_at=NOW() WHERE return_id=%s AND status='REQUESTED'",
                        (g.user["emp_id"],return_id))
            changed = cur.rowcount
    flash("반품을 승인했습니다." if changed else "요청 상태의 반품만 승인할 수 있습니다.", "success" if changed else "warning")
    return redirect(url_for("returns.index"))


@returns_bp.post("/<int:return_id>/reject")
@owner_required
def reject(return_id):
    reason = request.form.get("reject_reason", "").strip()
    if not reason:
        flash("반려 사유를 입력해 주세요.", "warning")
    else:
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE RETURN_ORDER SET status='REJECTED',decided_by=%s,decided_at=NOW(),reject_reason=%s WHERE return_id=%s AND status='REQUESTED'",
                            (g.user["emp_id"],reason,return_id))
                changed = cur.rowcount
        flash("반품 요청을 반려했습니다." if changed else "요청 상태의 반품만 반려할 수 있습니다.", "success" if changed else "warning")
    return redirect(url_for("returns.index"))


@returns_bp.post("/<int:return_id>/cancel")
@owner_required
def cancel(return_id):
    with transaction() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE RETURN_ORDER SET status='CANCELED',canceled_by=%s,canceled_at=NOW() "
                        "WHERE return_id=%s AND status='REQUESTED' AND (requested_by=%s OR %s='OWNER')",
                        (g.user["emp_id"],return_id,g.user["emp_id"],g.user["role"]))
            changed = cur.rowcount
    flash("반품 요청을 취소했습니다." if changed else "본인이 작성한 요청 중 대기 상태만 취소할 수 있습니다.", "success" if changed else "warning")
    return redirect(url_for("returns.index"))


@returns_bp.post("/<int:return_id>/complete")
@owner_required
def complete(return_id):
    try:
        complete_supplier_return(g.user["emp_id"], return_id)
        flash("반품 완료를 기록하고 LOT 재고를 차감했습니다.", "success")
    except BusinessError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("returns.index"))
