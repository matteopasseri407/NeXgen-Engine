"""The engine-owned slice of the retired local-model lane.

What is left is the part other machines depend on: the Drive MCP server
(``nexgen-local drive-mcp``), its staged-upload gate, and the supervisor's
task folders (``nexgen-local sup``). The lane's own model loop, tool
registry, tiers and evaluation suites were removed with the lane.
"""

__all__ = ["config", "drive_mcp", "proposals"]
