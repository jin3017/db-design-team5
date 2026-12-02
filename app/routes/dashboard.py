"""Live store overview built from operational tables."""

from flask import Blueprint, render_template

from app.repositories.sql import fetch_all, fetch_one
from app.security import login_required
from app.services.settings import expiry_alert_days

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.get("/")
@login_required
def index():
    metrics = fetch_one(
        "SELECT (SELECT COUNT(*) FROM PRODUCT) AS products, "
        "(SELECT COUNT(*) FROM (SELECT p.product_id, p.safety_stock, "
        "COALESCE(SUM(CASE WHEN l.expiry_date IS NULL OR l.expiry_date>=CURDATE() THEN l.remain_qty ELSE 0 END),0) AS available "
        "FROM PRODUCT p LEFT JOIN STOCK_LOT l ON l.product_id=p.product_id AND l.is_disposed=FALSE "
        "GROUP BY p.product_id,p.safety_stock HAVING available<=p.safety_stock) low_items) AS low_stock, "
        "(SELECT COUNT(*) FROM STOCK_LOT WHERE remain_qty>0 AND is_disposed=FALSE AND expiry_date<CURDATE()) AS expired, "
        "(SELECT COALESCE(SUM(total_amount),0) FROM SALE WHERE DATE(sold_at)=CURDATE()) AS today_sales"
    )
    expiry_days = expiry_alert_days()
    metrics["expiring"] = fetch_one(
        "SELECT COUNT(*) AS total FROM STOCK_LOT WHERE remain_qty>0 AND is_disposed=FALSE AND expiry_date BETWEEN CURDATE() "
        "AND DATE_ADD(CURDATE(), INTERVAL %s DAY)", (expiry_days,)
    )["total"]
    alerts = fetch_all(
        "SELECT p.product_name, SUM(l.remain_qty) AS qty, p.safety_stock "
        "FROM PRODUCT p LEFT JOIN STOCK_LOT l ON l.product_id=p.product_id AND l.is_disposed=FALSE "
        "AND (l.expiry_date IS NULL OR l.expiry_date>=CURDATE()) "
        "GROUP BY p.product_id,p.product_name,p.safety_stock "
        "HAVING COALESCE(SUM(l.remain_qty),0)<=p.safety_stock ORDER BY qty,p.product_name LIMIT 8"
    )
    recent_sales = fetch_all(
        "SELECT s.sale_id,s.sold_at,s.total_amount,e.emp_name FROM SALE s "
        "JOIN EMPLOYEE e ON e.emp_id=s.sold_by ORDER BY s.sold_at DESC LIMIT 6"
    )
    return render_template("dashboard.html", metrics=metrics, alerts=alerts, recent_sales=recent_sales,
                           expiry_days=expiry_days)
