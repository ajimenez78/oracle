"""Access to DynamoDB, shared by every store."""

import boto3
from botocore.config import Config

# Two short attempts, so DynamoDB leaves time for Notion within the 29-second API Gateway limit.
DYNAMODB_CONFIG = Config(
    connect_timeout=1,
    read_timeout=2,
    retries={"total_max_attempts": 2, "mode": "standard"},
)


def open_table(table_name: str):
    """A DynamoDB table, ready to read and write items. It does not call AWS yet."""
    return boto3.resource("dynamodb", config=DYNAMODB_CONFIG).Table(table_name)
