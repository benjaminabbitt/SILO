# Justfile for SILO project

# Run Claude with dangerously-skip-permissions flag
claude:
    claude --dangerously-skip-permissions

# Install dependencies
install:
    uv pip install -e ".[dev]"

# Run tests
test:
    python -m pytest tests/ -v

# Run tests with coverage
test-cov:
    python -m pytest tests/ -v --cov=silo --cov-report=term-missing

# Type check (if mypy is added)
typecheck:
    python -m mypy src/silo

# Analyze a regulation from the YAML config
analyze regulation_name:
    python -c "from silo import StaticDataFetcher, SILOCalculator, load_config; \
        config = load_config('config/sources.yaml'); \
        fetcher = StaticDataFetcher(data=config.static_data.data); \
        reg = fetcher.get_regulation('{{regulation_name}}'); \
        calc = SILOCalculator(); \
        score = calc.calculate(reg); \
        print(f'Regulation: {score.regulation_name}'); \
        print(f'Stakes (S): ${score.stakes:,.0f}/beneficiary'); \
        print(f'Impact (I): ${score.impact:,.2f}/cost-bearer'); \
        print(f'Stakes Ratio (S/I): {score.stakes_ratio:,.0f}'); \
        print(f'Leverage (L): {score.leverage:.2f}'); \
        print(f'Opposition (O): {score.opposition:.2f}'); \
        print(f'Power Ratio (L/O): {score.power_ratio:.2f}'); \
        print(f'Favoritism Index (F): {score.favoritism_index:,.0f}'); \
        print(f'Classification: {score.classification.value}')"

# List all regulations in the config
list:
    python -c "from silo import StaticDataFetcher, load_config; \
        config = load_config('config/sources.yaml'); \
        fetcher = StaticDataFetcher(data=config.static_data.data); \
        for reg in fetcher.get_all_regulations(): print(f'- {reg.name}')"

# Fetch congressional bills (requires CONGRESS_API_KEY env var)
# Get API key at: https://api.congress.gov/sign-up/
fetch-bills *args:
    python -m silo.congress.fetcher {{args}}

# Fetch bills with verbose output
fetch-bills-verbose:
    python -m silo.congress.fetcher -v

# Fetch only House and Senate bills (skip resolutions)
fetch-bills-main:
    python -m silo.congress.fetcher --bill-types hr s
