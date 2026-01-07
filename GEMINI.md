# YouTube Partner Scraper

## Project Overview

This project is a Python-based tool designed to identify potential partnership or sponsorship opportunities on YouTube. It automates the process of finding channels related to a specific keyword, scanning their recent videos for sponsorship indicators (like "Paid Promotion" labels, affiliate links, or specific keywords in descriptions), and categorizing them based on the findings.

## Key Features

-   **Channel Search:** Searches YouTube for channels matching a given keyword.
-   **Automated Scanning:** Visits identified channels and scans their latest videos (default: 3 latest videos).
-   **Sponsorship Detection:**
    -   **Confirmed:** Detects the official YouTube "Paid promotion" overlay or known affiliate links (e.g., Amazon, NordVPN).
    -   **Manual Check:** Flags descriptions containing ambiguous keywords like "thanks to", "promo code", etc.
-   **Consent Handling:** Automatically attempts to bypass YouTube's cookie consent forms.
-   **Data Export:** Saves the results to a CSV file named `youtube_partners_<keyword>.csv`.

## Directory Structure

```
/Users/sovattha/dev/youtube-scraper/
├── youtube_partner_scraper/
│   ├── scraper.py          # Main script containing the scraping logic
│   └── requirements.txt    # Python dependencies
├── youtube_partners_*.csv  # Output files from previous runs
```

## Setup & Installation

1.  **Install Dependencies:**
    Ensure you have Python installed, then install the required packages:
    ```bash
    pip install -r youtube_partner_scraper/requirements.txt
    ```

2.  **Install Playwright Browsers:**
    This tool uses Playwright which requires its own browser binaries:
    ```bash
    playwright install chromium
    ```

## Usage

Navigate to the source directory and run the scraper with a search keyword:

```bash
cd youtube_partner_scraper
python scraper.py "Your Keyword"
```

**Example:**
```bash
python scraper.py "Gaming Setup"
```

This will generate a file named `youtube_partners_Gaming_Setup.csv` in the current directory containing:
-   Channel Name
-   Channel URL
-   Status (`CONFIRMED_PARTNER`, `MANUAL_CHECK`, `NONE`)
-   Evidence (details of what was found)
-   Number of videos scanned

## Configuration

The `scraper.py` file contains some configurable constants at the top:
-   `NUM_VIDEOS_TO_SCAN`: Number of recent videos to check per channel (default: 3).
-   `HEADLESS`: Set to `False` to see the browser in action (useful for debugging).
-   `SPONSOR_KEYWORDS`: Regex list of keywords to flag for manual check.
-   `AFFILIATE_DOMAINS`: List of domains considered as confirmed affiliation.
