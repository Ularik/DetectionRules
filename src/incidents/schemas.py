from typing import Annotated, Literal, Optional, Any, Union
from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field

from src.events.schema import WazuhEventSchema


class IncidentLiteSchema(BaseModel):
    incident_id: str = Field(description="ID Incident")
    start_time: datetime = Field(description="Начало")
    end_time: datetime = Field(description="Окончание")
    severity: str = Field(description="Критичность")
    risk_score: int = Field(description="Risk score")
    priority: int = Field(description="Приоритет")
    attack_type: str = Field(description="Тип активности")
    source_ip: Optional[str] = Field(default=None, description="Source IP")
    source_user: Optional[str] = Field(default=None, description="Source user")
    observer_host: Optional[str] = Field(default=None, description="Observer host")
    destination_ip: Optional[str] = Field(default=None, description="Destination IP")
    destination_host: Optional[str] = Field(default=None, description="Destination host")
    decision: str = Field(description="Decision")
    action: str = Field(description="Action")
    organization_id: str | None = Field(default=None, description="Организация")
    event_count: int = Field(description="Количество событий")

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True
    )


class IncidentEventResponseSchema(BaseModel):
    """
    Ответ API:
    {
        incident_id,
        organization_id,
        attack_type,
        observer_host,
        items,
        total,
        page,
        size,
        returned,
        missing,
        missing_count
    }
    """

    model_config = ConfigDict(extra="allow")

    incident_id: str
    organization_id: str | None = None
    attack_type: str
    observer_host: str

    items: list[WazuhEventSchema] = Field(
        default_factory=list
    )

    total: int = Field(ge=0)
    page: int = Field(ge=1)
    size: int = Field(ge=1)
    returned: int = Field(ge=0)

    missing: list[Any] = Field(
        default_factory=list
    )

    missing_count: int = Field(ge=0)

AnalystStatus  = Literal["new", "in_review", "confirmed", "false_positive", "closed"]


class UpdateAnalystStatusSchema(BaseModel):
    analyst_status: AnalystStatus

class IncidentParams(BaseModel):
    page: Optional[int] = None
    size: Optional[int] = None
    organization_id: Optional[str] = None
    from_time: Optional[str] = None
    to_time: Optional[str] = None
    source_ip: Optional[str] = None
    destination_ip: Optional[str] = None
    host: Optional[str] = None
    user: Optional[str] = None
    attack_type: Optional[str] = None
    severity: Optional[str] = None
    analyst_status: Optional[AnalystStatus ] = None
    decision: Optional[str] = None
    action: Optional[str] = None
    priority: Optional[int] = None
    suppressed: Optional[bool] = None
    mitre_id: Optional[str] = None
    campaign_id: Optional[str] = None
    incident_id: Optional[str] = None
    risk_score_min: Optional[float] = None
    risk_score_max: Optional[float] = None
    detection_category: Optional[str] = None
    source_id: Optional[str] = None
    text: Optional[str] = None


class IncidentLite(BaseModel):
    """Элемент списка /hunting/incidents (облегчённая запись, не полный Incident)."""
    model_config = ConfigDict(extra="allow")

    incident_id: str
    start_time: datetime
    end_time: Optional[datetime] = None
    severity: Optional[str] = None
    risk_score: Optional[float] = None
    priority: Optional[int] = None
    analyst_status: Optional[str] = None
    organization_id: Optional[str] = None
    attack_type: Optional[str] = None
    source_ip: Optional[str] = None
    source_user: Optional[str] = None
    observer_host: Optional[str] = None
    destination_ip: Optional[str] = None
    destination_host: Optional[str] = None
    decision: Optional[str] = None
    action: Optional[str] = None
    suppressed: Optional[bool] = None
    event_count: int = 0
    scenario_count: int = 0
    raw_event_count: int = 0
    ioc_match_count: int = 0


class IncidentApiResponse(BaseModel):
    items: list[IncidentLite]
    total: int
    page: int
    size: int


class ElasticEventRef(BaseModel):
    index: str
    id: str


class _ScoreBreakdownBase(BaseModel):
    """Общие поля расчёта оценки риска; неописанные поля движка пропускаются как есть."""
    model_config = ConfigDict(extra="allow")

    base: int | float = Field(..., description="Базовая оценка")
    final: int | float = Field(..., description="Итоговая оценка")


class ScoreBreakdownMitre(_ScoreBreakdownBase):
    """Оценка по технике MITRE ATT&CK."""
    mitre: str = Field(..., description="ID техники MITRE", examples=["T1003"])
    technique: str = Field(..., description="Название техники", examples=["Credential Access"])
    sensitive_file: int | None = Field(None, description="Надбавка за обращение к чувствительному файлу")


class ScoreBreakdownVolume(_ScoreBreakdownBase):
    """Оценка по объёму событий за окно времени."""
    technique: str | None = Field(None, description="Название техники", examples=["Linux Discovery"])
    volume: int = Field(..., description="Надбавка за объём событий")
    timestamped_events: int = Field(..., description="Число событий с временной меткой")
    window_seconds: int = Field(..., description="Окно подсчёта, сек")
    max_events_60s: int = Field(..., description="Максимум событий за 60 с")


class ScoreBreakdownDetectionRule(_ScoreBreakdownBase):
    """Оценка по сработавшим правилам обнаружения."""
    source: Literal["detection_rule"] = Field(..., description="Источник оценки")
    severity_hint: str | None = Field(None, description="Критичность из правила", examples=["low"])
    detection_confidences: list[int | float] = Field(..., description="Уверенность сработавших правил")


class ScoreBreakdownBehavior(_ScoreBreakdownBase):
    """Поведенческая оценка по типу атаки и тактикам MITRE."""
    source: str | None = Field(None, description="Источник оценки", examples=["auto_generic"])
    attack_type: str = Field(..., description="Тип атаки")
    tactics: list[str] = Field(..., description="Тактики MITRE")
    behavior_signals: list[Any] = Field(default_factory=list, description="Поведенческие сигналы")
    tactic_weight: int | None = Field(None, description="Вес тактик")
    behavior_weight: int | None = Field(None, description="Вес поведенческих сигналов")
    frequency: int | None = Field(None, description="Надбавка за частоту")
    multiple_tactics: int | None = Field(None, description="Надбавка за несколько тактик")
    success: int | None = Field(None, description="Надбавка за успешность")


class ScoreBreakdownOther(BaseModel):
    """Неизвестный формат расчёта (новый у движка): поля отдаются как есть."""
    model_config = ConfigDict(extra="allow")

    base: int | float | None = Field(None, description="Базовая оценка")
    final: int | float | None = Field(None, description="Итоговая оценка")


# Порядок важен: варианты проверяются слева направо, ScoreBreakdownOther — запасной.
ScoreBreakdown = Annotated[
    Union[
        ScoreBreakdownMitre,
        ScoreBreakdownVolume,
        ScoreBreakdownDetectionRule,
        ScoreBreakdownBehavior,
        ScoreBreakdownOther,
    ],
    Field(union_mode="left_to_right", description="Расчёт оценки риска; набор полей зависит от способа расчёта"),
]


class Incident(BaseModel):
    # Метаданные записи и временные метки
    timestamp: datetime = Field(..., alias="@timestamp")
    incident_id: str
    organization_id: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    duration_seconds: float | None = None

    # Классификация MITRE ATT&CK и атаки
    attack_type: str | None = None
    mitre_ids: list[str] = Field(default_factory=list)
    tactics: list[str] = Field(default_factory=list)
    kill_chain: str | None = None
    attack_id: str | None = None
    campaign_id: str | None = None
    scenario_ids: list[str] = Field(default_factory=list)
    risk_score: int | None = None
    severity: str | None = None
    decision: str | None = None
    action: str | None = None
    priority: int | None = None
    score_breakdown: ScoreBreakdown | None = None

    # Сетевые параметры и хосты
    source_ip: Optional[str] = None
    source_ips: list[str] = Field(default_factory=list)
    source_users: list[str] = Field(default_factory=list)
    source_hosts: list[str] = Field(default_factory=list)
    observer_host: str | None = None
    destination_ip: str | None = None
    destination_ips: list[str] = Field(default_factory=list)
    destination_host: str | None = None
    destination_hosts: list[str] = Field(default_factory=list)
    target_ports: list[int] = Field(default_factory=list)
    target_users: list[str] = Field(default_factory=list)

    # Метрики событий
    event_count: int = 0
    micro_incidents: int | None = None
    unique_sources: int | None = None
    has_success: bool | None = None
    session_key: str | None = None

    # Источники логов и ссылки
    elastic_event_refs: list[ElasticEventRef] = Field(default_factory=list)
    log_source_types: list[str] = Field(default_factory=list)
    szi_sources: list[str] = Field(default_factory=list)
    product_names: list[str] = Field(default_factory=list)
    vendor_names: list[str] = Field(default_factory=list)

    # Payload и HTTP атрибуты
    payloads: list[Any] = Field(default_factory=list)
    payload_type: Optional[str] = None
    payload_indicators: list[Any] = Field(default_factory=list)
    request_uris: list[str] = Field(default_factory=list)
    urls: list[str] = Field(default_factory=list)
    http_methods: list[str] = Field(default_factory=list)
    http_statuses: list[int] = Field(default_factory=list)
    user_agents: list[str] = Field(default_factory=list)

    # Детекция и правила
    event_actions: list[str] = Field(default_factory=list)
    signatures: list[str] = Field(default_factory=list)
    signature_ids: list[str] = Field(default_factory=list)
    attack_names: list[str] = Field(default_factory=list)
    detection_rule_ids: list[str] = Field(default_factory=list)
    detection_rule_descriptions: list[str] = Field(default_factory=list)
    detection_categories: list[str] = Field(default_factory=list)
    detection_confidences: list[float] = Field(default_factory=list)
    severity_hints: list[str] = Field(default_factory=list)
    scenario_type: Optional[str] = None
    recommendations: list[str] = Field(default_factory=list)

    # Системные и лог-атрибуты (Windows / Linux)
    event_codes: list[int] = Field(default_factory=list)
    winlog_channels: list[str] = Field(default_factory=list)
    computer_names: list[str] = Field(default_factory=list)
    process_names: list[str] = Field(default_factory=list)
    process_paths: list[str] = Field(default_factory=list)
    process_command_lines: list[str] = Field(default_factory=list)
    parent_process_names: list[str] = Field(default_factory=list)
    parent_process_paths: list[str] = Field(default_factory=list)
    parent_process_command_lines: list[str] = Field(default_factory=list)
    file_paths: list[str] = Field(default_factory=list)
    registry_keys: list[str] = Field(default_factory=list)
    service_names: list[str] = Field(default_factory=list)
    task_names: list[str] = Field(default_factory=list)

    # Подавление (Suppression)
    suppressed: bool = False
    suppression_mode: Optional[str] = None
    suppression_rule: Optional[str] = None
    suppression_reason: Optional[str] = None

    # Описание и аналитика
    explanation: list[str] = Field(default_factory=list)
    ai_analysis: Optional[str] = None
    extra: dict[str, Any] = Field(default_factory=dict)

    # Служебные Elastic полей и статус
    elastic_index: str = Field(..., alias="_elastic_index")
    elastic_id: str = Field(..., alias="_elastic_id")
    analyst_status: str | None = None

    asset_id: str | None = None
    asset_hostname: str | None = None
    asset_type: str | None = None
    asset_criticality: str | None = None
    asset_tags: list[str] | None = None
    source_ids: list[str] | None = None


class MitreInfo(BaseModel):
    ids: list[str]
    tactics: list[str]
    techniques: list[str] = Field(default_factory=list)


class IncidentLinks(BaseModel):
    raw_events: str
    scenario: str | None = None
    case: str | None = None


class IncidentSchema(BaseModel):
    incident: Optional[Incident] = None
    scenario_ids: list[str] = Field(default_factory=list)
    related_scenarios: list[Any] = Field(default_factory=list)
    raw_event_count: int
    ioc_match_count: int
    ioc_matches: list[str] = Field(default_factory=list)
    mitre: MitreInfo
    links: IncidentLinks


class IncidentTestSchema(BaseModel):
    """Инцидент для тестирования правил подавления/корреляции.

    Описаны основные поля схемы Incident внешнего API, остальные поля
    (их около сотни) принимаются как есть и передаются без изменений.

    Поля инцидента и ключи `group_by` правила корреляции — разные уровни модели: при `group_by: ["source_user"]`
    учётная запись в инциденте передаётся списком `source_users: ["admin"]`. Поля `source_user` в Incident
    движка нет — переданное значение он отбросит, и инциденты не свяжутся.
    """
    model_config = ConfigDict(extra="allow", json_schema_extra={
        "examples": [
            {
                "incident_id": "test-1",
                "attack_type": "ssh_bruteforce",
                "source_ip": "10.0.0.5",
                "source_ips": ["10.0.0.5"],
                "source_users": ["admin"],
                "destination_ip": "10.0.0.10",
                "destination_hosts": ["srv-01"],
                "severity": "medium",
                "risk_score": 60,
                "start_time": "2026-12-01T10:00:00+06:00",
                "end_time": "2026-12-01T10:01:00+06:00",
            }
        ]
    })

    incident_id: str = Field(..., description="Идентификатор инцидента")
    organization_id: str | None = Field(default=None, description="Идентификатор организации")
    attack_type: str = Field(default="unknown", description="Тип атаки")
    scenario_type: str | None = Field(default=None, description="Тип сценария")
    source_ip: str | None = Field(default=None, description="IP-адрес источника")
    source_ips: list[str | None] = Field(default_factory=list, description="IP-адреса источника")
    source_users: list[str | None] = Field(
        default_factory=list,
        description="Учётные записи источника — именно это поле используется для group_by `source_user` "
                    "(поля `source_user` в Incident нет)",
        examples=[["admin"]],
    )
    source_hosts: list[str] = Field(default_factory=list, description="Хосты источника")
    target_users: list[str] = Field(default_factory=list, description="Целевые учётные записи")
    destination_ip: str | None = Field(default=None, description="IP-адрес назначения")
    destination_ips: list[str] = Field(default_factory=list, description="IP-адреса назначения")
    destination_host: str | None = Field(default=None, description="Хост назначения")
    destination_hosts: list[str] = Field(default_factory=list, description="Хосты назначения")
    observer_host: str | None = Field(default=None, description="Хост-наблюдатель")
    target_ports: list[Any] = Field(default_factory=list, description="Порты назначения")
    request_uris: list[str] = Field(default_factory=list, description="Запрошенные URI")
    detection_rule_ids: list[str] = Field(default_factory=list, description="ID сработавших правил")
    detection_categories: list[str] = Field(default_factory=list, description="Категории детектирования")
    severity: str = Field(default="low", description="Уровень критичности")
    risk_score: float = Field(default=0.0, description="Оценка риска")
    start_time: str | None = Field(default=None, description="Начало инцидента")
    end_time: str | None = Field(default=None, description="Окончание инцидента")


class IncidentArtifactSchema(BaseModel):
    """Технический признак, извлечённый из поля RAW-события (устаревший формат, `items[].artifacts`)."""
    type: str = Field(..., description="Тип артефакта (command, ip, user и т.д.)")
    value: Any = Field(None, description="Значение")
    field: str | None = Field(None, description="Поле RAW-события, из которого взят артефакт")


class IncidentNormalizedArtifactSchema(BaseModel):
    """Артефакт из нормализованных полей инцидента; относится ко всему инциденту, а не к одному RAW-событию."""
    type: str = Field(..., description="Тип артефакта (ip, host, user, process, file, payload, hash и т.д.)")
    field: str | None = Field(None, description="Нормализованное поле инцидента (destination_ips, process_paths, "
                                                "sha256_hashes, payloads и т.д.)")
    value: Any = Field(None, description="Значение")


class IncidentArtifactEventRefSchema(BaseModel):
    index: str = Field(..., description="Индекс Elasticsearch")
    id: str = Field(..., description="Идентификатор документа")


class IncidentArtifactItemSchema(BaseModel):
    """Артефакты одного RAW-события инцидента."""
    event_id: str | None = None
    timestamp: str | None = None
    hostname: str | None = None
    source_id: str | None = None
    source_name: str | None = None
    action: str | None = None
    rule_id: str | None = None
    rule_description: str | None = None
    rule_level: int | None = None
    mitre_ids: list[str] = Field(default_factory=list)
    artifacts: list[IncidentArtifactSchema] = Field(
        default_factory=list,
        description="Устарело, оставлено для совместимости: используйте incident_artifacts"
    )
    artifact_count: int = Field(0, description="Устарело, оставлено для совместимости")
    full_log: str | None = Field(None, description="Исходный текст журнала без обрезки; у части источников отсутствует")
    event_ref: IncidentArtifactEventRefSchema | None = None
    raw_url: str | None = Field(None, description="Путь к RAW-событию во внешнем API")


class IncidentArtifactsResponseSchema(BaseModel):
    """Ответ /hunting/incidents/{id}/artifacts: артефакты инцидента и RAW-события (пагинация только по событиям)."""
    incident_id: str
    organization_id: str | None = None
    incident_artifacts: list[IncidentNormalizedArtifactSchema] = Field(
        default_factory=list, description="Нормализованные артефакты всего инцидента (не зависят от page/size)"
    )
    incident_artifact_count: int = Field(0, description="Общее количество нормализованных артефактов")
    items: list[IncidentArtifactItemSchema] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    size: int = 50
    returned: int = 0
    missing: list[Any] = Field(default_factory=list)
    missing_count: int = 0
