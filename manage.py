#!/usr/bin/env python
"""Точка входа управления Django."""

import os
import sys


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    from django.apps import apps
    from django.core.management import execute_from_command_line
    from django.db import connections

    try:
        execute_from_command_line(sys.argv)
    finally:
        # Django returns borrowed connections, but the process still owns the
        # pool threads. Join them before Python 3.14 starts finalization.
        if apps.ready:
            for db in connections.all(initialized_only=True):
                # Both db.pool and close_pool() allocate a pool on first access.
                if db.alias in getattr(db, "_connection_pools", {}):
                    db.close_pool()


if __name__ == "__main__":
    main()
