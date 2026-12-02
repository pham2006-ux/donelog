<!-- donelog:start -->
## Task log (donelog)

This project records the work done by AI agents with donelog.
Use the `donelog` MCP tools every time you work:

- When you start a piece of work, call `add_task` with `status: "in_progress"`,
  a short title (60 characters or fewer) and a one-line summary of the plan.
- When you finish it, call `update_task` with `status: "done"` and a summary of
  what you did as 3 to 5 bullet points.
- If one request contains several pieces of work, record each one as a separate task.
- Put the files you created or changed in `files`, and a few keywords in `tags`.
- When asked whether something is done, use `search_tasks` or `list_tasks` and
  answer only from the recorded tasks.
<!-- donelog:end -->
