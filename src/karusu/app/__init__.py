"""Application layer: composes domain, storage, dispatch, providers and inspection.

The interface talks to this package and never to storage or providers directly.
"""

from karusu.app.controller import EXPECTED_ERRORS, ExecutionView, WorkspaceController
from karusu.app.location import LAYOUTS, PANES, Preferences, WorkspaceError
from karusu.app.providers import ProviderReport
from karusu.app.status import Action, Condition, MissionSituation
from karusu.app.timeline import Entry
from karusu.dispatch import exact_text
from karusu.environment import EnvironmentReport, Fact
from karusu.providers.simulated import Scenario
from karusu.repository import (
    Change,
    NotARepositoryError,
    RepositoryError,
    RepositorySnapshot,
    read_text_file,
)

__all__ = [
    "EXPECTED_ERRORS",
    "LAYOUTS",
    "PANES",
    "Action",
    "Change",
    "Condition",
    "Entry",
    "EnvironmentReport",
    "ExecutionView",
    "Fact",
    "MissionSituation",
    "NotARepositoryError",
    "Preferences",
    "ProviderReport",
    "RepositoryError",
    "RepositorySnapshot",
    "Scenario",
    "WorkspaceController",
    "WorkspaceError",
    "exact_text",
    "read_text_file",
]
