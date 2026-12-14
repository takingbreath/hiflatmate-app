# HiFlatmate

HiFlatmate helps people find rooms, flats, and flatmates in Bengaluru. This repository contains the customer-facing site, listing search, sign-in, and tenant and broker checkout.

## Local preview

From the repository root, use Python 3.12 and run the following commands.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python tests/preview.py
```

Open [the local preview](http://127.0.0.1:8765/). It uses synthetic listings. The checkout tests use fake payment providers.

## Tests

```sh
.venv/bin/python -m pytest -q hfapi hfsite
npm --prefix tests ci --ignore-scripts
npm --prefix tests test
```

## Commit history

This copy preserves the original commit dates. Some entries are labeled “development checkpoint” because private material was removed from their files or commit messages.
