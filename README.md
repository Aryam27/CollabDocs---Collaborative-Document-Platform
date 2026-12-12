# CollabDocs: Collaborative Document Platform (Backend API)

A simplified Notion / Google Docs backend built with **Django REST Framework** and **PostgreSQL**.
Users create workspaces, invite collaborators with roles, write versioned documents, leave threaded
comments, tag documents, and every important action is recorded in an audit log.

> **Demo video:** _add Loom / Google Drive link here_
> **Postman collection:** `CollabDocs.postman_collection.json` (repository root)

---

## Tech stack
- Python 3.10+ (tested on 3.13)
- Django 5.2 LTS, Django REST Framework 3.16
- PostgreSQL 14+
- python-dotenv for configuration

## Project structure
```
collabdocs/            Django project (settings, root urls)
core/
  models.py            all 8 models
  middleware.py        request logging middleware
  signals.py           Document post_save -> AuditLog
  exceptions.py        JSON error handler (404 / 409 / 400)
  serializers/         one file per domain
  views/               one ViewSet file per domain
  urls.py              DefaultRouter
  migrations/
```

## Setup

### 1. Clone and create a virtual environment
```bash
git clone https://github.com/Aryam27/CollabDocs---Collaborative-Document-Platform.git
cd CollabDocs---Collaborative-Document-Platform
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate
pip install -r requirements.txt
```

### 2. Create the PostgreSQL database
```sql
-- in psql or pgAdmin
CREATE DATABASE collabdocs;
```

### 3. Configure environment variables
```bash
cp .env.example .env        # Windows: copy .env.example .env
```
Edit `.env` and set `SECRET_KEY`, `DB_USER` and `DB_PASSWORD`. **Never commit `.env`.**

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Django secret key |
| `DEBUG` | `True` for local development |
| `ALLOWED_HOSTS` | Comma-separated hosts |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | PostgreSQL connection |
| `ALLOW_FAILURE_SIMULATION` | Enables the rollback demo (`?simulate_failure=true`) |

### 4. Apply migrations
```bash
python manage.py migrate
```

### 5. Run the server
```bash
python manage.py runserver
```
The API is at `http://127.0.0.1:8000/api/`. Every request is logged in the console by the custom middleware:
```
[RequestLog] POST   /api/workspaces/        -> 201  (18.42 ms)
```

---

## API endpoints (17)

| # | Method | Endpoint | Description |
|---|---|---|---|
| 1 | POST | `/api/users/` | Create a user |
| 2 | GET | `/api/users/{id}/` | Get user by ID |
| 3 | POST | `/api/workspaces/` | Create workspace + owner auto-added as admin (atomic) |
| 4 | GET | `/api/workspaces/{id}/` | Workspace with member count |
| 5 | POST | `/api/workspaces/{id}/members/` | Add a member with a role (409 if duplicate) |
| 6 | GET | `/api/workspaces/{id}/members/` | List members with roles |
| 7 | GET | `/api/workspaces/{id}/summary/` | Doc count, member count, total comments |
| 8 | POST | `/api/documents/` | Create document + first version (atomic) |
| 9 | PUT | `/api/documents/{id}/` | Update content, saves new version |
| 10 | GET | `/api/documents/` | List/filter docs (workspace, status, tag, title search) |
| 11 | GET | `/api/documents/{id}/versions/` | All versions in order |
| 12 | GET | `/api/documents/{id}/stats/` | Version, comment, contributor counts |
| 13 | POST | `/api/documents/{id}/tags/` | Add tags to a document |
| 14 | POST | `/api/comments/` | Add a top-level comment or reply |
| 15 | GET | `/api/comments/?document={id}` | Threaded comments for a document |
| 16 | POST | `/api/tags/` | Create a tag |
| 17 | GET | `/api/audit-logs/` | Audit logs filtered by actor and date range |

### Sample requests

**Create user**
```json
POST /api/users/
{ "first_name": "Aryam", "last_name": "Shrivastava", "email": "aryam@example.com", "phone": "+919876543210" }
```

**Create workspace**
```json
POST /api/workspaces/
{ "name": "Team Alpha", "owner": "<user_uuid>" }
```

**Add member**
```json
POST /api/workspaces/<workspace_uuid>/members/
{ "user": "<user_uuid>", "role": "editor" }
```

**Create a comment** (top-level, or pass `parent` to reply)
```json
POST /api/comments/
{ "document": "<document_uuid>", "author": "<user_uuid>", "content": "Looks good to me." }
```

**Create a tag** (duplicate name returns 409)
```json
POST /api/tags/
{ "name": "python", "actor": "<user_uuid>" }
```

**Create document**
```json
POST /api/documents/
{
  "title": "API Spec Draft",
  "content": "Initial draft for collaboration notes.",
  "status": "draft",
  "workspace": "<workspace_uuid>",
  "created_by": "<user_uuid>"
}
```

### Query parameters
- `GET /api/users/?search=&created_after=YYYY-MM-DD&created_before=YYYY-MM-DD`
- `GET /api/workspaces/?name=&is_active=true&owner=<uuid>&member=<uuid>&min_members=2&created_after=&created_before=`
- `GET /api/workspaces/{id}/members/?role=admin,editor&joined_after=YYYY-MM-DD&search=`
- `GET /api/comments/?document=<uuid>&author=<uuid>&search=&created_after=YYYY-MM-DD&created_before=YYYY-MM-DD`
- `GET /api/tags/?name=py`
- `GET /api/audit-logs/?actor=<uuid>&start=YYYY-MM-DD&end=YYYY-MM-DD&model_name=Comment&action=created`

### Error format
Every error returns JSON with an `error` message and the correct status code:
`400` validation, `404` not found, `409` conflict (e.g. duplicate workspace member).

---

## How the requirements are met

| Requirement | Where |
|---|---|
| UUID PKs, TextChoices, UniqueConstraint, M2M, self-FK | `core/models.py` |
| Workspace + admin member + AuditLog in one `transaction.atomic()` | `WorkspaceViewSet.create` |
| IntegrityError -> 409 on duplicate member | `WorkspaceViewSet._add_member` |
| DoesNotExist handled explicitly | `_get_workspace_or_404`, `_add_member`, `core/exceptions.py` |
| `annotate()` / `aggregate()` with Count | workspace detail, summary, document stats |
| `select_related` | workspace queryset, member list, comment list, audit log list |
| `values_list()` | `?member=` filter, summary breakdowns, parent-document check on comments |
| Custom validation | `UserSerializer` (email/phone), `WorkspaceSerializer` (name/owner), `CommentWriteSerializer` (content + same-document parent), `TagSerializer` (name) |
| SerializerMethodField | `full_name`, `member_count`, comment `replies`, tag `document_count` |
| Comment + AuditLog in one `transaction.atomic()` | `CommentViewSet.create` |
| Tag + AuditLog in one `transaction.atomic()`, duplicate name -> 409 | `TagViewSet.create` |
| Audit log list filters (`actor`, `timestamp__gte`, `timestamp__lte`) | `AuditLogViewSet` |
| Request logging middleware | `core/middleware.py`, registered in `settings.MIDDLEWARE` |
| post_save signal -> AuditLog | `core/signals.py`, connected in `CoreConfig.ready()` |

### Rollback demo
```
POST /api/workspaces/?simulate_failure=true
{ "name": "Rollback Test", "owner": "<user_uuid>" }
```
The workspace row is inserted, then an error is raised before the admin member is created.
The response shows `"workspace_exists_after_rollback": false`, and the console prints the ROLLBACK line.

---

## Demo video script (5–10 minutes)

Record the screen with the Postman app and the Django console both visible. Speak through these steps in order.

1. **Setup (30s).** Show `.env.example` (not the real `.env`), then `python manage.py runserver`. Point at a `[RequestLog]` line so the middleware is obvious before the first real call.
2. **User (30s).** `POST /api/users/` with a valid body. Then the invalid-email request and show the 400 `error` message.
3. **Atomic rollback (90s).** `POST /api/workspaces/?simulate_failure=true`. Show the 500 body with `"workspace_exists_after_rollback": false` and the console line `[Atomic] ROLLBACK`. Then create the workspace for real (201) and show the owner is already an admin member.
4. **Aggregation (60s).** `GET /api/workspaces/{id}/summary/`. Read out `document_count`, `member_count`, and `total_comments`.
5. **Comments (90s).** Create a document first (P3's `POST /api/documents/`, or a row inserted for the demo). `POST /api/comments/` as a top-level comment, then again with `parent` set to that comment's id. `GET /api/comments/?document={id}` and show the reply nested under `replies`. Send one reply whose parent belongs to a different document and show the 400.
6. **Tags (45s).** `POST /api/tags/` with `"name": "python"`. Repeat it and show the 409.
7. **Audit log from our own write (45s).** `GET /api/audit-logs/?actor={user_id}&start=2020-01-01&end=2030-12-31`. Show the `Comment` and `Tag` rows written in the same transaction as those creates. The console should already have printed `[Atomic] Comment ... and its AuditLog will commit together`.
8. **Audit log from the Document signal (60s, needs P3).** `PUT /api/documents/{id}/` to change the content. Then refresh `GET /api/audit-logs/?model_name=Document` and show a new row with `action` `updated`. Say that `signals.py` wrote it from `post_save`, using the create-vs-update flag captured in `pre_save`.
9. **Middleware recap (20s).** Scroll the console and point at method, path, status, and milliseconds on the requests you just sent.

Step 8 is the only part that waits on P3. Steps 1–7 can be recorded as soon as this branch is running.

---

## Screenshots

All endpoints were tested in Postman. Screenshots are in `docs/screenshots/`.

### Users
| Request | Screenshot |
|---|---|
| Create user (201) | ![Create user](docs/screenshots/users/0-create-user-201.png) |
| Create second user (201) | ![Create second user](docs/screenshots/users/01-create-second-user-201.png) |
| Create user, invalid data (400) | ![Invalid user](docs/screenshots/users/02-create-user-invalid-400.png) |
| Get user by ID (200) | ![Get user](docs/screenshots/users/03-get-user-200.png) |

### Workspaces
| Request | Screenshot |
|---|---|
| Create workspace, atomic (201) | ![Create workspace](docs/screenshots/workspaces/01-create-workspace-201.png) |
| Rollback demo (500) | ![Rollback](docs/screenshots/workspaces/02-rollback-500.png) |
| Get workspace with member count (200) | ![Get workspace](docs/screenshots/workspaces/03-get-workspace-200.png) |
| Add member (201) | ![Add member](docs/screenshots/workspaces/04-add-member-201.png) |
| Duplicate member (409) | ![Duplicate member](docs/screenshots/workspaces/05-duplicate-member-409.png) |
| List members (200) | ![List members](docs/screenshots/workspaces/06-list-members-200.png) |
| Workspace summary (200) | ![Summary](docs/screenshots/workspaces/07-summary-200.png) |

### Documents
| Request | Screenshot |
|---|---|
| Create document (201) | ![Create document](docs/screenshots/documents_ss/01_create_document.png) |
| List documents (200) | ![List documents](docs/screenshots/documents_ss/02_list_documents.png) |
| Update document (200) | ![Update document](docs/screenshots/documents_ss/03_update_document.png) |
| Get document versions (200) | ![Get document versions](docs/screenshots/documents_ss/04_get_version.png) |
| Get document stats (200) | ![Get document stats](docs/screenshots/documents_ss/05_document_stats.png) |
| Get document with non-existing document ID (404) | ![Get document with non-existing document ID](docs/screenshots/documents_ss/06_non-exixting_documentid.png) |

---

## Team
| Member | Responsibility |
|---|---|
| Aryam Shrivastava | Project setup, all models and migrations, middleware, Users and Workspaces APIs |
| Ishwari Kulkarni | Document API |
| Mukul Gharpure | Comments, Tags, and Audit Log APIs, Postman collection, demo script |
| Mandavi Srivastava | _to be updated_ |
