"""Login, logout, and one-time owner bootstrap."""

from datetime import datetime, timedelta

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.repositories.sql import fetch_one, transaction

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.get("user"):
        return redirect(url_for("dashboard.index"))
    if request.method == "POST":
        login_id = request.form.get("login_id", "").strip()
        password = request.form.get("password", "")
        user = fetch_one("SELECT * FROM EMPLOYEE WHERE login_id = %s", (login_id,))
        if not user or user["status"] != "ACTIVE":
            flash("아이디 또는 비밀번호가 올바르지 않습니다.", "danger")
            return render_template("login.html")

        now = datetime.now()
        if user["unlock_at"] and user["unlock_at"] > now:
            flash("로그인 시도가 잠겼습니다. 잠시 후 다시 시도해 주세요.", "warning")
            return render_template("login.html")
        if not check_password_hash(user["password_hash"], password):
            failed = int(user["login_fail_count"]) + 1
            unlock_at = now + timedelta(minutes=15) if failed >= 5 else None
            with transaction() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "UPDATE EMPLOYEE SET login_fail_count=%s, unlock_at=%s WHERE emp_id=%s",
                        (failed if failed < 5 else 0, unlock_at, user["emp_id"]),
                    )
            flash("아이디 또는 비밀번호가 올바르지 않습니다.", "danger")
            return render_template("login.html")

        with transaction() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "UPDATE EMPLOYEE SET login_fail_count=0, unlock_at=NULL, last_login_at=NOW() WHERE emp_id=%s",
                    (user["emp_id"],),
                )
        session.clear()
        session["emp_id"] = user["emp_id"]
        session.permanent = True
        flash(f"{user['emp_name']}님, 환영합니다.", "success")
        return redirect(url_for("dashboard.index"))
    return render_template("login.html")


@auth_bp.route("/setup", methods=["GET", "POST"])
def setup_owner():
    existing = fetch_one("SELECT emp_id FROM EMPLOYEE WHERE role='OWNER' AND status='ACTIVE' LIMIT 1")
    if existing:
        flash("점주 계정이 이미 설정되어 있습니다. 로그인해 주세요.", "info")
        return redirect(url_for("auth.login"))
    if request.method == "POST":
        name = request.form.get("emp_name", "").strip()
        login_id = request.form.get("login_id", "").strip()
        password = request.form.get("password", "")
        if not name or not login_id or len(password) < 8:
            flash("이름과 아이디를 입력하고 비밀번호는 8자 이상 설정해 주세요.", "warning")
            return render_template("setup.html")
        try:
            with transaction() as conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO EMPLOYEE (login_id, password_hash, emp_name, role, status) "
                        "VALUES (%s, %s, %s, 'OWNER', 'ACTIVE')",
                        (login_id, generate_password_hash(password), name),
                    )
        except Exception:
            flash("계정을 만들지 못했습니다. 아이디가 이미 사용 중인지 확인해 주세요.", "danger")
            return render_template("setup.html")
        flash("점주 계정을 만들었습니다. 로그인해 주세요.", "success")
        return redirect(url_for("auth.login"))
    return render_template("setup.html")


@auth_bp.post("/logout")
def logout():
    session.clear()
    flash("로그아웃했습니다.", "info")
    return redirect(url_for("auth.login"))
