from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, require_roles
from app.schemas.hospital import SimulationResultResponse, SimulationRunRequest
from app.services import simulator

router = APIRouter(
    prefix="/simulation",
    tags=["Readiness Simulator"],
    dependencies=[Depends(require_roles(UserRole.ADMIN))],
)


@router.post(
    "/run",
    response_model=SimulationResultResponse,
    summary="Run a simulated readiness update across fictional Mumbai hospitals",
)
def run_simulation(
    payload: SimulationRunRequest | None = None,
    db: Session = Depends(get_db),
) -> SimulationResultResponse:
    req = payload or SimulationRunRequest()
    return simulator.run_simulation(
        db,
        seed=req.seed,
        hospital_ids=req.hospital_ids,
        simulate_stale_count=req.simulate_stale_count,
    )


@router.post(
    "/reset",
    response_model=SimulationResultResponse,
    summary="Reset fictional Mumbai hospitals to baseline simulated readiness",
)
def reset_simulation(db: Session = Depends(get_db)) -> SimulationResultResponse:
    return simulator.reset_simulation(db)
