from typing import Any, Literal

from pydantic import BaseModel, Field


class NormalizationProfileSchema(BaseModel):
    """Профиль нормализации: соответствие полей СЗИ внутренним полям SIEM"""
    source_name: str
    source_type: str
    format: Literal["json", "syslog", "cef", "leef", "kv", "text"] = "json"
    enabled: bool = True
    description: str = ""
    field_mapping: dict[str, list[str]] = Field(default_factory=dict)


class NormalizationProfileTestSchema(BaseModel):
    """Проверка mapping на raw-событии без сохранения профиля"""
    profile: NormalizationProfileSchema
    raw_event: dict[str, Any]


class NormalizationFieldSchema(BaseModel):
    """Пользовательское поле нормализации (CustomNormalizationField движка):
    тело POST /normalization-fields и PUT /normalization-fields/{field_name}"""
    field: str = Field(min_length=1, description="Имя внутреннего поля SIEM")
    label: str = Field(min_length=1, description="Отображаемое название")
    category: str = Field("custom", description="Категория (id из `categories` каталога полей)")
    type: str = Field("string", description="Тип значения: string, ip, int, datetime, ...")
    required: bool = Field(False, description="Обязательное поле")
    description: str = Field("", description="Описание")
    example_source_fields: list[str] = Field(
        default_factory=list, description="Примеры полей источника, из которых берётся значение",
    )
