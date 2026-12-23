"""Рабочее место модератора: очередь, решения, жалобы, история."""
from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template,
                   request, url_for)

from .. import forms, repositories as repo, services
from ..security import role_required

bp = Blueprint("moderation", __name__, url_prefix="/moderation")


def _page() -> int:
    try:
        return max(int(request.args.get("page", 1)), 1)
    except ValueError:
        return 1


@bp.route("/")
@role_required("moderator")
def queue():
    rows, total = repo.list_posts(status="pending", page=1, per_page=100, oldest_first=True)
    return render_template("moderation/queue.html", posts=rows, total=total,
                           stats=repo.count_posts_by_status(),
                           open_reports=repo.count_open_reports(),
                           by_moderator=repo.decisions_by_moderator())


@bp.route("/posts/<int:post_id>", methods=["GET", "POST"])
@role_required("moderator")
def review(post_id):
    post = repo.get_post(post_id) or abort(404)
    errors = {}
    if request.method == "POST":
        decision = request.form.get("decision", "")
        reason, errors = forms.validate_reason(request.form, required=decision in ("rejected", "removed"))
        if not errors:
            services.moderate_post(post, g.user, decision, reason)
            flash(f"Решение сохранено: {decision}.", "success")
            return redirect(url_for("moderation.queue"))
        return render_template("moderation/review.html", post=post, errors=errors,
                               values=request.form, decisions=repo.list_decisions_for_post(post_id),
                               reports=repo.list_reports_for_post(post_id)), 400
    return render_template("moderation/review.html", post=post, errors=errors, values={},
                           decisions=repo.list_decisions_for_post(post_id),
                           reports=repo.list_reports_for_post(post_id))


@bp.route("/reports")
@role_required("moderator")
def reports():
    status = request.args.get("status", "open")
    if status not in ("open", "resolved", "dismissed", "all"):
        status = "open"
    rows = repo.list_reports(None if status == "all" else status)
    return render_template("moderation/reports.html", reports=rows, status=status)


@bp.route("/reports/<int:report_id>", methods=["POST"])
@role_required("moderator")
def resolve(report_id):
    report = repo.get_report(report_id) or abort(404)
    action = request.form.get("action", "")
    note = request.form.get("note", "").strip()[:500]
    services.resolve_report(report, g.user, action, note)
    flash("Жалоба рассмотрена.", "success")
    return redirect(url_for("moderation.reports"))


@bp.route("/history")
@role_required("moderator")
def history():
    per_page = 20
    rows, total = repo.list_decisions(page=_page(), per_page=per_page)
    pages = max((total + per_page - 1) // per_page, 1)
    return render_template("moderation/history.html", decisions=rows, page=_page(), pages=pages,
                           total=total)
