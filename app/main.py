import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.database.database import SessionLocal, engine
from app.database.init_db import init_db

# Routers
from app.routes.auth import router as auth_router
from app.routes.users import router as users_router
from app.routes.plant_catalog import router as plant_catalog_router
from app.routes.user_plants import router as user_plants_router
from app.routes.irrigation_rules import router as irrigation_rules_router
from app.routes.sensor import router as sensor_router
from app.routes.irrigation_engine import router as irrigation_engine_router
from app.routes.irrigation_events import router as irrigation_events_router
from app.routes.dashboard import router as dashboard_router
from app.routes import plant_stage_templates
from app.routes.properties import router as properties_router
from app.routes.reports import router as reports_router
from app.routes.designer import router as designer_router
from app.routes.simulation import router as simulation_router
from app.services.catalog_service import CatalogService
from app.services.farm_simulator import tick_all

@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Banco: aplica as migrações do Alembic (ou atualiza um banco antigo)
    init_db(engine)
    # Catálogo de culturas e fases sempre igual aos arquivos de app/data
    with SessionLocal() as db:
        CatalogService(db).sync_all()
    # Fazenda virtual: avança as simulações em andamento junto com o relógio
    task = None
    if settings.SIMULATOR_TICK_SECONDS > 0:
        task = asyncio.create_task(_simulator_loop(settings.SIMULATOR_TICK_SECONDS))
    yield
    if task is not None:
        task.cancel()


async def _simulator_loop(seconds: int):
    while True:
        await asyncio.sleep(seconds)
        try:
            await asyncio.to_thread(tick_all, SessionLocal)
        except Exception:  # noqa: BLE001
            logging.getLogger("irriva.simulator").exception("Falha no laço da simulação")


app = FastAPI(
    title="Irriva - Sistema de Irrigação Inteligente",
    version="1.2.0",
    lifespan=lifespan,
)

# Origens liberadas vêm do .env (ALLOWED_ORIGINS, separadas por vírgula)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["health"])
@app.get("/health", tags=["health"])
def health():
    return {"status": "ok"}


# ✅ Ordem aqui não é crítica, mas eu deixo auth primeiro
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(plant_catalog_router)
app.include_router(user_plants_router)
app.include_router(irrigation_rules_router)
app.include_router(sensor_router)
app.include_router(irrigation_engine_router)
app.include_router(irrigation_events_router)
app.include_router(dashboard_router)
app.include_router(plant_stage_templates.router)
app.include_router(properties_router)
app.include_router(reports_router)
app.include_router(designer_router)
app.include_router(simulation_router)
