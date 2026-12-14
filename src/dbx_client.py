import os
import re
from typing import Any
from databricks import sql
from dotenv import load_dotenv

load_dotenv()

FORBIDDEN_KEYWORDS = re.compile(
 r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|MERGE|CREATE|GRANT|REVOKE|COPY)\b",
 re.IGNORECASE,
)


class ReadOnlyDatabricksClient:
 def __init__(self) -> None:
     self.server_hostname = os.environ["DATABRICKS_HOST"].replace("https://", "")
     self.http_path = os.environ["DATABRICKS_HTTP_PATH"]
     self.access_token = os.environ["DATABRICKS_TOKEN"]

 def execute_read_query(
     self, query: str, params: dict[str, Any] | None = None
 ) -> list[dict[str, Any]]:
     cleaned = query.strip()
     if FORBIDDEN_KEYWORDS.search(cleaned):
         raise ValueError(
             "Blocked: Only read-only SELECT, SHOW, or DESCRIBE queries are permitted."
         )

     with sql.connect(
         server_hostname=self.server_hostname,
         http_path=self.http_path,
         access_token=self.access_token,
     ) as connection:
         with connection.cursor() as cursor:
             cursor.execute(cleaned, parameters=params)
             if not cursor.description:
                 return []
             columns = [col[0] for col in cursor.description]
             return [dict(zip(columns, row)) for row in cursor.fetchall()]
