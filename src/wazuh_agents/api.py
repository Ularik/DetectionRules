from typing import Annotated

from fastapi import APIRouter, Depends

from src.dependencies import AuthUserDep, DBDep
from src.exceptions.schemas import error_responses
from src.services.wazuh_agents_service import WazuhAgentsService
from src.wazuh_agents.schemas import WazuhAgentsQueryParams, WazuhAgentsResponseSchema, \
    WazuhAgentDetailSchema, WazuhAgentActivitySchema


router = APIRouter(prefix="/wazuh-agents", tags=["Агенты Wazuh"], responses=error_responses(401, 502, 504))


@router.get("/", response_model=WazuhAgentsResponseSchema, summary="Реестр и статистика агентов Wazuh")
async def get_wazuh_agents(
        db: DBDep,
        user: AuthUserDep,
        params: Annotated[WazuhAgentsQueryParams, Depends()],
):
    """Прокси GET /reference/wazuh-agents движка. Фильтры: `organization_id`, `status`
    (`active|disconnected|never_connected`), `activity` (`active|inactive`); сортировка `sort_by`
    (по умолчанию `agent_name`) и `sort_order` (по умолчанию `asc`).
    `total` — число агентов после фильтров, `stats` — счётчики по статусам с учётом только `organization_id`."""
    return await WazuhAgentsService(db).get_agents(params)


@router.get("/{agent_id}", response_model=WazuhAgentDetailSchema, responses=error_responses(404),
            summary="Карточка агента Wazuh")
async def get_wazuh_agent(db: DBDep, user: AuthUserDep, agent_id: str):
    """Прокси GET /wazuh-agents/{agent_id} движка: ОС, версия, keepalive, время последней проверки syscheck.
    `status` здесь в формате Wazuh (`Active`, `Disconnected`), в реестре — в нижнем регистре."""
    return await WazuhAgentsService(db).get_agent(agent_id)


@router.get("/{agent_id}/activity", response_model=WazuhAgentActivitySchema, responses=error_responses(404),
            summary="Активность агента Wazuh за 24 часа")
async def get_wazuh_agent_activity(db: DBDep, user: AuthUserDep, agent_id: str):
    """Прокси GET /wazuh-agents/{agent_id}/activity движка: события, алерты и связанные инциденты за период
    (`period_hours`, сейчас 24), время последнего события."""
    return await WazuhAgentsService(db).get_agent_activity(agent_id)
