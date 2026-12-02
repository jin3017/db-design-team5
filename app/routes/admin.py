"""Owner-only employee and system setting administration."""

from flask import Blueprint, flash, g, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

from app.repositories.sql import fetch_all, transaction
from app.security import owner_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/employees", methods=["GET", "POST"])
@owner_required
def employees():
    if request.method == "POST":
        name = request.form.get("emp_name", "").strip()
        login_id = request.form.get("login_id", "").strip()
        phone = request.form.get("phone", "").strip() or None
        password = request.form.get("password", "")
        if not name or not login_id or len(password) < 8:
            flash("이름·아이디를 입력하고 초기 비밀번호는 8자 이상 설정해 주세요.", "warning")
        else:
            try:
                with transaction() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "INSERT INTO EMPLOYEE (login_id,password_hash,emp_name,phone,role,status,updated_by,updated_at) "
                            "VALUES (%s,%s,%s,%s,'STAFF','ACTIVE',%s,NOW())",
                            (login_id,generate_password_hash(password),name,phone,g.user["emp_id"]),
                        )
                flash("직원 계정을 등록했습니다.", "success")
            except Exception:
                flash("직원 계정 등록에 실패했습니다. 아이디 중복 여부를 확인해 주세요.", "danger")
        return redirect(url_for("admin.employees"))
    rows = fetch_all("SELECT emp_id,login_id,emp_name,phone,role,status,created_at,last_login_at FROM EMPLOYEE ORDER BY emp_id")
    return render_template("admin.html", page="employees", rows=rows)


@admin_bp.post("/employees/<int:emp_id>/toggle")
@owner_required
def toggle_employee(emp_id):
    if emp_id == g.user["emp_id"]:
        flash("현재 로그인한 점주 계정은 여기서 중지할 수 없습니다.", "warning")
    else:
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE EMPLOYEE SET status=IF(status='ACTIVE','INACTIVE','ACTIVE'),updated_by=%s,updated_at=NOW() "
                            "WHERE emp_id=%s AND role='STAFF'", (g.user["emp_id"],emp_id))
                changed = cur.rowcount
        flash("직원 상태를 변경했습니다." if changed else "직원을 찾을 수 없습니다.", "success" if changed else "warning")
    return redirect(url_for("admin.employees"))


@admin_bp.post("/employees/<int:emp_id>/password")
@owner_required
def reset_employee_password(emp_id):
    password = request.form.get("password", "")
    if len(password) < 8:
        flash("새 비밀번호는 8자 이상이어야 합니다.", "warning")
    else:
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE EMPLOYEE SET password_hash=%s,login_fail_count=0,unlock_at=NULL,updated_by=%s,updated_at=NOW() "
                    "WHERE emp_id=%s AND role='STAFF'",
                    (generate_password_hash(password),g.user["emp_id"],emp_id),
                )
                changed = cur.rowcount
        flash("직원 비밀번호를 초기화했습니다." if changed else "직원을 찾을 수 없습니다.", "success" if changed else "warning")
    return redirect(url_for("admin.employees"))


@admin_bp.route("/settings", methods=["GET", "POST"])
@owner_required
def settings():
    if request.method == "POST":
        key = request.form.get("setting_key", "").strip().upper()
        value = request.form.get("setting_value", "").strip()
        description = request.form.get("description", "").strip()
        if not key or not value or not description:
            flash("설정 키, 값, 설명을 모두 입력해 주세요.", "warning")
        else:
            try:
                with transaction() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "INSERT INTO SYSTEM_SETTING (setting_key,setting_value,description,updated_by,updated_at) "
                            "VALUES (%s,%s,%s,%s,NOW()) ON DUPLICATE KEY UPDATE setting_value=VALUES(setting_value), "
                            "description=VALUES(description),updated_by=VALUES(updated_by),updated_at=NOW()",
                            (key,value,description,g.user["emp_id"]),
                        )
                flash("시스템 설정을 저장했습니다.", "success")
            except Exception:
                flash("설정 저장에 실패했습니다. 항목을 확인해 주세요.", "danger")
        return redirect(url_for("admin.settings"))
    rows = fetch_all("SELECT setting_key,setting_value,description,updated_at FROM SYSTEM_SETTING ORDER BY setting_key")
    return render_template("admin.html", page="settings", rows=rows)
