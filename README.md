# HiFlatmate

HiFlatmate helps people find rooms, flats, and flatmates in Bengaluru. This repository contains the customer-facing site, listing search, sign-in, and tenant and broker checkout.

## Business model

- **B2C for renters and flatmates.** People browse rental listings for free. HiFlatmate earns revenue from one-time payments for listing contact access and from Concierge, an assisted search service. [HiFlatmate landing page](https://hiflatmate.com/)
- **B2B for rental brokers.** HiFlatmate earns revenue from an annual plan with a lead allowance and from prepaid credits for contact unlocks. Brokers can work through the dashboard, export listings to Excel, or use the API. [HiFlatmate for Brokers landing page](https://hiflatmate.com/brokers/)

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
