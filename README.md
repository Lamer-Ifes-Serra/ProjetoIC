# IFES Campus Serra Integrated Energy Monitoring

[Português](README.pt-BR.md)

Research and software project developed at IFES Campus Serra to integrate data from the photovoltaic plant, the MAWS55 weather station, and the campus smart microgrid.

The project provides data acquisition, validation, storage, integration, analysis, and visualization components, with an emphasis on traceability and interoperability between different energy systems.

## Overview

The operational SQLite database integrates meteorological history from the MAWS55 station with manually exported PHB and KSTAR inverter reports. The dashboard provides pages for meteorology, PHB history, KSTAR history, and alarm history, alongside the existing plant analyses.

The microgrid has not yet been built. Automatic acquisition is currently operational only for the MAWS55 weather station; PHB and KSTAR reports are still downloaded manually.

## Research Context

The institutional name is **Lames Ifes Serra**. On GitHub, the organization slug is `Lamer-Ifes-Serra`, and the repository is `Lamer-Ifes-Serra/ProjetoIC`.

The project is part of a scientific initiation activity at IFES Campus Serra focused on communication and integration between:

- The campus photovoltaic plant;
- The MAWS55 weather station;
- The smart microgrid.

The long-term objective is to create a consistent data layer for monitoring, interoperability studies, performance analysis, diagnostics, and integrated energy system visualization.

## System Architecture

```text
MAWS55 weather station
        │
        │ FTP
        ▼
MAWS55 acquisition pipeline ──────────────┐
                                          │
Photovoltaic monitoring exports           │
        │                                 │
        ▼                                 ▼
PV integration pipeline ───────────► SQLite database
                                          │
                                          ├── Queries and analytics
                                          ├── Performance Ratio
                                          ├── Data quality checks
                                          └── Streamlit dashboard

Smart microgrid
        │
        └── Integration under development
```

The main architectural separation is:

- `pipeline/`: Acquisition, transformation, and data-loading routines;
- `app/`: Database access, queries, analyses, and presentation;
- `dados/`: Local operational and reference data;
- `testes/`: Automated validation;
- `relatorios/`: Technical and historical project documentation.

## Data Sources

The following counts describe the validated operational snapshot from 2026-12-01. The MAWS55 count grows as scheduled acquisition continues; it is not a fixed total.

| Source | Records | Acquisition |
|---|---:|---|
| MAWS55 | 123,834 in the 2026-12-01 snapshot; increasing | Automatic FTP every 15 minutes |
| PHB | 71,018 | Manually exported reports |
| KSTAR | 106,081 | Manually exported reports |
| Microgrid | No operational data | Not built yet |

### Photovoltaic Plant: PHB and KSTAR

The operational database stores normalized inverter history in dedicated `phb_leitura` and `kstar_leitura` tables. PHB has 71,018 records, and KSTAR has 106,081 records. Both sources still depend on manually downloaded and exported reports; automatic inverter acquisition is not operational.

Known coverage limitations include missing detailed PHB reports for 2023, PHB power data only from 2025-01-01, and PHB interval energy only from 2025-05-20. KSTAR has large gaps in 2023. Missing measurements remain `NULL`, not artificial zeros.

Direct PHB communication over Modbus/RS-485 has not been validated. Physical topology, the official register map, and authorized read-only tests are still required.

### Smart Microgrid

The campus microgrid has not been built and has no operational data. KSTAR history is stored as a separate inverter source and does not mean the microgrid is integrated. Its physical architecture, measurements, and acquisition method remain to be defined.

See [`relatorios/investigacao_comunicacao_atividade2.md`](relatorios/investigacao_comunicacao_atividade2.md).

## Database and Migrations

The project uses SQLite. The local operational database is `dados/leituras.db`, which is ignored by Git.

- Operational database version: **10**.
- Available migrations: **001 through 010**, under `app/migracoes/`.
- The next structural migration must be **011 or later**.
- An applied migration must never be edited; introduce structural changes in a new migration.

Important tables and views include:

- `leitura_15min`: photovoltaic plant data;
- `meteorologia_15min`: MAWS55 measurements and quality flags;
- `phb_leitura`: normalized PHB history;
- `kstar_leitura`: normalized KSTAR history;
- `historico_alarmes`: persistent alarm events;
- `vw_phb_resumo_diario`: daily PHB summary;
- `vw_kstar_resumo_diario`: daily KSTAR summary;
- `vw_kstar_15min`: KSTAR data at 15-minute resolution;
- `vw_leitura_completa`: integrated view used by analyses;
- `ingestao_arquivos`: file ingestion journal and diagnostics.

Missing measurements are represented as `NULL`, not as artificial zeros.

## MAWS55 Data Acquisition

A configuration file is required for FTP operation.

Create it by copying:

```text
config.exemplo.env
```

to:

```text
config.env
```

The `config.env` file must never be committed to Git.

Example:

```powershell
python pipeline\aquisicao_maws55.py --simular --config "C:\path\to\ProjetoIC\config.env"
```

Real acquisition:

```powershell
python pipeline\aquisicao_maws55.py --config "C:\path\to\ProjetoIC\config.env"
```

Historical or recovery acquisition:

```powershell
python pipeline\aquisicao_maws55.py --periodo AAAAMMDD --config "C:\path\to\ProjetoIC\config.env"
```

Normal execution selects the eight most recent files. If acquisition is interrupted for more than approximately two hours, the affected UTC dates should be recovered explicitly using `--periodo`.

The Windows development environment currently runs the acquisition process every 15 minutes through Task Scheduler and a batch wrapper.

The acquisition pipeline has been validated for:

- Repeated executions without duplication;
- New file ingestion;
- Reconnection after temporary connection failures;
- Interrupted acquisition periods;
- Historical backfilling;
- Malformed files;
- Independent file processing.

## Data Quality and Traceability

Meteorological ingestion records each processed file in `ingestao_arquivos`.

The ingestion process tracks:

- File name;
- SHA-256 hash;
- Processing status;
- Number of rows read and stored;
- Diagnostic messages.

Known gaps in the station history are preserved as gaps. The pipeline does not fabricate measurements to fill missing periods.

Quality rules are applied only when explicitly defined. Variables without validated treatment rules remain as raw measurements rather than being silently modified.

The current catalog is implemented in:

```text
app/catalogo_meteorologia.py
```

See [`relatorios/dicionario_meteorologia.md`](relatorios/dicionario_meteorologia.md).

## Dashboard

Start the Streamlit dashboard with:

```powershell
streamlit run app/dashboard.py
```

The dashboard includes the **Meteorology**, **PHB History**, **KSTAR History**, and **Alarm History** pages, as well as the existing general monitoring and plant analysis pages.

The validated alarm snapshot contains 106 events: 103 meteorological, 2 PHB, and 1 KSTAR. Alarm generation is idempotent, but periodic scheduling of the generator is still pending.

## Installation

Recommended environment:

- Python 3;
- Dependencies listed in `requirements.txt`;
- SQLite;
- Streamlit for the dashboard.

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Configuration

Copy `config.exemplo.env` to `config.env` and provide the required local FTP configuration. Never commit `config.env` or store credentials in documentation.

To point report queries at an alternate SQLite database, set:

```powershell
$env:PROJETOIC_RELATORIOS_DB_PATH = "C:\path\to\leituras.db"
```

Use a path appropriate to your environment. When this variable is unset, the application uses its default database path as documented in the code.

## Usage

Run the plant integration pipeline:

```bash
python pipeline/integra_usina_meteorologia.py
```

Load processed plant data:

```bash
python pipeline/carrega_banco.py
```

Simulate MAWS55 acquisition:

```bash
python pipeline/aquisicao_maws55.py --simular --config "path\to\config.env"
```

Run real MAWS55 acquisition:

```bash
python pipeline/aquisicao_maws55.py --config "path\to\config.env"
```

Start the dashboard:

```bash
streamlit run app/dashboard.py
```

## Operational Health Check

Run the read-only operational diagnostic:

```bash
python -m app.healthcheck --json
```

The check opens SQLite with `mode=ro` and `PRAGMA query_only=ON`; it never creates a database, runs migrations, writes alarm records, or starts the dashboard. `PRAGMA quick_check` runs by default and can be skipped with `--skip-quick-check`.

MAWS55 freshness defaults are 30 minutes for `AVISO` and 60 minutes for `CRITICO`. Disk-space defaults are 20% free for `AVISO` and 10% for `CRITICO`. Both sets of thresholds can be changed through command-line options. Naive database timestamps are interpreted in the host's local timezone.

The alarm task is reported as `DESCONHECIDO` unless a Task Scheduler event 107 can be correlated with its latest start event; a configured task or exit code 0 alone is not proof of a natural scheduled execution. Dashboard status is `DESCONHECIDO` unless a local endpoint is explicitly supplied with `--dashboard-url`; non-local endpoints are not queried.

Exit codes are `0` for `OK`, `1` for `AVISO` or `DESCONHECIDO`, and `2` for `CRITICO`. The overall state prioritizes `CRITICO`, then `AVISO`, then `DESCONHECIDO`.

## Tests

The project uses Python's built-in `unittest` framework.

Run:

```bash
python -m unittest discover -s testes -p "test_*.py" -v
```

The tests cover:

- Database migrations;
- Schema consistency;
- MAWS55 52-value and 56-value layouts;
- Meteorological data treatment;
- FTP source behavior;
- Configuration;
- Ingestion idempotency;
- Malformed input;
- Database integration.

Some reference data comparison tests are skipped when the large local XLSX reference files are unavailable.

## Repository Structure

```text
ProjetoIC/
├── app/
│   ├── alarmes.py
│   ├── banco.py
│   ├── consultas.py
│   ├── catalogo_meteorologia.py
│   ├── dashboard.py
│   ├── performance_ratio.py
│   └── migracoes/
│       ├── 001_base.sql
│       ├── 002_meteorologia_15min.sql
│       ├── 003_meteorologia_valores_legados.sql
│       ├── 004_ingestao_arquivos.sql
│       ├── 005_relatorios_inversores.sql
│       ├── 006_views_relatorios_inversores.sql
│       ├── 007_modo_inferido_kstar.sql
│       ├── 008_historico_alarmes.sql
│       ├── 009_deduplicacao_historico_alarmes.sql
│       └── 010_temperatura_phb.sql
├── pipeline/
│   ├── aquisicao/
│   ├── aquisicao_maws55.py
│   ├── carrega_banco.py
│   ├── carrega_relatorios_inversores.py
│   ├── integra_usina_meteorologia.py
│   └── legado/
├── dados/
│   ├── referencia_meteorologia/
│   ├── brutos/
│   └── processados/
├── testes/
├── relatorios/
│   └── plano_mestre_pos_carga.md
├── config.exemplo.env
├── requirements.txt
├── README.md
└── README.pt-BR.md
```

The operational database, credentials, raw acquisitions, backups, and acquisition logs are intentionally kept outside Git tracking.

## Current Limitations

- MAWS55 is the only source with automatic acquisition; its record count changes over time.
- PHB and KSTAR still depend on manually downloaded and exported reports.
- Detailed operational PHB reports for 2023 are unavailable; PHB power coverage starts on 2025-01-01, and interval energy coverage starts on 2025-05-20.
- KSTAR has large data gaps in 2023.
- The campus microgrid has not been built and has no operational data.
- PHB Modbus/RS-485 communication and its physical topology have not been validated.
- Performance Ratio (PR) methodology still requires scientific review, including irradiance selection and GHI versus plane-of-array irradiance.
- Some meteorological units and sensor semantics still require documentary confirmation.

## Security

- `config.env` is ignored by Git;
- Operational SQLite databases are ignored by Git;
- MAWS55 acquisition logs are ignored by Git;
- Credentials must not be stored in source code or documentation;
- Access to production equipment must follow authorization and least-privilege principles;
- Direct inverter communication experiments must remain read-only until the communication topology and official protocol information have been validated.

## Research Roadmap

Current development priorities include:

1. Maintaining continuous MAWS55 data acquisition;
2. Strengthening PHB and KSTAR acquisition after validating their communication interfaces;
3. Building and mapping the campus microgrid;
4. Reviewing Performance Ratio and expected-generation methodology;
5. Scheduling idempotent alarm generation;
6. Testing interoperability between all data sources;
7. Preparing for deployment and a stable public domain.
