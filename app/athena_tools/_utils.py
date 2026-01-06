from functools import lru_cache

from lib.aws.athena.athena_helper import AthenaHelper


@lru_cache(maxsize=1)
def get_athena_helper() -> AthenaHelper:
    return AthenaHelper()
