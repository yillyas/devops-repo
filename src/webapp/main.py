import os
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

app = FastAPI(title="GitOps Demo Webapp")
templates = Jinja2Templates(directory="templates")


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    env_name = os.getenv("ENV_NAME", "LOCAL")
    namespace = os.getenv("POD_NAMESPACE", "default")
    version = os.getenv("APP_VERSION", "1.0.0")
    
    model = {
            "title": f"GitOps Webapp ({env_name})",
            "env_name": env_name,
            "namespace": namespace,
            "version": version,
            }

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"model": model},
    )


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/readyz")
async def readyz():
    return {"status": "ready"}
