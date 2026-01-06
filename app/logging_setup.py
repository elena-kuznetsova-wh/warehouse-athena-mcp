import logging
from datetime import datetime
from pathlib import Path

from lib import loggerutils


def setup_mcp_logging(log_dir: Path) -> None:
    logger = loggerutils.getLogger('analytics')

    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f'mcp_server_{datetime.now():%Y%m%d_%H%M%S}.log'

    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(
        logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    )

    logger.addHandler(file_handler)
    logger.info('MCP server starting', data={'log_file': str(log_file)})
