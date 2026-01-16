from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests
import msal

from app.models import Proposal, TableSpec, FieldSpec


@dataclass
class DataverseAuth:
    environment_id: str  # expected to be org URL like https://org.crm.dynamics.com
    tenant_id: str  # Entra tenant (Directory) ID GUID
    client_id: str
    client_secret: str


class DataverseClient:
    def __init__(self, auth: DataverseAuth):
        self.auth = auth
        self.base_url = auth.environment_id.rstrip("/")

    def _get_token(self) -> str:
        tenant = (self.auth.tenant_id or "").strip()
        if not tenant:
            raise ValueError("Tenant ID is required for Dataverse authentication")

        authority = f"https://login.microsoftonline.com/{tenant}"
        app = msal.ConfidentialClientApplication(
            client_id=self.auth.client_id,
            authority=authority,
            client_credential=self.auth.client_secret,
        )

        scope = [f"{self.base_url}/.default"]
        result = app.acquire_token_for_client(scopes=scope)
        if "access_token" not in result:
            raise RuntimeError(f"Auth failed: {result.get('error')} - {result.get('error_description')}")
        return result["access_token"]

    def _headers(self) -> dict[str, str]:
        token = self._get_token()
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json; charset=utf-8",
            "OData-MaxVersion": "4.0",
            "OData-Version": "4.0",
        }

    def _api(self, path: str) -> str:
        return f"{self.base_url}/api/data/v9.2{path}"

    def create_from_proposal(self, proposal: Proposal) -> list[str]:
        logs: list[str] = []
        for table in proposal.tables:
            logs.extend(self._create_table_with_columns(table))
        return logs

    def _create_table_with_columns(self, table: TableSpec) -> list[str]:
        logs: list[str] = []

        # Create custom table (EntityDefinition)
        payload: dict[str, Any] = {
            "@odata.type": "Microsoft.Dynamics.CRM.EntityMetadata",
            "SchemaName": _schema_name(table.logical_name),
            "LogicalName": table.logical_name,
            "DisplayName": {"LocalizedLabels": [{"Label": table.display_name, "LanguageCode": 1033}]},
            "DisplayCollectionName": {
                "LocalizedLabels": [
                    {
                        "Label": table.plural_display_name or (table.display_name + "s"),
                        "LanguageCode": 1033,
                    }
                ]
            },
            "Description": {
                "LocalizedLabels": [
                    {"Label": table.description or "", "LanguageCode": 1033}
                ]
            },
            "OwnershipType": "UserOwned",
            "IsActivity": False,
            "HasNotes": True,
            "HasActivities": False,
        }

        r = requests.post(self._api("/EntityDefinitions"), headers=self._headers(), json=payload, timeout=60)
        if r.status_code not in (200, 201, 204):
            raise RuntimeError(f"Create table failed for {table.logical_name}: {r.status_code} {r.text}")
        logs.append(f"Created table: {table.display_name} ({table.logical_name})")

        # Create columns
        for field in table.fields:
            try:
                result = self._create_column(table.logical_name, field)
                if result:
                    logs.append(result)
            except NotImplementedError as e:
                logs.append(f"  - Skipped column (manual action required): {e}")

        return logs

    def _create_column(self, table_logical_name: str, field: FieldSpec) -> str:
        attribute_payload = build_attribute_payload(field)
        if attribute_payload is None:
            raise NotImplementedError(
                f"{table_logical_name}.{field.logical_name} ({field.display_name}) type={field.data_type}"
            )
        path = f"/EntityDefinitions(LogicalName='{table_logical_name}')/Attributes"

        r = requests.post(self._api(path), headers=self._headers(), json=attribute_payload, timeout=60)
        if r.status_code not in (200, 201, 204):
            raise RuntimeError(
                f"Create column failed for {table_logical_name}.{field.logical_name}: {r.status_code} {r.text}"
            )
        return f"  - Created column: {field.display_name} ({field.logical_name})"


def _schema_name(logical_name: str) -> str:
    # Dataverse SchemaName often uses PascalCase; keep simple conversion.
    parts = [p for p in logical_name.replace("-", "_").split("_") if p]
    return "".join(p[:1].upper() + p[1:] for p in parts)


def build_attribute_payload(field: FieldSpec) -> dict[str, Any] | None:
    display_name = {"LocalizedLabels": [{"Label": field.display_name, "LanguageCode": 1033}]}

    common: dict[str, Any] = {
        "SchemaName": _schema_name(field.logical_name),
        "LogicalName": field.logical_name,
        "DisplayName": display_name,
        "RequiredLevel": {
            "Value": "ApplicationRequired" if field.required else "None",
        },
    }

    dt = field.data_type.lower()
    if dt == "string":
        return {
            "@odata.type": "Microsoft.Dynamics.CRM.StringAttributeMetadata",
            **common,
            "MaxLength": int(field.max_length or 100),
            "FormatName": {"Value": "Text"},
        }
    if dt == "integer":
        return {
            "@odata.type": "Microsoft.Dynamics.CRM.IntegerAttributeMetadata",
            **common,
            "MinValue": -2147483648,
            "MaxValue": 2147483647,
        }
    if dt == "decimal":
        return {
            "@odata.type": "Microsoft.Dynamics.CRM.DecimalAttributeMetadata",
            **common,
            "MinValue": -1000000000,
            "MaxValue": 1000000000,
            "Precision": 2,
        }
    if dt == "boolean":
        return {
            "@odata.type": "Microsoft.Dynamics.CRM.BooleanAttributeMetadata",
            **common,
            "OptionSet": {
                "TrueOption": {"Label": {"LocalizedLabels": [{"Label": "Yes", "LanguageCode": 1033}]}, "Value": 1},
                "FalseOption": {"Label": {"LocalizedLabels": [{"Label": "No", "LanguageCode": 1033}]}, "Value": 0},
            },
        }
    if dt == "datetime":
        return {
            "@odata.type": "Microsoft.Dynamics.CRM.DateTimeAttributeMetadata",
            **common,
            "Format": "DateAndTime",
        }
    if dt == "choice":
        # Placeholder: without explicit options, create a simple option set with 2 options.
        return {
            "@odata.type": "Microsoft.Dynamics.CRM.PicklistAttributeMetadata",
            **common,
            "OptionSet": {
                "IsGlobal": False,
                "OptionSetType": "Picklist",
                "Options": [
                    {"Label": {"LocalizedLabels": [{"Label": "Option 1", "LanguageCode": 1033}]}, "Value": 1},
                    {"Label": {"LocalizedLabels": [{"Label": "Option 2", "LanguageCode": 1033}]}, "Value": 2},
                ],
            },
        }

    if dt == "lookup":
        # Relationship/lookup creation is more complex in Dataverse (often requires explicit
        # relationship metadata). For Phase 1, we log it for manual handling by IT.
        return None

    raise ValueError(f"Unsupported data_type: {field.data_type}")
