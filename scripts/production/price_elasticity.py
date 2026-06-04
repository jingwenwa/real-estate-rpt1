"""
Price Elasticity Analysis Tool
Uses RPT-1 Small foundation model to calculate renewal probability at different price points
"""

import logging
import numpy as np
from typing import Dict, List, Any
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)


def calculate_price_elasticity(
    tenant_data: Dict[str, Any],
    current_rent_psf: float,
    price_range_pct: float = 0.20,
    num_price_points: int = 11,
    conn_context = None
) -> Dict[str, Any]:
    """
    Calculate renewal probability at different price points using RPT-1 Small.

    Args:
        tenant_data: Dictionary with tenant information (all fields except rent)
        current_rent_psf: Current rent per sqft per month
        price_range_pct: Percentage range to test above/below current rent (default: 20%)
        num_price_points: Number of price points to test (default: 11)
        conn_context: HANA connection context (optional, not used for RPT-1)

    Returns:
        Dictionary with price elasticity analysis including:
        - price_points: List of rental prices tested
        - renewal_probabilities: Corresponding renewal probabilities
        - elasticity_metrics: Price sensitivity metrics
        - recommendations: Pricing recommendations
    """

    # Import RPT-1 prediction function
    try:
        from scripts.production.rpt1_prediction import predict_renewal_rpt1
    except ImportError:
        return {
            "error": "RPT-1 prediction module not available",
            "note": "Ensure rpt1_prediction.py is in scripts/production/"
        }

    # Calculate price range
    min_price = current_rent_psf * (1 - price_range_pct)
    max_price = current_rent_psf * (1 + price_range_pct)

    # Generate price points
    price_points = np.linspace(min_price, max_price, num_price_points)
    price_points = [round(p, 2) for p in price_points]

    # Store results
    results = []
    renewal_probabilities = []

    logger.info(f"Testing {num_price_points} price points from ${min_price:.2f} to ${max_price:.2f} using RPT-1")

    # Test each price point
    for proposed_rent in price_points:
        # Calculate rent increase percentage
        rent_increase_pct = (proposed_rent - current_rent_psf) / current_rent_psf

        # Get prediction from RPT-1
        prediction = predict_renewal_rpt1(
            tenant_id=tenant_data.get('Tenant_ID', 'ELASTICITY_ANALYSIS'),
            company_headcount=tenant_data.get('Company_Headcount'),
            current_space_sqft=tenant_data.get('Current_Space_Sqft'),
            number_of_prior_renewals=tenant_data.get('Number_of_Prior_Renewals'),
            current_contract_duration_months=tenant_data.get('Current_Contract_Duration_Months'),
            rental_duration_months=tenant_data.get('Rental_Duration_Months'),
            months_left_in_lease=tenant_data.get('Months_Left_in_Lease'),
            tenant_space_utilisation_rate=tenant_data.get('Tenant_Space_Utilisation_Rate'),
            tenant_satisfaction=tenant_data.get('Tenant_Satisfaction'),
            history_of_late_payments=tenant_data.get('History_of_Late_Payments'),
            local_price_momentum_pct=tenant_data.get('Local_Price_Momentum_Pct'),
            current_rent_psf=current_rent_psf,
            proposed_rent_psf=proposed_rent
        )

        # Extract probability
        if 'error' in prediction:
            logger.error(f"Prediction failed for price ${proposed_rent:.2f}: {prediction['error']}")
            continue

        # Parse prediction result (returns decimal 0-1)
        probability_decimal = extract_probability_from_prediction(prediction)
        probability_pct = probability_decimal * 100.0  # Convert to percentage for storage/display

        results.append({
            'proposed_rent_psf': proposed_rent,
            'rent_increase_pct': round(rent_increase_pct * 100, 2),
            'renewal_probability': probability_pct  # Store as percentage
        })

        renewal_probabilities.append(probability_decimal)  # Keep as decimal for calculations

    if not results:
        return {
            "error": "No successful predictions",
            "note": "All price point predictions failed"
        }

    # Calculate elasticity metrics
    elasticity_metrics = calculate_elasticity_metrics(
        price_points[:len(results)],
        renewal_probabilities,
        current_rent_psf
    )

    # Generate recommendations
    recommendations = generate_pricing_recommendations(
        results,
        current_rent_psf
    )

    return {
        "price_elasticity_curve": results,
        "elasticity_metrics": elasticity_metrics,
        "recommendations": recommendations
    }


def extract_probability_from_prediction(prediction: Dict[str, Any]) -> float:
    """Extract renewal probability from RPT-1 prediction result.

    Returns probability as a decimal in the range [0.0, 1.0].
    Handles cases where RPT-1 returns percentage values (0-100) or decimals (0-1).
    """
    probability = None

    # Check if probability is directly available
    if 'probability' in prediction:
        probability = prediction['probability']
    elif 'renewal_probability' in prediction:
        probability = prediction['renewal_probability']
    # Check for error in prediction
    elif 'error' in prediction:
        logger.warning(f"Prediction error: {prediction['error']}")
        return 0.5  # Return 50% as default for failed predictions
    # Parse from prediction text/result
    elif 'prediction' in prediction:
        pred_text = str(prediction['prediction']).lower()

        # Look for probability percentage in text
        import re
        prob_match = re.search(r'(\d+\.?\d*)%', pred_text)
        if prob_match:
            probability = float(prob_match.group(1)) / 100.0
        # Binary prediction: renewed/churned
        elif 'renewed' in pred_text or 'renew' in pred_text:
            probability = 0.75  # High probability estimate
        elif 'churn' in pred_text or 'not renew' in pred_text:
            probability = 0.25  # Low probability estimate

    # Normalize probability to [0, 1] range
    # RPT-1 model returns percentages (0-100), need to convert to decimals (0-1)
    if probability is not None:
        if probability > 1.0:
            # Value is a percentage, convert to decimal
            probability = probability / 100.0
        return probability

    # Default: assume 50% if unclear
    logger.warning("Could not extract probability from prediction, defaulting to 0.5")
    return 0.5


def calculate_elasticity_metrics(
    price_points: List[float],
    probabilities: List[float],
    current_rent: float
) -> Dict[str, Any]:
    """Calculate price elasticity metrics."""

    if len(price_points) < 2:
        return {"error": "Insufficient data points for elasticity calculation"}

    # Find current rent index
    current_idx = min(range(len(price_points)),
                     key=lambda i: abs(price_points[i] - current_rent))

    # Calculate elasticity at current price
    # Elasticity = (% change in probability) / (% change in price)
    if current_idx > 0 and current_idx < len(price_points) - 1:
        price_change = (price_points[current_idx + 1] - price_points[current_idx - 1]) / price_points[current_idx]
        prob_change = (probabilities[current_idx + 1] - probabilities[current_idx - 1]) / probabilities[current_idx]
        elasticity = prob_change / price_change if price_change != 0 else 0
    else:
        elasticity = 0

    return {
        "elasticity_coefficient": round(elasticity, 3),
        "interpretation": interpret_elasticity(elasticity)
    }


def interpret_elasticity(elasticity: float) -> str:
    """Interpret elasticity coefficient."""
    if elasticity > -0.5:
        return "Inelastic: Tenant relatively insensitive to price changes"
    elif elasticity > -1.5:
        return "Moderately elastic: Price changes have moderate impact"
    else:
        return "Highly elastic: Tenant very sensitive to price changes"


def generate_pricing_recommendations(
    results: List[Dict],
    current_rent: float
) -> Dict[str, Any]:
    """Generate pricing recommendations based on elasticity analysis."""

    # Find optimal price using marginal return analysis
    # Look for the "elbow" where additional price increases cause disproportionate probability drops
    optimal_price, optimal_probability = find_optimal_price_marginal(results, current_rent)

    # Find probabilities at different price points
    current_result = min(results, key=lambda r: abs(r['proposed_rent_psf'] - current_rent))
    current_probability = current_result['renewal_probability']

    # Calculate potential uplift
    price_increase_pct = ((optimal_price - current_rent) / current_rent) * 100
    probability_increase = optimal_probability - current_probability

    # Generate recommendations
    recommendations = {
        "recommended_rent": optimal_price,
        "current_rent_change_pct": f"{price_increase_pct:+.1f}%",
        "expected_probability": round(optimal_probability, 2),
        "probability_gain": f"{probability_increase:+.2f}%"
    }

    return recommendations


def find_optimal_price_marginal(results: List[Dict], current_rent: float) -> tuple[float, float]:
    """
    Find optimal price based on marginal return analysis.

    Identifies the "elbow" point where additional price increases start causing
    disproportionate drops in renewal probability (diminishing returns).

    Strategy:
    - Calculate marginal probability loss per dollar increase for each price point
    - Find where this marginal loss accelerates significantly
    - Return the price just before diminishing returns kick in
    """

    # Sort results by price
    sorted_results = sorted(results, key=lambda r: r['proposed_rent_psf'])

    if len(sorted_results) < 3:
        # Not enough points, return current rent
        current_result = min(results, key=lambda r: abs(r['proposed_rent_psf'] - current_rent))
        return current_result['proposed_rent_psf'], current_result['renewal_probability']

    # Calculate marginal return for each adjacent price pair
    # Marginal return = (probability change) / (price change)
    marginal_returns = []
    for i in range(len(sorted_results) - 1):
        price_change = sorted_results[i + 1]['proposed_rent_psf'] - sorted_results[i]['proposed_rent_psf']
        prob_change = sorted_results[i + 1]['renewal_probability'] - sorted_results[i]['renewal_probability']

        # Marginal return: how much probability do we lose (or gain) per dollar increase
        marginal_return = prob_change / price_change if price_change != 0 else 0
        marginal_returns.append({
            'index': i,
            'price': sorted_results[i]['proposed_rent_psf'],
            'marginal_return': marginal_return
        })

    # Find the elbow: where marginal returns start declining rapidly
    # Strategy: Find the steepest decline in marginal returns
    best_idx = 0
    if len(marginal_returns) > 1:
        max_decline = 0
        for i in range(len(marginal_returns) - 1):
            decline = marginal_returns[i]['marginal_return'] - marginal_returns[i + 1]['marginal_return']

            # We want the point just before the steepest decline
            # But only consider points at or above current rent (don't recommend lowering)
            if (decline > max_decline and
                sorted_results[i]['proposed_rent_psf'] >= current_rent * 0.95):  # Allow small decreases
                max_decline = decline
                best_idx = i

    # If no good point found above current rent, use current rent
    if sorted_results[best_idx]['proposed_rent_psf'] < current_rent * 0.95:
        current_result = min(results, key=lambda r: abs(r['proposed_rent_psf'] - current_rent))
        return current_result['proposed_rent_psf'], current_result['renewal_probability']

    optimal_result = sorted_results[best_idx]
    return optimal_result['proposed_rent_psf'], optimal_result['renewal_probability']


async def calculate_price_elasticity_existing(
    tenant_id: str,
    price_range_pct: float = 0.20,
    num_price_points: int = 11,
    conn_context = None
) -> Dict[str, Any]:
    """
    Calculate price elasticity for an existing tenant in the database.

    Args:
        tenant_id: Tenant ID in the database
        price_range_pct: Percentage range to test (default: 20%)
        num_price_points: Number of price points (default: 11)
        conn_context: HANA connection context (optional, not used for RPT-1)

    Returns:
        Price elasticity analysis dictionary
    """

    # Import tenant CRUD functions
    try:
        from scripts.production.tenant_crud import read_tenant
    except ImportError:
        return {
            "error": "Tenant CRUD module not available",
            "note": "Ensure tenant_crud.py is in scripts/production/"
        }

    # Fetch tenant data
    tenant_data = read_tenant(tenant_id=tenant_id)

    # Check for errors
    if isinstance(tenant_data, dict) and 'error' in tenant_data:
        return {
            "error": "Failed to fetch tenant data",
            "details": tenant_data
        }

    # tenant_data is now a single dict, not an array
    current_rent = tenant_data.get('Current_Rent_PSF')

    if not current_rent:
        return {
            "error": "Current rent not available for tenant"
        }

    # Run elasticity analysis
    return calculate_price_elasticity(
        tenant_data=tenant_data,
        current_rent_psf=current_rent,
        price_range_pct=price_range_pct,
        num_price_points=num_price_points,
        conn_context=conn_context
    )
