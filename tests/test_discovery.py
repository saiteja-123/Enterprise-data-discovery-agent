from unittest.mock import MagicMock, patch
import pytest
from src.dbx_client import ReadOnlyDatabricksClient
from src.discovery_tools import suggest_joins


def test_blocks_write_queries(monkeypatch):
 monkeypatch.setenv("DATABRICKS_HOST", "example.azuredatabricks.net")
 monkeypatch.setenv("DATABRICKS_HTTP_PATH", "/sql/1.0/warehouses/test")
 monkeypatch.setenv("DATABRICKS_TOKEN", "dapi_test")

 client = ReadOnlyDatabricksClient()
 with pytest.raises(ValueError, match="Blocked"):
     client.execute_read_query("DROP TABLE sales.orders")


@patch("src.discovery_tools.get_client")
def test_suggest_joins_infers_matching_keys(mock_get_client):
 mock_db = MagicMock()
 mock_get_client.return_value = mock_db

 mock_db.execute_read_query.side_effect = [
     [],
     [{"column_name": "customer_id", "data_type": "STRING", "is_nullable": "NO", "column_comment": ""}],
     [
         {"column_name": "order_id", "data_type": "STRING", "is_nullable": "NO", "column_comment": ""},
         {"column_name": "customer_id", "data_type": "STRING", "is_nullable": "NO", "column_comment": ""},
     ],
 ]

 result = suggest_joins("sales_prod", ["crm.customers", "orders.purchase_history"])
 assert len(result["inferred_key_matches"]) == 1
 assert result["inferred_key_matches"][0]["join_column"] == "customer_id"
