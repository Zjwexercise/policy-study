import os
import time
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse

from database import init_db, UPLOAD_DIR
from seed_data import seed_default_workbook
from seed_1000 import check_and_seed_1000
from routers.workbooks import router as workbooks_router
from routers.questions import router as questions_router
from routers.practice import router as practice_router
from routers.wrong_book import router as wrong_book_router
from routers.notes import router as notes_router
from routers.system import router as system_router
from routers.auth import router as auth_router
from routers.admin import router as admin_router
from routers.translate import router as translate_router
from routers.traffic import router as traffic_router, client_ip, log_request, is_ip_banned, is_admin_request
from routers.study_library import router as study_library_router
from starlette.concurrency import run_in_threadpool

@asynccontextmanager
async def lifespan(app: FastAPI):
    # 初始化数据库与示范数据
    init_db()
    seed_default_workbook()
    check_and_seed_1000()
    yield

app = FastAPI(
    title="考研政治刷题掌上宝 API",
    description="支持 PDF 题目解析、单选多选即时刷题、错题本、考点笔记、二刷重置等功能",
    version="1.0.0",
    lifespan=lifespan
)

# 允许跨域（支持前端 Vite 开发服务器）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

STEALTH_503_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>服务器异常</title>
<style>
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: #f8fafc; color: #334155; display: flex; align-items: center; justify-content: center; min-height: 100vh; }
  .box { background: #fff; border: 1px solid #e2e8f0; border-radius: 16px; padding: 36px 32px; max-width: 380px; width: 90%; text-align: center; box-shadow: 0 4px 20px rgba(15,23,42,.05); }
  .code { font-size: 42px; font-weight: 800; color: #64748b; margin-bottom: 8px; }
  h1 { font-size: 18px; margin: 0 0 8px; color: #0f172a; }
  p { font-size: 13px; color: #64748b; margin: 0 0 20px; line-height: 1.6; }
  button { background: #0f172a; color: #fff; border: none; border-radius: 10px; padding: 9px 20px; font-size: 13px; cursor: pointer; }
</style>
</head>
<body>
  <div class="box">
    <div class="code">503</div>
    <h1>服务器异常</h1>
    <p>当前服务响应异常，请稍后刷新页面重试。</p>
    <button onclick="location.reload()">重新加载</button>
  </div>
</body>
</html>"""

@app.middleware("http")
async def request_statistics(request: Request, call_next):
    started = time.perf_counter()
    status = 500
    req_ip = client_ip(request)
    try:
        if is_ip_banned(req_ip) and not is_admin_request(request):
            status = 503
            if request.url.path.startswith("/api/"):
                return JSONResponse(status_code=503, content={"detail": "服务器异常，请稍后再试"})
            return HTMLResponse(status_code=503, content=STEALTH_503_HTML)
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        await run_in_threadpool(log_request, req_ip, request.method, request.url.path, status,
                                (time.perf_counter() - started) * 1000)

# 注册 API 路由
app.include_router(traffic_router)
app.include_router(study_library_router)
app.include_router(workbooks_router)
app.include_router(questions_router)
app.include_router(practice_router)
app.include_router(wrong_book_router)
app.include_router(notes_router)
app.include_router(system_router)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(translate_router)

# 挂载上传文件目录
if os.path.exists(UPLOAD_DIR):
    app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

# 挂载前端构建产物（若存在 dist 目录）
FRONTEND_DIST = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"))

if os.path.exists(FRONTEND_DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIST, "assets")), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        target = (Path(FRONTEND_DIST) / full_path).resolve()
        if not target.is_relative_to(Path(FRONTEND_DIST).resolve()):
            raise HTTPException(status_code=404, detail="Not found")
        no_cache_headers = {
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0"
        }
        if os.path.exists(target) and os.path.isfile(target):
            if target.suffix == '.html':
                return FileResponse(target, headers=no_cache_headers)
            return FileResponse(target)
        return FileResponse(os.path.join(FRONTEND_DIST, "index.html"), headers=no_cache_headers)
else:
    @app.get("/")
    def index():
        return {
            "status": "running",
            "message": "考研政治刷题掌上宝后端运行中。前端开发模式请访问 http://localhost:5173"
        }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
