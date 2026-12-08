"""The memory of this computer: which of the three forms it has, and how it gets there.

- minimal: the notes are a Git folder on this computer, served to every assistant by `serve.py`;
- server: they live on a server, reached through the `vault-library` connector;
- company: a server, several spaces and a role for each computer.

Everything the installer imports from here uses only the standard library: it runs before
the engine's environment exists.
"""
