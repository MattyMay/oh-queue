import ast
import importlib
import inspect
import pkgutil
from pathlib import Path
from types import ModuleType
from typing import get_args

from fastapi import APIRouter
from fastapi.routing import APIRoute
from pydantic import BaseModel

import app.api.routes
import app.models
import app.schemas
import app.services
from app.core.log_lines import FIELD_NAMES
from app.db.base import Base
from app.main import app as fastapi_app

BACKEND = Path(__file__).resolve().parent.parent
TEST_FILE_PATTERNS = ("test_*.py", "*_test.py")
SKIPPED_DIRS = frozenset({".venv", "tests", "__pycache__", "node_modules"})


def test_every_model_is_registered() -> None:
    problems = [
        f"{model.__name__} (in {relative(module)}) is not registered, so "
        f"Alembic and the migrations check cannot see it. In "
        f'app/models/__init__.py, import it and add "{model.__name__}" to '
        f"__all__:\n"
        f"    from {module.__name__} import {model.__name__}"
        for module in submodules(app.models)
        for model in models_in(module)
        if not registered(model)
    ]

    assert not problems, "\n".join(problems)


def test_every_route_module_is_mounted() -> None:
    served = {operation["operationId"] for operation in operations()}
    problems = [
        f"The routes in {relative(module)} ({', '.join(missing)}) are not "
        f"served. Mount the router in app/api/router.py:\n"
        f"    from {module.__name__.rsplit('.', 1)[0]} import {short(module)}\n"
        f"    api_router.include_router({short(module)}.{name})"
        for module in submodules(app.api.routes)
        for name, router in routers_in(module)
        if (
            missing := [
                route for route in route_names(router) if route not in served
            ]
        )
    ]

    assert not problems, "\n".join(problems)


def test_routes_and_services_take_settings_as_a_dependency() -> None:
    problems = [
        f"{relative(module)}:{line} reads the module-level settings. A route "
        f"takes AppSettings from app/api/deps.py as a parameter instead, and "
        f"a service takes Settings in its constructor, so a test can "
        f"override it:\n"
        f"    async def my_route(config: AppSettings) -> ...:"
        for module in [
            *submodules(app.api.routes),
            *submodules(app.services),
        ]
        for line in settings_imports(module)
    ]

    assert not problems, "\n".join(problems)


def test_schemas_are_built_with_a_type_checked_constructor() -> None:
    problems = [
        f"{schema.__name__} (in {relative(module)}) sets from_attributes, "
        f"so model_validate can build it from any object, and the type "
        f"checker cannot check the fields. Remove from_attributes, and add an "
        f"`of` classmethod that calls the constructor:\n"
        f"    @classmethod\n"
        f"    def of(cls, item: Item) -> Self:\n"
        f"        return cls(id=item.id, ...)"
        for module in submodules(app.schemas)
        for schema in schemas_in(module)
        if schema.model_config.get("from_attributes")
    ]

    assert not problems, "\n".join(problems)


def test_response_schemas_are_strict() -> None:
    problems = [
        f"{schema.__name__} (in {schema.__module__}) is in a response, but it "
        f"is not strict, so the type checker accepts any value that Pydantic "
        f"can convert. Make it a subclass of ResponseSchema from "
        f"app/schemas/response.py:\n"
        f"    class {schema.__name__}(ResponseSchema):\n"
        f"A RootModel cannot, so give it the config itself:\n"
        f"    model_config = ConfigDict(strict=True)"
        for schema in sorted(response_schemas(), key=lambda s: s.__name__)
        if not schema.model_config.get("strict")
    ]

    assert not problems, "\n".join(problems)


def test_every_path_parameter_is_a_field_of_the_log_line() -> None:
    names = {
        parameter["name"]
        for path in fastapi_app.openapi()["paths"].values()
        for operation in path.values()
        for parameter in operation.get("parameters", [])
        if parameter["in"] == "path"
    }
    problems = [
        f"The path parameter {name} is not a field of the log line, so a "
        f"request to its route fails to write its line. Add it to Fields in "
        f"app/core/log_lines.py, with its type:\n"
        f"    {name}: int"
        for name in sorted(names - FIELD_NAMES)
    ]

    assert not problems, "\n".join(problems)


def test_every_test_file_is_under_tests() -> None:
    strays = sorted(
        path.relative_to(BACKEND)
        for pattern in TEST_FILE_PATTERNS
        for path in BACKEND.rglob(pattern)
        if SKIPPED_DIRS.isdisjoint(path.relative_to(BACKEND).parts)
    )
    problems = [
        f"{path} is not under tests/, so pytest never runs it. "
        f"Move it to tests/."
        for path in strays
    ]

    assert not problems, "\n".join(problems)


def submodules(package: ModuleType) -> list[ModuleType]:
    """Import and return every module inside a package, at any depth."""
    return [
        importlib.import_module(info.name)
        for info in pkgutil.walk_packages(
            package.__path__, f"{package.__name__}."
        )
    ]


def models_in(module: ModuleType) -> list[type[Base]]:
    """Return the SQLAlchemy models a module defines, except abstract ones."""
    return [
        member
        for _, member in inspect.getmembers(module, inspect.isclass)
        if issubclass(member, Base)
        and member is not Base
        and member.__module__ == module.__name__
        and not member.__dict__.get("__abstract__", False)
    ]


def registered(model: type[Base]) -> bool:
    """Tell if `app/models/__init__.py` registers a model.

    It must import the model and list it in `__all__`.
    """
    return (
        getattr(app.models, model.__name__, None) is model
        and model.__name__ in app.models.__all__
    )


def schemas_in(module: ModuleType) -> list[type[BaseModel]]:
    """Return the Pydantic models a module defines."""
    return [
        member
        for _, member in inspect.getmembers(module, inspect.isclass)
        if issubclass(member, BaseModel)
        and member.__module__ == module.__name__
    ]


def response_schemas() -> set[type[BaseModel]]:
    """Return each schema that a route answers with, and each one inside it."""
    found: set[type[BaseModel]] = set()
    pending: list[object] = [
        route.response_model
        for module in submodules(app.api.routes)
        for _, router in routers_in(module)
        for route in router.routes
        if isinstance(route, APIRoute)
    ]
    while pending:
        annotation = pending.pop()
        pending.extend(get_args(annotation))
        if (
            isinstance(annotation, type)
            and issubclass(annotation, BaseModel)
            and annotation not in found
        ):
            found.add(annotation)
            pending.extend(
                field.annotation for field in annotation.model_fields.values()
            )
    return found


def routers_in(module: ModuleType) -> list[tuple[str, APIRouter]]:
    """Return the routers a module holds, with the names it holds them under."""
    return [
        (name, member)
        for name, member in inspect.getmembers(module)
        if isinstance(member, APIRouter)
    ]


def route_names(router: APIRouter) -> list[str]:
    """Return the names of the routes a router adds to the schema."""
    return [
        route.name
        for route in router.routes
        if isinstance(route, APIRoute) and route.include_in_schema
    ]


def settings_imports(module: ModuleType) -> list[int]:
    """Return the lines that import `app.core.config` or its `settings`."""
    tree = ast.parse(Path(inspect.getfile(module)).read_text())
    return [
        node.lineno
        for node in ast.walk(tree)
        if (
            isinstance(node, ast.ImportFrom)
            and (
                (
                    node.module == "app.core.config"
                    and any(a.name == "settings" for a in node.names)
                )
                or (
                    node.module == "app.core"
                    and any(a.name == "config" for a in node.names)
                )
            )
        )
        or (
            isinstance(node, ast.Import)
            and any(a.name == "app.core.config" for a in node.names)
        )
    ]


def operations() -> list[dict[str, str]]:
    """List every operation in the schema the app serves."""
    return [
        operation
        for path in fastapi_app.openapi()["paths"].values()
        for operation in path.values()
    ]


def short(module: ModuleType) -> str:
    """Return the last part of a module's dotted name."""
    return module.__name__.rsplit(".", 1)[-1]


def relative(module: ModuleType) -> Path:
    """Return the file of a module, relative to the backend directory."""
    return Path(inspect.getfile(module)).relative_to(BACKEND)
