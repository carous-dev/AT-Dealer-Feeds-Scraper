# Vehicle Scraper Portable

A focused Autotrader vehicle scraper that:

- accepts one URL or a URL list
- captures listing data and product payloads via Chrome DevTools Protocol
- transforms payloads into normalized vehicle inventory JSON
- writes one inventory file per dealer (based on `advertiserName`)

This bundle is designed to be easy to run on Windows, macOS, and Linux.

## What This Project Does

For each dealer stock URL you provide, the scraper:

1. opens listing pages
2. captures gateway responses
3. extracts vehicle detail links
4. visits each vehicle detail page and captures product payloads
5. transforms payloads into inventory rows
6. writes a dealer-specific inventory file in `data/inventories/`

Each URL run is isolated, and dealer files are refreshed from that URL's latest capture.

## Requirements

- Python 3.9+
- Google Chrome installed
- Internet access to reach Autotrader pages and webdriver downloads

Python dependencies are in `requirements.txt`:

- `selenium`
- `webdriver-manager`

## Project Structure

```text
.
|-- main.py
|-- run_vehicle_scraper.bat
|-- run_vehicle_scraper.sh
|-- transform_data.py
|-- urls.csv
|-- modules/
|   |-- vehicle_scraper_cli.py
|   `-- vehicles_scraper.py
`-- data/
    |-- product_payloads.json
    `-- inventories/
```

## Quick Start

### Windows (PowerShell or CMD)

```bat
.\run_vehicle_scraper.bat --headless --vehicle-urls-file "urls.csv"
```

### macOS / Linux

```bash
chmod +x run_vehicle_scraper.sh
./run_vehicle_scraper.sh --headless --vehicle-urls-file "urls.csv"
```

The launchers create `.venv`, install dependencies, then run:

```bash
python main.py --vehicle_scraper ...
```

## Usage

### Run with a single URL

```bash
python main.py --vehicle_scraper --headless --vehicle-url "https://www.autotrader.co.uk/cars/retailer/stock?..."
```

### Run with a URL file

```bash
python main.py --vehicle_scraper --headless --vehicle-urls-file "urls.csv"
```

### Optional JSONL debug output

```bash
python main.py --vehicle_scraper --headless --vehicle-urls-file "urls.csv" --output "captures.jsonl"
```

## URL Input Formats

`--vehicle-urls-file` supports:

- CSV with `url` column
- CSV with one URL per line
- JSON array of strings
- JSON array of objects with fields like `url`, `link`, `href`, `stock_url`, or `source_stock_url`
- plain text file with one URL per line

If you do not pass `--vehicle-urls-file`, the scraper checks common defaults in this order:

1. `VEHICLE_URLS_FILE` (env var)
2. `urls.csv`
3. `data/post_coded_urls.json`
4. `data/post_coded_urls.csv`
5. `urls.txt`

## Outputs

### Primary output

- `data/inventories/<dealer_slug>.json`

Example:

- `data/inventories/r_r_motors_bedford_ltd.json`

### Transient runtime file

- `data/product_payloads.json`

This file is a per-URL buffer and is cleared between URLs.  
Seeing `[]` after a full run is expected.

### Optional capture output

- `--output <path>` writes raw captured gateway payload summaries to JSONL.

## CLI Options (main entrypoint)

Common options when using `python main.py --vehicle_scraper`:

- `--headless` run Chrome headless
- `--vehicle-url <url>` run one URL
- `--vehicle-urls-file <path>` run URL list file
- `--driver-path <path>` use a specific chromedriver executable
- `--delay <seconds>` delay between page navigations
- `--output <path>` append captured gateway records to JSONL

## Standalone Scraper CLI

You can also run the dedicated CLI directly:

```bash
python -m modules.vehicle_scraper_cli --headless --urls-file urls.csv
```

It exposes a few extra tuning flags (`--max-pages-fallback`, `--no-block-images`, `--no-block-css`, `--product-output`).

## Environment Hooks

Optional environment variables:

- `VEHICLE_URLS_FILE` default path for URL input file
- `VEHICLE_SCRAPER_URL` default single URL
- `VEHICLE_PRODUCT_OUTPUT` override product payload buffer file path
- `VEHICLE_EXPORT_JSON_PATH` copy product payload buffer after transform
- `VEHICLE_TRANSFORM_SCRIPT` run an extra post-transform script (`.py` or `.js`)
- `VEHICLE_TRANSFORM_CWD` working directory for `VEHICLE_TRANSFORM_SCRIPT`

## Troubleshooting

### No output files in `data/inventories/`

- Confirm URLs are valid dealer stock URLs.
- Run without `--headless` once to observe browser behavior.
- Check terminal logs for capture errors.

### `product_payloads.json` is empty (`[]`)

- This is normal at end of run because it is transient.
- Check `data/inventories/*.json` for final transformed output.

### ChromeDriver mismatch errors

- Ensure local Chrome is up to date.
- Re-run; `webdriver-manager` will fetch a matching driver.
- If needed, pass `--driver-path` to a known-good chromedriver binary.

### URL query parameters breaking in shell

- Always quote URLs to preserve `&` and other query characters.

## Notes

- Inventory transformation is handled by `transform_data.py`.
- Dealer filenames are sanitized from `advertiserName`.
- Duplicate rows are deduplicated by stable identity keys (for example advert id/source).
