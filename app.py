"""
SD = SeedableForum - Flask web app

Wraps sfpkg.ForumEngine with real HTTP sessions and password login so
members can actually log into a URL (e.g. forum.unframer.org) instead of
using the CLI/Python API directly.

Environment variables:
  FORUM_PACKAGE_PATH   path to the .sfpkg file (default: my_forum.sfpkg)
  SECRET_KEY           Flask session signing key (set a real random value in prod)
  BACKUP_ROOT           directory for automatic backups (default: backups)
  MAX_UPLOAD_MB         max source upload size in MB (default: 20)
"""

import os
from pathlib import Path

from flask import (
    Flask, flash, redirect, render_template, request, session, send_file, url_for,
)
from werkzeug.utils import secure_filename

from sfpkg.backup import BackupManager
from sfpkg.engine import ForumEngine, Session as ForumSession
from sfpkg.reader import SFPkgReader
from bootstrap import ensure_forum_exists

PACKAGE_PATH = os.environ.get("FORUM_PACKAGE_PATH", "my_forum.sfpkg")
BACKUP_ROOT = os.environ.get("BACKUP_ROOT", "backups")
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "20"))

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-insecure-change-me")
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

# Auto-create the package on process start if it's missing. This matters
# most on plans with no Shell access (e.g. Render free tier) and on
# ephemeral disks, where the file vanishes on every restart/redeploy.
_bootstrap_result = ensure_forum_exists(PACKAGE_PATH)
if _bootstrap_result["created"]:
    app.logger.info(
        "Bootstrapped new forum at %s (admin_user_id=%s, password_set=%s)",
        _bootstrap_result["path"], _bootstrap_result.get("admin_user_id"),
        _bootstrap_result.get("password_set"),
    )

engine = ForumEngine(PACKAGE_PATH)


# ---------------------------------------------------------------------
def current_session():
    if "user_id" not in session:
        return None
    return ForumSession(
        user_id=session["user_id"],
        display_name=session["display_name"],
        role=session["role"],
    )


def require_login():
    s = current_session()
    if not s:
        flash("Please log in first.", "error")
        return None
    return s


def role_permissions(role):
    perms = engine.reader().read_json("permissions.json")["roles"]
    return perms.get(role, {})


def user_name_map():
    return {u["user_id"]: u["display_name"] for u in engine.reader().users()}


@app.context_processor
def inject_globals():
    try:
        forum_title = engine.reader().forum().get("title")
    except Exception:
        forum_title = "SeedableForum"
    return {"forum_title": forum_title, "session_user": current_session()}


# ---------------------------------------------------------------------
@app.route("/health")
def health():
    return {"status": "ok"}


@app.route("/")
def dashboard():
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    reader = engine.reader()
    return render_template(
        "dashboard.html",
        chats=reader.chats(),
        sources=reader.sources(),
        perms=role_permissions(s.role),
        title="Dashboard",
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html", title="Log in")

    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    try:
        s = engine.login_with_password(email, password)
    except PermissionError as e:
        flash(str(e), "error")
        return redirect(url_for("login"))

    session["user_id"] = s.user_id
    session["display_name"] = s.display_name
    session["role"] = s.role
    flash(f"Welcome back, {s.display_name}.", "info")
    return redirect(url_for("dashboard"))


@app.route("/accept-invite", methods=["POST"])
def accept_invite():
    invitation_id = request.form.get("invitation_id", "").strip()
    token = request.form.get("token", "").strip()
    password = request.form.get("password", "")

    try:
        s = engine.login_with_invitation(invitation_id, token, password=password)
    except Exception as e:
        flash(f"Could not accept invitation: {e}", "error")
        return redirect(url_for("login"))

    session["user_id"] = s.user_id
    session["display_name"] = s.display_name
    session["role"] = s.role
    flash(f"Welcome, {s.display_name}! Your account is ready.", "info")
    return redirect(url_for("dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/account")
def account():
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    user = next(u for u in engine.reader().users() if u["user_id"] == s.user_id)
    return render_template("account.html", user=user, title="Account")


@app.route("/account/change-login", methods=["POST"])
def change_login():
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    new_email = request.form.get("new_email") or None
    new_whatsapp = request.form.get("new_whatsapp") or None
    try:
        engine.change_login(s, new_email=new_email, new_whatsapp=new_whatsapp)
        flash("Login updated.", "info")
    except Exception as e:
        flash(f"Could not update login: {e}", "error")
    return redirect(url_for("account"))


@app.route("/account/change-password", methods=["POST"])
def change_password():
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    new_password = request.form.get("new_password", "")
    try:
        engine.set_password(s, new_password)
        flash("Password updated.", "info")
    except Exception as e:
        flash(f"Could not update password: {e}", "error")
    return redirect(url_for("account"))


# ---- chats -------------------------------------------------------------
@app.route("/chats/new", methods=["POST"])
def new_chat():
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    title = request.form.get("title", "").strip()
    try:
        chat_id = engine.start_chat(s, title)
        return redirect(url_for("view_chat", chat_id=chat_id))
    except Exception as e:
        flash(f"Could not create chat: {e}", "error")
        return redirect(url_for("dashboard"))


@app.route("/chats/<chat_id>")
def view_chat(chat_id):
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    try:
        chat = engine.read_chat(chat_id)
    except KeyError:
        flash("Chat not found.", "error")
        return redirect(url_for("dashboard"))
    return render_template(
        "chat.html", chat=chat, sources=engine.list_sources(),
        user_names=user_name_map(), perms=role_permissions(s.role), title=chat["title"],
    )


@app.route("/chats/<chat_id>/post", methods=["POST"])
def post_message(chat_id):
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    body = request.form.get("body", "").strip()
    source_id = request.form.get("source_id") or None
    location = request.form.get("location") or None
    references = [{"source_id": source_id, "location": location}] if source_id else None
    try:
        engine.post_message(s, chat_id, body, references=references)
    except Exception as e:
        flash(f"Could not post message: {e}", "error")
    return redirect(url_for("view_chat", chat_id=chat_id))


# ---- sources ----------------------------------------------------------
@app.route("/sources/new", methods=["POST"])
def new_source():
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    title = request.form.get("title", "").strip()
    source_type = request.form.get("type", "other")
    url = request.form.get("url") or None
    file = request.files.get("file")

    file_bytes, filename = None, None
    if file and file.filename:
        filename = secure_filename(file.filename)
        file_bytes = file.read()

    try:
        engine.add_source(s, title, source_type, file_bytes=file_bytes, filename=filename, url=url)
    except Exception as e:
        flash(f"Could not add source: {e}", "error")
    return redirect(url_for("dashboard"))


@app.route("/sources/<source_id>")
def view_source(source_id):
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    source = next((x for x in engine.list_sources() if x["source_id"] == source_id), None)
    if not source:
        flash("Source not found.", "error")
        return redirect(url_for("dashboard"))
    comments = engine.read_comments(target_type="source", target_id=source_id)
    return render_template(
        "source.html", source=source, comments=comments,
        user_names=user_name_map(), perms=role_permissions(s.role), title=source["title"],
    )


@app.route("/sources/<source_id>/download")
def download_source(source_id):
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    source = next((x for x in engine.list_sources() if x["source_id"] == source_id), None)
    if not source or source.get("storage") != "internal":
        flash("File not available.", "error")
        return redirect(url_for("dashboard"))
    reader = engine.reader()
    data = reader.read_bytes(source["path"])
    import io
    return send_file(io.BytesIO(data), as_attachment=True,
                      download_name=Path(source["path"]).name)


@app.route("/sources/<source_id>/comment", methods=["POST"])
def post_comment(source_id):
    s = require_login()
    if not s:
        return redirect(url_for("login"))
    body = request.form.get("body", "").strip()
    try:
        engine.comment(s, "source", source_id, body)
    except Exception as e:
        flash(f"Could not post comment: {e}", "error")
    return redirect(url_for("view_source", source_id=source_id))


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 5000)))
