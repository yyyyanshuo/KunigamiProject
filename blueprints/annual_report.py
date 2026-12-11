"""Annual report page, its data API and the site-wide floating entry."""
from flask import Blueprint, jsonify, render_template, request, session

from core.context import get_current_user_id
from services import annual_report

annual_report_bp = Blueprint("annual_report", __name__)

# Pages where a floating button would cover sign-in, legal text or a live call.
_ENTRY_HIDDEN_PREFIXES = (
    "/annual-report", "/login", "/forgot_password", "/terms", "/privacy",
    "/call/", "/admin",
)
_ENTRY_LABELS = {
    "zh-CN": "{year} 年度报告",
    "ja": "{year} 年間レポート",
    "en": "{year} Year in Review",
}


@annual_report_bp.app_context_processor
def annual_report_entry():
    if not session.get("user_id") or request.path.startswith(_ENTRY_HIDDEN_PREFIXES):
        return {"annual_report_entry": None}
    if not annual_report.entry_ready(session.get("user_id")):
        return {"annual_report_entry": None}
    from core.localization import user_language
    year = annual_report.report_year()
    label = _ENTRY_LABELS.get(user_language(), _ENTRY_LABELS["en"]).format(year=year)
    return {"annual_report_entry": {"year": year, "label": label, "url": "/annual-report"}}


@annual_report_bp.route("/annual-report")
def annual_report_page():
    return render_template("annual_report.html", report_year=annual_report.report_year())


@annual_report_bp.route("/api/annual-report")
def annual_report_data():
    user_id = get_current_user_id()
    if not user_id:
        return jsonify(status="error", message="请先登录"), 401
    year = annual_report.report_year()
    requested = request.args.get("year", type=int)
    if requested is not None and requested != year:
        return jsonify(status="error", message="内容不存在或已被删除。"), 404
    report = annual_report.load_report(user_id, year)
    if report is None:
        # Only reached through a direct link: the entry appears once the nightly
        # job (or the start-up preview) has written the report. Counting is fast
        # (~0.4 s for 49k messages); keyword tokenization (~5 s) would stall the
        # single gevent worker, so it is left to the nightly job and the page says so.
        report = annual_report.refresh_report(user_id, year, include_keywords=False)
    response = jsonify(status="success", report=report)
    response.headers["Cache-Control"] = "no-store"
    return response
