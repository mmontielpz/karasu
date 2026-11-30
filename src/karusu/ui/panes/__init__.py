"""The four workspace capabilities."""

from karusu.ui.panes.base import Pane
from karusu.ui.panes.environment import EnvironmentPane
from karusu.ui.panes.execution import ExecutionPane
from karusu.ui.panes.planning import PlanningPane
from karusu.ui.panes.repository import WorkspacePane

__all__ = ["EnvironmentPane", "ExecutionPane", "Pane", "PlanningPane", "WorkspacePane"]
