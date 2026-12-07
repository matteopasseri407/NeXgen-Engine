"""The engine-owned slice of the retired local-model lane.

What is left is the part other machines depend on: the Drive MCP server
(``nexgen-local drive-mcp``) and its staged-upload gate. The lane's own model loop, tool
registry, tiers and evaluation suites were removed with the lane.
"""

__all__ = ["config", "drive_mcp", "proposals"]
