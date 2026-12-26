import os
import secrets
from datetime import timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .conversation import Conversations
from .models import ChatInput, ConfirmInput, DemoLogin, ExecuteInput, QuoteInput
from .policy import DomainError, retrieve
from .service import Aftercare, utcnow
from .store import Store, uid

ROOT = Path(__file__).resolve().parents[1]


def create_app(db_path=None):
    app = FastAPI(title="Airline Aftercare · 模拟退改签", docs_url="/api/docs", redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]"])
    store = Store(db_path or os.getenv("AFTERCARE_DB", str(ROOT / "runtime" / "aftercare.sqlite3")))
    service, conversations = Aftercare(store), None
    conversations = Conversations(service)
    app.state.service = service

    @app.exception_handler(DomainError)
    async def domain_error(_, exc):
        return JSONResponse({"error": exc.code, "message": exc.message}, status_code=exc.status)

    @app.middleware("http")
    async def same_origin(request, call_next):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            origin = request.headers.get("origin")
            expected = str(request.base_url).rstrip("/")
            if origin and origin != expected:
                return JSONResponse({"error": "ORIGIN", "message": "仅允许同源请求。"}, status_code=403)
            if request.headers.get("sec-fetch-site") == "cross-site":
                return JSONResponse({"error": "ORIGIN"}, status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
        return response

    def actor(request: Request):
        sid = request.cookies.get("aftercare_session", "")
        with store.transaction() as c:
            session = store.get(c, "session", sid)
        if not session or session["expires_at"] < utcnow().isoformat():
            raise DomainError("SESSION", "请先选择一个隔离的模拟用户。", 401)
        if request.method != "GET" and not secrets.compare_digest(request.headers.get("x-csrf-token", ""), session["csrf"]):
            raise DomainError("CSRF", "请求确认凭据失效，请刷新。", 403)
        return session["actor"]

    @app.get("/api/health")
    def health():
        return {"ok": True, "simulation": True, "model_enabled": os.getenv("AFTERCARE_LLM_ENABLED") == "1"}

    @app.post("/api/demo-session")
    def demo_session(body: DemoLogin):
        sid, csrf = uid("session"), secrets.token_urlsafe(24)
        with store.transaction() as c:
            store.put(c, "session", sid, body.user_id, {"actor": body.user_id, "csrf": csrf,
                       "expires_at": (utcnow() + timedelta(hours=8)).isoformat()})
        response = JSONResponse({"user_id": body.user_id, "csrf": csrf,
                                 "notice": "模拟身份选择，不是真实账户认证。"})
        response.set_cookie("aftercare_session", sid, httponly=True, samesite="strict", max_age=28800)
        return response

    @app.get("/api/session")
    def session_info(request: Request, user=Depends(actor)):
        with store.transaction() as c:
            session = store.get(c, "session", request.cookies["aftercare_session"])
        return {"user_id": user, "csrf": session["csrf"]}

    @app.get("/api/workspace")
    def workspace(user=Depends(actor)):
        return service.snapshot(user)

    @app.post("/api/chat")
    def chat(body: ChatInput, user=Depends(actor)):
        try:
            return conversations.chat(user, body.message, body.conversation_id,
                                      body.patch.model_dump(exclude_none=True) if body.patch else None)
        except DomainError:
            raise
        except Exception:
            # Do not expose credentials, raw provider response or exception internals.
            raise DomainError("TURN_FAILED", "本轮处理失败，订单未因此执行。请检查模型配置或稍后重试。", 503) from None

    @app.get("/api/conversations")
    def history(user=Depends(actor)):
        with store.transaction() as c:
            return store.list(c, "conversation", user)

    @app.post("/api/quotes")
    def quote(body: QuoteInput, user=Depends(actor)):
        return service.quote(user, body)

    @app.post("/api/confirmations")
    def confirm(body: ConfirmInput, user=Depends(actor)):
        return service.confirm(user, body.offer_id, body.fingerprint)

    @app.post("/api/operations")
    def execute(body: ExecuteInput, user=Depends(actor)):
        return service.execute(user, body.offer_id, body.confirmation_id, body.idempotency_key)

    @app.get("/api/policies")
    def policies(q: str = "退改签规则", operation: str | None = None, user=Depends(actor)):
        return retrieve(q[:1000], operation)

    @app.post("/api/cases/{reservation_id}")
    def review(reservation_id: str, user=Depends(actor)):
        return service.review_case(user, reservation_id, "用户请求人工复核；具体诉求见会话记录")

    app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")

    @app.get("/")
    def index():
        return FileResponse(ROOT / "web" / "index.html")

    return app
