# Dhoop - submission write-up

**AWS Winter Hacks 2026 · solo entry · Mahesh Thakur**

Repo: https://github.com/ursthakurmahesh/dhoop
Demo video: https://youtu.be/Mc1lT0S-D6A

## The problem

For six weeks every winter, the Indo-Gangetic plain disappears. Fog closes the roads, trains run
hours late, and the people who cannot stay home are the ones on two wheels: delivery riders,
street vendors, security guards, site workers. A weather app tells them it is 8 degrees. It does
not tell them the thing they actually need at 5 am, which is whether the next two hours are safe
and when the fog lifts.

Dhoop answers that in one sentence, for ten cities, hour by hour, for the next 48 hours. It then
re-scores the same forecast for the job the person actually does, because fog is a visibility
problem for a rider and a commute problem for a site worker, and cold is a different problem again.

## The build

- **The model** (`app/risk.py`) scores three hazards per hour: fog from dew-point depression, wind
  and forecast visibility; cold from apparent temperature plus a wind penalty; wet from rain amount
  and probability. They are combined with a noisy-or so a single hazard can reach *avoid* on its
  own, then banded into safe, caution and avoid. Each hour also carries a confidence label derived
  from forecast lead time and whether visibility was in the forecast at all.
- **The shift planner** takes start and end times, a job and a health sensitivity, and returns the
  worst hour, the best two-hour window inside the shift, and a plain-language sentence.
- **The page** is plain HTML, CSS and JS with no framework and no CDN, so it loads on a bad
  connection. It includes a sandbox that scores a made-up morning with the same code, so the model
  can be inspected rather than trusted.
- **Tests**: 18 tests covering model behaviour on known mornings (a clear afternoon is safe, a fog
  morning is avoid for every job, the clock never suppresses a low visibility forecast, sensitivity
  only ever raises risk) and the API contract against a mocked DynamoDB.

## Where AWS fits

The forecast is fetched and scored by an **ingest Lambda** on an **EventBridge** schedule
(`rate(1 hour)`). It writes one DynamoDB item per city-hour plus one advisory per city-night into a
single **DynamoDB** table keyed `CITY#<slug>` / `HOUR#<iso>`, and publishes to an **SNS** topic when
the next morning is in the avoid band. The page talks to an **API Lambda** (FastAPI behind Mangum)
through an **API Gateway HTTP API**, reading only from DynamoDB, so a weather-service outage never
takes the app down. The static page is hosted from **S3**. Everything is declared in `template.yaml`
(AWS SAM), and the same code runs locally against moto, which is how it was developed and demoed.

Only free-tier services are used, and the forecast source (Open-Meteo) needs no key and no card.

## AI tools used

- **Claude (Sonnet, via arena.ai)** - architecture and model review. It found three real errors in
  the first version: the hour-of-day prior was suppressing a low visibility forecast, the dew-point
  ramp was far too generous (6 C instead of 2.5 C), and the weighted average meant fog alone could
  never reach *avoid* for any job. All three are fixed and covered by tests.
- **Gemini** - second-opinion review of the scoring change. It caught that a rider's rain factor was
  too low for heavy rain ever to reach *avoid* on two wheels (0.45, now 0.75), and it proposed the
  sanity check that became `scripts/calibrate.py`.

The bands were then checked against real archived mornings rather than left as invented numbers:
Delhi on 13-15 January 2025 and 29-31 December 2025, and Lucknow on 13-15 January 2025 (all
documented fog and cold-wave spells) put their worst dawn hour at 0.94 to 0.97, deep in the avoid
band, while an ordinary mild day in Delhi on 18 November 2025 never got past 0.53.

## What is honest about it

The weights are engineering judgement from published fog and wind-chill criteria, not a calibrated
epidemiological model, and the write-up says so. Visibility in a gridded forecast under-resolves
shallow, patchy fog, which is exactly why every hour carries a confidence label and why the page
says an hour 30 hours out is a planning hint rather than a promise.

## Next

Station-level visibility from IMD instead of a gridded forecast, a WhatsApp digest for workers who
will never open a dashboard, and a week of comparing the avoid band against actual road-closure
reports to calibrate the bands.
