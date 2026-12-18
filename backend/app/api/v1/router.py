from fastapi import APIRouter

from app.api.v1.alerts import router as alerts_router
from app.api.v1.hospitals import router as hospitals_router
from app.api.v1.matching import router as matching_router
from app.api.v1.patients import router as patients_router
from app.api.v1.rerouting import router as rerouting_router
from app.api.v1.routing import router as routing_router
from app.api.v1.simulation import router as simulation_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(hospitals_router)
api_v1_router.include_router(patients_router)
api_v1_router.include_router(matching_router)
api_v1_router.include_router(routing_router)
api_v1_router.include_router(alerts_router)
api_v1_router.include_router(rerouting_router)
api_v1_router.include_router(simulation_router)


@api_v1_router.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "stage": "stage7-alerts-acknowledgement-rerouting"}
