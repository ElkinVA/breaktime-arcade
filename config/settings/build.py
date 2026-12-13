"""Build-time settings: production shape without owner-supplied DR secrets.

Used only by ``collectstatic`` during image build. Runtime services keep
``config.settings.prod`` and its fail-closed backup contract.
"""

from __future__ import annotations

import os

os.environ.setdefault("BA_SETTINGS_PROFILE", "build")

from .prod import *  # noqa: E402,F403
