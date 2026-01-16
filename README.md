# BA Assistant Dataverse App (Phase 1)

Python desktop app for Business Analysts to turn table descriptions (Excel or text) into real Microsoft Dataverse tables.

## Features (Phase 1)
- Input: paste text or choose an Excel file describing tables/fields
- Config: solution id, environment URL, tenant id, client id, secret (sensitive fields hidden)
- Agent: generates a table + field structure overview for approval
- Approval: creates tables/columns in Dataverse and shows success/error details

## Tech
- UI: PySide6
- Agents: LangChain + OpenAI (model `gpt-5.2`)
- Dataverse: Web API via OAuth2 client credentials

## Setup
1. Create and activate a virtualenv
2. Install deps:
   ```powershell
   pip install -r requirements.txt
   ```
3. Create `.env` (see `.env.example`) and set `OPENAI_API_KEY`.
4. Run:
   ```powershell
   python -m app
   ```

## Notes
- The app requests approval before creating anything.
- Secrets are kept in-memory during runtime; store secrets via environment variables where possible.

## How Dataverse Creation Works (Phase 1)

This project creates Dataverse tables and columns by calling the **Dataverse Web API** after you click **Approve & Create in Dataverse**.

Important: the **LLM does not “directly” write to Dataverse**. Instead, it acts as an *agent* that is allowed to call a **single tool** implemented in this app.

- The tool performs the real HTTP requests to Dataverse.
- The agent must call the tool to do any creation.
- Dataverse secrets are handled by the app and are **not** provided to the LLM.

### 1) Authentication (Client Credentials)
The app uses **OAuth2 client credentials** (app registration / service principal) via `msal`:

- Authority: `https://login.microsoftonline.com/common`
- Scope: `<ENVIRONMENT_URL>/.default`

Where `ENVIRONMENT_URL` is your Dataverse org URL, for example:

- `https://yourorg.crm.dynamics.com`

The token retrieval happens in `DataverseClient._get_token()`.

### 2) Creating a Table
Dataverse “tables” are created by POSTing metadata to:

- `POST {ENVIRONMENT_URL}/api/data/v9.2/EntityDefinitions`

The request body is an `EntityMetadata` payload (simplified for Phase 1), including:

- `SchemaName` (PascalCase)
- `LogicalName` (lowercase with underscores)
- `DisplayName` and `DisplayCollectionName`
- basic flags like ownership and notes

The code is in `app/services/dataverse_client.py` in `_create_table_with_columns()`.

The agent/tool wiring is in `app/services/dataverse_tool_agent.py`:

- The agent is instructed to call a tool named `create_dataverse`.
- That tool is a Python function closure that holds a configured `DataverseClient`.
- The LLM only passes the approved Proposal JSON into the tool.

#### Where the tool is added (code pointers)
The tool is defined and attached to the LLM in `create_in_dataverse_via_agent()`:

- A `StructuredTool` named **`create_dataverse`** is created from a Python function.
- `ChatOpenAI(...).bind_tools([tool])` enables tool-calling.
- A small loop executes the tool call(s) and feeds the tool output back to the model.

Key files:

- `app/services/dataverse_tool_agent.py` (tool definition + tool-calling loop)
- `app/services/dataverse_client.py` (real Dataverse HTTP requests)
- `app/ui/window.py` (UI calls the agent on approve)

### 3) Creating Columns (Fields)
After creating the table, each field is created by POSTing attribute metadata to:

- `POST {ENVIRONMENT_URL}/api/data/v9.2/EntityDefinitions(LogicalName='<table>')/Attributes`

The field payload depends on the field type, for example:

- `StringAttributeMetadata`
- `IntegerAttributeMetadata`
- `DecimalAttributeMetadata`
- `BooleanAttributeMetadata`
- `DateTimeAttributeMetadata`
- `PicklistAttributeMetadata`

This mapping is implemented in `build_attribute_payload()`.

### 4) Naming
The agent proposes Dataverse `logical_name` values directly (lowercase/underscore). This Phase 1 app does not auto-apply a publisher prefix.

### 5) Lookups / Relationships (Current Limitation)
Dataverse relationships can be more complex than “create one column” (they often require relationship metadata and careful naming rules).

Phase 1 behavior:

- The agent can propose `lookup` fields.
- If the lookup target table is missing/unclear, the app adds a **question** to the overview.
- During creation, lookup fields are **skipped** and logged as “manual action required” (so you can forward the exact requirement to IT).

### 6) Permissions and Common Errors
To successfully create tables/columns with **client id + secret**, you typically need:

- **Tenant ID (Directory ID)**: required to build the MSAL authority URL.
- **App registration** with a client secret.
- In Dataverse: an **Application User** created for the app registration, with a security role that can create/modify tables and columns.

Without the Dataverse application user + role assignment, authentication may succeed but API calls will fail with permission errors.

If creation fails, the app will show:

- HTTP status code
- Dataverse error body

These details are intended to be copy/pasted to an IT admin to troubleshoot permissions, naming rules, or environment policies.
