# Tenant Renewal Prediction System

**AI-Powered Commercial Lease Renewal Analysis with SAP HANA Cloud**

A streamlined MCP (Model Context Protocol) server for SAP Joule that combines HANA Cloud database access and AI-powered renewal predictions to optimize commercial lease renewals.

---

## Project Structure

```
real-estate-demo/
├── scripts/                                    # Scripts organized by usage
│   ├── production/                             # Production/recurring scripts
│   │   ├── rpt1_prediction.py                  # RPT-1 Small model predictions
│   │   ├── tenant_crud.py                      # Tenant CRUD operations
│   │   └── price_elasticity.py                 # Price elasticity analysis (using RPT-1)
│   └── utils/                                  # Shared utilities
│       └── db_connection.py                    # Consolidated HANA connections
├── data/                                       # Data files
│   ├── training_data.csv                       # Training dataset (5000 records)
│   └── training_data.json                      # Training data for RPT-1
├── schema/                                     # Database schemas
│   └── training_data_schema.sql                # HANA table definitions
├── .venv/                                      # Virtual environment (gitignored)
├── .env                                        # Environment variables (gitignored)
├── .env.template                               # Environment template
├── manifest.yml                                # Cloud Foundry deployment config
├── server.py                                   # MCP server (main entry point)
├── requirements.txt                            # Python dependencies
├── pyproject.toml                              # Project metadata (uv)
└── README.md                                   # This file
```

**Note:** This MCP server requires pre-existing data in HANA Cloud and a configured RPT-1 Small deployment in SAP GenAI Hub.

---

## Overview

This system helps property managers and leasing teams make data-driven decisions about tenant lease renewals through a streamlined MCP (Model Context Protocol) server optimized for SAP Joule Studio.

**Core Capabilities:**

1. **Tenant Data Management** - Query, create, update, and delete tenant records in SAP HANA Cloud
2. **Renewal Predictions** - AI-powered probability scoring using SAP-RPT-1-Small foundation model
3. **Price Elasticity Analysis** - Optimize renewal pricing using marginal return analysis with RPT-1

---

## Features

### MCP Tools (8 Total)

**Data Access (4 tools)**

1. **`read_tenant_tool`** - Retrieve a single tenant record by ID from HANA DB
   - Takes tenant_id (required)
   - Returns complete tenant record as JSON object

2. **`create_tenant_record_tool`** - Create new tenant record in HANA DB

3. **`update_tenant_record_tool`** - Update existing tenant information in HANA DB

4. **`delete_tenant_record_tool`** - Delete tenant record from HANA DB

**AI/ML Predictions (2 tools)**

5. **`predict_renewal_rpt1_tool`** - Predict renewal for any tenant data using SAP-RPT-1-Small
   - Uses SAP's foundation model via GenAI Hub
   - Provides contextual reasoning and probability scores
   - Works with ANY tenant data (not limited to database records)

6. **`predict_renewal_rpt1_existing_tool`** - Predict renewal for existing database tenant using SAP-RPT-1-Small
   - Fetches tenant data from HANA automatically
   - Same prediction engine as manual tool

**Price Elasticity Analysis (2 tools)**

7. **`calculate_price_elasticity_tool`** - Calculate renewal probability across multiple price points
   - Tests 11 price points by default (±20% range from current rent)
   - Uses RPT-1 Small foundation model for predictions at each price point
   - Returns elasticity curve, elasticity metrics, and optimal pricing recommendation
   - Example: Current rent $10/sqft → tests $8-12/sqft range

8. **`calculate_price_elasticity_existing_tool`** - Price elasticity for existing database tenant
   - Convenience function that fetches tenant data automatically
   - Same comprehensive analysis as manual tool
   - Ideal for quick elasticity checks on existing tenants

---

## Technology Stack

- **FastMCP** - Model Context Protocol server framework
- **SAP HANA Cloud** - Tenant data storage
- **SAP GenAI Hub** - Access to RPT-1 Small foundation model
- **Python 3.11+** - Runtime environment

---

## Installation & Setup

### Prerequisites

Before installing and running this MCP server, ensure you have:

1. **SAP HANA Cloud Instance** with:
   - Access credentials (host, port, user, password)
   - Pre-existing `CRE_TRAINING_DATA` table with tenant data
   - Schema defined (see `schema/training_data_schema.sql`)

2. **SAP GenAI Hub Access** with:
   - RPT-1 Small deployment configured
   - AI Core credentials (client ID, secret, auth URL, base URL)
   - Deployment ID for RPT-1 Small model

3. **Python 3.11+** installed on your system

**Note:** This server is a production-ready MCP interface. It does NOT include data generation or model training scripts. You must have existing data in HANA Cloud and a configured RPT-1 deployment before running the server.

---

### Option 1: Local Development

#### 1. Create Virtual Environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

#### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

#### 3. Configure Environment

```bash
cp .env.template .env
# Edit .env with your HANA credentials and GenAI Hub deployment IDs
```

Required variables:
- `HANA_HOST`, `HANA_PORT`, `HANA_USER`, `HANA_PASSWORD` - HANA Cloud connection
- `RPT1SMALL_DEPLOYMENT_ID` - RPT-1 Small deployment ID
- `AICORE_CLIENT_ID`, `AICORE_CLIENT_SECRET` - GenAI Hub credentials
- `AICORE_AUTH_URL`, `AICORE_BASE_URL` - GenAI Hub endpoints

#### 4. Run the MCP Server

```bash
python server.py
```

The server will start on `http://localhost:8080` with FastMCP HTTP transport.

### Option 2: Cloud Foundry Deployment

#### Prerequisites
- Cloud Foundry CLI installed (`cf --version`)
- Logged into your Cloud Foundry environment
- **SAP HANA Cloud with existing tenant data**
- **SAP GenAI Hub with RPT-1 Small configured**

#### 1. Configure Manifest

Copy the template and add your credentials:

```bash
cp manifest.yml.template manifest.yml
```

Edit `manifest.yml` and replace all placeholder values with your actual credentials:
- `your-hana-instance-id` → Your HANA Cloud instance ID
- `your-hana-password` → Your HANA password
- `your-rpt1-deployment-id` → Your RPT-1 deployment ID
- `your-aicore-client-id` → Your AI Core client ID
- `your-aicore-client-secret` → Your AI Core client secret
- Update region-specific URLs

**⚠️ Important:** Keep `manifest.yml` secure and never commit it to git (already in `.gitignore`).

#### 2. Deploy to Cloud Foundry

```bash
cf push
```

The manifest.yml contains all environment variables, so no additional `cf set-env` commands are needed.

**Deployment Configuration:**
- **Memory**: 4GB (ML dependencies require significant memory)
- **Disk**: 4GB (large dependency footprint)
- **Python Version**: 3.11+ (specified in `runtime.txt`)
- **Health Check**: HTTP endpoint at `/health`
- **Timeout**: 180 seconds (allows time for initialization)

#### 3. Verify Deployment

```bash
# Check app status
cf app your-app-name

# View logs
cf logs your-app-name --recent

# Test health endpoint
curl https://your-app-name.cfapps.ap10.hana.ondemand.com/health
```

The deployed MCP server will be accessible at the Cloud Foundry-assigned route.

**Important:** Ensure your HANA Cloud database has the `CRE_TRAINING_DATA` table populated with tenant data before deploying.

---

## Data Requirements

This MCP server requires pre-existing data in SAP HANA Cloud:

### Required Table: CRE_TRAINING_DATA

Must contain tenant records with the following columns:
- Tenant_ID (Primary Key)
- Company_Headcount, Current_Space_Sqft, Number_of_Prior_Renewals
- Current_Contract_Duration_Months, Rental_Duration_Months, Months_Left_in_Lease
- Tenant_Space_Utilisation_Rate, Tenant_Satisfaction, History_of_Late_Payments
- Market_Avg_Rent_PSF, Local_Price_Momentum_Pct
- Current_Rent_PSF, Proposed_Rent_PSF, Target_Renewed

See `schema/training_data_schema.sql` for the complete table definition.

**Sample Data:** The `data/` directory contains sample CSV and JSON files with 5,000 synthetic tenant records that can be uploaded to HANA Cloud using standard HANA import tools.

---

## Model Architecture (RPT-1 Small)

### Input Features (14 total)

1. **Company_Headcount** - Company size: "1-10", "11-50", "51-200", "201-500", "500+" (encoded 0-4)
2. **Current_Space_Sqft** - Leased space in square feet
3. **Number_of_Prior_Renewals** - Count of previous renewals
4. **Current_Contract_Duration_Months** - Current contract length
5. **Rental_Duration_Months** - Total time as tenant
6. **Months_Left_in_Lease** - Time until lease expires
7. **Tenant_Space_Utilisation_Rate** - Space usage percentage (0-100)
8. **Tenant_Satisfaction** - Satisfaction score (0-10, median=7.0 for missing)
9. **History_of_Late_Payments** - Binary: "Yes"→1, "No"→0
10. **Market_Avg_Rent_PSF** - Average market rent per sq ft
11. **Local_Price_Momentum_Pct** - Market price trend percentage
12. **Current_Rent_PSF** - Current rent per square foot
13. **Proposed_Rent_PSF** - Proposed new rent per square foot
14. **Rent_Increase_Pct** - Calculated: `((proposed - current) / current) * 100`

### Output

```python
{
    "renewal_probability": float,      # 0-100% probability of renewal
    "predicted_class": str,            # "Renewed" or "Churned"
    "rent_increase_pct": float         # Calculated rent increase percentage
}
```

---

## Price Elasticity Analysis: How Optimal Price is Determined

The price elasticity tools use **marginal return analysis** to find the optimal price point that balances revenue increase with retention risk.

### Methodology

1. **Test Multiple Prices**: Analyzes 11 price points across a ±20% range from current rent using RPT-1
2. **Calculate Marginal Returns**: For each price increase, calculates how much renewal probability drops per dollar
3. **Find the Elbow**: Identifies where marginal returns start declining rapidly (diminishing returns)
4. **Recommend Before the Drop**: Suggests the price just before diminishing returns kick in

### Example

- **Current rent**: $10.50/sqft (92.86% renewal probability)
- **Test range**: $8.40 - $12.60
- **$10.92 (+4%)**: 88.43% probability — small drop, acceptable trade-off
- **$11.34 (+8%)**: 81.79% probability — steeper decline begins (diminishing returns)
- **Optimal: $10.92** — balances revenue increase with retention risk

### Why This Approach?

This methodology finds the "sweet spot" where you maximize revenue without hitting steep probability drops, rather than:
- **Naive highest probability**: Would always recommend the lowest price tested
- **Naive highest revenue**: Would ignore retention risk entirely
- **Marginal return (used)**: Finds practical balance between competing objectives

---

## Database Schema

### CRE_TRAINING_DATA Table

The main table for tenant data and model training:

```sql
CREATE COLUMN TABLE "DBADMIN"."CRE_TRAINING_DATA" (
    "Tenant_ID" VARCHAR(20) PRIMARY KEY,
    "Company_Headcount" VARCHAR(20),
    "Current_Space_Sqft" DOUBLE,
    "Number_of_Prior_Renewals" INTEGER,
    "Current_Contract_Duration_Months" INTEGER,
    "Rental_Duration_Months" INTEGER,
    "Months_Left_in_Lease" INTEGER,
    "Tenant_Space_Utilisation_Rate" DOUBLE,
    "Tenant_Satisfaction" DOUBLE,
    "History_of_Late_Payments" VARCHAR(5),
    "Market_Avg_Rent_PSF" DOUBLE,
    "Local_Price_Momentum_Pct" DOUBLE,
    "Current_Rent_PSF" DOUBLE,
    "Proposed_Rent_PSF" DOUBLE,
    "Target_Renewed" INTEGER
)
```

**Column Descriptions:**

| Column | Type | Description | Example Values |
|--------|------|-------------|----------------|
| `Tenant_ID` | VARCHAR(20) | Unique tenant identifier | T-00001, T-00002 |
| `Company_Headcount` | VARCHAR(20) | Company size range | "1-10", "11-50", "51-200", "201-500", "500+" |
| `Current_Space_Sqft` | DOUBLE | Leased space in square feet | 1000-250000 |
| `Number_of_Prior_Renewals` | INTEGER | Count of previous lease renewals | 0-3 |
| `Current_Contract_Duration_Months` | INTEGER | Length of current contract | 36, 60, 120 months |
| `Rental_Duration_Months` | INTEGER | Total months as tenant | 36-480 |
| `Months_Left_in_Lease` | INTEGER | Months until lease expires | 1-12 |
| `Tenant_Space_Utilisation_Rate` | DOUBLE | Space usage percentage | 5.0-100.0 |
| `Tenant_Satisfaction` | DOUBLE | Satisfaction score (nullable) | 2.5-10.0 |
| `History_of_Late_Payments` | VARCHAR(5) | Payment reliability flag | "Yes", "No" |
| `Market_Avg_Rent_PSF` | DOUBLE | Average market rent per sq ft | 43.95-67.60 |
| `Local_Price_Momentum_Pct` | DOUBLE | Market price trend | -0.026 to 0.054 |
| `Current_Rent_PSF` | DOUBLE | Current rent per square foot | 23.29-70.97 |
| `Proposed_Rent_PSF` | DOUBLE | Proposed new rent per sq ft | 24.90-98.70 |
| `Target_Renewed` | INTEGER | Renewal outcome (target variable) | 0 = Churned, 1 = Renewed |

---

## Joule Studio Integration

### MCP Server Response Size Limits

When exposing this MCP server to **SAP Joule Studio**, be aware of the following constraint:

**10KB Response Limit**: Joule Studio enforces a strict 10KB limit on individual tool responses from MCP servers. This system implements several safeguards to stay within this limit:

1. **Read Tenant Pagination**: Maximum 50 tenant records per response (~8.5KB)
2. **Elasticity Analysis**: Returns structured summary data to stay under limit

These limits ensure reliable operation within Joule Studio while providing comprehensive data for most use cases. For larger result sets, use filtering or pagination in your queries.

---

## Environment Variables

Required environment variables (see `.env.template`):

```bash
# HANA Cloud Connection
HANA_HOST=your-hana-host.hanacloud.ondemand.com
HANA_PORT=443
HANA_USER=DBADMIN
HANA_PASSWORD=your-password
HANA_DATABASE=DBADMIN
HANA_ENCRYPT=true

# SAP GenAI Hub - RPT-1 Small Model
RPT1SMALL_DEPLOYMENT_ID=your-rpt1-deployment-id
AICORE_CLIENT_ID=your-client-id
AICORE_CLIENT_SECRET=your-client-secret
AICORE_AUTH_URL=https://your-auth-url.authentication.ap10.hana.ondemand.com
AICORE_BASE_URL=https://api.ai.prod.your-region.aws.ml.hana.ondemand.com/v2
AICORE_RESOURCE_GROUP=default
```

---

## API Usage Examples

### Example 1: Get Tenant Data

```python
# Get tenant by ID
result = read_tenant_tool(tenant_id="T-00001")
```

### Example 2: Predict Renewal with RPT-1

```python
# Predict renewal for specific tenant data
result = predict_renewal_rpt1_tool(
    tenant_id="T-00001",
    company_headcount="51-200",
    current_space_sqft=12500.0,
    number_of_prior_renewals=2,
    current_contract_duration_months=60,
    rental_duration_months=180,
    months_left_in_lease=6,
    tenant_space_utilisation_rate=85.5,
    tenant_satisfaction=8.5,
    history_of_late_payments="No",
    local_price_momentum_pct=0.03,
    current_rent_psf=45.00,
    proposed_rent_psf=48.00
)
# Returns: {"renewal_probability": 87.5, "predicted_class": "Renewed", ...}
```

### Example 3: Calculate Price Elasticity

```python
# Analyze price sensitivity for existing tenant
result = calculate_price_elasticity_existing_tool(
    tenant_id="T-00001",
    price_range_pct=0.20,  # Test ±20% range
    num_price_points=11     # Test 11 different prices
)
# Returns: elasticity curve, metrics, and optimal pricing recommendation
```

---

## Additional Resources

- [FastMCP Documentation](https://github.com/jlowin/fastmcp)
- [SAP HANA Cloud Documentation](https://help.sap.com/docs/hana-cloud)
- [SAP GenAI Hub SDK Documentation](https://help.sap.com/doc/generative-ai-hub-sdk/CLOUD/en-US/index.html)

---

## Architecture Overview

### Current System Architecture

```
┌─────────────────────────────────────────────────────┐
│           SAP Joule Studio / MCP Client             │
└─────────────────────┬───────────────────────────────┘
                      │
                      ↓
┌─────────────────────────────────────────────────────┐
│            FastMCP Server (server.py)               │
│  ┌───────────────────────────────────────────────┐  │
│  │  8 MCP Tools:                                 │  │
│  │  • 4 CRUD Tools (tenant data)                 │  │
│  │  • 2 RPT-1 Prediction Tools                   │  │
│  │  • 2 Price Elasticity Tools                   │  │
│  └───────────────────────────────────────────────┘  │
└───────┬─────────────────────────────┬───────────────┘
        │                             │
        ↓                             ↓
┌───────────────────┐     ┌────────────────────────┐
│  SAP HANA Cloud   │     │   SAP GenAI Hub        │
│  ───────────────  │     │  ──────────────────    │
│  • Tenant Data    │     │  • RPT-1 Small Model   │
│  • CRE_TRAINING   │     │  • Foundation Model    │
│    _DATA table    │     │    Predictions         │
└───────────────────┘     └────────────────────────┘
```