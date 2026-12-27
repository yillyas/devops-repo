"""
FastAPI entry point, middleware, and HTTP/HTML routes for OpsLedger.
Serves the Jinja2 dashboard at /, CRUD/query endpoints for services, deployments,
incidents, and load tests, plus /healthz, /readyz, /metrics, and /version.
Records request latency/status metrics and enforces service-to-deployment consistency.
"""

from datetime import datetime, timezone
import os
import time
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .db import check_db_ready, engine, get_db
from .metrics import (
    DEPLOYMENTS_RECORDED_TOTAL,
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_TOTAL,
    INCIDENTS_OPEN_GAUGE,
    render_metrics,
    update_pool_metrics,
)
from .models import Deployment, Incident, LoadTestRun, Service
from .schemas import (
    DeploymentCreate,
    DeploymentOut,
    IncidentCreate,
    IncidentOut,
    IncidentUpdate,
    LoadTestCreate,
    LoadTestOut,
    PaginatedDeploymentsOut,
    ServiceCreate,
    ServiceOut,
)

app = FastAPI(title="OpsLedger", version=os.getenv("APP_VERSION", "1.0.0"))
templates = Jinja2Templates(directory="templates")


def _route_label(request: Request) -> str:
    route = request.scope.get("route")
    return getattr(route, "path", request.url.path)


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    path = _route_label(request)
    status_str = str(response.status_code)
    HTTP_REQUESTS_TOTAL.labels(request.method, path, status_str).inc()
    HTTP_REQUEST_DURATION_SECONDS.labels(request.method, path).observe(elapsed)
    update_pool_metrics(engine.pool)
    return response


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/readyz")
async def readyz(response: Response):
    ok, detail = check_db_ready()
    if not ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "database": "error", "detail": detail}
    return {"status": "ready", "database": "ok"}


@app.get("/metrics")
async def metrics(db: Session = Depends(get_db)):
    open_count = db.scalar(select(func.count(Incident.id)).where(Incident.status == "open")) or 0
    INCIDENTS_OPEN_GAUGE.set(open_count)
    update_pool_metrics(engine.pool)
    payload, content_type = render_metrics()
    return Response(content=payload, media_type=content_type)


@app.get("/version")
async def version():
    return {
        "service": "opsledger",
        "version": os.getenv("APP_VERSION", "1.0.0"),
        "git_sha": os.getenv("GIT_SHA", "unknown"),
        "environment": os.getenv("ENV_NAME", "dev"),
    }


@app.get("/", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    deployment_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    recent_deployments = list(
        db.scalars(
            select(Deployment)
            .options(selectinload(Deployment.service))
            .order_by(Deployment.deployed_at.desc(), Deployment.id.desc())
            .limit(20)
        )
    )
    open_incidents = list(
        db.scalars(
            select(Incident)
            .options(selectinload(Incident.service))
            .where(Incident.status == "open")
            .order_by(Incident.opened_at.desc())
        )
    )
    recent_tests = list(
        db.scalars(
            select(LoadTestRun)
            .order_by(LoadTestRun.created_at.desc(), LoadTestRun.id.desc())
            .limit(20)
        )
    )

    selected_deployment = None
    selected_incidents: list[Incident] = []
    selected_tests: list[LoadTestRun] = []
    target_id = deployment_id or (recent_deployments[0].id if recent_deployments else None)
    if target_id is not None:
        selected_deployment = db.scalar(
            select(Deployment)
            .options(selectinload(Deployment.service))
            .where(Deployment.id == target_id)
        )
        if selected_deployment is not None:
            selected_incidents = list(
                db.scalars(
                    select(Incident)
                    .where(Incident.deployment_id == selected_deployment.id)
                    .order_by(Incident.opened_at.desc())
                )
            )
            selected_tests = list(
                db.scalars(
                    select(LoadTestRun)
                    .where(LoadTestRun.deployment_id == selected_deployment.id)
                    .order_by(LoadTestRun.created_at.desc())
                )
            )

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "recent_deployments": recent_deployments,
            "open_incidents": open_incidents,
            "recent_tests": recent_tests,
            "selected_deployment": selected_deployment,
            "selected_incidents": selected_incidents,
            "selected_tests": selected_tests,
            "app_version": os.getenv("APP_VERSION", "1.0.0"),
            "git_sha": os.getenv("GIT_SHA", "unknown"),
        },
    )


@app.get("/services", response_model=list[ServiceOut])
def list_services(db: Session = Depends(get_db)):
    return list(db.scalars(select(Service).order_by(Service.id.asc())))


@app.post("/services", response_model=ServiceOut, status_code=status.HTTP_201_CREATED)
def create_service(payload: ServiceCreate, db: Session = Depends(get_db)):
    svc = Service(
        name=payload.name.strip(),
        environment=payload.environment.strip(),
        owner=payload.owner.strip(),
    )
    db.add(svc)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Service with this name and environment already exists",
        ) from exc
    db.refresh(svc)
    return svc


@app.get("/deployments", response_model=PaginatedDeploymentsOut)
def list_deployments(
    service_id: int | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    filters = []
    if service_id is not None:
        filters.append(Deployment.service_id == service_id)

    total = db.scalar(select(func.count(Deployment.id)).where(*filters)) or 0
    items = list(
        db.scalars(
            select(Deployment)
            .where(*filters)
            .order_by(Deployment.deployed_at.desc(), Deployment.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    return PaginatedDeploymentsOut(items=items, total=total, limit=limit, offset=offset)


@app.post("/deployments", response_model=DeploymentOut, status_code=status.HTTP_201_CREATED)
def create_deployment(payload: DeploymentCreate, db: Session = Depends(get_db)):
    svc = db.get(Service, payload.service_id)
    if svc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found")

    dep = Deployment(
        service_id=payload.service_id,
        version=payload.version,
        git_sha=payload.git_sha,
        status=payload.status,
        deployed_at=payload.deployed_at or datetime.now(timezone.utc),
        duration_ms=payload.duration_ms,
    )
    db.add(dep)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid deployment data") from exc
    db.refresh(dep)
    DEPLOYMENTS_RECORDED_TOTAL.labels(dep.status).inc()
    return dep


@app.post("/incidents", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
def create_incident(payload: IncidentCreate, db: Session = Depends(get_db)):
    svc = db.get(Service, payload.service_id)
    if svc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found")

    if payload.deployment_id is not None:
        dep = db.get(Deployment, payload.deployment_id)
        if dep is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deployment not found")
        if dep.service_id != payload.service_id:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Deployment belongs to a different service",
            )

    inc = Incident(
        service_id=payload.service_id,
        deployment_id=payload.deployment_id,
        severity=payload.severity,
        description=payload.description,
        status="open",
        opened_at=datetime.now(timezone.utc),
    )
    db.add(inc)
    db.commit()
    db.refresh(inc)
    return inc


@app.patch("/incidents/{incident_id}", response_model=IncidentOut)
def update_incident(incident_id: int, payload: IncidentUpdate, db: Session = Depends(get_db)):
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")

    if payload.description is not None:
        inc.description = payload.description
    inc.status = payload.status
    if payload.status == "resolved" and inc.resolved_at is None:
        inc.resolved_at = datetime.now(timezone.utc)
    elif payload.status == "open":
        inc.resolved_at = None

    db.commit()
    db.refresh(inc)
    return inc


@app.post("/load-tests", response_model=LoadTestOut, status_code=status.HTTP_201_CREATED)
def create_load_test(payload: LoadTestCreate, db: Session = Depends(get_db)):
    dep = db.get(Deployment, payload.deployment_id)
    if dep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Deployment not found")

    run = LoadTestRun(
        run_id=payload.run_id,
        deployment_id=payload.deployment_id,
        scenario=payload.scenario,
        achieved_rps=payload.achieved_rps,
        p95_ms=payload.p95_ms,
        error_pct=payload.error_pct,
        duration_s=payload.duration_s,
        result=payload.result,
    )
    db.add(run)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Load test run_id already exists",
        ) from exc
    db.refresh(run)
    return run


@app.get("/load-tests", response_model=list[LoadTestOut])
def list_load_tests(
    deployment_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(LoadTestRun).order_by(LoadTestRun.created_at.desc(), LoadTestRun.id.desc())
    if deployment_id is not None:
        stmt = stmt.where(LoadTestRun.deployment_id == deployment_id)
    return list(db.scalars(stmt))