from contextlib import contextmanager

import aiohttp
from fastapi import HTTPException, status

from src.services.base import BaseService
from src.wazuh_agents.schemas import WazuhAgentsQueryParams, WazuhAgentsResponseSchema, \
    WazuhAgentDetailSchema, WazuhAgentActivitySchema


@contextmanager
def _agent_not_found():
    """404 движка («Wazuh agent not found or unavailable» / «Agent not found») → понятный 404.
    Остальные ошибки уходят в общий обработчик внешнего API."""
    try:
        yield
    except aiohttp.ClientResponseError as err:
        if err.status == status.HTTP_404_NOT_FOUND:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,
                                detail="Агент Wazuh не найден или недоступен") from err
        raise


class WazuhAgentsService(BaseService):

    async def get_agents(self, params: WazuhAgentsQueryParams) -> WazuhAgentsResponseSchema:
        res = await self.main_backend.get("/reference/wazuh-agents", params=params)
        return WazuhAgentsResponseSchema.model_validate(res)

    async def get_agent(self, agent_id: str) -> WazuhAgentDetailSchema:
        with _agent_not_found():
            res = await self.main_backend.get(f"/wazuh-agents/{agent_id}")
        return WazuhAgentDetailSchema.model_validate(res)

    async def get_agent_activity(self, agent_id: str) -> WazuhAgentActivitySchema:
        with _agent_not_found():
            res = await self.main_backend.get(f"/wazuh-agents/{agent_id}/activity")
        return WazuhAgentActivitySchema.model_validate(res)
