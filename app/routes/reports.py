"""Sales and inventory summary reports sourced from normalized transaction data."""

from datetime import date, timedelta

from flask import Blueprint, render_template, request

from app.repositories.sql import fetch_all, fetch_one
from app.security import owner_required

reports_bp = Blueprint("reports", __name__, url_prefix="/reports")


def _valid_date(raw, fallback):
    if not raw:
        return fallback
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return fallback


@reports_bp.get("/")
@owner_required
def index():
    today = date.today()
    start = _valid_date(request.args.get("start"), today - timedelta(days=6))
    end = _valid_date(request.args.get("end"), today)
    if start > end:
        start, end = end, start
    start_s, end_s = start.isoformat(), end.isoformat()
    summary = fetch_one(
        "SELECT COUNT(*) AS transactions,COALESCE(SUM(total_amount),0) AS revenue "
        "FROM SALE WHERE sold_at >= %s AND sold_at < DATE_ADD(%s, INTERVAL 1 DAY)", (start_s,end_s)
    )
    daily = fetch_all(
        "SELECT DATE(sold_at) AS sale_date,COUNT(*) AS transactions,SUM(total_amount) AS revenue "
        "FROM SALE WHERE sold_at >= %s AND sold_at < DATE_ADD(%s, INTERVAL 1 DAY) "
        "GROUP BY DATE(sold_at) ORDER BY sale_date DESC", (start_s,end_s)
    )
    top_products = fetch_all(
        "SELECT p.product_name,SUM(d.sale_qty) AS qty,SUM(d.amount) AS revenue "
        "FROM SALE_DETAIL d JOIN SALE s ON s.sale_id=d.sale_id JOIN PRODUCT p ON p.product_id=d.product_id "
        "WHERE s.sold_at >= %s AND s.sold_at < DATE_ADD(%s, INTERVAL 1 DAY) "
        "GROUP BY p.product_id,p.product_name ORDER BY qty DESC,revenue DESC LIMIT 10", (start_s,end_s)
    )
    disposals = fetch_all(
        "SELECT p.product_name,d.disposal_qty,d.reason_type,d.disposed_at,e.emp_name "
        "FROM DISPOSAL d JOIN STOCK_LOT l ON l.lot_id=d.lot_id JOIN PRODUCT p ON p.product_id=l.product_id "
        "JOIN EMPLOYEE e ON e.emp_id=d.disposed_by WHERE d.disposed_at >= %s "
        "AND d.disposed_at < DATE_ADD(%s, INTERVAL 1 DAY) ORDER BY d.disposed_at DESC LIMIT 100", (start_s,end_s)
    )
    recent_sales = fetch_all(
        "SELECT s.sale_id,s.sold_at,s.total_amount,e.emp_name,COUNT(d.sale_detail_id) AS line_count "
        "FROM SALE s JOIN EMPLOYEE e ON e.emp_id=s.sold_by LEFT JOIN SALE_DETAIL d ON d.sale_id=s.sale_id "
        "WHERE s.sold_at >= %s AND s.sold_at < DATE_ADD(%s, INTERVAL 1 DAY) "
        "GROUP BY s.sale_id,s.sold_at,s.total_amount,e.emp_name ORDER BY s.sold_at DESC LIMIT 100", (start_s,end_s)
    )
    return render_template("reports.html", start=start_s, end=end_s, summary=summary, daily=daily,
                           period_days=(end-start).days + 1,
                           top_products=top_products, disposals=disposals, recent_sales=recent_sales)
