# Memory spaces

🇮🇹 [Italiano](it/spaces.md)

One Vault for everybody is the default and stays so. A company that needs some notes read by a few computers only
declares **spaces**: one shared by everyone, the others restricted. Each space is its own note server, with its own
repository, port and tokens. Access is given to a **computer**: every bot on it has the same access.

## The registry

`spaces.yaml` sits beside the MCP manifest, in `03-INFRA/agent-universal-layer/mcp/` of your Vault. The engine ships
[an example](../03-INFRA/agent-universal-layer/mcp/spaces.yaml.example). Without the file nothing changes.

Take a company of ten people: ten computers and a server.

| Space | Who gets it |
|---|---|
| `common`, company knowledge | all computers (`nodes: all`) |
| `administration`, invoices and payroll | `office-1` and `server` write, `office-2` reads |
| `client-nda`, one client under NDA | the computers with the role `project-lead` |

A computer is named as it answers to `hostname`, written in lowercase. A **role** (optional) carries spaces to read or
write, MCP servers and skills. `nodes:` accepts one role for compatibility or a list, for example
`design-1: [project-lead, auditor]`. Spaces, MCP servers and skills from assigned roles are combined; where roles give
different access to the same space, `write` wins over `read`. A role without `mcp` or `skills` does not narrow that category.
A space that lists a computer wins over its roles, and roles win over `nodes: all`.

## What each computer gets

For each space it has, a connector (`vault-library` for `common`, `vault-administration`, ...) in every assistant. A
space it does not have does not appear at all. Each one reads two keys: `VAULT_<SPACE>_URL` and
`VAULT_<SPACE>_TOKEN` (`common` keeps `VAULT_LIBRARY_URL` and `VAULT_LIBRARY_TOKEN`).

`nexgen doctor` checks both ways: a missing token is a fault, a token of a space this computer does not have is a
warning. `nexgen plan --json` lists this computer's spaces. Only names are ever printed.

## Semantic search

The optional [Hybrid RAG add-on](https://github.com/matteopasseri407/NeXgen-addon-hybrid-rag-search) runs one
indexer for each space. Each indexer reads only that space's archive and has a separate Compose project and
index volume. A space's MCP server queries its matching index over the private `nexgen-vault-spaces` Docker
network. A computer without that space's connector and token cannot query its index. Each space also gets its own
search secret, minted once by the deploy into that space's private files: the compose file only names the variable,
the MCP server sends it on every search, and the add-on refuses a search without it.

Set `NEXGEN_SEMANTIC_RAG_SOURCE` in `03-INFRA/deploy/.env` on the server to the add-on checkout, then run
`nexgen deploy vault-mcp`. Company setup uses that deploy for each space it creates. Without the add-on source,
company spaces keep semantic search disabled and doctor reports the missing index; the single private Vault setup is unchanged.

Each archive may configure extra exclusions in `03-INFRA/semantic-search.json`:

```json
{
  "exclude_prefixes": ["03-INFRA/scripts/local-models/bench/cases/"]
}
```

`.git`, `.obsidian`, and `99-SECRETS` are always excluded. The add-on reloads this file during each index refresh.
`nexgen doctor` calls the authenticated `semantic_status` tool for each mounted Vault connector and reports if its
index is missing or stale. A space without the add-on is a warning, not a fault: the space works with the lexical
search alone. Search logs record UTC time, the tool, the result count, and a computer field that says `unverified`,
because one secret per space cannot prove which machine asked; they omit the query and the result contents.

## From a phone, through a bot

```sh
nexgen space list --json
nexgen space show administration --json
nexgen space add personnel --title "Personnel" --node office-1 --dry-run --json
nexgen space grant client-nda design-2 --dry-run --json
nexgen space grant administration office-3 --read-only --dry-run --json
nexgen space revoke administration office-3 --dry-run --json
nexgen role assign design-2 project-lead --dry-run --json
nexgen role assign design-2 auditor --dry-run --json
nexgen role unassign design-2 auditor --dry-run --json
nexgen role unassign design-2 --dry-run --json
```

Without `--dry-run` the command changes one line of the registry (comments stay), aligns the computer it runs on and
answers with `applied` and `next_steps`. `nexgen space remove <name>` takes a space out of the registry; its
repository is left on the server. `role assign` adds a role without removing the others; `role unassign COMPUTER ROLE`
removes one, while omitting the role name removes all of them. Roles themselves are written in the file by a person.

## What wants a keyboard

A bot never creates, receives or shows a token. After a grant a person:

1. publishes the Vault with `nexgen vault push`, so the server has the new registry (a server already running
   spaces accepts this on `common` while only `03-INFRA/` changes: [one door for writing](vault-company-access.md)).
   A computer recorded as the server does not publish from its copy: make the change on a computer that does;
2. on the server, runs `nexgen deploy vault-mcp --space administration` for a new space, then creates the
   computer's token (from `03-INFRA/deploy/vault-mcp/src`:
   `python3 -m vault_mcp_server.admin add --space administration --id office-3`);
3. at the keyboard of that computer runs `nexgen secret set VAULT_ADMINISTRATION_URL --this-host`
   and `nexgen secret set VAULT_ADMINISTRATION_TOKEN --this-host`; the computer aligns at its next sync.

Moving a server that already runs one instance: keep for `common` the port it answers on today (8081 for the
stack this engine ships).

`--this-host` matters: a key stored without it can be read by every computer of the Vault.

**Taking access away** needs the server too. `revoke` removes the connector at the computer's next sync, but the
token opens the space until it is revoked on the server. Then run `nexgen secret remove VAULT_ADMINISTRATION_TOKEN`.

## Limits

A role narrows what is set up, not what a person at that computer can do by hand: the wall is the token of each
space. Read-only is enforced by the server, through the token it gives that computer.

Keeping some **folders** of one Vault to some computers, inside a single server, is a different tool, called
**rooms**:
[Vault access in a company](vault-company-access.md).
