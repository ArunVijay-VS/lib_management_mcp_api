This is the sample readme file for the library management project using AIDLC 
This is placed in the api repo 

## Library Books API

Lets the librarian add, update, list, search and review book records. It runs only on your own computer.

### Install

Needs Python 3.13 or later and [uv](https://docs.astral.sh/uv/).

```
uv sync
```

### Test

```
uv run pytest
uv run ruff check
uv run ruff format --check
uv run mypy
```
