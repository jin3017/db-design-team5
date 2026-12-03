"""CSRF 방어: 세션마다 토큰을 만들고, 모든 POST 폼에 숨은 칸으로 넣어 서버에서 대조한다.
템플릿의 POST 폼에는 {{ csrf_field() }} 를 넣는다."""
import hmac
import secrets

from flask import flash, redirect, request, session, url_for
from markupsafe import Markup

FIELD = "_csrf_token"


def token():
    if FIELD not in session:
        session[FIELD] = secrets.token_urlsafe(32)
    return session[FIELD]


def csrf_field():
    return Markup(f'<input type="hidden" name="{FIELD}" value="{token()}">')


def check():
    """before_request: 토큰이 없거나 다르면 처리하지 않고 이전 화면으로 돌려보낸다."""
    if request.method != "POST":
        return None
    sent, expected = request.form.get(FIELD, ""), session.get(FIELD, "")
    if sent and expected and hmac.compare_digest(sent, expected):
        return None
    flash("화면이 오래되어 요청을 처리하지 않았습니다. 다시 시도해 주세요.", "error")
    return redirect(request.referrer or url_for("auth.login"))


def init_app(app):
    app.before_request(check)
    app.jinja_env.globals["csrf_field"] = csrf_field
