# Dhoop

**Know before you step out.** Hour-by-hour winter fog, cold and wet risk for the people who
work outside in north India, with a shift planner that answers the question they actually ask:
*is 6 am safe, or should I start at 10?*

Built for **AWS Winter Hacks 2026** (WeMakeDevs with AWS Builder Center), 17 to 20 December 2026.
Demo video (1:51): https://youtu.be/Mc1lT0S-D6A

![Dhoop home](docs/home.png)

## The problem

Every December and January, fog closes in over the Gangetic plain. Trains run hours late, two
trains collide because nobody can see the signal, and the people who cannot stay home are the
ones on two wheels: delivery riders, vendors, guards, site workers. A temperature forecast does
not help them. What they need is one sentence at 5 am: *the fog is going to sit until 9, ride
after that.*

Dhoop gives that sentence, for ten cities, for the next 48 hours, and then lets the worker
re-score the same forecast for their own job and their own health.

## What it does

- **City board** - ten cities across the winter fog belt, each with the current verdict and how
  many hours in the next 48 are in the avoid band.
- **48-hour strip** - one bar per hour, height and colour from the risk score, with the reason
  for any bad hour on hover.
- **Shift planner** - enter your hours and your job. The same forecast is re-weighted for a rider,
  a site worker, a vendor or a guard, and for asthma, a heart condition or age. It returns the
  worst hour, the best two-hour window inside the shift, and a plain sentence.
- **Evening advisory** - the message the ingest job publishes to SNS when tomorrow morning is bad.
- **Test the model** - sliders for temperature, dew point, wind, visibility and hour, scored by the
  same code the forecast goes through, so the model can be inspected instead of trusted.

![Shift planner](docs/planner.png)

## How the score is built

Three hazards, each a pure function of one forecast row (`app/risk.py`):

| Hazard | Signals | Why |
| --- | --- | --- |
| Fog | dew-point depression, wind, visibility, hour of day | Radiation fog forms when the air is within ~2 C of its dew point, wind is under ~10 km/h and the night is long. Visibility, when the forecast carries it, gets the largest single weight as ground truth. Fog is a dawn phenomenon, so the score is damped hard after 11 am. |
| Cold | apparent temperature, wind over 15 km/h | Apparent temperature already includes wind chill; strong wind is penalised again because it strips the warm layer off skin and out of clothing. |
| Wet | rain amount and probability | Small weight for most jobs, larger where stock or a phone has to stay dry. |

Hazards are combined with per-job weights, then a health sensitivity can only *raise* the hazard
it names (an additive boost, never a re-weighting, so a chest condition cannot quietly lower your
cold score). Bands: safe under 0.36, caution to 0.62, avoid above.

Every hour also carries a confidence level, derived from forecast lead time and from whether
visibility was in the forecast at all. An hour 30 hours out is a planning hint, not a promise, and
the page says so.

### Calibration

The bands are checked against real mornings from the Open-Meteo archive rather than invented
(`python -m scripts.calibrate`):

| Days | What they were | Worst dawn hour | Result |
| --- | --- | --- | --- |
| Delhi, 13-15 Jan 2025 | dense fog and cold wave | 0.97, avoid | 29 hours avoid, 31 safe |
| Delhi, 29-31 Dec 2025 | late December fog | 0.94, avoid | 29 avoid, 30 safe |
| Lucknow, 13-15 Jan 2025 | dense fog | 0.95, avoid | 29 avoid, 30 safe |
| Delhi, 18-19 Nov 2025 | mild, should be quiet | 0.53, caution | 0 avoid, 27 safe |

A known bad morning lands deep in the avoid band, and a mild November day never reaches it.

## Where AWS fits

```
EventBridge (rate 1 hour)
        |
        v
  Ingest Lambda  --->  Open-Meteo hourly forecast (free, no key)
        |                     |
        |                     v
        |            score each hour (app/risk.py)
        v
   DynamoDB table  <---- one item per city-hour, one advisory per city-night
        ^
        |  Query by city
  API Lambda (FastAPI + Mangum)
        ^
        |
  API Gateway HTTP API
        ^
        |
  Browser (static page, S3 bucket in the template)
        ^
        |
  SNS topic  <---- Ingest Lambda publishes when tomorrow morning is in the avoid band
```

- **DynamoDB** - single table, `pk=CITY#<slug>`, `sk=HOUR#<iso>` or `ADVISORY#<date>`. One Query per
  city is the only read pattern the app has.
- **Lambda** - two functions: the scheduled ingest, and the API behind API Gateway HTTP API.
- **EventBridge** - hourly refresh, `rate(1 hour)` in `template.yaml`.
- **SNS** - the warning channel; the ingest publishes only when a morning is actually bad.
- **S3** - static hosting for the page (website configuration and public-read policy in the template).
- **API Gateway HTTP API** - the front door, with CORS so the S3-hosted page can call it.

Everything is in `template.yaml` (AWS SAM). No paid service is used: DynamoDB on-demand, Lambda and
SNS all sit inside the free tier, and the forecast source needs no key.

## Run it locally (no AWS account)

```bash
pip install -r requirements.txt -r requirements-dev.txt
./scripts/dev.sh            # moto on :5000, table created, ten cities loaded, app on :8000
```

`moto` stands in for DynamoDB, so the same `boto3` calls run against a local endpoint. Open
<http://localhost:8000>.

```bash
python -m pytest -q         # 17 tests: model behaviour, API contract, DynamoDB round trip
./scripts/refresh.sh        # re-run the ingest against the local endpoint
```

## Deploy to AWS

```bash
sam build
sam deploy --guided          # creates the table, both functions, the topic, the API and the bucket
aws s3 sync web/ s3://<SiteBucket> --delete
```

The SAM template outputs the API URL, the table name, the topic ARN and the site bucket.

## Layout

```
app/risk.py        the model: fog, cold, wet, shift planning, advisory text
app/forecast.py    Open-Meteo fetch and parse (no key, no SDK)
app/store.py       DynamoDB single-table access
app/ingest.py      scheduled job: fetch, score, store, publish
app/api.py         FastAPI app: cities, city detail, plan, simulate
app/cities.py      the ten cities and their coordinates
lambda/            Mangum handler for API Gateway
web/               the page: index.html, styles.css, app.js, no framework, no CDN
tests/             model and API tests, moto-backed
scripts/           dev.sh, refresh.sh, shots.py (screenshots via Playwright)
template.yaml      SAM template: DynamoDB, Lambda x2, HTTP API, SNS, S3, EventBridge
```

## Data and limits

- Forecast: [Open-Meteo](https://open-meteo.com/) hourly API, free and keyless. Visibility is not
  always returned for every grid cell, which the confidence label reflects.
- Ten cities, city centres, 48 hours. Adding a city is one row in `app/cities.py`.
- The weights are engineering judgement from published fog and wind-chill criteria, not a
  calibrated epidemiological model. `docs/writeup.md` says so plainly, and the sandbox exists so
  anyone can check the behaviour against their own morning.
- This is a planning aid. It does not replace an official weather warning.

## AI tools used

Built with Claude (Sonnet, via arena.ai) for architecture and model review, and Gemini for a
second-opinion review of the scoring change, alongside the agent that wrote and tested the code.
The write-up lists exactly what each one changed.

## Licence

MIT.
