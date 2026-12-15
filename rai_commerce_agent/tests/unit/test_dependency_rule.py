"""Dependency rule from SDD section 3.

- channels and platform_api (the SDD's api/) may call agents and commerce;
- agents may call commerce and fulfilment only through tool functions (``agents/tools``);
- nothing imports from platform_api, except www (the page entry points, same level as platform_api);
- the lower layers (tenancy, shop, fulfilment, billing) never import channels, agents or platform_api.
"""

from __future__ import annotations

import ast
from pathlib import Path

PACKAGE = "rai_commerce_agent"
ROOT = Path(__file__).resolve().parents[2]  # .../rai_commerce_agent (the package)

# layer -> layers it must not import
FORBIDDEN = {
    "commerce_agent_tenancy": {"channels", "agents", "platform_api", "commerce_agent_shop", "commerce_agent_fulfilment", "billing"},
    "commerce_agent_shop": {"channels", "agents", "platform_api"},
    "commerce_agent_fulfilment": {"channels", "agents", "platform_api"},
    "billing": {"channels", "agents", "platform_api"},
    "agents": {"channels", "platform_api"},
    "channels": {"platform_api"},
}
# Everyone except platform_api itself and www (the web page entry points) must not import platform_api.
NOBODY_IMPORTS = "platform_api"
WEB_ENTRY_LAYERS = {"platform_api", "www", ""}  # "" = top-level modules such as integration_data.py
# agents reach these layers only from agents/tools/.
AGENT_TOOLS_ONLY = {"commerce_agent_shop", "commerce_agent_fulfilment"}


def _imported_layers(source: str) -> set[str]:
    layers = set()
    for node in ast.walk(ast.parse(source)):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module]
        for name in names:
            parts = name.split(".")
            if parts[0] == PACKAGE and len(parts) > 1:
                layers.add(parts[1])
    return layers


def violations(layer: str, relative_parts: tuple[str, ...], source: str) -> list[str]:
    """Problems for one file in ``layer`` (``relative_parts`` is the path inside that layer)."""
    found = []
    imported = _imported_layers(source)
    for target in sorted(imported & FORBIDDEN.get(layer, set())):
        found.append(f"{layer} must not import {target}")
    if layer not in WEB_ENTRY_LAYERS and NOBODY_IMPORTS in imported:
        found.append(f"{layer} must not import {NOBODY_IMPORTS}")
    if layer == "agents" and relative_parts[:1] != ("tools",):
        for target in sorted(imported & AGENT_TOOLS_ONLY):
            found.append(f"agents may import {target} only from agents/tools")
    return sorted(set(found))


def test_package_has_no_dependency_violations():
    problems = []
    for path in ROOT.rglob("*.py"):
        relative = path.relative_to(ROOT)
        if relative.parts[0] == "tests":
            continue
        layer = relative.parts[0] if len(relative.parts) > 1 else ""
        for message in violations(layer, relative.parts[1:-1], path.read_text(encoding="utf8")):
            problems.append(f"{relative}: {message}")
    assert not problems, "\n".join(problems)


# The checker itself must catch what it claims to catch.


def test_checker_flags_agents_importing_commerce_outside_tools():
    assert violations("agents", (), "from rai_commerce_agent.commerce_agent_shop import orders")


def test_checker_allows_agents_tools_importing_commerce():
    assert not violations("agents", ("tools",), "from rai_commerce_agent.commerce_agent_shop import orders")


def test_checker_flags_anything_importing_api():
    assert violations("channels", (), "import rai_commerce_agent.platform_api.v1")
    assert violations("commerce_agent_shop", (), "from rai_commerce_agent.platform_api import x")


def test_checker_flags_commerce_importing_agents():
    assert violations("commerce_agent_shop", (), "from rai_commerce_agent.agents import runtime")


def test_checker_allows_channels_importing_agents_and_commerce():
    assert not violations(
        "channels",
        (),
        "from rai_commerce_agent.agents import runtime\nfrom rai_commerce_agent.commerce_agent_shop import orders",
    )
