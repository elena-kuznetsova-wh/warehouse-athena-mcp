import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from jinja2 import Environment, StrictUndefined, Template
from mcp_athena_analytics.lib import timeutils
from mcp_athena_analytics.lib.aws.athena.exceptions import TableS3LocationNotFound, TemplateFileNotFoundError
from mcp_athena_analytics.lib.enums import AthenaQueryNames
from mcp_athena_analytics.lib.queryutils import strip_sql_comments
from mcp_athena_analytics.settings import (
    AWS_ATHENA_BRAND_NAME,
    AWS_ATHENA_QUERY_TEMPLATES_DIR,
    AWS_ATHENA_QUERY_TEMPLATES_STRIP_COMMENTS,
    AWS_ATHENA_S3_DATA_SOURCE_LOCATION,
    AWS_ATHENA_S3_UNLOAD_LOCATION,
)


def load_query_template(query_template_path: str) -> str:
    query_file_path = os.path.join(AWS_ATHENA_QUERY_TEMPLATES_DIR, query_template_path)
    try:
        with open(query_file_path, 'r') as sql_file:
            query_template = sql_file.read()
            if AWS_ATHENA_QUERY_TEMPLATES_STRIP_COMMENTS:
                query_template = strip_sql_comments(query_template)
    except FileNotFoundError:
        raise TemplateFileNotFoundError(query_file_path)

    return query_template


def load_jinja_query_template(query_template_path: str) -> Template:
    query_file_path = os.path.join(AWS_ATHENA_QUERY_TEMPLATES_DIR, query_template_path)
    try:
        with open(query_file_path, 'r') as sql_file:
            query_template = sql_file.read()
            if AWS_ATHENA_QUERY_TEMPLATES_STRIP_COMMENTS:
                query_template = strip_sql_comments(query_template)
    except FileNotFoundError:
        raise TemplateFileNotFoundError(query_file_path)

    # SQL templates, not HTML - autoescape not applicable
    env = Environment(undefined=StrictUndefined)  # nosec B701
    return env.from_string(query_template)


@dataclass
class AwsAthenaQuery:
    name: AthenaQueryNames
    query_template: str | Template
    source_s3_location: str = AWS_ATHENA_S3_DATA_SOURCE_LOCATION
    aggregation_s3_location: str = AWS_ATHENA_S3_UNLOAD_LOCATION
    brand: str = AWS_ATHENA_BRAND_NAME
    version: str = 'latest'
    comment: str | None = None
    available_up_to_date: datetime | None = None

    def __post_init__(self):
        self.available_up_to_date = timeutils.to_utc(self.available_up_to_date)

    def gen_uuid(self, params: dict[str, Any]) -> str:
        query_conf = {
            'name': self.name,
            'brand': self.brand,
            'version': self.version,
        }
        query_conf.update(params)
        uid = ','.join([f'{k}={v}' for k, v in query_conf])
        return uid

    def render(self, params: dict[str, Any] | None = None) -> str:
        data = {
            'aggregation_s3_location': self.aggregation_s3_location,
            'source_s3_location': self.source_s3_location,
            'brand': self.brand,
        }
        if params:
            data.update(params)

        if isinstance(self.query_template, Template):
            return self.query_template.render(**data)
        else:
            return self.query_template.format(**data)

    def get_s3_location(self, params: dict[str, Any] | None) -> str:
        rendered_query = self.render(params)

        pattern = r"\b(?:TO|LOCATION)\s*'(?P<url>s3://[^']+)'"
        match = re.search(pattern, rendered_query, re.IGNORECASE | re.DOTALL)

        if not match:
            raise TableS3LocationNotFound(self.name)

        return match.group(1)
