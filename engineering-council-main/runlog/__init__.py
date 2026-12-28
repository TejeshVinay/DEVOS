"""One verbose log file per project run: `<project dir>/logs/run-<timestamp>.log`.

  start(dir)    opens a new run log and traces every function call in our packages (arguments, result, time, errors)
  ensure(dir)   the same, but keeps the open log when the run is already writing to that project (the meeting and the build share one file)

Everything else in the code just uses `logging.getLogger(name)`: the file handler sits on the root logger, so every record anywhere lands in the file. A2A messages and
model requests log their full text at DEBUG (loggers `agent.msg` and `llm.io`). Keys are redacted. Nothing here imports the other packages."""

from runlog.run import current_path, ensure, start, stop

__all__ = ["current_path", "ensure", "start", "stop"]
