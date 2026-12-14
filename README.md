# Enterprise Data Discovery Agent (Databricks + Antigravity POC)

An MCP-enabled AI agent that discovers tables, inspects Unity Catalog schemas, infers join keys across multi-table data lakes, and generates read-only SQL queries inside **Google Antigravity**.

## Setup
1. Create a virtual environment and install dependencies:
`python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`
2. Copy `.env.example` to `.env` and add your Databricks SQL Warehouse details:
`cp .env.example .env`
3. Open this folder in **Antigravity** and enable `databricks-discovery` under **Customizations -> MCP Servers**.
