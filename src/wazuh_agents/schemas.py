from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from src.utils.sorting import SortOrderEnum


# ---------- параметры запроса (сверены с движком: другое значение → 422) ----------

class WazuhAgentStatusEnum(str, Enum):
    active = "active"
    disconnected = "disconnected"
    never_connected = "never_connected"


class WazuhAgentActivityEnum(str, Enum):
    active = "active"
    inactive = "inactive"


class WazuhAgentSortByEnum(str, Enum):
    agent_id = "agent_id"
    agent_name = "agent_name"
    status = "status"
    organization_id = "organization_id"
    registered_at = "registered_at"
    last_keepalive = "last_keepalive"
    events_24h = "events_24h"


class WazuhAgentsQueryParams(BaseModel):
    """Фильтры и сортировка реестра агентов (прокси GET /reference/wazuh-agents)"""
    organization_id: Optional[str] = Field(default=None, description="ID организации")
    status: Optional[WazuhAgentStatusEnum] = Field(default=None, description="Статус агента в Wazuh")
    activity: Optional[WazuhAgentActivityEnum] = Field(default=None, description="Активность агента")
    sort_by: WazuhAgentSortByEnum = Field(default=WazuhAgentSortByEnum.agent_name, description="Поле сортировки")
    sort_order: SortOrderEnum = Field(default=SortOrderEnum.asc, description="asc — по возрастанию, desc — по убыванию")


# ---------- ответ (в OpenAPI движка схема пустая, сверено по фактическому ответу) ----------

class WazuhAgentSchema(BaseModel):
    agent_id: str = Field(..., description="ID агента в Wazuh", examples=["002"])
    agent_name: str = Field(..., description="Имя агента", examples=["irp"])
    ip: Optional[str] = Field(default=None, description="IP агента (Wazuh может отдавать any)", examples=["any"])
    status: str = Field(..., description="active | disconnected | never_connected", examples=["active"])
    organization_id: Optional[str] = Field(default=None, description="Организация агента (null — не привязан)")
    registered_at: Optional[datetime] = Field(default=None, description="Дата регистрации агента")
    last_keepalive: Optional[datetime] = Field(default=None, description="Последний keepalive")
    events_24h: int = Field(default=0, description="Число событий от агента за 24 часа")

    model_config = ConfigDict(extra="allow")  # новые поля движка пропускаем как есть


class WazuhAgentsStatsSchema(BaseModel):
    """Счётчики по статусам; учитывают только фильтр organization_id"""
    total: int = 0
    active: int = 0
    disconnected: int = 0
    never_connected: int = 0

    model_config = ConfigDict(extra="allow")


class WazuhAgentsResponseSchema(BaseModel):
    items: list[WazuhAgentSchema]
    total: int = Field(..., description="Число агентов после всех фильтров")
    stats: WazuhAgentsStatsSchema

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "items": [{"agent_id": "002", "agent_name": "irp", "ip": "any", "status": "active",
                   "organization_id": "org-a", "registered_at": "2026-04-20T05:40:04+00:00",
                   "last_keepalive": "2026-12-02T07:23:52+00:00", "events_24h": 9527}],
        "total": 1,
        "stats": {"total": 2, "active": 1, "disconnected": 1, "never_connected": 0},
    }]})


# ---------- карточка агента (GET /wazuh-agents/{agent_id}, сверено по фактическим ответам) ----------

class WazuhAgentDetailSchema(BaseModel):
    agent_id: str = Field(..., description="ID агента в Wazuh", examples=["002"])
    agent_name: str = Field(..., description="Имя агента", examples=["irp"])
    ip: Optional[str] = Field(default=None, description="IP агента (Wazuh может отдавать any)")
    # здесь движок отдаёт статус как в Wazuh, с заглавной буквы (Active, Disconnected), в отличие от реестра
    status: Optional[str] = Field(default=None, description="Статус агента из Wazuh", examples=["Active"])
    os: Optional[str] = Field(default=None, description="ОС агента (строка Wazuh через |)")
    version: Optional[str] = Field(default=None, description="Версия агента", examples=["Wazuh v4.14.4"])
    last_keepalive: Optional[datetime] = Field(default=None, description="Последний keepalive")
    # строки в формате Wazuh («Wed Dec  2 13:35:27 2026»), не ISO — отдаём как есть
    syscheck_last_started: Optional[str] = Field(default=None, description="Начало последней проверки целостности (syscheck)")
    syscheck_last_ended: Optional[str] = Field(default=None, description="Окончание последней проверки целостности (syscheck)")

    model_config = ConfigDict(extra="allow", json_schema_extra={"examples": [{
        "agent_id": "002", "agent_name": "irp", "ip": "any", "status": "Active",
        "os": "Linux |irp |5.15.0-198-generic |#208-Ubuntu SMP Fri Sep 4 10:22:38 UTC 2026 |x86_64",
        "version": "Wazuh v4.14.4", "last_keepalive": "2026-12-02T07:39:12+00:00",
        "syscheck_last_started": "Wed Dec  2 13:35:27 2026", "syscheck_last_ended": "Wed Dec  2 13:35:31 2026",
    }]})


# ---------- активность агента (GET /wazuh-agents/{agent_id}/activity) ----------

class WazuhAgentActivitySchema(BaseModel):
    agent_id: str = Field(..., description="ID агента в Wazuh")
    agent_name: str = Field(..., description="Имя агента")
    period_hours: int = Field(..., description="Период подсчёта, часов (движок считает за 24)")
    from_time: datetime = Field(..., description="Начало периода")
    to_time: datetime = Field(..., description="Конец периода")
    indexed_events: int = Field(0, description="Событий агента в индексе за период")
    alerts_24h: int = Field(0, description="Алертов за 24 часа")
    host_related_incidents: int = Field(0, description="Инцидентов, связанных с хостом агента")
    last_event_at: Optional[datetime] = Field(default=None, description="Время последнего события (null — событий нет)")

    model_config = ConfigDict(extra="allow", json_schema_extra={"examples": [{
        "agent_id": "002", "agent_name": "irp", "period_hours": 24,
        "from_time": "2026-12-01T07:39:14.724864+00:00", "to_time": "2026-12-02T07:39:14.724864+00:00",
        "indexed_events": 9591, "alerts_24h": 9591, "host_related_incidents": 8,
        "last_event_at": "2026-12-02T07:39:04.906Z",
    }]})
