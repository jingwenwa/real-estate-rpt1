"""
Tenant Renewal Assistant - FastMCP Server for SAP Joule Agents
Provides tenant renewal analysis with market research, HANA database access,
and AI-powered renewal predictions
"""

import os
import json
import logging
import hdbcli.dbapi as hana_db
from fastmcp import FastMCP
from fastmcp.tools.base import ToolResult, TextContent
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables with simplified logic
env_file = Path(".env")
if not env_file.exists():
    env_file = Path("../.env")
load_dotenv(env_file)

# Import HANA ML after environment variables are loaded
try:
    from hana_ml.dataframe import ConnectionContext
    from scripts.production.tenant_crud import (
        read_tenant,
        create_tenant,
        update_tenant,
        delete_tenant
    )
    from scripts.production.rpt1_prediction import (
        predict_renewal_rpt1,
        predict_renewal_rpt1_existing
    )
    HANA_ML_AVAILABLE = True
    RPT1_AVAILABLE = True
except ImportError as e:
    HANA_ML_AVAILABLE = False
    RPT1_AVAILABLE = False
    logger.warning(f"hana-ml or RPT-1 not available: {e}")


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("tenant-renewal-mcp")

# Initialize FastMCP server
mcp = FastMCP("TenantRenewalMCP")

# Global database connection
db_connection = None
hana_ml_connection = None

# Configuration from environment variables
HANA_HOST = os.getenv("HANA_HOST")
HANA_PORT = int(os.getenv("HANA_PORT", "443"))
HANA_USER = os.getenv("HANA_USER")
HANA_PASSWORD = os.getenv("HANA_PASSWORD")
HANA_DATABASE = os.getenv("HANA_DATABASE")
HANA_ENCRYPT = os.getenv("HANA_ENCRYPT", "true").lower() == "true"

def get_hana_connection():
    """Get or create HANA database connection with retry logic"""
    global db_connection

    if db_connection is None:
        if not all([HANA_HOST, HANA_USER, HANA_PASSWORD]):
            logger.warning("HANA connection parameters not fully configured")
            return None

        try:
            logger.info(f"Attempting to connect to HANA Cloud at {HANA_HOST}:{HANA_PORT}")
            db_connection = hana_db.connect(
                address=HANA_HOST,
                port=HANA_PORT,
                user=HANA_USER,
                password=HANA_PASSWORD,
                database=HANA_DATABASE,
                encrypt=HANA_ENCRYPT
            )
            logger.info("Successfully connected to HANA Cloud database")
        except Exception as e:
            logger.error(f"Failed to connect to HANA Cloud: {e}")
            db_connection = None
            return None

    # Test if connection is still alive
    try:
        if db_connection:
            cursor = db_connection.cursor()
            cursor.execute("SELECT 1 FROM DUMMY")
            cursor.fetchone()
            cursor.close()
            return db_connection
    except Exception as e:
        logger.warning(f"Connection test failed, reconnecting: {e}")
        db_connection = None
        return get_hana_connection()

    return db_connection


def get_hana_ml_connection():
    """Get or create HANA ML ConnectionContext for model operations"""
    global hana_ml_connection

    if not HANA_ML_AVAILABLE:
        return None

    if hana_ml_connection is None:
        if not all([HANA_HOST, HANA_USER, HANA_PASSWORD]):
            logger.warning("HANA ML connection parameters not configured")
            return None

        try:
            logger.info("Creating HANA ML ConnectionContext")
            hana_ml_connection = ConnectionContext(
                address=HANA_HOST,
                port=HANA_PORT,
                user=HANA_USER,
                password=HANA_PASSWORD,
                encrypt=HANA_ENCRYPT,
                sslValidateCertificate=False
            )
            logger.info("HANA ML connection established")

        except Exception as e:
            logger.error(f"Failed to create HANA ML connection: {e}")
            hana_ml_connection = None
            return None

    return hana_ml_connection

@mcp.tool()
def read_tenant_tool(tenant_id: str) -> ToolResult:
    """
    Read a single tenant record from HANA Cloud database.

    Retrieves complete tenant information for a specific tenant ID.
    Use this to get tenant details before making predictions or analysis.

    Args:
        tenant_id: Tenant identifier (e.g., "T-001", "T-1234") - REQUIRED

    Returns:
        JSON object with tenant record containing all fields:
        - Tenant_ID: Unique identifier
        - Company_Headcount: Company size ("1-10", "11-50", "51-200", "201-500", "500+")
        - Current_Space_Sqft: Leased space in square feet
        - Number_of_Prior_Renewals: Count of previous renewals
        - Months_Left_in_Lease: Time until current lease expires
        - Tenant_Satisfaction: Score 0-10 (null if unavailable)
        - History_of_Late_Payments: "Yes" or "No"
        - Current_Rent_PSF: Current rent per square foot
        - Proposed_Rent_PSF: Proposed new rent
        - And other lease/financial fields

    Example Response:
        {
          "Tenant_ID": "T-001",
          "Company_Headcount": "51-200",
          "Current_Space_Sqft": 12500.0,
          "Current_Rent_PSF": 10.50,
          ...
        }
    """
    result = read_tenant(tenant_id=tenant_id)
    result_json = json.dumps(result, indent=2, default=str)
    return ToolResult(content=[TextContent(type="text", text=result_json)])



@mcp.tool()
def create_tenant_record(
    tenant_id: str,
    company_headcount: str,
    current_space_sqft: float,
    number_of_prior_renewals: int,
    current_contract_duration_months: int,
    rental_duration_months: int,
    months_left_in_lease: int,
    tenant_space_utilisation_rate: float,
    tenant_satisfaction: float,
    history_of_late_payments: str,
    local_price_momentum_pct: float,
    current_rent_psf: float,
    proposed_rent_psf: float,
    rent_increase_pct: float,
    target_renewed: int
) -> ToolResult:
    """
    Create a new tenant record in HANA Cloud database.

    Inserts a new tenant into the CRE_TRAINING_DATA table. Use this to add
    data.

    Args:
        tenant_id: Unique identifier (e.g., "T-999")
        company_headcount: Company size - "1-10", "11-50", "51-200", "201-500", "500+"
        current_space_sqft: Leased space in square feet
        number_of_prior_renewals: Count of previous renewals
        current_contract_duration_months: Current contract length in months
        rental_duration_months: Total time as tenant in months
        months_left_in_lease: Months remaining on current lease
        tenant_space_utilisation_rate: Space usage percentage 0-100
        tenant_satisfaction: Satisfaction score 0-10
        history_of_late_payments: "Yes" or "No"
        local_price_momentum_pct: Market trend as decimal (e.g., 0.02)
        current_rent_psf: Current rent per square foot
        proposed_rent_psf: Proposed new rent per square foot
        rent_increase_pct: Rent increase as decimal (e.g., 0.05 for 5%)
        target_renewed: Actual outcome - 0=Churned, 1=Renewed

    Returns:
        JSON string with success confirmation or error message
    """
    result = create_tenant(
        tenant_id=tenant_id,
        company_headcount=company_headcount,
        current_space_sqft=current_space_sqft,
        number_of_prior_renewals=number_of_prior_renewals,
        current_contract_duration_months=current_contract_duration_months,
        rental_duration_months=rental_duration_months,
        months_left_in_lease=months_left_in_lease,
        tenant_space_utilisation_rate=tenant_space_utilisation_rate,
        tenant_satisfaction=tenant_satisfaction,
        history_of_late_payments=history_of_late_payments,
        local_price_momentum_pct=local_price_momentum_pct,
        current_rent_psf=current_rent_psf,
        proposed_rent_psf=proposed_rent_psf,
        rent_increase_pct=rent_increase_pct,
        target_renewed=target_renewed
    )
    result_json = json.dumps(result, indent=2)
    return ToolResult(content=[TextContent(type="text", text=result_json)])


@mcp.tool()
def update_tenant_record(
    tenant_id: str,
    company_headcount: str | None = None,
    current_space_sqft: float | None = None,
    number_of_prior_renewals: int | None = None,
    current_contract_duration_months: int | None = None,
    rental_duration_months: int | None = None,
    months_left_in_lease: int | None = None,
    tenant_space_utilisation_rate: float | None = None,
    tenant_satisfaction: float | None = None,
    history_of_late_payments: str | None = None,
    local_price_momentum_pct: float | None = None,
    current_rent_psf: float | None = None,
    proposed_rent_psf: float | None = None,
    rent_increase_pct: float | None = None,
    target_renewed: int | None = None
) -> ToolResult:
    """
    Update an existing tenant record in HANA Cloud database.

    Modifies specific fields of an existing tenant record. Only provided fields
    are updated; other fields remain unchanged. Use this to update lease terms,
    satisfaction scores, or other tenant attributes.

    Args:
        tenant_id: Unique identifier of tenant to update (required)
        company_headcount: Optional new company size
        current_space_sqft: Optional new leased space
        number_of_prior_renewals: Optional updated renewal count
        current_contract_duration_months: Optional new contract duration
        rental_duration_months: Optional new total rental duration
        months_left_in_lease: Optional updated months remaining
        tenant_space_utilisation_rate: Optional new utilization rate
        tenant_satisfaction: Optional new satisfaction score
        history_of_late_payments: Optional new payment history
        local_price_momentum_pct: Optional new market momentum
        current_rent_psf: Optional new current rent
        proposed_rent_psf: Optional new proposed rent
        rent_increase_pct: Optional new rent increase percentage
        target_renewed: Optional new actual outcome (0 or 1)

    Returns:
        JSON string with success confirmation including updated fields,
        or error message if tenant not found
    """
    result = update_tenant(
        tenant_id=tenant_id,
        company_headcount=company_headcount,
        current_space_sqft=current_space_sqft,
        number_of_prior_renewals=number_of_prior_renewals,
        current_contract_duration_months=current_contract_duration_months,
        rental_duration_months=rental_duration_months,
        months_left_in_lease=months_left_in_lease,
        tenant_space_utilisation_rate=tenant_space_utilisation_rate,
        tenant_satisfaction=tenant_satisfaction,
        history_of_late_payments=history_of_late_payments,
        local_price_momentum_pct=local_price_momentum_pct,
        current_rent_psf=current_rent_psf,
        proposed_rent_psf=proposed_rent_psf,
        rent_increase_pct=rent_increase_pct,
        target_renewed=target_renewed
    )
    result_json = json.dumps(result, indent=2)
    return ToolResult(content=[TextContent(type="text", text=result_json)])


@mcp.tool()
def delete_tenant_record(tenant_id: str) -> ToolResult:
    """
    Delete a tenant record from HANA Cloud database.

    Permanently removes a tenant record from the CRE_TRAINING_DATA table.
    Use with caution - this operation cannot be undone.

    Args:
        tenant_id: Unique identifier of tenant to delete (e.g., "T-001")

    Returns:
        JSON string with success confirmation or error if tenant not found
    """
    result = delete_tenant(tenant_id=tenant_id)
    result_json = json.dumps(result, indent=2)
    return ToolResult(content=[TextContent(type="text", text=result_json)])


@mcp.tool()
def predict_renewal_rpt1_tool(
    tenant_id: str,
    company_headcount: str,
    current_space_sqft: float,
    number_of_prior_renewals: int,
    current_contract_duration_months: int,
    rental_duration_months: int,
    months_left_in_lease: int,
    tenant_space_utilisation_rate: float,
    tenant_satisfaction: float,
    history_of_late_payments: str,
    local_price_momentum_pct: float,
    current_rent_psf: float,
    proposed_rent_psf: float
) -> ToolResult:
    """
    Predict tenant renewal using RPT-1 Small foundation model (SAP GenAI Hub).

    Uses SAP's RPT-1 Small foundation model for advanced contextual reasoning about
    tenant renewal. RPT-1 can understand complex patterns and relationships in the
    training data to make more nuanced predictions than traditional ML models.

    Args:
        tenant_id: Unique tenant identifier for reference (e.g., "T-001")
        company_headcount: Company size - "1-10", "11-50", "51-200", "201-500", or "500+"
        current_space_sqft: Leased space in square feet (e.g., 5000.0)
        number_of_prior_renewals: Count of previous renewals (e.g., 0, 1, 2)
        current_contract_duration_months: Current contract length in months (e.g., 36)
        rental_duration_months: Total time as tenant in months (e.g., 120)
        months_left_in_lease: Months remaining on current lease (e.g., 6)
        tenant_space_utilisation_rate: Space usage percentage 0-100 (e.g., 75.5)
        tenant_satisfaction: Satisfaction score 0-10 (e.g., 8.5)
        history_of_late_payments: "Yes" or "No" for payment history
        local_price_momentum_pct: Market trend as decimal (e.g., 0.02 for 2%)
        current_rent_psf: Current rent per square foot (e.g., 42.00)
        proposed_rent_psf: Proposed new rent per square foot (e.g., 48.00)

    Returns:
        JSON string containing:
        - renewal_probability: Predicted probability of renewal (0-100%)
        - predicted_class: "Renewed" or "Churned"
        - rent_increase_pct: Percentage increase from current rent

    Note:
        Requires RPT1SMALL_DEPLOYMENT_ID to be configured in environment.
        RPT-1 provides contextual understanding but predicts single price points
        (unlike Logistic Regression which can test multiple scenarios at once).
    """
    if not RPT1_AVAILABLE:
        result_json = json.dumps({
            "error": "RPT-1 prediction not available",
            "note": "Check gen-ai-hub package installation and GenAI Hub configuration"
        })
        return ToolResult(content=[TextContent(type="text", text=result_json)])

    try:
        result = predict_renewal_rpt1(
            tenant_id=tenant_id,
            company_headcount=company_headcount,
            current_space_sqft=current_space_sqft,
            number_of_prior_renewals=number_of_prior_renewals,
            current_contract_duration_months=current_contract_duration_months,
            rental_duration_months=rental_duration_months,
            months_left_in_lease=months_left_in_lease,
            tenant_space_utilisation_rate=tenant_space_utilisation_rate,
            tenant_satisfaction=tenant_satisfaction,
            history_of_late_payments=history_of_late_payments,
                local_price_momentum_pct=local_price_momentum_pct,
            current_rent_psf=current_rent_psf,
            proposed_rent_psf=proposed_rent_psf
        )

        result_json = json.dumps(result, indent=2, default=str)
        return ToolResult(content=[TextContent(type="text", text=result_json)])

    except Exception as e:
        logger.error(f"RPT-1 prediction failed: {e}")
        result_json = json.dumps({"error": f"RPT-1 prediction failed: {str(e)}"})
        return ToolResult(content=[TextContent(type="text", text=result_json)])


@mcp.tool()
def predict_renewal_rpt1_existing_tool(
    tenant_id: str,
    proposed_rent_psf: float,
    local_price_momentum_pct: float | None = None
) -> ToolResult:
    """
    Predict renewal for existing tenant using RPT-1 foundation model.

    Convenience function that fetches tenant data from the database and predicts
    renewal using SAP's RPT-1 Small foundation model. Provides advanced contextual
    reasoning compared to traditional ML models.

    Args:
        tenant_id: Unique tenant identifier (e.g., "T-001")
        proposed_rent_psf: Proposed rent per square foot (e.g., 48.50)
                            If not provided, uses value from database.
        local_price_momentum_pct: Optional override for market momentum (as decimal).
                                 If not provided, uses value from database.

    Returns:
        JSON string containing:
        - renewal_probability: Predicted probability of renewal (0-100%)
        - predicted_class: "Renewed" or "Churned"
        - rent_increase_pct: Percentage increase from current rent

    Note:
        Tenant must exist in CRE_TRAINING_PREPROCESSED table.
        Requires RPT1SMALL_DEPLOYMENT_ID environment variable.
    """
    if not RPT1_AVAILABLE:
        result_json = json.dumps({
            "error": "RPT-1 prediction not available",
            "note": "Check gen-ai-hub package installation"
        })
        return ToolResult(content=[TextContent(type="text", text=result_json)])

    try:
        conn = get_hana_ml_connection()
        if not conn:
            # Fallback to regular hdbcli connection
            conn = get_hana_connection()
            if not conn:
                result_json = json.dumps({"error": "Database connection not available"})
                return ToolResult(content=[TextContent(type="text", text=result_json)])

        result = predict_renewal_rpt1_existing(
            tenant_id=tenant_id,
            proposed_rent_psf=proposed_rent_psf,
            conn_context=conn,
                local_price_momentum_pct=local_price_momentum_pct
        )

        result_json = json.dumps(result, indent=2, default=str)
        return ToolResult(content=[TextContent(type="text", text=result_json)])

    except ValueError as e:
        result_json = json.dumps({"error": f"Tenant not found: {str(e)}"})
        return ToolResult(content=[TextContent(type="text", text=result_json)])
    except Exception as e:
        logger.error(f"RPT-1 prediction failed: {e}")
        result_json = json.dumps({"error": f"Prediction failed: {str(e)}"})
        return ToolResult(content=[TextContent(type="text", text=result_json)])


@mcp.tool()
def calculate_price_elasticity_tool(
    # Tenant data
    company_headcount: str,
    current_space_sqft: float,
    number_of_prior_renewals: int,
    current_contract_duration_months: int,
    rental_duration_months: int,
    months_left_in_lease: int,
    tenant_space_utilisation_rate: float,
    tenant_satisfaction: float,
    history_of_late_payments: str,
    local_price_momentum_pct: float,
    current_rent_psf: float,
    # Analysis parameters
    tenant_id: str = "ELASTICITY_ANALYSIS",
    price_range_pct: float = 0.20,
    num_price_points: int = 11
) -> ToolResult:
    """
    Calculate price elasticity: how renewal probability changes across rental price points.

    Uses RPT-1 Small foundation model to predict renewal probability at multiple
    price points, generating a comprehensive price elasticity analysis with:
    - Renewal probability curve across price range
    - Elasticity metrics (coefficient, sensitivity, interpretation)
    - Optimal pricing recommendations

    Args:
        company_headcount: Company size category ("1-10", "11-50", "51-200", "201-500", "500+")
        current_space_sqft: Leased space in square feet
        number_of_prior_renewals: Number of previous lease renewals
        current_contract_duration_months: Current contract length in months
        rental_duration_months: Total time as tenant in months
        months_left_in_lease: Months until lease expires
        tenant_space_utilisation_rate: Space usage percentage (0-100)
        tenant_satisfaction: Satisfaction score (0-10)
        history_of_late_payments: Payment history ("Yes" or "No")
        local_price_momentum_pct: Market trend percentage (as decimal, e.g., 0.03 for 3%)
        current_rent_psf: Current rent per sqft per month
        tenant_id: Optional tenant identifier (default: "ELASTICITY_ANALYSIS")
        price_range_pct: Percentage range to test above/below current (default: 0.20 = ±20%)
        num_price_points: Number of price points to test (default: 11)

    Returns:
        JSON string containing:
        - tenant_summary: Test parameters and range info
        - price_elasticity_curve: Array of {proposed_rent_psf, rent_increase_pct, renewal_probability}
        - elasticity_metrics: Statistical analysis of price sensitivity
            * elasticity_coefficient: How responsive renewal probability is to price changes
              (negative value indicates inverse relationship; closer to 0 = less sensitive)
            * interpretation: Human-readable classification (Inelastic/Moderately elastic/Highly elastic)
        - recommendations: {recommended_rent, current_rent_change_pct, expected_probability, probability_gain}

    Example:
        Testing ±20% range around $10/sqft with 11 price points:
        Tests: $8.00, $8.40, $8.80, $9.20, $9.60, $10.00, $10.40, $10.80, $11.20, $11.60, $12.00
        Returns probability at each point with optimal pricing recommendation.
    """
    try:
        from scripts.production.price_elasticity import calculate_price_elasticity

        # Get HANA connection
        conn = get_hana_ml_connection()
        if not conn:
            result_json = json.dumps({
                "error": "HANA connection not available",
                "note": "Check HANA credentials in .env file"
            })
            return ToolResult(content=[TextContent(type="text", text=result_json)])

        # Prepare tenant data
        tenant_data = {
            'Tenant_ID': tenant_id,
            'Company_Headcount': company_headcount,
            'Current_Space_Sqft': current_space_sqft,
            'Number_of_Prior_Renewals': number_of_prior_renewals,
            'Current_Contract_Duration_Months': current_contract_duration_months,
            'Rental_Duration_Months': rental_duration_months,
            'Months_Left_in_Lease': months_left_in_lease,
            'Tenant_Space_Utilisation_Rate': tenant_space_utilisation_rate,
            'Tenant_Satisfaction': tenant_satisfaction,
            'History_of_Late_Payments': history_of_late_payments,
            'Local_Price_Momentum_Pct': local_price_momentum_pct
        }

        result = calculate_price_elasticity(
            tenant_data=tenant_data,
            current_rent_psf=current_rent_psf,
            price_range_pct=price_range_pct,
            num_price_points=num_price_points,
            conn_context=conn
        )

        result_json = json.dumps(result, indent=2, default=str)
        return ToolResult(content=[TextContent(type="text", text=result_json)])

    except ImportError as e:
        result_json = json.dumps({
            "error": "Price elasticity module not available",
            "details": str(e)
        })
        return ToolResult(content=[TextContent(type="text", text=result_json)])
    except Exception as e:
        logger.error(f"Price elasticity calculation failed: {e}")
        result_json = json.dumps({"error": f"Analysis failed: {str(e)}"})
        return ToolResult(content=[TextContent(type="text", text=result_json)])


@mcp.tool()
async def calculate_price_elasticity_existing_tool(
    tenant_id: str,
    price_range_pct: float = 0.20,
    num_price_points: int = 11
) -> ToolResult:
    """
    Calculate price elasticity for an existing tenant in the database.

    Convenience function that fetches tenant data from HANA and performs complete
    price elasticity analysis using RPT-1 Small foundation model.

    Args:
        tenant_id: Unique tenant identifier (e.g., "T-00001")
        price_range_pct: Percentage range to test (default: 0.20 = ±20%)
        num_price_points: Number of price points to test (default: 11)

    Returns:
        JSON string containing:
        - tenant_summary: Test parameters and range info
        - price_elasticity_curve: Array of {proposed_rent_psf, rent_increase_pct, renewal_probability}
        - elasticity_metrics: Statistical analysis of price sensitivity
            * elasticity_coefficient: How responsive renewal probability is to price changes
              (negative value indicates inverse relationship; closer to 0 = less sensitive)
            * interpretation: Human-readable classification (Inelastic/Moderately elastic/Highly elastic)
        - recommendations: {recommended_rent, current_rent_change_pct, expected_probability, probability_gain}

    Example:
        For tenant T-00001 with current rent $10/sqft:
        - Tests range: $8.00 - $12.00
        - Returns optimal price point and renewal probabilities at each price
        - Provides optimal pricing recommendation

    Note:
        Tenant must exist in CRE_TRAINING_DATA table.
        Uses RPT-1 Small foundation model for predictions.
    """
    try:
        from scripts.production.price_elasticity import calculate_price_elasticity_existing

        # Get HANA connection
        conn = get_hana_ml_connection()
        if not conn:
            result_json = json.dumps({
                "error": "HANA connection not available",
                "note": "Check HANA credentials in .env file"
            })
            return ToolResult(content=[TextContent(type="text", text=result_json)])

        result = await calculate_price_elasticity_existing(
            tenant_id=tenant_id,
            price_range_pct=price_range_pct,
            num_price_points=num_price_points,
            conn_context=conn
        )

        result_json = json.dumps(result, indent=2, default=str)
        return ToolResult(content=[TextContent(type="text", text=result_json)])

    except ImportError as e:
        result_json = json.dumps({
            "error": "Price elasticity module not available",
            "details": str(e)
        })
        return ToolResult(content=[TextContent(type="text", text=result_json)])
    except Exception as e:
        logger.error(f"Price elasticity calculation failed: {e}")
        result_json = json.dumps({"error": f"Analysis failed: {str(e)}"})
        return ToolResult(content=[TextContent(type="text", text=result_json)])


@mcp.resource("health://status")
def health_status() -> ToolResult:
    """Health check resource"""
    hana_status = "connected" if get_hana_connection() else "disconnected"
    hana_ml_status = "connected" if get_hana_ml_connection() else "disconnected"
    rpt1_status = "available" if RPT1_AVAILABLE else "not available"

    return json.dumps({
        "status": "healthy",
        "hana_database": hana_status,
        "hana_ml_connection": hana_ml_status,
        "rpt1_model": rpt1_status,
        "use_case": "tenant_renewal_analysis",
        "tools_available": 8,
        "models": {
            "rpt1_foundation": {
                "model": "RPT-1 Small via GenAI Hub",
                "provider": "SAP GenAI Hub",
                "features": "Natural language reasoning, contextual analysis, price elasticity"
            } if RPT1_AVAILABLE else None
        }
    }, indent=2)


@mcp.resource("schema://training-data")
def training_data_schema() -> ToolResult:
    """SQL schema for training data tables"""
    schema_path = "schema/training_data_schema.sql"
    try:
        with open(schema_path, 'r') as f:
            return f.read()
    except FileNotFoundError:
        return "-- Schema file not found\n-- Expected at: schema/training_data_schema.sql"


if __name__ == "__main__":
    # Initialize database connections on startup
    get_hana_connection()
    if HANA_ML_AVAILABLE:
        get_hana_ml_connection()

    # Check if running on Cloud Foundry (has PORT env var)
    if os.environ.get("PORT"):
        # Cloud Foundry - FastMCP HTTP transport
        port = int(os.environ.get("PORT", 8080))

        print(f"Starting Tenant Renewal MCP Server on Cloud Foundry port {port}")
        print("\nTENANT RENEWAL ANALYSIS TOOLS")
        print("=" * 60)
        print("\nData Access Tools:")
        print("  1. read_tenant_tool         - Get tenant profile from HANA")
        print("  2. create_tenant_record     - Create new tenant")
        print("  3. update_tenant_record     - Update tenant data")
        print("  4. delete_tenant_record     - Delete tenant")
        print("\nAI Analysis Tools:")
        print("  5. predict_renewal_rpt1_tool          - RPT-1 predictions")
        print("  6. predict_renewal_rpt1_existing_tool - RPT-1 for existing tenant")
        print("\nPrice Elasticity Tools:")
        print("  7. calculate_price_elasticity_tool          - Price elasticity analysis")
        print("  8. calculate_price_elasticity_existing_tool - Elasticity for existing tenant")
        print("\nAvailable Resources:")
        print("  - health://status")
        print("\nTransport: HTTP (streamable)")
        print("Endpoints:")
        print("  - POST /mcp (MCP protocol)")
        print("  - GET /health (Cloud Foundry health checks)")
        print("  - GET /tools (Tool discovery)")
        print("  - GET /resources (Resource discovery)")
        print("=" * 60)

        # Run with uvicorn
        import uvicorn
        app = mcp.http_app()
        uvicorn.run(app, host="0.0.0.0", port=port)


    else:
        # Local development - stdio transport
        print("\n" + "=" * 60)
        print("TENANT RENEWAL ASSISTANT - MCP SERVER")
        print("=" * 60)
        print("\nServer initialized successfully!")
        print("Use 'fastmcp dev server.py' to run the development server")
        print("\nAVAILABLE TOOLS (8):")
        print("\nData Access (4):")
        print("  1. read_tenant_tool         - Get tenant by ID")
        print("  2. create_tenant_record     - Create new tenant")
        print("  3. update_tenant_record     - Update tenant data")
        print("  4. delete_tenant_record     - Delete tenant")
        print("\nRPT-1 Predictions (2):")
        print("  5. predict_renewal_rpt1_tool          - Predict renewal (manual)")
        print("  6. predict_renewal_rpt1_existing_tool - Predict renewal (existing)")
        print("\nPrice Elasticity (2):")
        print("  7. calculate_price_elasticity_tool          - Price elasticity analysis")
        print("  8. calculate_price_elasticity_existing_tool - Elasticity (existing)")
        print("\nResources:")
        print("  - health://status")
        print("  - schema://training-data")
        print("\nTransport: stdio (Standard I/O)")
        print("=" * 60)
        print()

        # FastMCP stdio transport for local development
        mcp.run()
