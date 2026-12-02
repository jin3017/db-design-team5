"""Inventory balances, expiry monitoring, stock adjustments and disposals."""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.repositories.sql import fetch_all, fetch_one
from app.security import login_required, owner_required
from app.services.operations import BusinessError, adjust_stock, dispose_stock
from app.services.settings import expiry_alert_days

inventory_bp = Blueprint("inventory", __name__, url_prefix="/inventory")


@inventory_bp.get("/")
@login_required
def index():
    query = request.args.get("q", "").strip()
    preselected_lot_id = request.args.get("lot_id", type=int)
    preselected_reason = request.args.get("reason_type", "")
    if preselected_reason not in {"EXPIRED", "SPOILED", "ETC"}:
        preselected_reason = ""
    products = fetch_all(
        "SELECT p.product_id,p.product_name,p.barcode,p.safety_stock,p.sale_status, "
        "COALESCE(SUM(l.remain_qty),0) AS physical_qty, "
        "COALESCE(SUM(CASE WHEN l.expiry_date IS NULL OR l.expiry_date>=CURDATE() THEN l.remain_qty ELSE 0 END),0) AS sellable_qty, "
        "MIN(CASE WHEN l.remain_qty>0 THEN l.expiry_date END) AS next_expiry "
        "FROM PRODUCT p LEFT JOIN STOCK_LOT l ON l.product_id=p.product_id AND l.is_disposed=FALSE "
        "WHERE (%s='' OR p.product_name LIKE %s OR p.barcode LIKE %s) "
        "GROUP BY p.product_id,p.product_name,p.barcode,p.safety_stock,p.sale_status ORDER BY p.product_name LIMIT 300",
        (query, f"%{query}%", f"%{query}%"),
    )
    lots = fetch_all(
        "SELECT l.lot_id,p.product_name,p.barcode,l.received_date,l.expiry_date,l.received_qty,l.remain_qty "
        "FROM STOCK_LOT l JOIN PRODUCT p ON p.product_id=l.product_id "
        "WHERE l.remain_qty>0 AND l.is_disposed=FALSE ORDER BY l.expiry_date IS NULL,l.expiry_date,l.received_date,l.lot_id LIMIT 500"
    )
    return render_template("inventory.html", page="stock", title="재고 조회", products=products, lots=lots, query=query,
                           preselected_lot_id=preselected_lot_id, preselected_reason=preselected_reason)


@inventory_bp.get("/expiry")
@login_required
def expiry():
    alert_days = expiry_alert_days()
    status_filter = request.args.get("status", "all")
    if status_filter not in {"all", "expired", "expiring"}:
        status_filter = "all"
    query = request.args.get("q", "").strip()
    status_conditions = {
        "all": "(l.expiry_date<CURDATE() OR l.expiry_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL %s DAY))",
        "expired": "l.expiry_date<CURDATE()",
        "expiring": "l.expiry_date BETWEEN CURDATE() AND DATE_ADD(CURDATE(), INTERVAL %s DAY)",
    }
    condition = status_conditions[status_filter]
    params = [alert_days] if "%s" in condition else []
    params.extend((query, f"%{query}%", f"%{query}%"))
    rows = fetch_all(
        "SELECT l.lot_id,p.product_name,p.barcode,l.expiry_date,l.remain_qty, "
        "DATEDIFF(l.expiry_date,CURDATE()) AS days_remaining, "
        "CASE WHEN l.expiry_date<CURDATE() THEN 'EXPIRED' ELSE 'EXPIRING' END AS expiry_status "
        "FROM STOCK_LOT l JOIN PRODUCT p ON p.product_id=l.product_id "
        "WHERE l.remain_qty>0 AND l.is_disposed=FALSE AND l.expiry_date IS NOT NULL "
        f"AND {condition} AND (%s='' OR p.product_name LIKE %s OR p.barcode LIKE %s) "
        "ORDER BY l.expiry_date,l.lot_id LIMIT 500",
        tuple(params),
    )
    counts = fetch_one(
        "SELECT SUM(expiry_date<CURDATE()) AS expired, "
        "SUM(expiry_date>=CURDATE() AND expiry_date<=DATE_ADD(CURDATE(), INTERVAL %s DAY)) AS expiring "
        "FROM STOCK_LOT WHERE remain_qty>0 AND is_disposed=FALSE AND expiry_date IS NOT NULL",
        (alert_days,),
    )
    counts = {key: int(value or 0) for key, value in counts.items()}
    return render_template("inventory.html", page="expiry", title="소비기한 관리", rows=rows,
                           status_filter=status_filter, query=query, expiry_days=alert_days, counts=counts)


@inventory_bp.post("/adjustments")
@login_required
def create_adjustment():
    try:
        adjust_stock(g.user["emp_id"], int(request.form.get("lot_id", "")),
                     int(request.form.get("after_qty", "")), request.form.get("reason_type", ""),
                     request.form.get("reason_detail", "").strip())
        flash("재고를 조정하고 변동 이력을 기록했습니다.", "success")
    except (ValueError, BusinessError) as exc:
        flash(str(exc) or "조정 내용을 확인해 주세요.", "warning")
    return redirect(url_for("inventory.index"))


@inventory_bp.post("/disposals")
@login_required
def create_disposal():
    try:
        dispose_stock(g.user["emp_id"], int(request.form.get("lot_id", "")),
                      int(request.form.get("disposal_qty", "")), request.form.get("reason_type", ""),
                      request.form.get("reason_detail", "").strip())
        flash("폐기 처리하고 재고변동 이력을 기록했습니다.", "success")
    except (ValueError, BusinessError) as exc:
        flash(str(exc) or "폐기 내용을 확인해 주세요.", "warning")
    return redirect(url_for("inventory.index"))


@inventory_bp.get("/movements")
@owner_required
def movements():
    rows = fetch_all(
        "SELECT m.movement_id,p.product_name,m.movement_type,m.qty_change,m.remain_after,m.reason,m.moved_at,e.emp_name,l.lot_id "
        "FROM STOCK_MOVEMENT m JOIN PRODUCT p ON p.product_id=m.product_id JOIN EMPLOYEE e ON e.emp_id=m.moved_by "
        "JOIN STOCK_LOT l ON l.lot_id=m.lot_id ORDER BY m.moved_at DESC,m.movement_id DESC LIMIT 500"
    )
    return render_template("inventory.html", page="movements", title="재고 변동 이력", rows=rows)
