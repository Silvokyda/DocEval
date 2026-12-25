# Deployment

Nothing is deployed yet. The Docker files were written on a machine without Docker, so they have not been
built there; the `docker` job in CI builds them.

## What you need

| Item | Used for | Required |
| --- | --- | --- |
| Vercel account | Web app | Yes, or any Node.js host |
| Container host with a persistent disk | API | Yes |
| PostgreSQL 15 or later with pgvector | Database | Yes |
| A long random `ADMIN_API_KEY` | Protecting changes and paid models | Yes |
| OpenAI, Gemini or Anthropic key | LLM answers | No |

## API

1. Create the database. The first migration runs `CREATE EXTENSION vector`, so the user needs that right, or
   an administrator must create the extension first.
2. Build from the repository root: `docker build -f infrastructure/api.Dockerfile -t doceval-api .`
3. Set these variables:

   ```text
   DOCEVAL_ENV=production
   DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/doceval
   ADMIN_API_KEY=<long random value>
   CORS_ORIGINS=https://your-web-app.example
   ```

4. Mount a persistent volume at `/data`. It holds uploaded PDFs and the downloaded models.
5. Run **one** instance. Jobs and rate limits live in the process.
6. Use `GET /health` as the health check. The container applies migrations when it starts.
7. Load the sample data once: `doceval seed`.

The first request that needs a local model downloads it (about 175 MB in total). Allow about 2 GB of memory.

Behind a proxy, all visitors can appear to share one address and so one rate limit. Start uvicorn with
trusted proxy headers for your host, or apply rate limits at the proxy.

## Web app

1. Import the repository in Vercel and set the root directory to `apps/web`.
2. Set `NEXT_PUBLIC_API_URL` to the public HTTPS address of the API. It is compiled into the bundle, so
   redeploy after changing it.
3. Add the resulting address to `CORS_ORIGINS` on the API.

## Before making it public

- Confirm that uploading without the key returns 401.
- Set `DAILY_COST_LIMIT_USD` to an amount you accept losing in a day, and set a limit at the provider too.
- Set up database backups. Uploaded PDFs live on the volume, not in the database.
