import pytest

from dongbo import config


@pytest.fixture(scope="session")
def built():
    """DB·벡터 산출물이 없으면 1회 빌드."""
    if not (config.SQLITE_PATH.exists() and config.HERB_MATRIX_PATH.exists()):
        from dongbo.pipeline import build
        from dongbo.vector import build_and_save
        build()
        build_and_save()
    return True
