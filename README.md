# SILO Framework

A quantitative framework for identifying rent-seeking regulation using the formula:

```
F = (S/I) × (L/O)
```

Where:
- **S** = Stakes (per-beneficiary gain)
- **I** = Impact (per-cost-bearer harm)
- **L** = Leverage (beneficiary organizational capacity)
- **O** = Opposition (cost-bearer organizational capacity)

## Installation

```bash
pip install -e .
```

## Data Sources & API Keys

The SILO framework fetches data from multiple government and third-party APIs. Below are the required API keys and registration links.

### Required API Keys

| API | Environment Variable | Registration | Rate Limit |
|-----|---------------------|--------------|------------|
| Congress.gov | `CONGRESSGOV_API_KEY` | [api.congress.gov](https://api.congress.gov/sign-up/) | 5,000/hour |
| OpenSecrets | `OPENSECRETS_API_KEY` | [opensecrets.org/api](https://www.opensecrets.org/api/admin/index.php?function=signup) | Varies |
| NewsAPI | `NEWSAPI_KEY` | [newsapi.org/register](https://newsapi.org/register) | 1,000/day (free) |
| GovInfo (GPO) | `GOVINFO_API_KEY` | [api.data.gov](https://api.data.gov/signup/) | 1,000/hour |
| Regulations.gov | `REGULATIONS_GOV_API_KEY` | [api.data.gov](https://api.data.gov/signup/) | 1,000/hour |
| Census Bureau | `CENSUS_API_KEY` (optional) | [census.gov/data/developers](https://api.census.gov/data/key_signup.html) | Unlimited |

### No API Key Required

| API | Base URL | Documentation |
|-----|----------|---------------|
| ProPublica Nonprofit Explorer | `projects.propublica.org/nonprofits/api/v2/` | [docs](https://projects.propublica.org/nonprofits/api) |
| Federal Register | `federalregister.gov/api/v1/` | [docs](https://www.federalregister.gov/developers/documentation/api/v1) |

### Configuration

Create a `.env` file in the project root:

```env
CONGRESSGOV_API_KEY=your_key_here
OPENSECRETS_API_KEY=your_key_here
NEWSAPI_KEY=your_key_here
GOVINFO_API_KEY=your_key_here
REGULATIONS_GOV_API_KEY=your_key_here
CENSUS_API_KEY=your_key_here  # Optional but recommended
```

## Data Source Mapping

Each data source provides specific data for SILO model components:

| Component | Data Source | Metric |
|-----------|-------------|--------|
| **L_lobby** | OpenSecrets | Lobbying expenditure by industry |
| **L_size** | Census CBP | Industry establishment counts |
| **L_revolving** | OpenSecrets | Revolving door percentage |
| **L_geographic** | Census CBP | HHI by state |
| **O_org** | ProPublica | Nonprofit assets (IRS 990) |
| **O_lobby** | OpenSecrets | Consumer group lobbying |
| **O_salience** | NewsAPI | Media coverage ratio |
| **O_preexisting** | Static | Prior regulatory framework |
| **Regulation Text** | Federal Register, GovInfo | Rule text and metadata |
| **Public Comments** | Regulations.gov | Comment counts, engagement |
| **Bills** | Congress.gov, GovInfo | Legislative history |

## Usage

### Basic SILO Score Calculation

```python
from silo.domain.models import Regulation, LeverageComponents, OppositionComponents
from silo.services.calculator import SILOCalculator

# Define regulation
regulation = Regulation(
    name="Example Regulation",
    stakes_total=10_000_000,
    beneficiary_count=100,
    impact_total=50_000_000,
    cost_bearer_count=1_000_000,
    leverage=LeverageComponents(
        lobby_expenditure=5_000_000,
        industry_size=10_000,
        revolving_door_pct=25.0,
        geographic_concentration=2500.0,
    ),
    opposition=OppositionComponents(
        organization_resources=500_000,
        consumer_lobby=100_000,
        media_salience=5.0,
        preexisting_regulation=0.2,
    ),
)

# Calculate score
calculator = SILOCalculator()
score = calculator.calculate(regulation)

print(f"F-Index: {score.f_index}")
print(f"Classification: {score.classification}")
```

### Fetching Data

```python
from silo.data_sources.opensecrets import OpenSecretsFetcher
from silo.data_sources.census import CensusFetcher
from silo.data_sources.propublica import ProPublicaFetcher

# Using factory methods (production)
opensecrets = OpenSecretsFetcher.create(api_key="your_key")
census = CensusFetcher.create(api_key="your_key")
propublica = ProPublicaFetcher.create()  # No key needed

# Fetch data
lobbying = await opensecrets.get_lobbying_expenditure("energy")
population = await census.get_population()
nonprofits = await propublica.search_nonprofits("consumer advocacy")

# Clean up
await opensecrets.close()
await census.close()
await propublica.close()
```

### Dependency Injection for Testing

All fetchers support IoC for easy mocking:

```python
from unittest.mock import AsyncMock

# Create mock HTTP client
mock_client = AsyncMock()
mock_client.get.return_value.json.return_value = {"data": "test"}

# Inject mock
fetcher = OpenSecretsFetcher(http_client=mock_client)
```

## Fetching Congressional Bills

```bash
# Using the Justfile
just fetch-bills
```

Or programmatically:

```python
from silo.congress.fetcher import CongressBillFetcher

fetcher = CongressBillFetcher.create(
    api_key="your_congressgov_key",
    output_dir="corpus/2015-2025",
)

# Fetch bills for a congress
async for bill in fetcher.fetch_congress(118):
    await fetcher.save_bill(bill)
```

## Running Tests

```bash
pytest tests/ -v
```

## Architecture

```
src/silo/
├── domain/
│   └── models.py          # Core domain models (Regulation, SILOScore)
├── services/
│   ├── interfaces.py      # Protocol definitions, HttpClient
│   └── calculator.py      # SILO score calculation
├── data_sources/
│   ├── opensecrets.py     # Lobbying data
│   ├── census.py          # Census Bureau data
│   ├── propublica.py      # Nonprofit data (IRS 990)
│   ├── federal_register.py # Federal Register rules
│   ├── newsapi.py         # News coverage
│   ├── govinfo.py         # GPO publications
│   ├── regulations_gov.py # Regulations.gov
│   ├── config.py          # YAML configuration loader
│   └── static.py          # Static data fetcher
└── congress/
    ├── models.py          # Bill, BillStatus, BillType
    └── fetcher.py         # Congress.gov bill fetcher
```

## SILO Score Thresholds

| F-Index | Classification |
|---------|----------------|
| > 100,000 | Certain Capture |
| > 50,000 | Highly Likely Capture |
| > 10,000 | Likely Capture |
| > 100 | Contested |
| ≤ 100 | Public Interest Likely |
