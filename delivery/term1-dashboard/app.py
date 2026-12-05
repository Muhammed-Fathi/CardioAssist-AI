"""Entry point for the Term 1 bilingual dashboard.

    streamlit run delivery/term1-dashboard/app.py

Streamlit re-executes *this file* on every interaction, but it caches imported
modules. So the app body lives in :func:`term1_dashboard.app.main`, which this
file calls explicitly on every run. Putting the body at module scope inside the
package would make the dashboard render once and then go blank on the first
interaction, which is exactly the failure mode this layout avoids.
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from term1_dashboard.app import main  # noqa: E402  (import after sys.path setup)

main()
