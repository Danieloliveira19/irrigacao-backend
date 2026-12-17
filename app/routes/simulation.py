"""
Fazenda virtual: simulação dentro do Irriva (ver app/services/farm_simulator.py).

Os dados gerados ficam marcados como simulados (simulated=true) e podem ser
apagados de uma vez quando o hardware real for instalado.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.deps import get_db
from app.models.user import User
from app.schemas.simulation import SimulationClearOut, SimulationOut, SimulationStartIn
from app.services.farm_simulator import FarmSimulator

router = APIRouter(tags=["Fazenda virtual (simulação)"])


def simulator(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FarmSimulator:
    return FarmSimulator(db, current_user.id)


@router.get("/properties/{property_id}/simulation", response_model=SimulationOut)
def get_simulation(property_id: int, svc: FarmSimulator = Depends(simulator)):
    return svc.status(property_id)


@router.post("/properties/{property_id}/simulation/start", response_model=SimulationOut)
def start_simulation(
    property_id: int, payload: SimulationStartIn, svc: FarmSimulator = Depends(simulator)
):
    return svc.start(property_id, payload.backfill_days, payload.confirm)


@router.post("/properties/{property_id}/simulation/stop", response_model=SimulationOut)
def stop_simulation(property_id: int, svc: FarmSimulator = Depends(simulator)):
    return svc.stop(property_id)


@router.delete("/properties/{property_id}/simulation", response_model=SimulationClearOut)
def clear_simulation(
    property_id: int,
    confirm: bool = Query(default=False),
    svc: FarmSimulator = Depends(simulator),
):
    return svc.clear(property_id, confirm)
