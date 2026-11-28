"""Background jobs.

Jobs run in the API process with FastAPI's built-in ``BackgroundTasks``: a router
schedules a job with ``background_tasks.add_task(job, id)`` and the job runs after
the response has been sent. The request's DB session is closed by then, so every
job opens its own session with ``api.core.db.async_session_factory``.

Progress is stored in the database (``materials.status``,
``canvas_connections.import_status``), so the frontend polls it and a job left
unfinished by a restart is picked up again by ``recover_unfinished_jobs`` on startup.
"""
