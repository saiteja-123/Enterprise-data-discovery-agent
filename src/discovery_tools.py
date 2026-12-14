from typing import Any
from src.dbx_client import ReadOnlyDatabricksClient

_client: ReadOnlyDatabricksClient | None = None


def get_client() -> ReadOnlyDatabricksClient:
 global _client
 if _client is None:
     _client = ReadOnlyDatabricksClient()
 return _client


def _validate_identifier(value: str) -> str:
 if not all(part.isidentifier() for part in value.split(".")):
     raise ValueError(f"Invalid SQL identifier: {value}")
 return value


def search_tables(catalog: str, keyword: str, limit: int = 25) -> list[dict[str, Any]]:
 safe_catalog = _validate_identifier(catalog)
 kw = f"%{keyword.lower()}%"
 query = f"""
 SELECT DISTINCT
     t.table_catalog,
     t.table_schema,
     t.table_name,
     t.table_type,
     COALESCE(t.comment, '') AS table_comment
 FROM {safe_catalog}.information_schema.tables t
 LEFT JOIN {safe_catalog}.information_schema.columns c
     ON t.table_catalog = c.table_catalog
     AND t.table_schema = c.table_schema
     AND t.table_name = c.table_name
 WHERE t.table_schema != 'information_schema'
   AND (
       LOWER(t.table_name) LIKE :kw
       OR LOWER(COALESCE(t.comment, '')) LIKE :kw
       OR LOWER(c.column_name) LIKE :kw
       OR LOWER(COALESCE(c.comment, '')) LIKE :kw
   )
 LIMIT :limit
 """
 return get_client().execute_read_query(query, {"kw": kw, "limit": limit})


def get_table_schema(catalog: str, schema: str, table: str) -> list[dict[str, Any]]:
 safe_catalog = _validate_identifier(catalog)
 query = f"""
 SELECT
     column_name,
     data_type,
     is_nullable,
     COALESCE(comment, '') AS column_comment
 FROM {safe_catalog}.information_schema.columns
 WHERE table_catalog = :catalog
   AND table_schema = :schema
   AND table_name = :table
 ORDER BY ordinal_position
 """
 return get_client().execute_read_query(
     query, {"catalog": catalog, "schema": schema, "table": table}
 )


def suggest_joins(catalog: str, tables: list[str]) -> dict[str, Any]:
 safe_catalog = _validate_identifier(catalog)
 parsed = [t.split(".") for t in tables if "." in t]
 if len(parsed) < 2:
     return {"error": "Provide at least two tables formatted as schema.table."}

 fk_query = f"""
 SELECT
     kcu1.table_schema AS source_schema,
     kcu1.table_name AS source_table,
     kcu1.column_name AS source_column,
     kcu2.table_schema AS target_schema,
     kcu2.table_name AS target_table,
     kcu2.column_name AS target_column
 FROM {safe_catalog}.information_schema.referential_constraints rc
 JOIN {safe_catalog}.information_schema.key_column_usage kcu1
     ON rc.constraint_name = kcu1.constraint_name
 JOIN {safe_catalog}.information_schema.key_column_usage kcu2
     ON rc.unique_constraint_name = kcu2.constraint_name
 """
 declared_fks = get_client().execute_read_query(fk_query)

 table_columns: dict[str, set[str]] = {}
 for schema_name, table_name in parsed:
     cols = get_table_schema(safe_catalog, schema_name, table_name)
     table_columns[f"{schema_name}.{table_name}"] = {
         c["column_name"]
         for c in cols
         if c["column_name"].lower().endswith(("_id", "_key", "_code", "id"))
     }

 heuristic_joins = []
 table_keys = list(table_columns.keys())
 for i in range(len(table_keys)):
     for j in range(i + 1, len(table_keys)):
         t1, t2 = table_keys[i], table_keys[j]
         shared = table_columns[t1].intersection(table_columns[t2])
         for col in shared:
             heuristic_joins.append({
                 "left_table": f"{safe_catalog}.{t1}",
                 "right_table": f"{safe_catalog}.{t2}",
                 "join_column": col,
                 "suggested_sql": f"{safe_catalog}.{t1}.{col} = {safe_catalog}.{t2}.{col}",
             })

 return {
     "declared_foreign_keys": declared_fks,
     "inferred_key_matches": heuristic_joins,
 }


def preview_sample_rows(full_table_name: str, limit: int = 5) -> list[dict[str, Any]]:
 safe_table = _validate_identifier(full_table_name)
 safe_limit = min(max(1, limit), 10)
 return get_client().execute_read_query(f"SELECT * FROM {safe_table} LIMIT {safe_limit}")
