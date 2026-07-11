# Deliberately present: this makes backend/mcp a *regular* package so it
# wins import resolution over the PyPI "mcp" distribution (pulled in as a
# transitive dependency of docling). Without this file, backend/mcp is only
# a namespace package, and Python prefers site-packages' regular "mcp"
# package - which silently breaks every `from mcp.google_calendar...` import
# in this app.
