"""Flask application factory."""

import hmac
import os
import secrets
from datetime import timedelta

from flask import Flask, abort, g, render_template, request, session

from app.repositories.sql import fetch_one


def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = os.getenv("FLASK_SECRET_KEY") or "local-development-key-change-before-deployment"
    app.permanent_session_lifetime = timedelta(minutes=30)
    app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

    from app.routes.auth import auth_bp
    from app.routes.catalog import catalog_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.inventory import inventory_bp
    from app.routes.purchasing import purchasing_bp
    from app.routes.sales import sales_bp
    from app.routes.returns import returns_bp
    from app.routes.reports import reports_bp
    from app.routes.admin import admin_bp

    for blueprint in (
        auth_bp,
        dashboard_bp,
        catalog_bp,
        inventory_bp,
        purchasing_bp,
        sales_bp,
        returns_bp,
        reports_bp,
        admin_bp,
    ):
        app.register_blueprint(blueprint)

    @app.before_request
    def load_user_and_check_csrf():
        g.user = None
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_urlsafe(32)
        if request.method == "POST":
            sent = request.form.get("_csrf_token", "")
            expected = session.get("_csrf_token", "")
            if not sent or not hmac.compare_digest(sent, expected):
                abort(400, description="요청 토큰이 유효하지 않습니다. 페이지를 새로고침해 주세요.")

        emp_id = session.get("emp_id")
        if emp_id:
            user = fetch_one(
                "SELECT emp_id, login_id, emp_name, role, status "
                "FROM EMPLOYEE WHERE emp_id = %s",
                (emp_id,),
            )
            if not user or user["status"] != "ACTIVE":
                session.clear()
            else:
                g.user = user

    @app.context_processor
    def inject_template_globals():
        return {"csrf_token": session.get("_csrf_token", ""), "current_user": g.get("user")}

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("error.html",
            code=403, message="이 기능을 사용할 권한이 없습니다.", current_user=g.get("user"), csrf_token=session.get("_csrf_token", "")
        ), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html",
            code=404, message="요청한 화면을 찾을 수 없습니다.", current_user=g.get("user"), csrf_token=session.get("_csrf_token", "")
        ), 404

    @app.errorhandler(400)
    def bad_request(error):
        message = getattr(error, "description", None) or "요청을 처리할 수 없습니다. 입력 내용을 확인해 주세요."
        return render_template("error.html",
            code=400, message=message, current_user=g.get("user"), csrf_token=session.get("_csrf_token", "")
        ), 400

    return app
