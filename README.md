# Incident and Ticket Enrichment Copilot

## Overview

An AI-powered copilot that integrates Agentic AI, Model Context Protocol (MCP), and Retrieval-Augmented Generation (RAG) to analyze alarms and enrich incident tickets with relevant operational knowledge.

## Project Structure

| Directory | Responsibility |
|---|---|
| apps/backend | Copilot backend and agent orchestration |
| apps/frontend | User interface |
| apps/alarm-api | Mock alarm and ticketing systems |
| mcp-servers | MCP server and tool implementations |
| rag | Document ingestion and knowledge retrieval |
| connectors | External system integrations |
| config | Application configuration |
| tests | Unit, integration and end-to-end testing |
| docs | Architecture and technical documentation |
| scripts | Utility and automation scripts |
| test-data | Synthetic test data |

## Design Decisions

- The alarm simulator and mock ticketing system reside in `apps/alarm-api/` because they represent external systems.
- Directories containing hyphens are organizational directories. Importable Python packages such as `alarm_api` and `alarm_mcp` reside inside them. Their parent paths will be configured for Python imports.
- Synthetic data will be used to protect confidential production information.

## Project Status

Initial repository setup in progress.

## License

MIT License.

## Demo Video

[Watch the Incident and Ticket Enrichment Copilot Demo](https://drive.google.com/file/d/12xxdgzZP4EHPfS6lus45ymPP-2rrTrWX/view?usp=sharing)