from mcp.server.fastmcp import FastMCP
from src.discovery_tools import (
 get_table_schema,
 preview_sample_rows,
 search_tables,
 suggest_joins,
)

mcp = FastMCP("databricks-enterprise-discovery")


@mcp.tool()
def discover_tables(catalog: str, keyword: str) -> list[dict]:
 """Search Databricks Unity Catalog tables and columns matching a business keyword."""
 return search_tables(catalog=catalog, keyword=keyword)


@mcp.tool()
def inspect_schema(catalog: str, schema: str, table: str) -> list[dict]:
 """Get column names, types, and descriptions for a Databricks table."""
 return get_table_schema(catalog=catalog, schema=schema, table=table)


@mcp.tool()
def find_table_relationships(catalog: str, schema_tables: list[str]) -> dict:
 """Find declared foreign keys and inferred join columns across multiple tables."""
 return suggest_joins(catalog=catalog, tables=schema_tables)


@mcp.tool()
def sample_table(full_table_name: str) -> list[dict]:
 """Preview up to 5 sample rows from a catalog.schema.table to confirm formats."""
 return preview_sample_rows(full_table_name=full_table_name, limit=5)


if __name__ == "__main__":
 mcp.run()
