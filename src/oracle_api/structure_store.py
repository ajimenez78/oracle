"""Where the confirmed PARA structure of each user is kept."""

from typing import Protocol

from .dynamodb import open_table


class StructureStore(Protocol):
    """Keeps the Notion page id of each confirmed category, never the page name.

    The owner is a user in a workspace, not a session: it must survive a new login.
    """

    def save(self, workspace_id: str, notion_user_id: str, page_ids: dict[str, str]) -> None: ...

    def get(self, workspace_id: str, notion_user_id: str) -> dict[str, str]: ...


class InMemoryStructureStore:
    """Keeps structures in a dict. For tests and local development only."""

    def __init__(self) -> None:
        self._structures: dict[tuple[str, str], dict[str, str]] = {}

    def save(self, workspace_id: str, notion_user_id: str, page_ids: dict[str, str]) -> None:
        self._structures[(workspace_id, notion_user_id)] = dict(page_ids)

    def get(self, workspace_id: str, notion_user_id: str) -> dict[str, str]:
        return dict(self._structures.get((workspace_id, notion_user_id), {}))


class DynamoDbStructureStore:
    """Keeps structures in a DynamoDB table, one item per user and workspace."""

    def __init__(self, table_name: str) -> None:
        self._table = open_table(table_name)

    def save(self, workspace_id: str, notion_user_id: str, page_ids: dict[str, str]) -> None:
        self._table.put_item(
            Item={
                "workspaceId": workspace_id,
                "notionUserId": notion_user_id,
                "pageIds": page_ids,
            }
        )

    def get(self, workspace_id: str, notion_user_id: str) -> dict[str, str]:
        response = self._table.get_item(
            Key={"workspaceId": workspace_id, "notionUserId": notion_user_id},
            ConsistentRead=True,
        )
        item = response.get("Item")
        return item["pageIds"] if item else {}
    