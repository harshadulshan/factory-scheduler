"""
Checks of a schedule, step by step, written apart from the planner: every step once, on a machine of its own work
centre, for exactly its time; the steps of an order one after the other, not before the order's release; a machine
never doing two things at once, nor working while it is down; steps already running left where they are. Also the
numbers a plan is judged by, computed again from scratch.
"""

from __future__ import annotations

import numpy as np

from .model import merge_downtime



