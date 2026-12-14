<p align="center">
  <img src="assets/socialwatch-banner.png" alt="SocialWatch Banner" width="100%">
</p>

# SocialWatch — Synthetic Social Media Data Generator

SocialWatch is a Python-based prototype for collecting, importing, processing and analysing social-media content for controlled SOCMINT and misinformation-detection testing.

The project supports investigations across Telegram, X and YouTube. It includes live public-channel collection for Telegram, synthetic-data workflows for X and YouTube, and CSV/JSON import for externally supplied datasets.

## 1. Evaluator dataset import

SocialWatch provides a command-line importer for evaluator-provided synthetic social-media datasets.

The importer:

1. Reads a CSV or JSON file.
2. Maps supported column names and aliases to SocialWatch post fields.
3. Validates required fields and supported platforms.
4. Parses timestamps and applies the requested date range.
5. Rejects malformed records while retaining valid records.
6. Groups valid posts by platform.
7. Creates one unified investigation for the platforms represented in the input.
8. Persists posts and account information in SQLite.
9. Reuses matching existing posts rather than inserting duplicates.
10. Writes an import summary JSON file.

The importer is implemented in `collectors/file_importer.py`.

### Supported platforms

Use these platform values (case-insensitive):

* `telegram`
* `x`
* `youtube`

The importer trims whitespace and converts the platform value to lowercase before validation.

### 1.1 Required fields

Every post record must contain all five required fields. Use either the standard field name or one of its supported aliases.

|Standard field|Accepted aliases|Description|Example|
|-|-|-|-|
|`platform`|`source_platform`|Source platform|`telegram`|
|`external_post_id`|`post_id`, `id`|Post identifier|`TG-001`|
|`username`|`author`, `account_username`|Username or channel name|`news_channel`|
|`text`|`content`, `message`, `description`|Post text/content|`Customers are discussing Acme Bank.`|
|`published_at`|`timestamp`, `date`, `created_at`|Publication date/time|`2026-12-10T10:30:00Z`|

Aliases are exact and case-sensitive. For example, `post_id` is supported, but `Post_ID` is not.

### 1.2 Optional fields

Optional fields may be omitted. If an optional engagement metric is blank or missing, the importer uses `0`.

|Standard field|Accepted aliases|Description|Example|
|-|-|-|-|
|`external_account_id`|`account_id`|External account/channel identifier|`CHAN-001`|
|`display_name`|`author_name`|Account display name|`News Channel`|
|`post_url`|`url`, `link`|Original post URL|`https://example.com/post/1`|
|`likes`|`like_count`|Like count|`25`|
|`shares`|`share_count`, `retweets`|Share/retweet count|`10`|
|`views`|`view_count`|View count|`500`|
|`comments`|`comment_count`|Comment count|`8`|
|`media_type`|—|Media type supplied by the dataset|`image`|
|`media_urls`|`media_url`|One media URL or a list of media URLs|`https://example.com/image.jpg`|
|`language`|`lang`|Language code or label|`en`|

The importer stores the original input record in the post's raw metadata for traceability.

### 1.3 Timestamp formats

The importer accepts:

* ISO 8601 date-time strings, for example `2026-12-10T10:30:00Z`.
* ISO 8601 date-time strings with a UTC offset, for example `2026-12-10T16:00:00+05:30`.
* Date-only values in `YYYY-MM-DD` format. These are interpreted as midnight UTC.
* Numeric Unix epoch timestamps in seconds.

A timestamp without timezone information is interpreted as UTC.

Unix epoch milliseconds are not explicitly supported. Convert millisecond timestamps to seconds before import.

The requested investigation dates must use `YYYY-MM-DD`.

### 1.4 Metric validation

The `likes`, `shares`, `views` and `comments` fields must be non-negative whole numbers.

|Input|Behaviour|
|-|-|
|`12`|Accepted|
|`12.0`|Accepted as `12`|
|`12.5`|Rejected|
|`-5`|Rejected|
|`abc`|Rejected|
|Blank or missing|Defaults to `0`|

Boolean and non-finite values are rejected.

### 1.5 Media URL input

`media_urls` / `media_url` accepts:

* A single URL string.
* A JSON array represented as a list.
* A string containing a JSON array, for example `["https://example.com/a.jpg","https://example.com/b.jpg"]`.

A plain string is treated as one media URL. This importer records media references; it does not, by itself, download or analyse media.

## 2. Input file formats

### 2.1 CSV format

CSV files must have a header row. Header names must match one of the supported field names or aliases exactly.

Example file: `evaluator_input.csv`

```csv
platform,post_id,username,account_id,text,published_at,url,likes,shares,views,comments
telegram,TG-001,news_channel,CHAN-001,"Customers are discussing Acme Bank.",2026-12-10T10:30:00Z,https://example.com/tg/1,10,2,100,3
x,X-001,user_alpha,USER-001,"Concerns about Acme Bank services.",2026-12-11T11:00:00Z,https://example.com/x/1,25,5,500,8
youtube,YT-001,finance_channel,CHAN-002,"Discussion about Acme Bank.",2026-12-12T12:00:00Z,https://example.com/yt/1,40,3,1200,6
```

The CSV reader supports UTF-8 with or without a byte-order mark (BOM).

### 2.2 JSON format

JSON input may be either:

* A top-level array of post objects; or
* An object containing a `posts` array.

Example file: `evaluator_input.json`

```json
{
  "posts": [
    {
      "platform": "telegram",
      "post_id": "TG-001",
      "username": "news_channel",
      "account_id": "CHAN-001",
      "text": "Customers are discussing Acme Bank.",
      "published_at": "2026-12-10T10:30:00Z",
      "url": "https://example.com/tg/1",
      "likes": 10,
      "shares": 2,
      "views": 100,
      "comments": 3
    },
    {
      "platform": "x",
      "post_id": "X-001",
      "username": "user_alpha",
      "account_id": "USER-001",
      "text": "Concerns about Acme Bank services.",
      "published_at": "2026-12-11T11:00:00Z",
      "url": "https://example.com/x/1",
      "likes": 25,
      "shares": 5,
      "views": 500,
      "comments": 8
    }
  ]
}
```

A JSON file containing neither a top-level list nor an object with a list-valued `posts` key is rejected.

## 3. Running the importer

Run commands from the SocialWatch project root with the project's Python virtual environment activated.

### 3.1 Command

For CSV:

```powershell
python -m collectors.file_importer `
  --file .\evaluator_input.csv `
  --topic "Acme Bank monitoring" `
  --start-date 2026-12-01 `
  --end-date 2026-12-13 `
  --db-path .\demo_runtime\import_test.db
```

For JSON, replace the input filename:

```powershell
python -m collectors.file_importer `
  --file .\evaluator_input.json `
  --topic "Acme Bank monitoring" `
  --start-date 2026-12-01 `
  --end-date 2026-12-13 `
  --db-path .\demo_runtime\import_test.db
```

### 3.2 Arguments

|Argument|Required|Description|
|-|-|-|
|`--file`|Yes|Path to the `.csv` or `.json` input file|
|`--topic`|Yes|Investigation topic|
|`--start-date`|Yes|Start date in `YYYY-MM-DD` format|
|`--end-date`|Yes|End date in `YYYY-MM-DD` format|
|`--db-path`|Yes|Explicit SQLite database path|

The end date cannot be earlier than the start date.

**Testing recommendation:** Use a separate test database path during evaluation dry-runs, for example `.\test_runtime\import_test.db`. Use the intended project database only when you deliberately want to persist the imported investigation there.

### 3.3 Output

The importer prints an import summary and writes a JSON summary file to:

```text
exports/import_summary_<investigation_id>.json
```

The summary includes:

* Investigation ID and topic.
* Requested date range.
* Platforms represented in the accepted records.
* Number of input and valid records.
* Posts saved, reused and skipped.
* Records outside the date range.
* Rejected record count and row-level reasons.
* Persistence errors and per-platform persistence details.

### 3.4 Import behaviour

Records are validated individually.

* Records outside the requested date range are excluded.
* Malformed records are listed in `rejected_rows`.
* Valid records can still be imported when other records are rejected.
* If no valid records remain in the requested date range, the import fails without creating an investigation.
* Valid posts are grouped by platform and added to one investigation.
* Matching existing posts may be reused rather than inserted again.
* The CLI returns a non-zero exit code if records were rejected or persistence errors occurred, even if other valid records were imported. Review the printed summary and JSON summary file rather than relying on the exit code alone.

## 4. Evaluator input checklist

Before submitting a dataset, check that:

* [ ] The file is `.csv` or `.json`.
* [ ] CSV has a header row, or JSON uses a top-level array / `posts` array.
* [ ] Every record has a supported platform value.
* [ ] Every record has a post ID, username, text and publication timestamp.
* [ ] Field names match the supported names or aliases exactly, including case.
* [ ] Timestamps use a supported format.
* [ ] Engagement metrics are non-negative whole numbers.
* [ ] The requested start and end dates use `YYYY-MM-DD`.
* [ ] The selected date range includes the posts intended for the investigation.

## 5. Validation performed

The importer was tested with controlled synthetic datasets. The recorded tests included:

|Test|Result|
|-|-|
|CSV import containing Telegram, X and YouTube posts|Passed|
|JSON import containing Telegram and X posts|Passed|
|Unified investigation creation|Passed|
|Date-range filtering|Passed|
|Missing timestamp rejection|Passed|
|Unsupported platform rejection|Passed|
|Valid records retained when other records are rejected|Passed|
|Duplicate post reuse|Passed|
|SQLite persistence|Passed|
|Foreign-key integrity check|Passed|
|Whole-number metric validation|Passed|
|Fractional metric rejection|Passed|
|Final CSV regression test after metric-validation change|Passed|

These are controlled test results, not proof that every possible evaluator dataset or schema will work without adaptation.

## 6. Known limitations and validation boundaries

* The importer supports the documented schema and aliases; it does not guarantee compatibility with arbitrary CSV or JSON structures.
* Field names are case-sensitive.
* Unix epoch milliseconds are not explicitly supported.
* Naive timestamps are assumed to be UTC.
* Engagement values must be whole numbers; fractional values are rejected.
* The importer does not independently collect posts from X or YouTube. It imports records supplied in a file.
* The importer does not download media or perform OCR, image analysis or video transcription.
* Import success does not validate the truthfulness, completeness or authenticity of the supplied dataset.
* Actual evaluator-provided data has not yet been tested. If its schema differs, a mapping or preprocessing step may be required.

## 7. Project overview and scope

SocialWatch is a Python-based prototype for controlled SOCMINT, social-media monitoring and misinformation-detection testing.

### Supported workflows

|Platform|Current workflow|
|-|-|
|Telegram|Live collection from public channels using Telethon|
|X|Synthetic post generation for controlled testing|
|YouTube|Synthetic video/post generation for controlled testing|
|CSV/JSON|Import externally supplied datasets for Telegram, X and YouTube|

The project combines collection, data persistence, similarity analysis, narrative analysis and coordination indicators in an investigation-oriented workflow.

## 8. Repository structure

```text
SocialWatch/
├── collectors/       # Data collectors and synthetic generators
├── processing/       # Search and similarity processing
├── detection/        # Narrative and coordination detection
├── database/         # SQLite database and repository
├── tests/            # Tests and evaluation scripts
├── sample_data/      # Controlled sample datasets
├── socialwatch.py    # Main application
├── requirements.txt
└── .env.example
```

## 9. Installation and setup

### Prerequisites

* Python 3.15.0 (development environment; fresh-install compatibility not yet verified)
* Git
* Telegram API credentials for live Telegram collection

### Install

```powershell
git clone https://github.com/hrishikesh997datta/SocialWatch.git
cd SocialWatch
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Configure Telegram

Copy `.env.example` to `.env` and add your own Telegram API credentials.

```env
TELEGRAM_API_ID=your_telegram_api_id
TELEGRAM_API_HASH=your_telegram_api_hash
```

Obtain credentials from https://my.telegram.org.

Never commit `.env` or Telegram session files to Git.

## 10. Run SocialWatch

Activate the virtual environment and launch the application:

```powershell
python socialwatch.py
```

On startup, SocialWatch initializes the demo database at:

`demo_runtime/socialwatch_demo.db`

The application displays the main menu with the following options:

- `1–4`: Existing collection and import workflows
- `5`: Cross-Language Search
- `C`: Open the collection/import menu for Telegram Live, synthetic X/YouTube, combined collection, and CSV/JSON import.

The demo workflow uses the dedicated demo database and does not use the original `socialwatch.db`.

Live Telegram collection requires valid Telegram API credentials in `.env`.
