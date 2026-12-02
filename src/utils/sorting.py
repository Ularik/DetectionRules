from enum import Enum

from pydantic import BaseModel, Field


class SortByEnum(str, Enum):
    created_at = "created_at"
    name = "name"


class SortOrderEnum(str, Enum):
    asc = "asc"
    desc = "desc"


class RulesSort(BaseModel):
    """Сортировка списков правил (обнаружения, корреляции, подавления)"""
    sort_by: SortByEnum = Field(SortByEnum.created_at, description="Поле сортировки: дата создания или имя")
    sort_order: SortOrderEnum = Field(SortOrderEnum.desc, description="Порядок: asc — по возрастанию, desc — по убыванию")
