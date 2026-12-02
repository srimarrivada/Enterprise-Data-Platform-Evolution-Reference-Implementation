# Enterprise Data Platform Evolution: Reference Implementation
[![CI](https://github.com/srimarrivada/Enterprise-Data-Platform-Evolution-Reference-Implementation/actions/workflows/ci.yml/badge.svg)](https://github.com/srimarrivada/Enterprise-Data-Platform-Evolution-Reference-Implementation/actions/workflows/ci.yml)

Runnable reference implementation of the
[Enterprise Data Platform Evolution Reference Architecture](https://github.com/srimarrivada/Enterprise-Data-Platform-Evolution-Reference-Architecture):
An HR data platform modernized in four phases, **from an on-prem batch lake to a cloud-native governed lakehouse**,
then rebuilt on AWS.

> **This repo holds the code.** The design (architecture, ADRs, diagrams, NFRs, migration notes) lives in the
> [architecture repo](https://github.com/srimarrivada/Enterprise-Data-Platform-Evolution-Reference-Architecture).
> Numbers in the diagrams are **design targets**; numbers measured here go in `docs/benchmarks/`.
>
> **Synthetic data only.** No proprietary names, data, code or configurations.

## What This Demonstrates

What each phase delivers once it's built. The status table shows what runs today.

- **Config-driven pipelines (Phase 1):** Sources and dependencies are YAML; the DAG is generated from them, so it can't drift.
- **Two engines, one set of rules:** Every transformation runs in pure Python *and* PySpark, with parity tests proving they agree.
- **Safe re-runs (Phase 1):** A failed run publishes nothing and keeps its watermark; a re-run gives identical results.
- **Warehouse-grade curation (Phases 1–2):** SCD Type 2, unknown members, blocking DQ gates, quarantined rejects.
- **Identity resolution (Phase 2):** A 4-pass master person index scored against known answers.
- **Lambda architecture (Phase 3):** Two-phase webhook dedup, an order-independent stream consumer, batch/stream reconciliation.
- **Governed Lakehouse (Phase 4):** Incremental Delta MERGE, restore on failure, published snapshots, Unity Catalog data products.
- **Same design on AWS:** Glue, Lake Formation, Athena, MSK Serverless and DocumentDB, with the trade-offs written down.

## Implementation Status

| Phase | Status | Stack | Folder | Design |
|---|---|---|---|---|
| 0. Mock HCM Source | 🔲 Planned | FastAPI, Faker, SFTP, webhook sender | `mock-workday/` | N/A |
| Shared Framework | 🔲 Planned | Python, PySpark, Pydantic, Jinja2, Zeep | `framework/` | [ADR-0001](https://github.com/srimarrivada/Enterprise-Data-Platform-Evolution-Reference-Architecture/blob/main/docs/adr/0001-yaml-driven-extraction.md) |
| 1. Batch Data Lake | 🔲 Planned | HDFS, Hive, PySpark, Airflow, Tableau | `phase1-batch-lake/` | [Phase 1](https://github.com/srimarrivada/Enterprise-Data-Platform-Evolution-Reference-Architecture/blob/main/docs/architecture/phase1-batch-lake.md) |
| 2. Multi-Source Analytics | 🔲 Planned | + MPI, DQ framework, MongoDB, SFTP, ServiceNow | `phase2-multi-source/` | [Phase 2](https://github.com/srimarrivada/Enterprise-Data-Platform-Evolution-Reference-Architecture/blob/main/docs/architecture/phase2-multi-source.md) |
| 3. Real-Time Hybrid (Lambda) | 🔲 Planned | + Flask, Redis, Kafka, Spark Streaming, Cassandra | `phase3-lambda-realtime/` | [Phase 3](https://github.com/srimarrivada/Enterprise-Data-Platform-Evolution-Reference-Architecture/blob/main/docs/architecture/phase3-lambda.md) |
| 4. Cloud-Native Lakehouse | 🔲 Planned | Terraform, Azure Databricks, Delta, Unity Catalog, Event Hubs, Cosmos DB | `phase4-azure-lakehouse/` | [Phase 4](https://github.com/srimarrivada/Enterprise-Data-Platform-Evolution-Reference-Architecture/blob/main/docs/architecture/phase4-lakehouse.md) |
| AWS Variant | 🔲 Planned | S3, Glue, Lake Formation, Athena, MSK, DocumentDB | `aws-variant/` | N/A |

🔲 Planned · ⏳ In Progress · ✅ Built. A phase is **Built** when its demo runs end to end,
its architecture exit criteria pass, and its measured results are in `docs/benchmarks/`.

## Run Modes

| Mode | What Runs | Needs |
|---|---|---|
| A. Laptop | Python engine, local files, in-process stand-ins | Python 3.11 |
| B. Native Windows | Hadoop, Hive, Spark, Kafka, Cassandra, MongoDB, Redis; Airflow in WSL | [BigData-Installation-on-Windows](https://github.com/srimarrivada/BigData-Installation-on-Windows) and related guides |
| C. Docker | Pinned images per phase | Docker Desktop, 8–16 GB RAM |
| D. Cloud | Terraform + Databricks bundle (Azure), Terraform + Glue (AWS) | Azure / AWS accounts |

## Prerequisites

Install only what your run mode and current step need. `make doctor` checks the machine and says which step
needs anything that's missing. Full instructions, versions and project settings: Environment Setup
(`docs/implementation/05-environment-setup.md`, from P0-04).

### Every Mode

| Tool | Version | Needed From | Install |
|---|---|---|---|
| Git for Windows (Git Bash) | Latest | P0-01 | `winget install Git.Git` |
| Python | **3.11.9** _(not 3.12: PySpark workers crash on Windows)_ | P0-02 | [python.org](https://www.python.org/), then check `py -3.11 --version` |
| make (optional) | any | P0-02 | `winget install ezwinports.make`, then reopen Git Bash. Without it, run `bash scripts/dev.sh <command>` |
| VS Code + recommended extensions (optional) | Latest | P0-02 | Prompted from `.vscode/extensions.json` |
| Java | 8 (native) or 17 | P1-04 (Spark engine) | Without Java, Spark tests are skipped |
| pandoc | 3.x | P0-04 (Word document) | `winget install JohnMacFarlane.Pandoc` |

### Mode B. Native Windows (Phases 1–3)

Install with the linked guides. Project-specific settings are in Environment Setup.

| Tool | Version | Needed from | Guide |
|---|---|---|---|
| Hadoop (HDFS) + winutils | 3.3.6 | P1-02 | [Hadoop](https://github.com/srimarrivada/BigData-Installation-on-Windows/blob/main/Install%20Apache%20Hadoop%203.3.6%20on%20Windows%2010.md) |
| MySQL | 8.0 | P1-11 | [MySQL](https://github.com/srimarrivada/MySQL-Installation-on-Windows10) |
| Hive (MySQL metastore) | 4.0.0 | P1-11 | [Hive](https://github.com/srimarrivada/BigData-Installation-on-Windows/blob/main/Install%20Apache%20Hive%204.0%20on%20Windows%2010%20and%20Configure%203%20Metastore%20Modes.md) |
| Spark | 3.5.1 | P1-13 (optional cluster runs) | [Spark](https://github.com/srimarrivada/BigData-Installation-on-Windows/blob/main/Install%20Apache%20Spark%203.5.1%20on%20Windows%2010%20and%20Integrate%20with%20Jupiter%20Notebook.md) |
| WSL2 (Ubuntu) + Airflow + OpenSSH Server | Airflow 3.1.3 | P1-13 | [Airflow guides](https://github.com/srimarrivada/Apache-Airflow-Zero-To-Cluster-On-Windows) |
| MongoDB (replica set) | 8.0.4 | P2-10 | [MongoDB](https://github.com/srimarrivada/BigData-Installation-on-Windows/blob/main/Install%20MongoDB%208.0.4%20with%20Sharded%20Cluster%20on%20Windows%2010%20and%20Connect%20from%20Python.md) |
| Redis (+ Sentinel) | 3.0.504 | P3-03 | [Redis](https://github.com/srimarrivada/Redis-Installation-on-Windows10) |
| Kafka (3 brokers) | 3.8.0 | P3-04 | [Kafka](https://github.com/srimarrivada/BigData-Installation-on-Windows/blob/main/Install%20Apache%20Kafka%203.8%20on%20Windows%2010%20and%20Integrate%20with%20Spark.md) |
| Cassandra (2 nodes) + Python 2.7 for cqlsh | 3.11.17, JDK 8u251 | P3-07 | [Cassandra](https://github.com/srimarrivada/BigData-Installation-on-Windows/blob/main/Install%20Apache%20Cassandra%203.11.17%20on%20Windows%2010%20and%20Access%20Cassandra%20Utilities.md) |
| Tableau Desktop (trial) / Tableau Public | Latest | P1-15 | [tableau.com](https://www.tableau.com/) |

### Mode C. Docker

| Tool | Needed From | Notes |
|---|---|---|
| Docker Desktop (WSL 2 backend, Compose v2.24+) | P0-08 (mock), P1-02 (HDFS) | 8 GB memory; 12–16 GB for Phase 3. [Guide](https://github.com/srimarrivada/Docker-Installation-on-Windows) |

### Mode D. Cloud

| Tool | Needed From |
|---|---|
| Azure subscription, Azure CLI, Terraform ≥ 1.6, Databricks CLI | P4-11 |
| AWS account, AWS CLI, Terraform | AWS-02 |

Mode A (laptop) needs only the "Every mode" rows. Each later step's chapter lists exactly what it needs.

## Developer Setup

Commands in this repo are shown as `make <command>`. **No make? Run `bash scripts/dev.sh <command>` instead.**
Both run the same script, so the results are identical. `make help` (or `bash scripts/dev.sh help`) lists every command.

```bash
# [Git Bash] needs Python 3.11.9 (py -3.11) and Git for Windows
make setup        # or: bash scripts/dev.sh setup   (creates .venv, dev tools, git hooks, .env)
make check        # or: bash scripts/dev.sh check   (everything a pull request must pass)
make doctor       # or: bash scripts/dev.sh doctor  (checks this machine against the active profile)
```

| make | Without make |
|---|---|
| `make setup` | `bash scripts/dev.sh setup` |
| `make check` | `bash scripts/dev.sh check` |
| `make check-fast` | `bash scripts/dev.sh check --fast` |
| `make test ARGS="-k scd2"` | `bash scripts/dev.sh test -k scd2` |
| `make doctor PROFILE=native ARGS=--strict` | `bash scripts/dev.sh doctor --profile native --strict` |
| `make fmt` · `make lint` · `make clean` | `bash scripts/dev.sh fmt` · `lint` · `clean` |

The mock-source quickstart arrives in P0-08.

## Documentation

The **Technical Implementation Document** (Word) is built from `docs/implementation/`. Every chapter includes the
complete code of the commit it was built from. A copy is attached to each phase release.

## Related

- [Enterprise Data Platform Evolution: Reference Architecture](https://github.com/srimarrivada/Enterprise-Data-Platform-Evolution-Reference-Architecture): The design this repo implements
- [Hybrid HR Data Platform: Reference Architecture](https://github.com/srimarrivada/Hybrid-HR-Data-Platform-Reference-Architecture): Shared decisions (Kimball modeling, idempotent loads, change detection, defense in depth)
- [BigData-Installation-on-Windows](https://github.com/srimarrivada/BigData-Installation-on-Windows) and [Apache-Airflow-Zero-To-Cluster-On-Windows](https://github.com/srimarrivada/Apache-Airflow-Zero-To-Cluster-On-Windows): Native tool setup used in Mode B

## Confidentiality

A personal reference implementation built on synthetic data. It contains no client or system names, real data,
production code, configurations, schedules or volumes.

## License

[MIT](LICENSE)

## Author

**Sri Adilakshmi Marrivada**: Data Platform Architect<br>
[LinkedIn](https://www.linkedin.com/in/sri-adilakshmi-marrivada/)
