# CLAUDE.md

This file gives coding agents a fast project overview and the local rules for working in this repository.

## Project Overview

This is a social-post rewrite and content generation web app. The main workflow is:

1. User pastes a social platform link or manually enters extracted content.
2. Backend normalizes the source into `ExtractedPost`.
3. User can edit the extracted title, body, tags, and image links in the UI.
4. Backend sends the edited content through the rewrite pipeline.
5. The app generates multiple rewritten post variants and image prompts.
6. The image service calls configured image2 APIs: `/v1/images/generations` for text-to-image and `/v1/images/edits` for image-to-image replication.

The app is designed as a portfolio/resume project, so changes should be beginner-readable and easy to explain.

## Important Local Rules

- After backend or `.env` changes, restart the FastAPI server.
- Do not hard-code API keys in Python or frontend files.
- Keep real secrets only in `.env`; `.env` is gitignored.
- Prefer small, focused changes over broad refactors.
- Keep user-facing behavior explicit: if an API fails, show the real failure reason instead of silently falling back.
- After completing code tasks, include a learning summary suitable for beginner study notes.

## Required Final Summary Format

When finishing a coding task, explain:

1. What was implemented
2. Technologies used, with beginner-friendly explanations
3. Problems encountered
4. How they were solved
5. What the user should learn from this task
6. Possible next optimizations

Also clearly state any requirement that could not be achieved and how it would be achieved.

## Tech Stack

- Backend: Python, FastAPI, Pydantic
- Frontend: plain HTML, CSS, JavaScript
- Background jobs: in-memory Python job dictionaries and browser polling
- LLM providers: n8n webhook by default, with DeepSeek, Claude, and mock provider support
- Image generation: direct image API integration through `backend/image_service.py`
- Content rules: `.claude/skills/social-post-clone/reference/` is the single source of truth for prompt and schema definitions

## Key Files

- `backend/app.py`: FastAPI routes and static frontend hosting.
- `backend/config.py`: reads `.env` and exposes runtime configuration.
- `backend/models.py`: Pydantic request and response models.
- `backend/pipeline_jobs.py`: full pipeline job orchestration for extract, rewrite, and image generation.
- `backend/image_service.py`: builds image prompts and calls image generation APIs.
- `backend/skill_runtime.py`: reads the social-post-clone skill prompt and schemas.
- `backend/llm/`: LLM provider implementations.
- `backend/scrapers/`: platform extraction logic and scraper factory.
- `frontend/index.html`: page structure.
- `frontend/app.js`: browser logic, API calls, polling, and rendering.
- `frontend/style.css`: UI styling.
- `.claude/skills/social-post-clone/reference/prompt_template.md`: rewrite prompt rules.
- `.claude/skills/social-post-clone/reference/extraction_schema.json`: extracted input schema.
- `.claude/skills/social-post-clone/reference/output_schema.json`: generated post schema.

## Run Commands

Use the project virtual environment on Windows:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

Open:

```text
http://127.0.0.1:8000/
```

Health check:

```powershell
Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/health" -UseBasicParsing
```

Syntax check:

```powershell
.\.venv\Scripts\python.exe -m py_compile backend\config.py backend\image_service.py backend\pipeline_jobs.py
```

## Environment Configuration

The project reads `.env` at backend startup. Restart the backend after changing it.

Current image API shape:

```env
IMAGE_GENERATION_API_URL=https://zexapi.com/v1/images/generations
IMAGE_EDIT_API_URL=https://zexapi.com/v1/images/edits
IMAGE_GENERATION_API_KEY=sk-...
IMAGE_GENERATION_MODEL=image2
IMAGE_GENERATION_SIZE=1024x1792
IMAGE_GENERATION_TIMEOUT=180
```

Image generation now uses the direct image API URLs. `N8N_IMAGE_WEBHOOK_URL` is no longer used for the image step.

## zexapi image2 Notes

zexapi image2 is called through two JSON APIs:

```text
POST https://zexapi.com/v1/images/generations  # 图片高仿 / 文生图
POST https://zexapi.com/v1/images/edits        # 图片复刻 / 图生图
```

The request body is built per prompt:

```json
{
  "model": "image2",
  "prompt": "...",
  "size": "1024x1792",
  "image": [
    "https://example.com/reference-1.jpg",
    "https://example.com/reference-2.jpg"
  ]
}
```

For `high_fidelity`, the backend calls `IMAGE_GENERATION_API_URL` and does not send `image`. For `replicate`, the backend calls `IMAGE_EDIT_API_URL`, fills `image` from the edited `ExtractedPost.images` and `video.cover`, and prompts the API to preserve the original subject while changing only angle, lighting, composition, and filter. `backend/image_service.py` also abstracts sensitive sports/person prompts into a fictional athlete prompt before calling the image API, because prompts containing real athletes, teams, competitions, or copyrighted references may be rejected by the API.

## Common Debugging

- Page says `等待图片API`: inspect `/api/pipeline/jobs/{jobId}` and check `image_error`.
- `image_workflow: true` in `/api/health`: backend has read an image API configuration.
- `api_ready: false`: image generation did not return usable image URLs.
- HTTP 400 with copyright text: prompt likely mentions real people, real teams, competitions, logos, or copyrighted content. Use safer fictional wording.
- HTTP 401: API key is invalid or not authorized.
- If `.env` was changed but behavior did not change, restart the backend.

## Current Design Constraint

Generated copy may mention real events or public figures, but image prompts sent to the image API should avoid real-person likeness, team logos, event marks, copyrighted characters, and recognizable brand marks.
