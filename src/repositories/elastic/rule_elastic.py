from src.repositories.elastic.base import ElasticRepository
from src.rules.schemas import RuleApiResponseSchema, RuleESSchema


class ElasticRulesRepository(ElasticRepository):
    INDEX = "soc-detection-rules"

    async def search_rules(
            self,
            text: str | None = None,
            pattern: str | None = None,
            description: str | None = None,
            enabled_only: bool = False,  # Добавляем флаг для фильтрации активных правил
            limit: int = 10,
            offset: int = 0,
            sort_by: str = "created_at",
            sort_order: str = "desc",
    ) -> RuleApiResponseSchema:

        must = []
        filter_conditions = []

        # 1. Полнотекстовый поиск: text — по обоим полям, pattern/description — каждый по своему полю
        if text:
            must.append({
                "multi_match": {
                    "query": text,
                    "fields": ["pattern", "description"],
                    "type": "best_fields",
                    "fuzziness": "AUTO"
                }
            })
        for field_name, value in (("pattern", pattern), ("description", description)):
            if value:
                must.append({
                    "match": {
                        field_name: {"query": value, "fuzziness": "AUTO"}
                    }
                })

        # 2. Фильтрация по статусу enabled=True (для тестирования)
        if enabled_only:
            filter_conditions.append({
                "term": {
                    "enabled": True  # В ES запрашивает только включенные правила
                }
            })

        # 3. Сборка итогового ES DSL Query
        query_body = {"match_all": {}}

        if must or filter_conditions:
            bool_query = {}
            if must:
                bool_query["must"] = must
            if filter_conditions:
                bool_query["filter"] = filter_conditions

            query_body = {"bool": bool_query}

        # 4. Сортировка: у правила обнаружения нет поля name — «имя» это rule_id (keyword).
        # description в индексе — text без keyword, сортировать по нему нельзя.
        # Второй ключ — rule_id, чтобы порядок при равных датах был стабильным между страницами.
        if sort_by == "name":
            sort = [{"rule_id": {"order": sort_order}}]
        else:
            sort = [
                {"created_at": {"order": sort_order, "unmapped_type": "date", "missing": "_last"}},
                {"rule_id": {"order": "asc"}},
            ]

        query = {
            "from": offset,
            "size": limit,
            "query": query_body,
            "sort": sort,
        }

        items, total = await self.search(query)
        result = RuleApiResponseSchema(
            total=total,
            has_next=total > (limit + offset),
            items=items
        )
        return result

    async def create_rule(self, data: RuleESSchema) -> RuleESSchema:
        res = await super().create(doc_id=data.rule_id, body=data.model_dump())
        return RuleESSchema.model_validate(res)

    async def get_one_rule(self, doc_id: str) -> RuleESSchema:
        res = await super().get_by_id(doc_id=doc_id)
        return RuleESSchema.model_validate(res)

    async def update_rule(self, doc_id: str, data: RuleESSchema) -> RuleESSchema:
        res = await super().update(doc_id=doc_id, body=data.model_dump())
        return RuleESSchema.model_validate(res)
