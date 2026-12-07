# Reknit

A visual learning workspace. Give it a topic or a page of notes, and it turns the idea into a diagram, an illustration, a mind map or a short animation that you can save, organise and come back to later.

I built Reknit because my own notes kept turning into a place where ideas went to be forgotten. Rereading three pages to recover one concept is slow, and most of the time I didn't bother. I wanted revisiting an old idea to take ten seconds and feel closer to looking at a picture than to studying.

**[Try the live demo →](https://surabhisonkar.github.io/Reknit-ALearningDashboard/)**

No sign-up needed: you start as a demo user with a sample library. The demo runs entirely in your browser, so AI responses are simulated and anything you create stays in that browser. A *Reset demo* button puts the sample library back.

![Reknit landing page: "Turn your notes into visual concepts that actually stick"](screenshots/landing.png)

**Contents:** [What it does](#what-it-does) · [How it works](#how-it-works) · [Tech stack](#tech-stack) · [Running it locally](#running-it-locally) · [API](#api) · [Project layout](#project-layout) · [Tests](#tests) · [CI/CD](#cicd) · [Status](#status)

## What it does

The screenshots below come from the demo build, with its banner hidden. The sample library is hand-written, and the draft and the Spark answer are the demo's simulated output, not responses from a live model.

### One note, four kinds of visual

Different ideas want different shapes, so you choose the form from the dropdown on the Visualize button. Here are the same four lines of notes, drawn each way:

| Structured diagram | Illustration |
| --- | --- |
| ![Water cycle notes beside a flowchart of evaporation, condensation, precipitation and collection](screenshots/visual-diagram.png) | ![Water cycle notes beside a labelled picture with numbered callouts and a key](screenshots/visual-illustration.png) |

| Mind map | Animation |
| --- | --- |
| ![Water cycle notes beside a mind map with branches and leaves](screenshots/visual-mindmap.png) | ![Water cycle notes beside a storyboard player showing scene two of five and a list of scenes](screenshots/visual-animation.png) |

- **Structured diagram.** The model writes Mermaid code and the app draws it as SVG, so every label and arrow is real text.
- **Illustration.** The model writes a detailed image prompt, Qwen-Image draws the picture with no text in it, and the app adds the labels and explanations on top as SVG. That keeps the words sharp and correctly spelled.
- **Mind map.** The model picks the main concept and its subtopics and returns them as a tree. React Flow draws it and ELK.js lays it out.
- **Animation.** The model writes a 4-8 scene storyboard with on-screen elements, timing and transitions. A scene can name a layout (steps, cycle, compare, before/after, focus) instead of placing every element by hand. Remotion renders it to an MP4 stored in S3, and the same composition plays live in the app when there is no MP4.

### Capture

Type a topic, or paste your own notes. If you only have a topic, Reknit can first write an explanation with the idea itself, an analogy and a worked example, and you can visualize either that or your own notes.

The visual comes back as a draft that you can save, regenerate or throw away. Nothing is stored until you save it.

| Pick a form | Review the draft |
| --- | --- |
| ![Capture form with a topic and notes, and the Visualize menu open on four options](screenshots/capture-picker.png) | ![Draft diagram of the cache-aside pattern with Discard, Regenerate and Save to library buttons](screenshots/capture-draft.png) |

### Make it yours

A generated visual is a starting point, so you can change it.

Mind maps are fully editable: expand, collapse, rename, add, delete and drag branches around, then save the result as a new version of the concept. Diagrams can open their Mermaid source next to the picture, which redraws as you type. Diagram edits are for trying things out and aren't saved yet.

| Edit a mind map | Try out a diagram's source |
| --- | --- |
| ![BFS vs DFS mind map with Add branch, Delete, Expand all, Collapse all and Tidy layout buttons](screenshots/mindmap-edit.png) | ![Merge sort diagram with its Mermaid source open in an editor beside it](screenshots/diagram-edit.png) |

### Library and concept view

Saved concepts live in folders with search, and each folder gets a colour from the palette or one you pick yourself. Regenerating a concept adds a new version instead of overwriting the old one, so you can flip back through earlier attempts.

Opening a concept shows the visual along with a few things around it:

- **A sidebar** with your folders and concepts, so you can move between them without going back to the library.
- **Connects to**, which lists the saved concepts closest in meaning, across folders. It is built on embeddings of your own library, so the links are between things you have actually learned.
- **Notes** saved from Spark chats.
- **Source notes**, the text the visual was made from.

| Library | Concept |
| --- | --- |
| ![Library with folder tabs, a search box and concept cards](screenshots/library.png) | ![Concept page with a folder sidebar, a TLS handshake diagram, a related concept, a saved note and source notes](screenshots/concept.png) |

### Spark

Spark is the review feed: a swipeable stream of your saved concepts, shuffled or limited to one folder, with a couple of quick games mixed in. Each card shows only the title first, so you try to recall the idea before you tap to reveal it. A revealed card can be read aloud or lead you to related concepts.

| Recall | Reveal |
| --- | --- |
| ![Spark card showing only the title and a Tap to reveal button](screenshots/spark-teaser.png) | ![Spark card with the diagram revealed and narration, related and deep-dive buttons](screenshots/spark-reveal.png) |

If something still doesn't make sense, ask. You can save a useful answer as a note on the concept, or turn the chat into a new visual. In the demo, as shown here, the answer comes from a template.

![Ask sheet open over a Spark card, with a question about the TLS handshake and Save as note, Make a visual and Discard buttons](screenshots/spark-ask.png)

### On a phone

The layout works on small screens. The concept sidebar becomes a slide-in drawer, and Spark supports swipe gestures.

![Library, a mind map and a revealed Spark card on a phone-sized screen](screenshots/mobile.png)

## How it works

```mermaid
flowchart LR
    UI[React SPA] -->|JWT| API[Spring Boot API]
    UI <-->|Hosted UI, PKCE| COG[Cognito]
    API --> DB[(MySQL)]
    API --> REDIS[(Redis)]
    API -->|enqueue job| SQS[[SQS]]
    SQS --> W[Worker]
    W --> LLM[Claude / Gemini / OpenAI / Qwen-Image]
    W -->|storyboard| R[Animation renderer]
    W --> S3[(S3)]
    W --> DB
    UI -.->|poll job status| API
    UI -.->|presigned URL| S3
```

The backend is one Spring Boot codebase that runs as two processes. The API process handles requests and never calls an AI provider. Anything that needs a model becomes a job row and an SQS message, the request returns `202 Accepted`, and the browser polls `GET /api/jobs/{id}` until the job finishes. A second process, started with the `worker` profile, consumes the queue and does the slow work. A model call that hangs for a minute cannot tie up a request thread, because the request threads live in a different process.

A few decisions that shaped the rest of the code:

- **Providers sit behind interfaces.** Text, image and embedding generation each have their own interface and an ordered fallback chain set by environment variable (`TEXT_PROVIDER_ORDER=claude,gemini`). Every provider has its own retry policy and circuit breaker through Resilience4j. Adding a provider means writing one adapter class and registering one bean.
- **Model output is never trusted as-is.** The model returns JSON that is parsed into a typed payload (`MindMapPayload`, `DiagramPayload`, `AnimationPayload`, `ImagePayload`) and validated before it is stored or returned. The frontend renders that stable shape and never sees raw model output. Your own mind map edits go through the same checks.
- **One animation composition, two places.** The Remotion composition lives in `packages/storyboard` and is shared by the frontend player and the render service, so a storyboard looks the same live in the browser as it does in the MP4. The renderer is optional.
- **Retrieval runs on the server, in MySQL.** Embeddings are stored as JSON arrays and ranked by cosine similarity in application code. MySQL has no vector type, and at the size of one person's library this is fast enough. The lookup is a single method on `RetrievalService`, so moving to a vector store later would not touch its callers.
- **Ownership is part of the query.** Every lookup is scoped by user id (`findByIdAndUserId`). Asking for someone else's concept returns the same 404 as asking for one that does not exist.
- **Rate limits follow the user.** Bucket4j buckets are stored in Redis and keyed by user id instead of IP address, so the limit holds across instances.
- **Accounts can be deleted properly.** A deletion request starts a grace period (30 days by default) during which it can be cancelled. After that a scheduled job removes the user row and the foreign keys cascade through everything else.

## Tech stack

| Layer | What |
| --- | --- |
| Frontend | React 19, Vite, Tailwind CSS 4, React Router 7 |
| Visuals | Mermaid, React Flow, ELK.js, Remotion |
| Backend | Java 21, Spring Boot 4.1, Spring Security (OAuth2 resource server), Spring Data JPA |
| Data | MySQL 8 with Flyway migrations, Redis |
| AWS | Cognito (auth), SQS (job queue), S3 (generated images and animation MP4s) |
| AI | Anthropic Claude, Google Gemini, OpenAI, Qwen-Image |
| Resilience | Resilience4j (retry, circuit breaker), Bucket4j (rate limiting) |
| Testing | JUnit 5 for the backend, Playwright scripts for end-to-end checks |

Sign-in uses the Cognito Hosted UI with the Authorization Code + PKCE flow. I wrote that flow against the Web Crypto API instead of pulling in Amplify. Tokens are kept in `sessionStorage`, so closing the tab signs you out.

## Running it locally

If you only want to look around, [demo mode](#demo-mode-no-backend) needs nothing but Node.

For the full app you will need:

- Java 21 and Maven
- Node 22
- MySQL 8 and Redis (on Windows, Memurai works as the Redis server)
- An AWS account with a Cognito user pool and a public app client (no client secret), a standard SQS queue with a dead-letter queue, and a private S3 bucket
- A Gemini API key. Gemini alone is enough to run everything. Claude, OpenAI and Qwen-Image keys are optional.

### Backend

The backend reads all of its configuration from environment variables. There is a PowerShell template to start from:

```powershell
cd backend
copy set-env.example.ps1 set-env.ps1    # fill in your values; this file is gitignored
. .\set-env.ps1
mvn test
mvn spring-boot:run                     # API on port 8080
```

Then start the worker in a second terminal:

```powershell
. .\set-env.ps1
$env:SPRING_PROFILES_ACTIVE = "worker"
mvn spring-boot:run                     # worker on port 8081
```

On macOS or Linux, export the same variables in your shell and run `SPRING_PROFILES_ACTIVE=worker mvn spring-boot:run` for the worker. Flyway creates the schema the first time the API starts.

Both processes need to be running. Without the worker, jobs are accepted and then sit in `PENDING`.

### Frontend

```bash
cd frontend
cp .env.example .env.local    # API base URL and Cognito app client settings
npm ci
npm run dev                   # http://localhost:5173
```

Every `VITE_*` value is compiled into the browser bundle, so only public client settings belong in that file.

### Animation renderer (optional)

Without this service, animations still play live in the browser. To get MP4s, see [`animation-renderer/README.md`](animation-renderer/README.md):

```bash
cd animation-renderer
npm install
npm start                     # then set ANIMATION_RENDERER_URL=http://localhost:3100 for the worker
```

### Demo mode (no backend)

```bash
cd frontend
npm ci
npm run dev:demo              # or: npm run build:demo
```

`VITE_DEMO_MODE=true` (set in `frontend/.env.demo`) builds a version that needs no backend, database or Cognito:

- **Mock API.** [Mock Service Worker](https://mswjs.io) intercepts the app's `fetch` calls in the browser and answers them on the same routes, status codes and JSON shapes as the Spring Boot API (`src/mocks/handlers.js`). The `src/api` modules and every page run unchanged.
- **Simulated jobs.** Explain, Visualize, Regenerate and Spark's Ask return `202` and finish after a second or two of polling, like the real queue. Their output is built from your topic and notes in the same payload shapes the worker validates (`src/mocks/simulatedAi.js`).
- **Saved in the browser.** The sample library (`src/mocks/seed.js`) and your edits live in `localStorage`, so they survive a refresh until you press *Reset demo*.
- **Stubbed sign-in and storage.** Visitors start signed in as a demo user, and generated images come from local object URLs instead of presigned S3 links.

### Configuration

The variables you are most likely to touch. The full set, with defaults, is in [`backend/src/main/resources/application.yml`](backend/src/main/resources/application.yml).

| Variable | Purpose |
| --- | --- |
| `COGNITO_ISSUER_URI` | User pool issuer, used to validate JWTs |
| `DB_URL`, `DB_USERNAME`, `DB_PASSWORD` | MySQL connection |
| `REDIS_HOST`, `REDIS_PORT` | Rate limiter storage |
| `GENERATION_QUEUE_URL`, `GENERATION_DLQ_URL` | SQS job queue and its dead-letter queue |
| `ARTIFACTS_BUCKET` | S3 bucket for generated images and animation MP4s |
| `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `DASHSCOPE_API_KEY` | Provider keys. Only the providers named in the order variables need one. `DASHSCOPE_API_KEY` is for Qwen-Image. |
| `ANIMATION_RENDERER_URL` | Optional. The Remotion render service in [`animation-renderer/`](animation-renderer/README.md). Without it animations play live in the browser instead of as an MP4. |
| `TEXT_PROVIDER_ORDER`, `VISUAL_PROVIDER_ORDER`, `EMBEDDING_PROVIDER_ORDER` | Fallback order for each capability |
| `CORS_ALLOWED_ORIGINS` | Allowed frontend origins, comma separated |
| `RELATED_TOP_K`, `RELATED_MAX_DISTANCE` | How many related concepts to show, and how close they must be |

## API

Every route needs a Cognito access token as a bearer token.

| Method | Route | What it does |
| --- | --- | --- |
| `POST` | `/api/jobs/explain` | Queue an explanation for a topic |
| `POST` | `/api/jobs/visualize` | Queue a visualization. Without a `conceptId` it produces a draft; with one it adds a new version. |
| `GET` | `/api/jobs/{id}` | Job status and result |
| `POST` | `/api/concepts` | Save a draft as a concept |
| `GET` | `/api/concepts`, `/api/concepts/{id}` | List and read concepts |
| `PATCH`, `DELETE` | `/api/concepts/{id}` | Update or delete a concept |
| `GET` | `/api/concepts/{id}/versions`, `/api/concepts/{id}/versions/{version}` | Version history, and one past version |
| `PUT` | `/api/concepts/{id}/visualization` | Save your own edit of a mind map as the next version (no AI call) |
| `GET` | `/api/concepts/{id}/related` | Nearest saved concepts |
| `GET` | `/api/concepts/spark-feed` | Concepts for a Spark session |
| `POST` | `/api/concepts/{id}/ask` | Ask a question about a concept |
| `POST` | `/api/concepts/{id}/notes/from-chat` | Turn a chat answer into a note |
| `GET`, `DELETE` | `/api/concepts/{id}/notes` | List notes, delete one |
| `PUT` | `/api/concepts/{id}/folder` | Move a concept to a folder |
| `GET`, `POST`, `PATCH`, `DELETE` | `/api/folders` | Manage folders |
| `GET` | `/api/artifacts/{id}` | Presigned URL for a generated image or MP4 |
| `GET`, `DELETE` | `/api/account` | Account details, request deletion |
| `PUT` | `/api/account/profile` | Update your profile |
| `POST` | `/api/account/cancel-deletion` | Cancel a pending deletion |

## Project layout

```
backend/                      Spring Boot service (API and worker)
  src/main/java/.../
    concept/                  concepts, drafts, versions, notes, Spark feed sampling
    folder/                   folders and colour assignment
    generation/               jobs, pipelines, prompts, providers, validation, edits
    rag/                      embeddings and related-concept retrieval
    storage/                  S3 artifacts
    security/, ratelimit/     Cognito user provisioning, Redis rate limiter
    user/                     account and data deletion
    web/                      controllers, DTOs, error handling
  src/main/resources/db/migration/   Flyway migrations
  docs/design/                design notes for individual features
frontend/                     React app
  src/
    pages/                    one component per route
    features/                 capture, generate, library, showcase, spark, workspace
    api/, domain/             HTTP clients and response mappers
    auth/                     Cognito PKCE flow and session handling
    mocks/                    demo mode: mock API, simulated AI, sample library
    shared/                   UI primitives, hooks, narration
  scripts/                    end-to-end verification scripts
animation-renderer/           Node service that renders animation storyboards to MP4 with Remotion
packages/storyboard/          Remotion composition shared by frontend/ and animation-renderer/
```

## Tests

```bash
cd backend && mvn test
cd frontend && npm run lint && npm run build
```

The backend has about 160 unit tests covering payload validation, provider fallback, prompt building, similarity ranking, folder rules, mind map edits and the save and versioning flows. None of them call a real AI provider.

The scripts in `frontend/scripts/` are end-to-end checks that drive the real UI with Playwright against a running backend. They create and delete real data, so run them with a separate test account. Each script explains its setup at the top of the file.

## CI/CD

Four GitHub Actions workflows live in `.github/workflows/`. Each runs only when its part of the repository changes.

**Backend** compiles the service and runs the tests against MySQL 8 and Redis 7 service containers, then scans the dependencies with OWASP Dependency-Check. On `main`, once the tests pass, it builds the Docker image and pushes it to GitHub Container Registry as `ghcr.io/<owner>/reknit-backend`, tagged `latest` and with the commit SHA. This needs no configuration.

**Animation renderer** builds the render service's image and checks that it works: the container starts, answers `/health` and turns a two-scene storyboard into an MP4. On `main` it then pushes the image as `ghcr.io/<owner>/reknit-animation-renderer`. This also needs no configuration.

**Frontend** lints, builds and runs `npm audit` against production dependencies. On `main` it then rebuilds with the real client settings and uploads the site to S3. The deploy job is skipped until these repository variables exist (Settings → Secrets and variables → Actions → Variables):

| Variable | Purpose |
| --- | --- |
| `AWS_DEPLOY_ROLE_ARN` | IAM role the workflow assumes through GitHub OIDC. Setting it switches the deploy on. |
| `AWS_REGION` | Region of the bucket |
| `FRONTEND_BUCKET` | S3 bucket that serves the site |
| `CLOUDFRONT_DISTRIBUTION_ID` | Optional. Invalidates `index.html` after an upload. |
| `VITE_API_BASE_URL` and the four `VITE_COGNITO_*` values | The same settings as `frontend/.env.example` |

The role needs `s3:ListBucket`, `s3:PutObject` and `s3:DeleteObject` on the bucket, plus `cloudfront:CreateInvalidation` if you use CloudFront. No AWS keys are stored in GitHub.

**Demo site** builds the frontend in demo mode and publishes it to GitHub Pages on every push to `main` that touches `frontend/` or `packages/storyboard/`. It sets Vite's `base` to `/<repo>/` and copies `index.html` to `404.html`, so deep links such as `/library` still load on refresh. It needs Pages turned on once, with the source set to GitHub Actions (Settings → Pages).

## Status

Reknit is a personal project and still in development. Capture, all four kinds of visual, the library, folders, versioning, related concepts and Spark work end to end. Some things are not finished:

- The two games in Spark are placeholders.
- A "due for review" mode based on review history is planned but not built.
- Diagram source edits can be previewed but not saved. Only mind map edits are saved as new versions.
- There is no infrastructure-as-code yet. The AWS resources are created by hand, and the Docker images are published but not yet rolled out automatically.
- Narration uses the browser's built-in speech synthesis.

## Author

Built by Surabhi Sonkar ([@Surabhisonkar](https://github.com/Surabhisonkar)). If you try it and something breaks or feels off, I'd be glad to hear about it in an issue.
