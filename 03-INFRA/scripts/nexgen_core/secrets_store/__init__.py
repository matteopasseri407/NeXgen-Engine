"""The credential store: the one place a person's keys are kept, encrypted, and handed to the tools that need them.

One owner for what `nexgen secret set / remove / list` do. The store is a file inside the Vault, encrypted with
`age` for every enrolled machine; each machine holds its own key (never in git), and `materialize` writes the
machine-local file the CLIs and the MCP servers read (`deposit_env`). A value is typed at the keyboard of the
machine and goes nowhere else: no function here returns one to a caller that prints.
"""
