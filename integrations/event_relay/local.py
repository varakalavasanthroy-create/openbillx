"""Local factory. There is no network sender configuration in this entry point."""

import os

from .service import create_app


def application():
    return create_app(
        os.environ["OBX_RELAY_DB"],
        os.environ["OBX_RELAY_TENANT"],
        os.environ["OBX_RELAY_OPERATOR"],
        {},
    )
