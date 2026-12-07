# MCP Tool Catalog

The Alarm Management MCP server exposes the alarm simulator and mock ticketing system through Streamable HTTP. Input and output schemas below are obtained from live tool discovery. Read-only example responses are captured from the synthetic simulator. No ticket is created by this generator.

## Start independently

With the Alarm API running and the repository virtual environment active, set `ALARM_API_BASE_URL` and `ALARM_API_TOKEN`, then run the following from the repository root:

```bash
PYTHONPATH="mcp-servers/alarm-management;apps/alarm-api" python -m alarm_mcp.server
```

The command above is for Windows Git Bash. On Linux/macOS use `:` instead of `;`. With Docker, use `docker compose up -d alarm-api alarm-mcp`. The local MCP endpoint is `http://localhost:9000/mcp`.

## Shared tool behaviour

- Authentication: the MCP-to-source connector uses the configured bearer token (`ALARM_API_TOKEN`). The local MCP endpoint itself has no independent caller authentication; restrict it to the trusted local demonstration environment. The source token is not part of a tool argument or LLM prompt.
- Validation: FastMCP typed contracts and the copilot's discovered JSON Schema validation are used; tool and transport errors are mapped to safe failure results. The client expects structured object responses. Invalid identifiers or unavailable sources may return tool errors.
- Timeouts: the copilot MCP client uses a 30-second read timeout. The source connector uses bounded HTTP timeouts (10 seconds, 3 seconds for connection establishment in the implemented design); confirm against `connectors/alarm_client.py` if changed.
- Retry: the source connector retries eligible read-only operations on transient connection/timeout and selected 5xx errors, with up to three attempts in the implemented design. Ticket writes are not automatically retried.
- Tracing: the client supplies a generated trace ID when supported and records tool status, duration and error. The connector forwards trace/client/metadata headers to source requests.
- Pagination: list tools return page metadata where applicable. Callers must follow pages for exhaustive results; the agent's bounded loop may limit completeness.
- Writes: `create_ticket` is excluded from the planner's available tools. A separate local human approval workflow submits the reviewed payload and idempotency key. This is not production-grade caller authorization.

## Registered tools (15)

### `create_ticket`

**Purpose:** Create a reviewed synthetic incident after explicit approval

**Registered description:** Create an incident ticket after explicit user confirmation.

**Source operation:** `POST /tickets`.

**Access:** Restricted; not available to the LLM planner. See shared authentication, validation, error and timeout behaviour above.

An unconfirmed request is blocked. Invalid payloads, unknown asset/alarm IDs, source failure and conflicting idempotency keys may prevent creation. Existing open-ticket checks are performed by the application before submission. A new preview must be reviewed after edits.

**Input schema (discovered):**

```json
{
  "$defs": {
    "TicketDraft": {
      "additionalProperties": false,
      "properties": {
        "short_description": {
          "maxLength": 200,
          "minLength": 3,
          "title": "Short Description",
          "type": "string"
        },
        "description": {
          "minLength": 1,
          "title": "Description",
          "type": "string"
        },
        "priority": {
          "enum": [
            "P1",
            "P2",
            "P3",
            "P4"
          ],
          "title": "Priority",
          "type": "string"
        },
        "asset_id": {
          "minLength": 1,
          "title": "Asset Id",
          "type": "string"
        },
        "site": {
          "minLength": 1,
          "title": "Site",
          "type": "string"
        },
        "alarm_ids": {
          "items": {
            "type": "string"
          },
          "minItems": 1,
          "title": "Alarm Ids",
          "type": "array"
        }
      },
      "required": [
        "short_description",
        "description",
        "priority",
        "asset_id",
        "site",
        "alarm_ids"
      ],
      "title": "TicketDraft",
      "type": "object"
    }
  },
  "properties": {
    "draft": {
      "$ref": "#/$defs/TicketDraft"
    },
    "confirmed": {
      "title": "Confirmed",
      "type": "boolean"
    },
    "idempotency_key": {
      "maxLength": 128,
      "minLength": 1,
      "title": "Idempotency Key",
      "type": "string"
    },
    "trace_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "draft",
    "confirmed",
    "idempotency_key"
  ],
  "title": "create_ticketArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "TicketStatus": {
      "enum": [
        "open",
        "in_progress",
        "resolved",
        "closed"
      ],
      "title": "TicketStatus",
      "type": "string"
    }
  },
  "additionalProperties": false,
  "properties": {
    "ticket_id": {
      "title": "Ticket Id",
      "type": "string"
    },
    "short_description": {
      "title": "Short Description",
      "type": "string"
    },
    "description": {
      "default": "",
      "title": "Description",
      "type": "string"
    },
    "priority": {
      "enum": [
        "P1",
        "P2",
        "P3",
        "P4"
      ],
      "title": "Priority",
      "type": "string"
    },
    "status": {
      "$ref": "#/$defs/TicketStatus"
    },
    "asset_id": {
      "title": "Asset Id",
      "type": "string"
    },
    "site": {
      "title": "Site",
      "type": "string"
    },
    "alarm_ids": {
      "items": {
        "type": "string"
      },
      "title": "Alarm Ids",
      "type": "array"
    },
    "opened_at": {
      "format": "date-time",
      "title": "Opened At",
      "type": "string"
    },
    "resolved_at": {
      "anyOf": [
        {
          "format": "date-time",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Resolved At"
    },
    "resolution_notes": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Resolution Notes"
    }
  },
  "required": [
    "ticket_id",
    "short_description",
    "priority",
    "status",
    "asset_id",
    "site",
    "opened_at"
  ],
  "title": "Ticket",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "create_ticket",
  "arguments": {
    "draft": {
      "short_description": "High vibration on Compressor 301",
      "description": "Synthetic incident; investigate possible bearing wear using approved procedures.",
      "priority": "P2",
      "asset_id": "AST-CMP-301",
      "site": "EastRefinery",
      "alarm_ids": [
        "AL-000957"
      ]
    },
    "confirmed": true,
    "idempotency_key": "example-only-do-not-submit"
  }
}
```

**Example response (illustrative, not executed):**

```json
{
  "ticket_id": "INC-EXAMPLE",
  "short_description": "High vibration on Compressor 301",
  "description": "Synthetic incident; investigate possible bearing wear using approved procedures.",
  "priority": "P2",
  "status": "open",
  "asset_id": "AST-CMP-301",
  "site": "EastRefinery",
  "alarm_ids": [
    "AL-000957"
  ],
  "opened_at": "2026-12-07T00:00:00Z",
  "resolved_at": null,
  "resolution_notes": null
}
```

The actual ID, timestamp and status come from the simulator after approved creation; this is not a recorded write result.

### `get_alarm_correlation`

**Purpose:** Identify related equipment alarms

**Registered description:** Identify co-occurring alarms across industrial assets.

    Use this tool to investigate related equipment
    and potential root cause hypotheses.

    Correlation does not establish causation.
    

**Source operation:** `POST /alarms/correlation`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "$defs": {
    "TimeRange": {
      "properties": {
        "start_time": {
          "format": "date-time",
          "title": "Start Time",
          "type": "string"
        },
        "end_time": {
          "format": "date-time",
          "title": "End Time",
          "type": "string"
        }
      },
      "required": [
        "start_time",
        "end_time"
      ],
      "title": "TimeRange",
      "type": "object"
    }
  },
  "properties": {
    "time_range": {
      "$ref": "#/$defs/TimeRange"
    },
    "asset_ids": {
      "items": {
        "type": "string"
      },
      "minItems": 1,
      "title": "Asset Ids",
      "type": "array"
    },
    "correlation_method": {
      "const": "cooccurrence",
      "default": "cooccurrence",
      "title": "Correlation Method",
      "type": "string"
    },
    "lag_window_minutes": {
      "default": 15,
      "maximum": 60,
      "minimum": 1,
      "title": "Lag Window Minutes",
      "type": "integer"
    },
    "severity_threshold": {
      "default": "medium",
      "enum": [
        "low",
        "medium",
        "high",
        "critical"
      ],
      "title": "Severity Threshold",
      "type": "string"
    },
    "min_support": {
      "default": 1,
      "minimum": 1,
      "title": "Min Support",
      "type": "integer"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "time_range",
    "asset_ids"
  ],
  "title": "get_alarm_correlationArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "CorrelationRow": {
      "properties": {
        "asset_id_1": {
          "title": "Asset Id 1",
          "type": "string"
        },
        "asset_id_2": {
          "title": "Asset Id 2",
          "type": "string"
        },
        "support": {
          "minimum": 1,
          "title": "Support",
          "type": "integer"
        },
        "avg_lag_minutes": {
          "minimum": 0,
          "title": "Avg Lag Minutes",
          "type": "number"
        },
        "example_alarm_ids": {
          "items": {
            "type": "string"
          },
          "title": "Example Alarm Ids",
          "type": "array"
        }
      },
      "required": [
        "asset_id_1",
        "asset_id_2",
        "support",
        "avg_lag_minutes",
        "example_alarm_ids"
      ],
      "title": "CorrelationRow",
      "type": "object"
    }
  },
  "properties": {
    "total": {
      "minimum": 0,
      "title": "Total",
      "type": "integer"
    },
    "correlations": {
      "items": {
        "$ref": "#/$defs/CorrelationRow"
      },
      "title": "Correlations",
      "type": "array"
    }
  },
  "required": [
    "total",
    "correlations"
  ],
  "title": "AlarmCorrelationResponse",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "get_alarm_correlation",
  "arguments": {
    "time_range": {
      "start_time": "2026-05-01T00:00:00Z",
      "end_time": "2026-07-01T00:00:00Z"
    },
    "asset_ids": [
      "AST-BFP-101",
      "AST-DEA-201",
      "AST-FWV-101"
    ],
    "lag_window_minutes": 15,
    "min_support": 1
  }
}
```

**Example response (captured):**

```json
{
  "total": 6,
  "correlations": [
    {
      "asset_id_1": "AST-BFP-101",
      "asset_id_2": "AST-DEA-201",
      "support": 82,
      "avg_lag_minutes": 6.81,
      "example_alarm_ids": [
        "AL-000001",
        "AL-000003"
      ]
    },
    {
      "asset_id_1": "AST-BFP-101",
      "asset_id_2": "AST-FWV-101",
      "support": 64,
      "avg_lag_minutes": 7.22,
      "example_alarm_ids": [
        "AL-000002",
        "AL-000003"
      ]
    },
    {
      "asset_id_1": "AST-BFP-102",
      "asset_id_2": "AST-DEA-201",
      "support": 50,
      "avg_lag_minutes": 3.07,
      "example_alarm_ids": [
        "AL-000910",
        "AL-000913"
      ]
    },
    {
      "asset_id_1": "AST-DEA-201",
      "asset_id_2": "AST-FWV-101",
      "support": 48,
      "avg_lag_minutes": 2.85,
      "example_alarm_ids": [
        "AL-000001",
        "AL-000002"
      ]
    },
    {
      "asset_id_1": "AST-BFP-101",
      "asset_id_2": "AST-BFP-102",
      "support": 25,
      "avg_lag_minutes": 3.16,
      "example_alarm_ids": [
        "AL-000909",
        "AL-000910"
      ]
    },
    {
      "asset_id_1": "AST-BFP-102",
      "asset_id_2": "AST-FWV-101",
      "support": 20,
      "avg_lag_minutes": 3.08,
      "example_alarm_ids": [
        "AL-000910",
        "AL-000916"
      ]
    }
  ]
}
```

### `get_alarm_details`

**Purpose:** Get a single alarm

**Registered description:** Retrieve detailed information about a specific alarm.

    Use an alarm ID obtained from get_alarms.
    Returns severity, state, timestamps and alarm message.
    

**Source operation:** `GET /alarms/{alarm_id}`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "properties": {
    "alarm_id": {
      "maxLength": 100,
      "minLength": 1,
      "pattern": "^[A-Za-z0-9_-]+$",
      "title": "Alarm Id",
      "type": "string"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "alarm_id"
  ],
  "title": "get_alarm_detailsArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "AlarmState": {
      "enum": [
        "active",
        "acknowledged",
        "cleared"
      ],
      "title": "AlarmState",
      "type": "string"
    },
    "Severity": {
      "enum": [
        "low",
        "medium",
        "high",
        "critical"
      ],
      "title": "Severity",
      "type": "string"
    }
  },
  "additionalProperties": false,
  "properties": {
    "alarm_id": {
      "title": "Alarm Id",
      "type": "string"
    },
    "asset_id": {
      "title": "Asset Id",
      "type": "string"
    },
    "alarm_name": {
      "title": "Alarm Name",
      "type": "string"
    },
    "severity": {
      "$ref": "#/$defs/Severity"
    },
    "state": {
      "$ref": "#/$defs/AlarmState"
    },
    "start_time": {
      "format": "date-time",
      "title": "Start Time",
      "type": "string"
    },
    "acknowledged_time": {
      "anyOf": [
        {
          "format": "date-time",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Acknowledged Time"
    },
    "end_time": {
      "anyOf": [
        {
          "format": "date-time",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "End Time"
    },
    "site": {
      "title": "Site",
      "type": "string"
    },
    "unit": {
      "title": "Unit",
      "type": "string"
    },
    "message": {
      "title": "Message",
      "type": "string"
    },
    "alarm_type": {
      "default": "process",
      "enum": [
        "process",
        "safety",
        "device"
      ],
      "title": "Alarm Type",
      "type": "string"
    }
  },
  "required": [
    "alarm_id",
    "asset_id",
    "alarm_name",
    "severity",
    "state",
    "start_time",
    "site",
    "unit",
    "message"
  ],
  "title": "Alarm",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "get_alarm_details",
  "arguments": {
    "alarm_id": "AL-000957"
  }
}
```

**Example response (captured):**

```json
{
  "alarm_id": "AL-000957",
  "asset_id": "AST-CMP-301",
  "alarm_name": "High Vibration",
  "severity": "critical",
  "state": "active",
  "start_time": "2026-12-04T21:00:00Z",
  "acknowledged_time": null,
  "end_time": null,
  "site": "EastRefinery",
  "unit": "Unit 3",
  "message": "High Vibration on Compressor 301",
  "alarm_type": "device"
}
```

### `get_alarm_flood_analysis`

**Purpose:** Detect alarm flood windows

**Registered description:** Detect alarm floods within an industrial unit.

    Use this tool to identify periods of excessive
    alarm activity and affected industrial assets.
    Obtain the exact unit name from asset metadata.
    

**Source operation:** `POST /alarms/flood-analysis`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "$defs": {
    "TimeRange": {
      "properties": {
        "start_time": {
          "format": "date-time",
          "title": "Start Time",
          "type": "string"
        },
        "end_time": {
          "format": "date-time",
          "title": "End Time",
          "type": "string"
        }
      },
      "required": [
        "start_time",
        "end_time"
      ],
      "title": "TimeRange",
      "type": "object"
    }
  },
  "properties": {
    "unit": {
      "maxLength": 100,
      "minLength": 1,
      "title": "Unit",
      "type": "string"
    },
    "time_range": {
      "$ref": "#/$defs/TimeRange"
    },
    "threshold_count": {
      "default": 10,
      "minimum": 2,
      "title": "Threshold Count",
      "type": "integer"
    },
    "rolling_window_minutes": {
      "default": 10,
      "maximum": 60,
      "minimum": 1,
      "title": "Rolling Window Minutes",
      "type": "integer"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "unit",
    "time_range"
  ],
  "title": "get_alarm_flood_analysisArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "FloodWindow": {
      "properties": {
        "start": {
          "format": "date-time",
          "title": "Start",
          "type": "string"
        },
        "end": {
          "format": "date-time",
          "title": "End",
          "type": "string"
        },
        "site": {
          "title": "Site",
          "type": "string"
        },
        "unit": {
          "title": "Unit",
          "type": "string"
        },
        "alarm_count": {
          "minimum": 1,
          "title": "Alarm Count",
          "type": "integer"
        },
        "asset_ids": {
          "items": {
            "type": "string"
          },
          "title": "Asset Ids",
          "type": "array"
        }
      },
      "required": [
        "start",
        "end",
        "site",
        "unit",
        "alarm_count",
        "asset_ids"
      ],
      "title": "FloodWindow",
      "type": "object"
    }
  },
  "properties": {
    "total": {
      "minimum": 0,
      "title": "Total",
      "type": "integer"
    },
    "flood_windows": {
      "items": {
        "$ref": "#/$defs/FloodWindow"
      },
      "title": "Flood Windows",
      "type": "array"
    }
  },
  "required": [
    "total",
    "flood_windows"
  ],
  "title": "FloodAnalysisResponse",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "get_alarm_flood_analysis",
  "arguments": {
    "time_range": {
      "start_time": "2026-05-01T00:00:00Z",
      "end_time": "2026-07-01T00:00:00Z"
    },
    "unit": "Unit 2",
    "threshold_count": 10,
    "rolling_window_minutes": 10
  }
}
```

**Example response (captured):**

```json
{
  "total": 1,
  "flood_windows": [
    {
      "start": "2026-06-10T03:00:00Z",
      "end": "2026-06-10T03:07:40Z",
      "site": "EastRefinery",
      "unit": "Unit 2",
      "alarm_count": 24,
      "asset_ids": [
        "AST-BFP-101",
        "AST-BFP-102",
        "AST-DEA-201",
        "AST-FWV-101"
      ]
    }
  ]
}
```

### `get_alarm_priority_score`

**Purpose:** Retrieve the source-system alarm priority score and factors

**Registered description:** Calculate the priority score of a specific alarm.

    Returns a deterministic score between 0 and 100
    with individual contributing factors.

    Use this tool to support incident prioritization.
    

**Source operation:** `POST /alarms/priority-score`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "properties": {
    "alarm_id": {
      "maxLength": 100,
      "minLength": 1,
      "pattern": "^[A-Za-z0-9_-]+$",
      "title": "Alarm Id",
      "type": "string"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "alarm_id"
  ],
  "title": "get_alarm_priority_scoreArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "properties": {
    "alarm_id": {
      "title": "Alarm Id",
      "type": "string"
    },
    "score": {
      "maximum": 100,
      "minimum": 0,
      "title": "Score",
      "type": "integer"
    },
    "factors": {
      "additionalProperties": {
        "type": "integer"
      },
      "title": "Factors",
      "type": "object"
    }
  },
  "required": [
    "alarm_id",
    "score",
    "factors"
  ],
  "title": "PriorityScoreResponse",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "get_alarm_priority_score",
  "arguments": {
    "alarm_id": "AL-000957"
  }
}
```

**Example response (captured):**

```json
{
  "alarm_id": "AL-000957",
  "score": 95,
  "factors": {
    "severity": 70,
    "asset_criticality": 10,
    "active": 10,
    "unacknowledged": 5,
    "recurrence": 0
  }
}
```

### `get_alarm_summary`

**Purpose:** Aggregate alarms and KPI metrics

**Registered description:** Calculate alarm KPIs grouped by selected dimensions.

    Use this tool to identify recurring alarms,
    alarm counts and operator acknowledgement delays.
    

**Source operation:** `POST /alarms/summary`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "$defs": {
    "TimeRange": {
      "properties": {
        "start_time": {
          "format": "date-time",
          "title": "Start Time",
          "type": "string"
        },
        "end_time": {
          "format": "date-time",
          "title": "End Time",
          "type": "string"
        }
      },
      "required": [
        "start_time",
        "end_time"
      ],
      "title": "TimeRange",
      "type": "object"
    }
  },
  "properties": {
    "time_range": {
      "$ref": "#/$defs/TimeRange"
    },
    "group_by": {
      "items": {
        "enum": [
          "alarm_name",
          "asset_id",
          "asset_name",
          "severity"
        ],
        "type": "string"
      },
      "minItems": 1,
      "title": "Group By",
      "type": "array"
    },
    "kpis": {
      "items": {
        "enum": [
          "alarm_count",
          "recurring_rate",
          "avg_ack_delay",
          "critical_count",
          "suppression_candidate_rate"
        ],
        "type": "string"
      },
      "minItems": 1,
      "title": "Kpis",
      "type": "array"
    },
    "asset_ids": {
      "anyOf": [
        {
          "items": {
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Asset Ids"
    },
    "site": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Site"
    },
    "unit": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Unit"
    },
    "severity": {
      "anyOf": [
        {
          "items": {
            "enum": [
              "low",
              "medium",
              "high",
              "critical"
            ],
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Severity"
    },
    "alarm_types": {
      "anyOf": [
        {
          "items": {
            "enum": [
              "process",
              "safety",
              "device"
            ],
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Alarm Types"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "time_range",
    "group_by",
    "kpis"
  ],
  "title": "get_alarm_summaryArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "SummaryRow": {
      "properties": {
        "group": {
          "additionalProperties": {
            "type": "string"
          },
          "title": "Group",
          "type": "object"
        },
        "metrics": {
          "additionalProperties": {
            "anyOf": [
              {
                "type": "integer"
              },
              {
                "type": "number"
              },
              {
                "type": "null"
              }
            ]
          },
          "title": "Metrics",
          "type": "object"
        }
      },
      "required": [
        "group",
        "metrics"
      ],
      "title": "SummaryRow",
      "type": "object"
    }
  },
  "properties": {
    "total": {
      "minimum": 0,
      "title": "Total",
      "type": "integer"
    },
    "data": {
      "items": {
        "$ref": "#/$defs/SummaryRow"
      },
      "title": "Data",
      "type": "array"
    }
  },
  "required": [
    "total",
    "data"
  ],
  "title": "AlarmSummaryResponse",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "get_alarm_summary",
  "arguments": {
    "time_range": {
      "start_time": "2026-05-01T00:00:00Z",
      "end_time": "2026-07-01T00:00:00Z"
    },
    "asset_ids": [
      "AST-CMP-301"
    ],
    "group_by": [
      "severity"
    ],
    "kpis": [
      "alarm_count"
    ]
  }
}
```

**Example response (captured):**

```json
{
  "total": 28,
  "data": [
    {
      "group": {
        "severity": "high"
      },
      "metrics": {
        "alarm_count": 9
      }
    },
    {
      "group": {
        "severity": "low"
      },
      "metrics": {
        "alarm_count": 19
      }
    }
  ]
}
```

### `get_alarm_trends`

**Purpose:** Retrieve alarm metrics over time

**Registered description:** Retrieve daily alarm trends over a selected time range.

    Use this tool to identify alarm spikes, recurring
    patterns and changes in acknowledgement delays.
    

**Source operation:** `POST /alarms/trends`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "$defs": {
    "TimeRange": {
      "properties": {
        "start_time": {
          "format": "date-time",
          "title": "Start Time",
          "type": "string"
        },
        "end_time": {
          "format": "date-time",
          "title": "End Time",
          "type": "string"
        }
      },
      "required": [
        "start_time",
        "end_time"
      ],
      "title": "TimeRange",
      "type": "object"
    }
  },
  "properties": {
    "time_range": {
      "$ref": "#/$defs/TimeRange"
    },
    "metrics": {
      "items": {
        "enum": [
          "alarm_count",
          "avg_ack_delay"
        ],
        "type": "string"
      },
      "minItems": 1,
      "title": "Metrics",
      "type": "array"
    },
    "asset_ids": {
      "anyOf": [
        {
          "items": {
            "type": "string"
          },
          "type": "array"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Asset Ids"
    },
    "site": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Site"
    },
    "unit": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Unit"
    },
    "bucket": {
      "const": "daily",
      "default": "daily",
      "title": "Bucket",
      "type": "string"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "time_range",
    "metrics"
  ],
  "title": "get_alarm_trendsArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "TrendRow": {
      "properties": {
        "date": {
          "format": "date",
          "title": "Date",
          "type": "string"
        },
        "metrics": {
          "additionalProperties": {
            "anyOf": [
              {
                "type": "integer"
              },
              {
                "type": "number"
              },
              {
                "type": "null"
              }
            ]
          },
          "title": "Metrics",
          "type": "object"
        }
      },
      "required": [
        "date",
        "metrics"
      ],
      "title": "TrendRow",
      "type": "object"
    }
  },
  "properties": {
    "total": {
      "minimum": 0,
      "title": "Total",
      "type": "integer"
    },
    "bucket": {
      "const": "daily",
      "title": "Bucket",
      "type": "string"
    },
    "data": {
      "items": {
        "$ref": "#/$defs/TrendRow"
      },
      "title": "Data",
      "type": "array"
    }
  },
  "required": [
    "total",
    "bucket",
    "data"
  ],
  "title": "AlarmTrendsResponse",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "get_alarm_trends",
  "arguments": {
    "time_range": {
      "start_time": "2026-05-01T00:00:00Z",
      "end_time": "2026-07-01T00:00:00Z"
    },
    "asset_ids": [
      "AST-CMP-301"
    ],
    "bucket": "daily",
    "metrics": [
      "alarm_count"
    ]
  }
}
```

**Example response (captured):**

```json
{
  "total": 28,
  "bucket": "daily",
  "data": [
    {
      "date": "2026-05-01",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-02",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-03",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-04",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-05",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-06",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-07",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-08",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-09",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-10",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-11",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-12",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-13",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-14",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-15",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-16",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-17",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-18",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-19",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-20",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-21",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-22",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-23",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-24",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-25",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-26",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-27",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-28",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-29",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-05-30",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-05-31",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-01",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-06-02",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-03",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-06-04",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-05",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-06-06",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-06-07",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-08",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-09",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-10",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-11",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-12",
      "metrics": {
        "alarm_count": 2
      }
    },
    {
      "date": "2026-06-13",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-14",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-06-15",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-16",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-17",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-18",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-19",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-06-20",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-21",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-06-22",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-23",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-24",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-25",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-06-26",
      "metrics": {
        "alarm_count": 2
      }
    },
    {
      "date": "2026-06-27",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-06-28",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-06-29",
      "metrics": {
        "alarm_count": 1
      }
    },
    {
      "date": "2026-06-30",
      "metrics": {
        "alarm_count": 0
      }
    },
    {
      "date": "2026-07-01",
      "metrics": {
        "alarm_count": 0
      }
    }
  ]
}
```

### `get_alarms`

**Purpose:** Retrieve a filtered, paginated alarm list

**Registered description:** Retrieve industrial alarms with filters and pagination.

    Use this tool to investigate active, historical,
    high-severity or recurring alarms.

    Use total_pages to determine whether more pages
    need to be retrieved.
    

**Source operation:** `GET /alarms`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "properties": {
    "asset_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Asset Id"
    },
    "site": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Site"
    },
    "unit": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Unit"
    },
    "severity": {
      "anyOf": [
        {
          "enum": [
            "low",
            "medium",
            "high",
            "critical"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Severity"
    },
    "status": {
      "anyOf": [
        {
          "enum": [
            "active",
            "acknowledged",
            "cleared"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Status"
    },
    "start_time": {
      "anyOf": [
        {
          "format": "date-time",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Start Time"
    },
    "end_time": {
      "anyOf": [
        {
          "format": "date-time",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "End Time"
    },
    "page": {
      "default": 1,
      "minimum": 1,
      "title": "Page",
      "type": "integer"
    },
    "page_size": {
      "default": 50,
      "maximum": 200,
      "minimum": 1,
      "title": "Page Size",
      "type": "integer"
    },
    "sort_order": {
      "default": "desc",
      "enum": [
        "asc",
        "desc"
      ],
      "title": "Sort Order",
      "type": "string"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "title": "get_alarmsArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "Alarm": {
      "additionalProperties": false,
      "properties": {
        "alarm_id": {
          "title": "Alarm Id",
          "type": "string"
        },
        "asset_id": {
          "title": "Asset Id",
          "type": "string"
        },
        "alarm_name": {
          "title": "Alarm Name",
          "type": "string"
        },
        "severity": {
          "$ref": "#/$defs/Severity"
        },
        "state": {
          "$ref": "#/$defs/AlarmState"
        },
        "start_time": {
          "format": "date-time",
          "title": "Start Time",
          "type": "string"
        },
        "acknowledged_time": {
          "anyOf": [
            {
              "format": "date-time",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Acknowledged Time"
        },
        "end_time": {
          "anyOf": [
            {
              "format": "date-time",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "End Time"
        },
        "site": {
          "title": "Site",
          "type": "string"
        },
        "unit": {
          "title": "Unit",
          "type": "string"
        },
        "message": {
          "title": "Message",
          "type": "string"
        },
        "alarm_type": {
          "default": "process",
          "enum": [
            "process",
            "safety",
            "device"
          ],
          "title": "Alarm Type",
          "type": "string"
        }
      },
      "required": [
        "alarm_id",
        "asset_id",
        "alarm_name",
        "severity",
        "state",
        "start_time",
        "site",
        "unit",
        "message"
      ],
      "title": "Alarm",
      "type": "object"
    },
    "AlarmState": {
      "enum": [
        "active",
        "acknowledged",
        "cleared"
      ],
      "title": "AlarmState",
      "type": "string"
    },
    "Severity": {
      "enum": [
        "low",
        "medium",
        "high",
        "critical"
      ],
      "title": "Severity",
      "type": "string"
    }
  },
  "properties": {
    "data": {
      "items": {
        "$ref": "#/$defs/Alarm"
      },
      "title": "Data",
      "type": "array"
    },
    "page": {
      "minimum": 1,
      "title": "Page",
      "type": "integer"
    },
    "page_size": {
      "minimum": 1,
      "title": "Page Size",
      "type": "integer"
    },
    "total": {
      "minimum": 0,
      "title": "Total",
      "type": "integer"
    },
    "total_pages": {
      "minimum": 0,
      "title": "Total Pages",
      "type": "integer"
    }
  },
  "required": [
    "data",
    "page",
    "page_size",
    "total",
    "total_pages"
  ],
  "title": "AlarmListResponse",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "get_alarms",
  "arguments": {
    "asset_id": "AST-CMP-301",
    "status": "active",
    "page": 1,
    "page_size": 5
  }
}
```

**Example response (captured):**

```json
{
  "data": [
    {
      "alarm_id": "AL-000957",
      "asset_id": "AST-CMP-301",
      "alarm_name": "High Vibration",
      "severity": "critical",
      "state": "active",
      "start_time": "2026-12-04T21:00:00Z",
      "acknowledged_time": null,
      "end_time": null,
      "site": "EastRefinery",
      "unit": "Unit 3",
      "message": "High Vibration on Compressor 301",
      "alarm_type": "device"
    }
  ],
  "page": 1,
  "page_size": 5,
  "total": 1,
  "total_pages": 1
}
```

### `get_asset_metadata`

**Purpose:** Get equipment and site metadata

**Registered description:** Retrieve detailed metadata for an industrial asset.

    Use an asset ID obtained from search_assets.
    Returns site, unit, asset type and criticality.
    

**Source operation:** `GET /assets/{asset_id}/metadata`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "properties": {
    "asset_id": {
      "maxLength": 100,
      "minLength": 1,
      "title": "Asset Id",
      "type": "string"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "asset_id"
  ],
  "title": "get_asset_metadataArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "additionalProperties": false,
  "properties": {
    "asset_id": {
      "title": "Asset Id",
      "type": "string"
    },
    "name": {
      "title": "Name",
      "type": "string"
    },
    "tag": {
      "title": "Tag",
      "type": "string"
    },
    "asset_type": {
      "title": "Asset Type",
      "type": "string"
    },
    "site": {
      "title": "Site",
      "type": "string"
    },
    "unit": {
      "title": "Unit",
      "type": "string"
    },
    "area": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Area"
    },
    "criticality": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Criticality"
    },
    "aliases": {
      "items": {
        "type": "string"
      },
      "title": "Aliases",
      "type": "array"
    }
  },
  "required": [
    "asset_id",
    "name",
    "tag",
    "asset_type",
    "site",
    "unit"
  ],
  "title": "Asset",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "get_asset_metadata",
  "arguments": {
    "asset_id": "AST-CMP-301"
  }
}
```

**Example response (captured):**

```json
{
  "asset_id": "AST-CMP-301",
  "name": "Compressor 301",
  "tag": "CMP-301",
  "asset_type": "compressor",
  "site": "EastRefinery",
  "unit": "Unit 3",
  "area": null,
  "criticality": "high",
  "aliases": [
    "CMP-301",
    "CMP 301"
  ]
}
```

### `get_operator_recommendations`

**Purpose:** Get suggested operator actions and related alarm context

**Registered description:** Retrieve recommended investigation actions for an alarm.

    Includes related alarm evidence, asset metadata
    and historical recurrence information when requested.

    Recommendations are advisory and must be reviewed
    by an authorized operator.
    

**Source operation:** `POST /recommendations/operator-actions`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "properties": {
    "alarm_id": {
      "maxLength": 100,
      "minLength": 1,
      "pattern": "^[A-Za-z0-9_-]+$",
      "title": "Alarm Id",
      "type": "string"
    },
    "include_related": {
      "default": true,
      "title": "Include Related",
      "type": "boolean"
    },
    "include_asset_context": {
      "default": true,
      "title": "Include Asset Context",
      "type": "boolean"
    },
    "include_historical_pattern": {
      "default": true,
      "title": "Include Historical Pattern",
      "type": "boolean"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "alarm_id"
  ],
  "title": "get_operator_recommendationsArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "Asset": {
      "additionalProperties": false,
      "properties": {
        "asset_id": {
          "title": "Asset Id",
          "type": "string"
        },
        "name": {
          "title": "Name",
          "type": "string"
        },
        "tag": {
          "title": "Tag",
          "type": "string"
        },
        "asset_type": {
          "title": "Asset Type",
          "type": "string"
        },
        "site": {
          "title": "Site",
          "type": "string"
        },
        "unit": {
          "title": "Unit",
          "type": "string"
        },
        "area": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Area"
        },
        "criticality": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Criticality"
        },
        "aliases": {
          "items": {
            "type": "string"
          },
          "title": "Aliases",
          "type": "array"
        }
      },
      "required": [
        "asset_id",
        "name",
        "tag",
        "asset_type",
        "site",
        "unit"
      ],
      "title": "Asset",
      "type": "object"
    }
  },
  "properties": {
    "alarm_id": {
      "title": "Alarm Id",
      "type": "string"
    },
    "recommended_actions": {
      "items": {
        "type": "string"
      },
      "title": "Recommended Actions",
      "type": "array"
    },
    "related_alarm_ids": {
      "items": {
        "type": "string"
      },
      "title": "Related Alarm Ids",
      "type": "array"
    },
    "asset_context": {
      "anyOf": [
        {
          "$ref": "#/$defs/Asset"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "historical_count": {
      "anyOf": [
        {
          "minimum": 0,
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Historical Count"
    }
  },
  "required": [
    "alarm_id",
    "recommended_actions"
  ],
  "title": "OperatorRecommendationsResponse",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "get_operator_recommendations",
  "arguments": {
    "alarm_id": "AL-000957"
  }
}
```

**Example response (captured):**

```json
{
  "alarm_id": "AL-000957",
  "recommended_actions": [
    "Review the alarm details and equipment status.",
    "Consult the approved troubleshooting procedure.",
    "Escalate according to the approved critical alarm procedure."
  ],
  "related_alarm_ids": [],
  "asset_context": {
    "asset_id": "AST-CMP-301",
    "name": "Compressor 301",
    "tag": "CMP-301",
    "asset_type": "compressor",
    "site": "EastRefinery",
    "unit": "Unit 3",
    "area": null,
    "criticality": "high",
    "aliases": [
      "CMP-301",
      "CMP 301"
    ]
  },
  "historical_count": 3
}
```

### `get_ticket_details`

**Purpose:** Get a ticket and its resolution information

**Registered description:** Retrieve detailed information about an incident ticket.

    Use this tool to inspect historical resolutions,
    linked alarms and existing incident status.

    This is a read-only operation.
    

**Source operation:** `GET /tickets/{ticket_id}`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "properties": {
    "ticket_id": {
      "maxLength": 100,
      "minLength": 1,
      "pattern": "^[A-Za-z0-9_-]+$",
      "title": "Ticket Id",
      "type": "string"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "ticket_id"
  ],
  "title": "get_ticket_detailsArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "TicketStatus": {
      "enum": [
        "open",
        "in_progress",
        "resolved",
        "closed"
      ],
      "title": "TicketStatus",
      "type": "string"
    }
  },
  "additionalProperties": false,
  "properties": {
    "ticket_id": {
      "title": "Ticket Id",
      "type": "string"
    },
    "short_description": {
      "title": "Short Description",
      "type": "string"
    },
    "description": {
      "default": "",
      "title": "Description",
      "type": "string"
    },
    "priority": {
      "enum": [
        "P1",
        "P2",
        "P3",
        "P4"
      ],
      "title": "Priority",
      "type": "string"
    },
    "status": {
      "$ref": "#/$defs/TicketStatus"
    },
    "asset_id": {
      "title": "Asset Id",
      "type": "string"
    },
    "site": {
      "title": "Site",
      "type": "string"
    },
    "alarm_ids": {
      "items": {
        "type": "string"
      },
      "title": "Alarm Ids",
      "type": "array"
    },
    "opened_at": {
      "format": "date-time",
      "title": "Opened At",
      "type": "string"
    },
    "resolved_at": {
      "anyOf": [
        {
          "format": "date-time",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Resolved At"
    },
    "resolution_notes": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Resolution Notes"
    }
  },
  "required": [
    "ticket_id",
    "short_description",
    "priority",
    "status",
    "asset_id",
    "site",
    "opened_at"
  ],
  "title": "Ticket",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "get_ticket_details",
  "arguments": {
    "ticket_id": "INC-10012"
  }
}
```

**Example response (captured):**

```json
{
  "ticket_id": "INC-10012",
  "short_description": "High Vibration on Compressor 301",
  "description": "Investigation of alarm AL-000774: High Vibration on Compressor 301",
  "priority": "P2",
  "status": "resolved",
  "asset_id": "AST-CMP-301",
  "site": "EastRefinery",
  "alarm_ids": [
    "AL-000774"
  ],
  "opened_at": "2026-05-22T09:10:00Z",
  "resolved_at": "2026-05-22T11:10:00Z",
  "resolution_notes": "Inspection identified possible bearing wear; maintenance reviewed it."
}
```

### `search_assets`

**Purpose:** Resolve an asset name or tag to its identifier

**Registered description:** Search industrial assets by name, tag or alias.

    Use this tool to resolve an asset ID before
    retrieving alarms or investigating incidents.
    

**Source operation:** `GET /assets/search`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "properties": {
    "query": {
      "maxLength": 200,
      "minLength": 1,
      "title": "Query",
      "type": "string"
    },
    "limit": {
      "default": 10,
      "maximum": 50,
      "minimum": 1,
      "title": "Limit",
      "type": "integer"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "required": [
    "query"
  ],
  "title": "search_assetsArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "Asset": {
      "additionalProperties": false,
      "properties": {
        "asset_id": {
          "title": "Asset Id",
          "type": "string"
        },
        "name": {
          "title": "Name",
          "type": "string"
        },
        "tag": {
          "title": "Tag",
          "type": "string"
        },
        "asset_type": {
          "title": "Asset Type",
          "type": "string"
        },
        "site": {
          "title": "Site",
          "type": "string"
        },
        "unit": {
          "title": "Unit",
          "type": "string"
        },
        "area": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Area"
        },
        "criticality": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Criticality"
        },
        "aliases": {
          "items": {
            "type": "string"
          },
          "title": "Aliases",
          "type": "array"
        }
      },
      "required": [
        "asset_id",
        "name",
        "tag",
        "asset_type",
        "site",
        "unit"
      ],
      "title": "Asset",
      "type": "object"
    }
  },
  "properties": {
    "results": {
      "items": {
        "$ref": "#/$defs/Asset"
      },
      "title": "Results",
      "type": "array"
    },
    "total": {
      "minimum": 0,
      "title": "Total",
      "type": "integer"
    }
  },
  "required": [
    "results",
    "total"
  ],
  "title": "AssetSearchResponse",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "search_assets",
  "arguments": {
    "query": "Compressor 301",
    "limit": 5
  }
}
```

**Example response (captured):**

```json
{
  "results": [
    {
      "asset_id": "AST-CMP-301",
      "name": "Compressor 301",
      "tag": "CMP-301",
      "asset_type": "compressor",
      "site": "EastRefinery",
      "unit": "Unit 3",
      "area": null,
      "criticality": "high",
      "aliases": [
        "CMP-301",
        "CMP 301"
      ]
    }
  ],
  "total": 1
}
```

### `search_historical_tickets`

**Purpose:** Search resolved historical incidents

**Registered description:** Search resolved and closed historical incident tickets.

    Use this tool to identify previous incidents,
    recurring problems and historical resolutions.

    Historical findings are supporting evidence,
    not confirmation of the current root cause.
    

**Source operation:** `GET /tickets (historical filter)`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "properties": {
    "asset_id": {
      "anyOf": [
        {
          "maxLength": 100,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Asset Id"
    },
    "site": {
      "anyOf": [
        {
          "maxLength": 100,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Site"
    },
    "text": {
      "anyOf": [
        {
          "maxLength": 200,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Text"
    },
    "page": {
      "default": 1,
      "minimum": 1,
      "title": "Page",
      "type": "integer"
    },
    "page_size": {
      "default": 10,
      "maximum": 50,
      "minimum": 1,
      "title": "Page Size",
      "type": "integer"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "title": "search_historical_ticketsArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "Ticket": {
      "additionalProperties": false,
      "properties": {
        "ticket_id": {
          "title": "Ticket Id",
          "type": "string"
        },
        "short_description": {
          "title": "Short Description",
          "type": "string"
        },
        "description": {
          "default": "",
          "title": "Description",
          "type": "string"
        },
        "priority": {
          "enum": [
            "P1",
            "P2",
            "P3",
            "P4"
          ],
          "title": "Priority",
          "type": "string"
        },
        "status": {
          "$ref": "#/$defs/TicketStatus"
        },
        "asset_id": {
          "title": "Asset Id",
          "type": "string"
        },
        "site": {
          "title": "Site",
          "type": "string"
        },
        "alarm_ids": {
          "items": {
            "type": "string"
          },
          "title": "Alarm Ids",
          "type": "array"
        },
        "opened_at": {
          "format": "date-time",
          "title": "Opened At",
          "type": "string"
        },
        "resolved_at": {
          "anyOf": [
            {
              "format": "date-time",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Resolved At"
        },
        "resolution_notes": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Resolution Notes"
        }
      },
      "required": [
        "ticket_id",
        "short_description",
        "priority",
        "status",
        "asset_id",
        "site",
        "opened_at"
      ],
      "title": "Ticket",
      "type": "object"
    },
    "TicketStatus": {
      "enum": [
        "open",
        "in_progress",
        "resolved",
        "closed"
      ],
      "title": "TicketStatus",
      "type": "string"
    }
  },
  "properties": {
    "data": {
      "items": {
        "$ref": "#/$defs/Ticket"
      },
      "title": "Data",
      "type": "array"
    },
    "total": {
      "minimum": 0,
      "title": "Total",
      "type": "integer"
    },
    "page": {
      "minimum": 1,
      "title": "Page",
      "type": "integer"
    },
    "page_size": {
      "minimum": 1,
      "title": "Page Size",
      "type": "integer"
    },
    "total_pages": {
      "minimum": 0,
      "title": "Total Pages",
      "type": "integer"
    }
  },
  "required": [
    "data",
    "total",
    "page",
    "page_size",
    "total_pages"
  ],
  "title": "TicketSearchResponse",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "search_historical_tickets",
  "arguments": {
    "asset_id": "AST-CMP-301",
    "page": 1,
    "page_size": 2
  }
}
```

**Example response (captured):**

```json
{
  "data": [
    {
      "ticket_id": "INC-10012",
      "short_description": "High Vibration on Compressor 301",
      "description": "Investigation of alarm AL-000774: High Vibration on Compressor 301",
      "priority": "P2",
      "status": "resolved",
      "asset_id": "AST-CMP-301",
      "site": "EastRefinery",
      "alarm_ids": [
        "AL-000774"
      ],
      "opened_at": "2026-05-22T09:10:00Z",
      "resolved_at": "2026-05-22T11:10:00Z",
      "resolution_notes": "Inspection identified possible bearing wear; maintenance reviewed it."
    },
    {
      "ticket_id": "INC-10011",
      "short_description": "High Vibration on Compressor 301",
      "description": "Investigation of alarm AL-000769: High Vibration on Compressor 301",
      "priority": "P2",
      "status": "resolved",
      "asset_id": "AST-CMP-301",
      "site": "EastRefinery",
      "alarm_ids": [
        "AL-000769"
      ],
      "opened_at": "2026-05-15T09:10:00Z",
      "resolved_at": "2026-05-15T11:10:00Z",
      "resolution_notes": "Inspection identified possible bearing wear; maintenance reviewed it."
    }
  ],
  "total": 4,
  "page": 1,
  "page_size": 2,
  "total_pages": 2
}
```

### `search_open_tickets`

**Purpose:** Search existing open tickets for an alarm or asset

**Registered description:** Search existing open and in-progress incident tickets.

    Use this tool before recommending incident creation
    to identify potentially duplicate incidents.

    Verify alarm identifiers and incident context before
    recommending an update to an existing ticket.
    

**Source operation:** `GET /tickets (open filter)`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

**Input schema (discovered):**

```json
{
  "properties": {
    "asset_id": {
      "anyOf": [
        {
          "maxLength": 100,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Asset Id"
    },
    "site": {
      "anyOf": [
        {
          "maxLength": 100,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Site"
    },
    "alarm_id": {
      "anyOf": [
        {
          "maxLength": 100,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Alarm Id"
    },
    "text": {
      "anyOf": [
        {
          "maxLength": 200,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Text"
    },
    "page": {
      "default": 1,
      "minimum": 1,
      "title": "Page",
      "type": "integer"
    },
    "page_size": {
      "default": 10,
      "maximum": 50,
      "minimum": 1,
      "title": "Page Size",
      "type": "integer"
    },
    "trace_id": {
      "anyOf": [
        {
          "maxLength": 128,
          "minLength": 1,
          "pattern": "^[A-Za-z0-9_.:-]+$",
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Trace Id"
    }
  },
  "title": "search_open_ticketsArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "$defs": {
    "Ticket": {
      "additionalProperties": false,
      "properties": {
        "ticket_id": {
          "title": "Ticket Id",
          "type": "string"
        },
        "short_description": {
          "title": "Short Description",
          "type": "string"
        },
        "description": {
          "default": "",
          "title": "Description",
          "type": "string"
        },
        "priority": {
          "enum": [
            "P1",
            "P2",
            "P3",
            "P4"
          ],
          "title": "Priority",
          "type": "string"
        },
        "status": {
          "$ref": "#/$defs/TicketStatus"
        },
        "asset_id": {
          "title": "Asset Id",
          "type": "string"
        },
        "site": {
          "title": "Site",
          "type": "string"
        },
        "alarm_ids": {
          "items": {
            "type": "string"
          },
          "title": "Alarm Ids",
          "type": "array"
        },
        "opened_at": {
          "format": "date-time",
          "title": "Opened At",
          "type": "string"
        },
        "resolved_at": {
          "anyOf": [
            {
              "format": "date-time",
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Resolved At"
        },
        "resolution_notes": {
          "anyOf": [
            {
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "title": "Resolution Notes"
        }
      },
      "required": [
        "ticket_id",
        "short_description",
        "priority",
        "status",
        "asset_id",
        "site",
        "opened_at"
      ],
      "title": "Ticket",
      "type": "object"
    },
    "TicketStatus": {
      "enum": [
        "open",
        "in_progress",
        "resolved",
        "closed"
      ],
      "title": "TicketStatus",
      "type": "string"
    }
  },
  "properties": {
    "data": {
      "items": {
        "$ref": "#/$defs/Ticket"
      },
      "title": "Data",
      "type": "array"
    },
    "total": {
      "minimum": 0,
      "title": "Total",
      "type": "integer"
    },
    "page": {
      "minimum": 1,
      "title": "Page",
      "type": "integer"
    },
    "page_size": {
      "minimum": 1,
      "title": "Page Size",
      "type": "integer"
    },
    "total_pages": {
      "minimum": 0,
      "title": "Total Pages",
      "type": "integer"
    }
  },
  "required": [
    "data",
    "total",
    "page",
    "page_size",
    "total_pages"
  ],
  "title": "TicketSearchResponse",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "search_open_tickets",
  "arguments": {
    "alarm_id": "AL-000957",
    "page": 1,
    "page_size": 2
  }
}
```

**Example response (captured):**

```json
{
  "data": [],
  "total": 0,
  "page": 1,
  "page_size": 2,
  "total_pages": 0
}
```

### `server_status`

**Purpose:** Inspect MCP server status

**Registered description:** Verify connectivity to the MCP server.

**Source operation:** `MCP server status operation`.

**Access:** Read-only. See shared authentication, validation, error and timeout behaviour above.

This is a server-level status tool; source authentication/retry rules apply only if it performs an upstream request.

**Input schema (discovered):**

```json
{
  "properties": {
    "client_name": {
      "maxLength": 80,
      "minLength": 1,
      "title": "Client Name",
      "type": "string"
    }
  },
  "required": [
    "client_name"
  ],
  "title": "server_statusArguments",
  "type": "object"
}
```

**Output schema:**

```json
{
  "properties": {
    "server": {
      "title": "Server",
      "type": "string"
    },
    "status": {
      "const": "ok",
      "title": "Status",
      "type": "string"
    },
    "client_name": {
      "title": "Client Name",
      "type": "string"
    }
  },
  "required": [
    "server",
    "status",
    "client_name"
  ],
  "title": "ServerStatus",
  "type": "object"
}
```

**Example invocation (MCP tool arguments):**

```json
{
  "name": "server_status",
  "arguments": {
    "client_name": "copilot-documentation"
  }
}
```

**Example response (captured):**

```json
{
  "server": "alarm-management",
  "status": "ok",
  "client_name": "copilot-documentation"
}
```

## Generation audit

Discovery trace ID: `63c305411f9640d0965a3c50e6ec9194`.

All read examples were invoked using the normal schema-aware MCP client. No LLM was called and no write tool was invoked.
