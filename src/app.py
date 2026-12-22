from __future__ import annotations
import json
import os
import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types

from src.dbx_client import ReadOnlyDatabricksClient
from src.discovery_tools import (
    get_table_schema,
    search_tables,
    suggest_joins,
)

load_dotenv()

st.set_page_config(page_title="Enterprise Data Discovery Agent", layout="wide")

# --- Agent Architect Custom Theme & Background ---
st.markdown("""
<style>
    .stApp {
        background-color: #0b0f19;
        background-image:
            radial-gradient(circle at 15% 20%, rgba(56, 189, 248, 0.14), transparent 35%),
            radial-gradient(circle at 85% 80%, rgba(139, 92, 246, 0.16), transparent 40%),
            linear-gradient(rgba(148, 163, 184, 0.05) 1px, transparent 1px),
            linear-gradient(90deg, rgba(148, 163, 184, 0.05) 1px, transparent 1px);
        background-size: 100% 100%, 100% 100%, 40px 40px, 40px 40px;
        background-attachment: fixed;
        color: #e2e8f0;
    }
    section[data-testid="stSidebar"] {
        background: rgba(15, 23, 42, 0.85);
        border-right: 1px solid rgba(56, 189, 248, 0.2);
        backdrop-filter: blur(10px);
    }
    .agent-badge {
        display: inline-block;
        padding: 4px 12px;
        border-radius: 999px;
        background: linear-gradient(90deg, rgba(56, 189, 248, 0.2), rgba(139, 92, 246, 0.2));
        border: 1px solid rgba(56, 189, 248, 0.45);
        color: #7dd3fc;
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.08em;
        margin-bottom: 8px;
    }
    .stTextInput input {
        background-color: rgba(15, 23, 42, 0.85) !important;
        border: 1px solid rgba(56, 189, 248, 0.35) !important;
        color: #f8fafc !important;
        border-radius: 8px;
    }
    .stButton > button[kind="primary"] {
        background: linear-gradient(90deg, #0284c7, #7c3aed);
        border: none;
        color: white;
        font-weight: 600;
        border-radius: 8px;
    }
</style>
""", unsafe_allow_html=True)

st.markdown('<div class="agent-badge">TEAM: AGENT ARCHITECT</div>', unsafe_allow_html=True)

st.title("Enterprise Data Discovery Agent")
st.caption("Ask a business question to discover Databricks tables, inspect SQL, view results, and explore charts.")

with st.sidebar:
    st.header("Configuration")
    catalog = st.text_input("Unity Catalog", value="samples")
    gemini_key = os.environ.get("GEMINI_API_KEY", "")
    if not gemini_key:
        gemini_key = st.text_input("Gemini API Key", type="password")
    max_rows = st.slider("Max rows to fetch", min_value=10, max_value=500, value=100, step=10)

SYSTEM_PROMPT = f"""
You are an Enterprise Data Discovery Agent for Databricks Unity Catalog (default catalog: '{catalog}').
When given a user question:
1. Call `search_tables` to locate relevant tables.
2. Call `get_table_schema` on the top matches.
3. Call `suggest_joins` if multiple tables are needed.
4. Return ONLY a valid JSON object (no markdown fences) with this exact structure:
{{
  "summary": "Brief explanation of which tables were found and how they join",
  "sql": "SELECT ... LIMIT {max_rows}",
  "chart": {{
    "type": "bar" | "line" | "scatter" | "pie" | "none",
    "x": "column_name_for_x_axis",
    "y": "numeric_column_name_for_y_axis",
    "title": "Short chart title"
  }}
}}
Strict rules:
- Use ONLY read-only SELECT statements.
- Never use INSERT, UPDATE, DELETE, DROP, ALTER, or MERGE.
- Always include a LIMIT {max_rows} clause if not aggregating into a small result set.
- Pick a numeric column for chart.y when possible; otherwise set chart.type to "none".
"""

query = st.text_input(
    "Ask a question about your data",
    placeholder="e.g., Show total order amount by customer market segment in samples.tpch",
)

if st.button("Run Discovery", type="primary") and query:
    if not gemini_key:
        st.error("Add GEMINI_API_KEY to your .env file or enter it in the sidebar.")
        st.stop()

    with st.spinner("Discovering tables, generating SQL, and querying Databricks..."):
        ai_client = genai.Client(api_key=gemini_key)
        tool_map = {
            "search_tables": search_tables,
            "get_table_schema": get_table_schema,
            "suggest_joins": suggest_joins,
        }
        contents = [types.Content(role="user", parts=[types.Part.from_text(text=query)])]
        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=[search_tables, get_table_schema, suggest_joins],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        response = None
        import time

        def _generate_with_retry(contents_arg, config_arg):
            models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash"]
            last_err = None
            for model_name in models_to_try:
                for attempt in range(3):
                    try:
                        return ai_client.models.generate_content(
                            model=model_name,
                            contents=contents_arg,
                            config=config_arg,
                        )
                    except Exception as exc:
                        last_err = exc
                        if "503" in str(exc) or "UNAVAILABLE" in str(exc) or "429" in str(exc):
                            time.sleep(2 * (attempt + 1))
                            continue
                        raise
            raise last_err

        for step in range(10):
            response = _generate_with_retry(contents, config)
            fcs = getattr(response, "function_calls", None) or []
            if not fcs:
                break
            contents.append(response.candidates[0].content)
            fr_parts = []
            for fc in fcs:
                fn = tool_map.get(fc.name)
                try:
                    result = fn(**dict(fc.args or {})) if fn else {"error": f"Unknown tool: {fc.name}"}
                except Exception as exc:
                    result = {"error": str(exc)}
                fr_parts.append(
                    types.Part.from_function_response(
                        name=fc.name,
                        response={"result": result},
                    )
                )
            contents.append(types.Content(role="user", parts=fr_parts))
        else:
            # Force a final JSON response without tools if max steps reached
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text="Stop calling tools and return your final JSON response now using the schema/tables already discovered.")]))
            response = _generate_with_retry(
                contents,
                types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
            )

        raw_text = (response.text or "").strip()
        if not raw_text:
            st.error("Gemini returned empty text. Full response details:")
            st.write(response)
            st.stop()

        if raw_text.startswith("```"):
            raw_text = raw_text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()

        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError:
            st.error("Could not parse the agent response as JSON. Raw output:")
            st.code(raw_text)
            st.stop()

        sql_code = payload.get("sql", "")
        summary = payload.get("summary", "")
        chart_cfg = payload.get("chart", {})

        st.subheader("Discovery Summary")
        st.write(summary)

        st.subheader("Generated SQL Code")
        st.code(sql_code, language="sql")

        try:
            dbx = ReadOnlyDatabricksClient()
            rows = dbx.execute_read_query(sql_code)
            df = pd.DataFrame(rows)
        except Exception as exc:
            st.error(f"Databricks execution error: {exc}")
            st.stop()

        if df.empty:
            st.info("Query ran successfully, but returned 0 rows.")
            st.stop()

        tab_results, tab_chart = st.tabs(["📊 Results Table", "📈 Graph"])

        with tab_results:
            st.dataframe(df, use_container_width=True)
            csv = df.to_csv(index=False).encode("utf-8")
            st.download_button("Download CSV", csv, "discovery_results.csv", "text/csv")

        with tab_chart:
            chart_type = chart_cfg.get("type", "none")
            x_col = chart_cfg.get("x")
            y_col = chart_cfg.get("y")
            chart_title = chart_cfg.get("title", "Query Results")

            numeric_cols = df.select_dtypes(include="number").columns.tolist()
            if (x_col not in df.columns or y_col not in df.columns) and numeric_cols:
                y_col = numeric_cols[0]
                non_numeric = [c for c in df.columns if c != y_col]
                x_col = non_numeric[0] if non_numeric else df.columns[0]
                chart_type = "bar"

            if chart_type != "none" and x_col in df.columns and y_col in df.columns:
                if chart_type == "line":
                    fig = px.line(df, x=x_col, y=y_col, title=chart_title)
                elif chart_type == "scatter":
                    fig = px.scatter(df, x=x_col, y=y_col, title=chart_title)
                elif chart_type == "pie":
                    fig = px.pie(df, names=x_col, values=y_col, title=chart_title)
                else:
                    fig = px.bar(df, x=x_col, y=y_col, title=chart_title)
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("No numeric columns available to plot a chart for this result set.")
