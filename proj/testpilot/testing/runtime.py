"""Expose one run's resolved configuration to pytest and project scripts."""

from contextlib import contextmanager
from importlib.machinery import ModuleSpec
import os
from pathlib import Path
import sys
from types import ModuleType

from testpilot.core.config import Config, PATH_OPTIONS
from testpilot.core.workspace import Workspace


@contextmanager
def run_environment(config: Config, workspace: Workspace, project: str, report: Path, limit: int):
    original_env = os.environ.copy()
    original_path = sys.path[:]
    original_modules = {name: module for name, module in sys.modules.items()
                        if name == "projects" or name.startswith("projects.")}
    existing_modules = set(sys.modules)
    for name in original_modules:
        del sys.modules[name]
    package = ModuleType("projects")
    package.__path__ = [str(workspace.projects)]
    package.__package__ = "projects"
    package.__spec__ = ModuleSpec("projects", loader=None, is_package=True)
    package.__spec__.submodule_search_locations = package.__path__
    sys.modules["projects"] = package
    project_path = workspace.projects / project
    sys.path.insert(0, str(project_path))
    try:
        os.environ.update(config.environment)
        os.environ.update({key: str(getattr(workspace, name)) for name, key in PATH_OPTIONS.items()})
        os.environ.update(TP_PROJECT=project, TP_PROJECT_DIR=str(project_path), TP_REPORT=str(report),
                          TP_LIMIT=str(limit), TP_URL=config.url, TP_CHANNEL=config.channel,
                          TP_AUTH="1" if config.auth else "0")
        if config.configuration_id:
            os.environ["TP_CONFIGURATION_ID"] = config.configuration_id
        else:
            os.environ.pop("TP_CONFIGURATION_ID", None)
        yield
    finally:
        os.environ.clear()
        os.environ.update(original_env)
        for name, module in reversed(list(sys.modules.items())):
            if name == "projects" or name.startswith("projects."):
                del sys.modules[name]
            elif name not in existing_modules:
                file = getattr(module, "__file__", None)
                locations = getattr(module, "__path__", ()) or ()
                if ((file and Path(file).resolve().is_relative_to(workspace.projects))
                        or any(Path(path).resolve().is_relative_to(workspace.projects) for path in locations)):
                    del sys.modules[name]
        sys.path[:] = original_path
        sys.modules.update(original_modules)
