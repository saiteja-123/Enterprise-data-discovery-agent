# Antigravity Project Context
- **Project:** Enterprise Data Discovery Agent (Databricks Unity Catalog POC)
- **MCP Toolset:** `databricks-discovery` (configured in `.mcp.json`)
- **Primary Catalog:** Default to `main` or `enterprise_prod` unless the user specifies another catalog.
- **Orchestration Behavior:** When answering multi-domain discovery queries, spawn parallel discovery searches for each business entity before merging results into a unified ER explanation and SQL query.
