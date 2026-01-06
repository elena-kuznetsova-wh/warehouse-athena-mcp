import logging.config
import traceback
from datetime import datetime
from logging import LogRecord
from types import TracebackType
from typing import Any

from mcp_athena_analytics.lib import jsonutils
from mcp_athena_analytics.lib.enums import MigrationName
from mcp_athena_analytics.lib.jsonutils import json_serial


def json_dumps(obj: Any) -> str:
    return jsonutils.dumps(obj, default=json_serial)


class CHANNELS:
    TASKS = 'TASKS'
    SLACK = 'SLACK'

    # analytics apis
    API_SERVICE_ROUTER = 'API_SERVICE_ROUTER'
    V0_API_ROUTER = 'V0_API_ROUTER'
    V1_API_ROUTER = 'V1_API_ROUTER'
    V2_PARTNER_API_ROUTER = 'V2_PARTNER_API_ROUTER'
    PROMO_API_ROUTER = 'PROMO_API_ROUTER'

    # analytics api v3
    API_MIDDLEWARE = 'API_MIDDLEWARE'
    API_V3_SERVICE_ROUTER = 'API_V3_SERVICE_ROUTER'

    # external project apis
    BM_ANALYTICS_API = 'BM_ANALYTICS_API'
    BM_PROMO_API = 'BM_PROMO_API'
    HYPER_API = 'HYPER_API'
    BOOONKER_API = 'BOOONKER_API'


class LogContext:
    channel: str = ''
    job: str = ''
    request_id: str = ''
    project_uid: str = ''
    project_name: str = ''
    server_name: str = ''
    campaign_uid: str | int = ''
    migration: MigrationName | str = ''

    @classmethod
    def set(cls, clear_others=False, **kw):
        if clear_others:
            cls.clear()
        for key, value in kw.items():
            if key == 'job':
                value = str(value)
            if hasattr(cls, key):
                setattr(cls, key, value)

    @classmethod
    def get(cls, name):
        return getattr(cls, name, None)

    @classmethod
    def clear(cls):
        cls.channel = ''
        cls.job = ''
        cls.request_id = ''
        cls.project_uid = ''
        cls.project_name = ''
        cls.server_name = ''
        cls.campaign_uid = ''
        cls.migration = ''


class BaseFormat(logging.Formatter):
    MAX_LOG_SIZE: int = 0

    @staticmethod
    def find(*args, **kwargs):
        return -1

    def formatException(self, exc_info):
        s = super().formatException(exc_info)
        rows = s.split('\n')
        rows[-1] = '  ' + rows[-1]
        return '\n'.join(rows)

    def format(self, record: LogRecord) -> str:
        extra = record.__dict__
        log_extra_data = str(extra.get('extra_data', ''))
        if record.exc_info:
            log_extra_data = self._format_tb(record.exc_info, log_extra_data)

        data = {
            'log_message': record.getMessage(),
            'log_data': str(extra.get('data', '')),
            'log_extra_data': log_extra_data,
            'log_level': record.levelname,
            'number': extra.get('number', 0),
            'log_channel': extra.get('channel') or LogContext.channel or '',
            'job': LogContext.job or '',
            'request_id': LogContext.request_id or '',
            'project_uid': LogContext.project_uid or '',
            'project_name': LogContext.project_name or '',
            'server_name': LogContext.server_name or '',
            'campaign_uid': LogContext.campaign_uid or '',
            'migration': LogContext.migration or '',
            'name': record.name,
            'pathname': record.pathname,
            'lineno': record.lineno,
            'log_ts': record.created,
            'log_date': datetime.strftime(datetime.fromtimestamp(record.created), self.datefmt),
        }
        return self._format(data)

    @classmethod
    def _format(cls, data: dict[str, Any]) -> str:
        raise NotImplementedError

    @classmethod
    def _format_tb(
        cls,
        exc_info: tuple[type[BaseException], BaseException, TracebackType | None],
        log_extra_data: str,
    ) -> str:
        try:
            _, _, tb = exc_info
            tb_formatted = traceback.format_tb(tb)
            tb_formatted = '\n'.join(tb_formatted)
        except Exception:
            tb_formatted = ''

        if log_extra_data and tb_formatted:
            return f'{log_extra_data}\n{tb_formatted}'
        return log_extra_data or tb_formatted

    @classmethod
    def _truncate_log(cls, data: dict[str, Any]) -> dict[str, Any]:
        if len(json_dumps(data)) < cls.MAX_LOG_SIZE:
            return data

        max_field_size = int(cls.MAX_LOG_SIZE / 3) - 1000

        for key in ('log_data', 'log_message', 'log_extra_data'):
            if not isinstance(data[key], str):
                data[key] = json_dumps(data[key])

            if len(data[key]) > max_field_size:
                data[key] = data[key][:max_field_size]

        return data


class JsonFormatter(BaseFormat):
    @classmethod
    def _format(cls, data: dict[str, Any]) -> str:
        data = cls._truncate_log(data)
        data = json_dumps(data)
        return f'{data}\n'


class TextFormatter(BaseFormat):
    @classmethod
    def _get_context_msg(cls):
        context_msg = ''
        for k in dir(LogContext):
            if k.startswith('__'):
                continue

            value = LogContext.get(k)

            if k in ('get', 'set', 'clear'):
                continue

            if not value:
                continue

            context_msg += '\n{}={}'.format(k, value)

        return context_msg

    @classmethod
    def _format(cls, data: dict[str, Any]) -> str:
        get_context_msg = cls._get_context_msg()
        template = """{}: {} - {}\n{}\n{}\ncontext:{}\n{}{}
        """
        data = cls._truncate_log(data)
        return template.format(
            data['log_date'],
            data['log_level'],
            data['log_channel'],
            data['log_message'],
            data['log_data'],
            get_context_msg,
            data['log_extra_data'],
            '\nnumber:%s' % str(data['number']) if data.get('number') else '',
        )


class JsonStreamHandler(logging.StreamHandler):
    def __init__(self, stream=None):
        super().__init__(stream)
        formatter = JsonFormatter(datefmt='%Y-%m-%dT%H:%M:%SZ', style='{')
        self.setFormatter(formatter)


class TextStreamHandler(logging.StreamHandler):
    def __init__(self, stream=None):
        super().__init__(stream)
        formatter = TextFormatter(datefmt='%Y-%m-%dT%H:%M:%SZ', style='{')
        self.setFormatter(formatter)


class WarehouseLogger(logging.Logger):
    def __init__(self, name, level=logging.WARNING):
        super().__init__(name, level)
        self.set_context()

    def set_context(self, clear_others=False, **kwargs):
        LogContext.set(clear_others, **kwargs)

    def info(
        self,
        msg: str,
        *args,
        data: Any = None,
        extra_data: Any = None,
        number: float = None,
        **kwargs,
    ) -> None:
        self._log_with_additional_fields(
            logging.INFO, msg, args, data=data, extra_data=extra_data, number=number, **kwargs
        )

    def warning(
        self,
        msg: str,
        *args,
        data: Any = None,
        extra_data: Any = None,
        number: float = None,
        sentry_skip: bool = False,
        **kwargs,
    ) -> None:
        self._log_with_additional_fields(
            logging.WARNING,
            msg,
            args,
            data=data,
            extra_data=extra_data,
            number=number,
            sentry_skip=sentry_skip,
            **kwargs,
        )

    def error(
        self,
        msg: str,
        *args,
        data: Any = None,
        extra_data: Any = None,
        number: float = None,
        sentry_skip: bool = False,
        **kwargs,
    ) -> None:
        self._log_with_additional_fields(
            logging.ERROR,
            msg,
            args,
            data=data,
            extra_data=extra_data,
            number=number,
            sentry_skip=sentry_skip,
            **kwargs,
        )

    def debug(
        self,
        msg: str,
        *args,
        data: Any = None,
        extra_data: Any = None,
        number: float = None,
        **kwargs,
    ) -> None:
        self._log_with_additional_fields(
            logging.DEBUG, msg, args, data=data, extra_data=extra_data, number=number, **kwargs
        )

    def _log_with_additional_fields(
        self,
        level,
        msg,
        args,
        *,
        data: Any = None,
        extra_data: Any = None,
        number: float | None = None,
        sentry_skip: bool = False,
        exc_info: Any = None,
        stack_info: Any = False,
        **kwargs,
    ):
        extra = {
            'data': data,
            'extra_data': extra_data,
            'number': number,
            'sentry_skip': sentry_skip,
        }
        extra.update(kwargs)
        super()._log(
            level,
            msg,
            args,
            exc_info=exc_info,
            extra=extra,
            stack_info=stack_info,
        )


def getLogger(name: str) -> WarehouseLogger:
    logging.setLoggerClass(WarehouseLogger)
    return logging.getLogger(name)
