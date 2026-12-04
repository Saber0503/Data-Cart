# Data-Cart

End-to-end e-commerce data engineering, ETL warehousing, and analytics pipeline built to transform raw transactional data into structured staging tables, schema documentation, and executive insights.

## Overview

**Data-Cart** unifies multi-entity e-commerce data—including orders, order details, products, categories, customers, payments, shipments, and returns—into a structured workflow spanning data preparation, automated SSIS ingestion into SQL Server, database schema/ERD documentation, and interactive reporting.

## Architecture & Pipeline

1. **Data Preparation & Source Datasets (`DATA SOURCE/`)**: Cleaned datasets ready for ingestion into the staging layer.
2. **ETL Pipeline (SSIS)**: Data Flow package (`Package.dtsx`) extracting cleaned flat-file sources and loading them into SQL Server staging tables via **OLE DB Destination** connectors.
3. **Database Layer & ERD Documentation (SQL Server / T-SQL)**: Staging and analytical database in SQL Server with metadata queries extracting tables, columns, data types, and constraints (`PK`, `FK`, `UNIQUE`, `CHECK`, `DEFAULT`, `NOT NULL`) for ERD modeling and `.bak` backups.
4. **Analytics & Presentation**: Interactive dashboard views and presentation deck summarizing KPIs across customers, delivered/undelivered orders, product catalog size, and top-performing products.

## Repository Structure


Data-Cart/
├── DATA SOURCE/              # Cleaned source datasets ready for ETL ingestion
├── DOCS/                     # Project documentation, ERD diagrams, and presentation slides
├── ETL_LOAD_DATA_DWH/        # SSIS ETL packages loading transformed data into the Data Warehouse
├── ETL_LOAD_DATA_STG_DB/     # SSIS ETL packages ingesting flat files into the Staging Database
├── SQL_ECOMMERCE/            # T-SQL scripts for Staging/DWH schemas, constraints, and metadata
├── Website & live dashboard/ # Web interface and interactive KPI dashboard
├── airflow/                  # Apache Airflow DAGs for pipeline scheduling and orchestration
├── notebooks/                # Jupyter Notebooks for exploratory analysis and data cleaning
├── scripts/                  # Python scripts for data generation and preprocessing
├── DATABASES.zip             # SQL Server database backups (.bak) for quick restoration
└── README.md
