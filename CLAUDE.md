<!-- donelog:start -->
## Task log (donelog)

This project records the work done by AI agents with donelog.
Use the `donelog` MCP tools every time you change files, even for a small change.
Do these steps in this order:

1. **Check first.** Before your first change in a session, call
   `list_unverified_tasks`. For each done task it returns, look at the code (and
   run the tests, if any) to see whether the work is really finished, and report
   it with `verify_task`. If it is not finished, use `"not_done"`, tell the user
   what is wrong, and ask for permission before fixing it.
2. **Start.** Call `add_task` with `status: "in_progress"`, a short title (60
   characters or fewer) and a one-line summary of the plan. If the work is
   already a `todo` task, set that task to `"in_progress"` with `update_task`
   instead of adding a new one.
3. **Finish.** Call `update_task` with `status: "done"` and a summary of what you
   did as 3 to 5 bullet points.

Also:

- If one request contains several pieces of work, record each one as a separate task.
- Put the files you created or changed in `files`, and a few keywords in `tags`.
- When you are given a requirements document or a list of things to do, split it
  into tasks, show the list first, and register it with `add_todo_tasks` only
  after the user agrees.
- When asked whether something is done, use `search_tasks` or `list_tasks` and
  answer only from the recorded tasks.
<!-- donelog:end -->
