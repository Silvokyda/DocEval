# MCP server

`doceval mcp` serves five tools over stdio, using the same services and database as the API.

| Tool | Purpose |
| --- | --- |
| `list_documents` | Documents with status, page count and source |
| `search_documents` | Ranked passages with page numbers and scores |
| `ask_document_question` | An answer with page citations, or a refusal |
| `list_evaluation_datasets` | Datasets with size and review status |
| `get_experiment_results` | Recent experiments, or the metrics of one |

## Configuration

For clients that use the `mcpServers` format. Use absolute paths.

```json
{
  "mcpServers": {
    "doceval": {
      "command": "C:/path/to/DocEval/apps/api/.venv/Scripts/doceval.exe",
      "args": ["mcp"],
      "env": { "DATABASE_URL": "embedded" }
    }
  }
}
```

On macOS or Linux the command is `/path/to/DocEval/apps/api/.venv/bin/doceval`.

## Security

- The server runs as a local process with your access to the database. It has no network listener and no key.
- No tool can upload, change or delete documents, datasets or experiments. Searching with new chunk settings
  can build an index.
- `ask_document_question` uses the default answer model from Settings. If that is a paid model, each call
  costs money, within the daily limit.
- Document text in the results is untrusted. The server tells clients so, but the client's model must still
  be treated as exposed to whatever the PDFs contain.
