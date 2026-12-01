from fastapi import APIRouter, Depends, Body, Query
from src.dependencies import DBDep
from src.incidents.schemas import (
    IncidentParams, UpdateAnalystStatusSchema, IncidentArtifactsResponseSchema, IncidentApiResponse, IncidentSchema,
)
from typing import Annotated
from src.services.incident_service import IncidentService


QueryParams = Annotated[IncidentParams, Depends(IncidentParams)]


router = APIRouter(prefix="/incidents", tags=["Инциденты"])


@router.get("/", response_model=IncidentApiResponse)
async def get_incidents(
        db: DBDep,
        params: QueryParams
):
    result = await IncidentService(db).get_incidents(params)
    return result


@router.get("/daily_count_incidents")
async def get_daily_count_incidents(
        db: DBDep,
        params: QueryParams
):
    result = await IncidentService(db).get_daily_count_of_incidents(params)
    return result


@router.get("/{inc_id}", response_model=IncidentSchema)
async def get_incident_detail(
        db: DBDep,
        inc_id: str
):
    result = await IncidentService(db).get_detail_incident(inc_id)
    return result


@router.get("/{inc_id}/events", summary="Raw Events конкретного инцидента")
async def get_incident_events(
        db: DBDep,
        inc_id: str,
        page: int = Query(default=1, ge=1, description="Номер страницы, начиная с 1"),
        size: int = Query(default=50, ge=1, le=200, description="Количество событий на странице"),
):
    """Исходные события Wazuh, участвовавшие в формировании инцидента (по `elastic_event_refs`).
    У старых инцидентов без `elastic_event_refs` `items` может быть пустым — это не ошибка."""
    result = await IncidentService(db).get_incident_events(inc_id, page=page, size=size)
    return result


@router.get(
    "/{inc_id}/artifacts",
    summary="Артефакты инцидента и полные RAW-журналы",
    response_model=IncidentArtifactsResponseSchema,
)
async def get_incident_artifacts(
        db: DBDep,
        inc_id: str,
        page: int = Query(default=1, ge=1, description="Номер страницы RAW-событий, начиная с 1"),
        size: int = Query(default=50, ge=1, le=200, description="Количество RAW-событий на странице"),
):
    """- `incident_artifacts[]` (`type`, `field`, `value`) и `incident_artifact_count` — нормализованные артефакты
    всего инцидента (IP, хосты, пользователи, процессы, файлы, полезная нагрузка, хеши); от `page`/`size` не зависят.
    Для раздела артефактов использовать их.
    - `items[]` — связанные RAW-события с пагинацией; `items[].full_log` — исходный журнал без обрезки
    (может отсутствовать). `items[].artifacts` / `artifact_count` устарели и оставлены для совместимости."""
    return await IncidentService(db).get_incident_artifacts(inc_id, page=page, size=size)


@router.patch("/{inc_id}/status")
async def patch_inc(
        db: DBDep,
        inc_id: str,
        payload: UpdateAnalystStatusSchema = Body(...)
):
    await IncidentService(db).patch_incident(inc_id, payload.analyst_status)
    return {"status": "success", "incident_id": inc_id}
