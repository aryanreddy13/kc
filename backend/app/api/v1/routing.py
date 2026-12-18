from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import UserRole, require_roles
from app.models.hospital import Hospital
from app.models.routing import RoutingAssessment
from app.schemas.routing import (
    BatchHospitalRoutingRequest,
    BatchHospitalRoutingResponse,
    RouteEstimateRequest,
    RouteEstimateResponse,
    WeatherStatusResponse,
)
from app.services.hospital_service import get_hospital_or_404
from app.services.routing_service import get_osrm_route
from app.services.weather_service import (
    WeatherAssessment,
    detect_flood_corridors,
    fetch_weather_for_location,
)

router = APIRouter(
    prefix="/routing",
    tags=["OSRM Routing & Weather/Flood Awareness"],
)


def _build_and_persist_route(
    db: Session,
    *,
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    hospital_id: UUID | None,
    include_weather: bool,
    shared_weather: WeatherAssessment | None = None,
    precomputed_route=None,
) -> RoutingAssessment:
    route = (
        precomputed_route
        if precomputed_route is not None
        else get_osrm_route(origin_lat, origin_lon, dest_lat, dest_lon)
    )
    corridors = detect_flood_corridors(origin_lat, origin_lon, dest_lat, dest_lon)

    if include_weather:
        weather = (
            shared_weather
            if shared_weather is not None
            else fetch_weather_for_location(
                origin_lat, origin_lon, corridors_crossed=corridors
            )
        )
        # Re-evaluate multiplier if corridors were crossed on this specific route
        rain = weather.rain_mm
        if weather.weather_source == "OPEN_METEO_LIVE" and rain is not None:
            if rain >= 30.0 or (rain >= 15.0 and corridors):
                risk, mult = "SEVERE", 0.45
            elif rain >= 15.0 or (rain >= 5.0 and corridors):
                risk, mult = "HIGH", 0.25
            elif rain >= 2.5 or (rain > 0.0 and corridors):
                risk, mult = "MODERATE", 0.10
            else:
                risk, mult = "LOW", 0.0
        else:
            risk, mult = weather.risk_level, weather.penalty_multiplier
        weather_source = weather.weather_source
        weather_warnings = list(weather.warnings)
        if corridors and rain and rain > 0.0 and not any("corridor" in w for w in weather_warnings):
            weather_warnings.append(
                f"Route passes near flood-prone corridor(s): {', '.join(corridors)}."
            )
    else:
        risk, mult = "SKIPPED", 0.0
        weather_source = "SKIPPED"
        weather_warnings = []

    penalty_mins = round(route.baseline_eta_minutes * mult, 2)
    adjusted_mins = round(route.baseline_eta_minutes + penalty_mins, 2)

    record = RoutingAssessment(
        hospital_id=hospital_id,
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        dest_lat=dest_lat,
        dest_lon=dest_lon,
        distance_meters=route.distance_meters,
        baseline_eta_minutes=route.baseline_eta_minutes,
        weather_penalty_minutes=penalty_mins,
        adjusted_eta_minutes=adjusted_mins,
        routing_source=route.routing_source,
        is_routing_fallback=route.is_fallback,
        weather_source=weather_source,
        weather_risk_level=risk,
        flood_corridors_crossed=corridors,
        route_geojson=route.route_geojson,
        warnings=route.warnings + weather_warnings,
    )
    db.add(record)
    return record


@router.post(
    "/estimate",
    response_model=RouteEstimateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Compute OSRM and weather-adjusted ETA to a hospital or coordinates",
)
def estimate_route(
    payload: RouteEstimateRequest,
    db: Session = Depends(get_db),
    _=Depends(
        require_roles(UserRole.DISPATCHER, UserRole.AMBULANCE_CREW, UserRole.ADMIN)
    ),
) -> RouteEstimateResponse:
    if payload.hospital_id is not None:
        hospital = get_hospital_or_404(db, payload.hospital_id)
        dest_lat, dest_lon = hospital.latitude, hospital.longitude
    elif payload.dest_lat is not None and payload.dest_lon is not None:
        dest_lat, dest_lon = payload.dest_lat, payload.dest_lon
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Provide either hospital_id or both dest_lat and dest_lon.",
        )

    record = _build_and_persist_route(
        db,
        origin_lat=payload.origin_lat,
        origin_lon=payload.origin_lon,
        dest_lat=dest_lat,
        dest_lon=dest_lon,
        hospital_id=payload.hospital_id,
        include_weather=payload.include_weather,
    )
    db.commit()
    db.refresh(record)
    return RouteEstimateResponse.model_validate(record)


@router.post(
    "/assess-hospitals",
    response_model=BatchHospitalRoutingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Compute weather-adjusted ETAs from an origin to hospitals for FCAW input",
)
def assess_hospital_routes(
    payload: BatchHospitalRoutingRequest,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> BatchHospitalRoutingResponse:
    stmt = select(Hospital).order_by(Hospital.hospital_code)
    if payload.hospital_ids:
        stmt = stmt.where(Hospital.id.in_(payload.hospital_ids))
    hospitals = list(db.scalars(stmt).all())

    shared_weather = (
        fetch_weather_for_location(payload.origin_lat, payload.origin_lon)
        if payload.include_weather
        else None
    )

    # Fetch OSRM routes concurrently (falls back cleanly to Haversine if OSRM is slow/unreachable)
    def _fetch_for_hospital(h: Hospital):
        return get_osrm_route(
            payload.origin_lat,
            payload.origin_lon,
            h.latitude,
            h.longitude,
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        precomputed_routes = list(pool.map(_fetch_for_hospital, hospitals))

    records: list[RoutingAssessment] = []
    for h, pre_route in zip(hospitals, precomputed_routes):
        rec = _build_and_persist_route(
            db,
            origin_lat=payload.origin_lat,
            origin_lon=payload.origin_lon,
            dest_lat=h.latitude,
            dest_lon=h.longitude,
            hospital_id=h.id,
            include_weather=payload.include_weather,
            shared_weather=shared_weather,
            precomputed_route=pre_route,
        )
        records.append(rec)

    db.commit()
    for rec in records:
        db.refresh(rec)

    eta_map = {str(rec.hospital_id): rec.adjusted_eta_minutes for rec in records}
    return BatchHospitalRoutingResponse(
        origin_lat=payload.origin_lat,
        origin_lon=payload.origin_lon,
        weather_source=shared_weather.weather_source if shared_weather else "SKIPPED",
        weather_risk_level=shared_weather.risk_level if shared_weather else "SKIPPED",
        eta_minutes_by_hospital=eta_map,
        routes=[RouteEstimateResponse.model_validate(r) for r in records],
    )


@router.get(
    "/assessments/{assessment_id}",
    response_model=RouteEstimateResponse,
    summary="Retrieve a persisted routing assessment by ID",
)
def get_routing_assessment(
    assessment_id: UUID,
    db: Session = Depends(get_db),
    _=Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
) -> RouteEstimateResponse:
    try:
        record = db.scalar(
            select(RoutingAssessment).where(RoutingAssessment.id == assessment_id)
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while retrieving routing assessment.",
        ) from exc

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Routing assessment '{assessment_id}' not found.",
        )
    return RouteEstimateResponse.model_validate(record)


@router.get(
    "/weather",
    response_model=WeatherStatusResponse,
    summary="Get Open-Meteo weather and prototype flood-risk status for a coordinate",
)
def get_weather_status(
    latitude: float = Query(..., ge=-90.0, le=90.0),
    longitude: float = Query(..., ge=-180.0, le=180.0),
    _=Depends(
        require_roles(UserRole.DISPATCHER, UserRole.AMBULANCE_CREW, UserRole.ADMIN)
    ),
) -> WeatherStatusResponse:
    w = fetch_weather_for_location(latitude, longitude)
    return WeatherStatusResponse(
        latitude=w.latitude,
        longitude=w.longitude,
        weather_source=w.weather_source,
        precipitation_mm=w.precipitation_mm,
        rain_mm=w.rain_mm,
        wind_speed_kmh=w.wind_speed_kmh,
        weather_code=w.weather_code,
        risk_level=w.risk_level,
        penalty_multiplier=w.penalty_multiplier,
        warnings=w.warnings,
    )
