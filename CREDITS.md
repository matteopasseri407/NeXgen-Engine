# Credits

NeXgen Engine builds on the work of others. This file identifies third-party
software and source material used or called by the engine. Each component keeps
its own license. Components described as optional are separate programs and are
not bundled into NeXgen Engine unless explicitly stated.

## Python runtime and build dependencies

| Component | Upstream | License | Use |
|---|---|---|---|
| PyYAML | https://github.com/yaml/pyyaml | MIT | Parse manifests and configuration |
| MCP Python SDK (`mcp`) | https://github.com/modelcontextprotocol/python-sdk | MIT, Copyright (c) 2024 Anthropic, PBC | MCP client sessions and stdio transport in the engine and its Vault MCP service |
| Starlette | https://github.com/Kludex/starlette | BSD-3-Clause | HTTP framework used by the Vault MCP service |
| Uvicorn | https://github.com/Kludex/uvicorn | BSD-3-Clause | ASGI server for the Vault MCP service |
| filelock | https://github.com/tox-dev/filelock | MIT | Cross-platform host lock |
| tomlkit | https://github.com/python-poetry/tomlkit | MIT | Preserve and edit Codex TOML configuration |
| AnyIO | https://github.com/agronholm/anyio | MIT | Async I/O used by the MCP client |
| Pydantic | https://github.com/pydantic/pydantic | MIT | Data validation used by the MCP client |
| setuptools | https://github.com/pypa/setuptools | MIT | Build the Python distribution |
| wheel | https://github.com/pypa/wheel | MIT | Build-system dependency of the Vault MCP service |
| pytest | https://github.com/pytest-dev/pytest | MIT | Development test runner |
| pytest-xdist | https://github.com/pytest-dev/pytest-xdist | MIT | Optional parallel test runner; NeXgen does not require parallel test execution |
| Ruff | https://github.com/astral-sh/ruff | MIT OR Apache-2.0 | Development linting and formatting |
| TypeScript | https://github.com/microsoft/TypeScript | Apache-2.0 | Build-time dependency of the Orca plugin |

## Optional host programs

These programs are installed separately. NeXgen invokes them when the relevant
feature is used; they are not source-code dependencies of the engine.

| Program | Upstream | License | Called for |
|---|---|---|---|
| Git | https://git-scm.com/ | GPL-2.0-or-later | Repository operations, publishing and Vault MCP container operations |
| Python | https://www.python.org/psf/license/ | PSF License | Run the engine and its scripts; also the base runtime in the Vault MCP Docker image |
| Node.js and npm/npx | https://github.com/nodejs/node and https://github.com/npm/cli | Node.js: MIT; npm CLI: Artistic License 2.0 | Run the Orca plugin and fetch the optional `skills` CLI |
| uv | https://github.com/astral-sh/uv | MIT OR Apache-2.0, Copyright (c) Astral Software Inc. | Optional Python environment creation and dependency installation; pip remains the fallback |
| Docker Engine and Compose | https://github.com/moby/moby and https://github.com/docker/compose | Apache-2.0 | Build or run optional self-hosted services |
| age and age-keygen | https://github.com/FiloSottile/age | BSD-3-Clause | Encrypt and decrypt the local secrets store |
| gitleaks | https://github.com/gitleaks/gitleaks | MIT, Copyright (c) 2019 Zachary Rice | Maintainer commit and repository leak scanning |
| `skills` CLI | https://github.com/vercel-labs/skills | MIT, Copyright (c) 2026 Vercel, Inc. | Optional fetch backend for pinned GitHub skills; NeXgen reimplements its published skill-hash algorithm and test vectors in `nexgen_core/skill_hash.py` |
| Rulesync 46.0.0 | https://github.com/dyoshikawa/rulesync | MIT | OpenCode V1 MCP format reference in `nexgen_core/mcp_render/format_registry.py`; format metadata only, no code copied |
| llama.cpp (`llama-server`) | https://github.com/ggml-org/llama.cpp | MIT | Optional user-selected local model server |
| Strata | https://github.com/Niko1221/Strata | MIT, Copyright (c) 2026 Niko1221 and the Strata contributors | Optional user-selected local model server and profile manager |
| Unsloth Studio | https://github.com/unslothai/unsloth | AGPL-3.0 for the Studio UI; Apache-2.0 for the core Unsloth package | Optional user-selected local model application; installed and run separately |

Docker images include their own software and license notices. The optional
n8n image is not built from or embedded in NeXgen Engine; the repository only
contains deployment configuration for it. n8n is distributed under the
[Sustainable Use License](https://github.com/n8n-io/n8n/blob/master/LICENSE.md),
which permits internal business use and non-commercial use subject to its
terms. Anyone selling a setup that includes n8n must ensure that the offered
service and use comply with those limits or obtain the appropriate commercial
license from n8n. The Python base image used for the Vault MCP service also
contains Debian base-image components with their own licenses.

## Skills shipped in the engine repository

These first-party skills are authored for NeXgen Engine by Matteo Passeri and
are covered by this repository's license. They are instructions, not vendored
copies of public third-party skills.

| Skill | Author | Upstream | License |
|---|---|---|---|
| `nexgen-browser-and-web` | Matteo Passeri | — | This repository's LICENSE |
| `nexgen-discipline` | Matteo Passeri | — | This repository's LICENSE |
| `nexgen-doctor` | Matteo Passeri | — | This repository's LICENSE |
| `nexgen-firecrawl` | Matteo Passeri | — | This repository's LICENSE |
| `nexgen-layer-sync` | Matteo Passeri | — | This repository's LICENSE |
| `nexgen-machine-manager` | Matteo Passeri | — | This repository's LICENSE |
| `nexgen-n8n` | Matteo Passeri | — | This repository's LICENSE |
| `nexgen-orchestrate` | Matteo Passeri | — | This repository's LICENSE |
| `nexgen-secrets` | Matteo Passeri | — | This repository's LICENSE |
| `nexgen-update` | Matteo Passeri | — | This repository's LICENSE |
| `nexgen-working-style` | Matteo Passeri | — | This repository's LICENSE |
| `vault-close` | Matteo Passeri | — | This repository's LICENSE |
| `vault-groom` | Matteo Passeri | — | This repository's LICENSE |
| `vault-map` | Matteo Passeri | — | This repository's LICENSE |
| `vault-save` | Matteo Passeri | — | This repository's LICENSE |
| `vault-write-rules` | Matteo Passeri | — | This repository's LICENSE |

`nexgen-n8n` and `nexgen-firecrawl` are companion skills for optional third-party
services. They remain in the engine tree; their presence does not include n8n
or Firecrawl code in NeXgen Engine. OCR has been retired and `nexgen-ocr` is no
longer shipped.

## Other adapted material and required notices

- `03-INFRA/scripts/nexgen_local/gate_filter.py` is adapted from the MCP filter
  used by Strata's NeXgen bridge. Strata is MIT licensed; its copyright notice
  and the MIT permission notice are reproduced below. The source file also
  carries a pointer to this notice.
- `03-INFRA/scripts/nexgen_core/skill_hash.py` implements the published
  `vercel-labs/skills` hash algorithm and uses its published test vectors. Its
  source file preserves the upstream copyright attribution.
- `CODE_OF_CONDUCT.md` adapts Contributor Covenant version 2.1. The source file
  retains its attribution and links. Contributor Covenant text is licensed
  under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

### Strata MIT license notice

Copyright (c) 2026 Niko1221 and the Strata contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Optional maintainer CI

These tools serve this repository's maintenance and are not dependencies of
NeXgen Engine's runtime.

| Tool | Upstream | License | Purpose |
|---|---|---|---|
| Dependabot | GitHub (built in) | — | Grouped weekly dependency updates configured in `.github/dependabot.yml` |
| osv-scanner | https://github.com/google/osv-scanner | Apache-2.0 | Report-only dependency vulnerability scan in maintainer CI |

If you extend NeXgen Engine with a third-party component, update this file with
its upstream, license, and how the engine uses it.
