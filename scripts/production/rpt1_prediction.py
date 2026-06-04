"""
RPT-1 Small Foundation Model Prediction for Tenant Renewal
Uses SAP GenAI Hub's RPT-1 Small model via native SAP client
"""

import os
import json
import logging
import math
from typing import Dict, Any
from pathlib import Path
from dotenv import load_dotenv
from gen_ai_hub.proxy.native.sap.models import RPTRequest, PredictionConfig, TargetColumn
from gen_ai_hub.proxy.native.sap.client import RPTClient

load_dotenv()

logger = logging.getLogger(__name__)


def scrub_nan_values(data, preserve_none_in_keys=None):
    """Recursively replace NaN, None, and inf values with safe defaults."""
    if preserve_none_in_keys is None:
        preserve_none_in_keys = set()

    if isinstance(data, dict):
        result = {}
        for k, v in data.items():
            if k in preserve_none_in_keys and v is None:
                # Preserve None for specified keys
                result[k] = None
            else:
                result[k] = scrub_nan_values(v, preserve_none_in_keys)
        return result
    elif isinstance(data, list):
        return [scrub_nan_values(item, preserve_none_in_keys) for item in data]
    elif isinstance(data, float):
        if math.isnan(data) or math.isinf(data):
            return 0.0
        return data
    elif data is None:
        return 0.0
    else:
        return data


def load_training_data() -> Dict[str, Any]:
    """Load training data JSON for RPT-1 context."""
    json_path = Path('data/training_data.json')

    if not json_path.exists():
        raise FileNotFoundError(
            f"Training data JSON not found at {json_path}. "
            "Generate training data first with scripts/generate_training_data.py"
        )

    with open(json_path, 'r') as f:
        return json.load(f)


def predict_renewal_rpt1(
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
) -> Dict[str, Any]:
    """Predict tenant renewal using RPT-1 foundation model via SAP GenAI Hub."""
    try:
        # Load training data for context
        training_data = load_training_data()

        # Calculate rent increase
        rent_increase_pct = ((proposed_rent_psf - current_rent_psf) / current_rent_psf)

        # Validate rent_increase_pct
        import math
        if math.isnan(rent_increase_pct) or math.isinf(rent_increase_pct):
            logger.warning(f"Invalid rent_increase_pct calculated: {rent_increase_pct}, using 0.0")
            rent_increase_pct = 0.0

        # Convert History_of_Late_Payments to integer (0 or 1)
        late_payment_value = 1 if history_of_late_payments == "Yes" else 0

        # Create prediction row - ensure no None/NaN values
        # Match training data format exactly
        prediction_row = {
            "Tenant_ID": tenant_id,
            "Company_Headcount": company_headcount,
            "Current_Space_Sqft": int(current_space_sqft),
            "Number_of_Prior_Renewals": number_of_prior_renewals,
            "Current_Contract_Duration_Months": current_contract_duration_months,
            "Rental_Duration_Months": rental_duration_months,
            "Months_Left_in_Lease": months_left_in_lease,
            "Tenant_Space_Utilisation_Rate": float(tenant_space_utilisation_rate),  # As percentage (e.g., 75.0)
            "Tenant_Satisfaction": float(tenant_satisfaction) if tenant_satisfaction is not None else 7.0,
            "History_of_Late_Payments": late_payment_value,
            "Local_Price_Momentum_Pct": float(local_price_momentum_pct),  # As decimal (e.g., 0.022)
            "Current_Rent_PSF": float(current_rent_psf),
            "Proposed_Rent_PSF": float(proposed_rent_psf),
            "Rent_Increase_Pct": float(rent_increase_pct),  # As decimal (e.g., 0.0711)
            "Target_Renewed": "[PREDICT]"  # Use "[PREDICT]" as specified in docs
        }

        # Log prediction row to verify inputs
        logger.info(f"Prediction row being sent to RPT-1:")
        logger.info(f"  Proposed_Rent_PSF: {prediction_row['Proposed_Rent_PSF']}")
        logger.info(f"  Current_Rent_PSF: {prediction_row['Current_Rent_PSF']}")
        logger.info(f"  Rent_Increase_Pct: {prediction_row['Rent_Increase_Pct']}")

        # Validate no NaN values in prediction row
        import math
        for key, value in prediction_row.items():
            if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
                raise ValueError(f"Invalid value for {key}: {value}")

        # Use ALL training rows for context (no sampling)
        # Filter and clean training rows to remove NaN values
        # API LIMIT: Maximum 2176 rows total (including prediction row)
        MAX_TOTAL_ROWS = 2176
        MAX_TRAINING_ROWS = MAX_TOTAL_ROWS - 1  # Reserve 1 for prediction row

        valid_training_rows = []
        for row in training_data['rows']:
            # Check all required fields are present and not None
            if (row.get('Tenant_Satisfaction') is not None
                and row.get('Target_Renewed') is not None
                and row.get('Company_Headcount') is not None
                and row.get('Tenant_ID') is not None):

                # Replace any remaining None values with defaults
                cleaned_row = {}
                for key, value in row.items():
                    if value is None:
                        # Set appropriate defaults based on column type
                        if 'Satisfaction' in key:
                            cleaned_row[key] = 7.0
                        elif 'Pct' in key or 'Rate' in key:
                            cleaned_row[key] = 0.0
                        else:
                            cleaned_row[key] = 0
                    else:
                        cleaned_row[key] = value

                valid_training_rows.append(cleaned_row)

        if len(valid_training_rows) < 100:
            raise ValueError(f"Not enough valid training data: only {len(valid_training_rows)} complete rows found")

        logger.info(f"Total valid training rows available: {len(valid_training_rows)}")

        # Sample training rows if exceeding API limit
        # API allows max 2176 total rows (training + prediction)
        if len(valid_training_rows) > MAX_TRAINING_ROWS:
            logger.info(f"Sampling {MAX_TRAINING_ROWS} rows from {len(valid_training_rows)} (API limit: {MAX_TOTAL_ROWS} total)")
            import random
            random.seed(42)  # Reproducible sampling
            valid_training_rows = random.sample(valid_training_rows, MAX_TRAINING_ROWS)
        else:
            logger.info(f"Using all {len(valid_training_rows)} training rows (within API limit)")

        # Combine training rows with prediction row
        all_rows = valid_training_rows + [prediction_row]

        # Final scrub to remove any remaining NaN/None/inf values
        # But preserve "[PREDICT]" string in Target_Renewed column
        all_rows_cleaned = []
        for row in all_rows:
            if row.get('Target_Renewed') == "[PREDICT]":
                # Preserve the [PREDICT] marker
                cleaned_row = scrub_nan_values(row, preserve_none_in_keys=set())
                cleaned_row['Target_Renewed'] = "[PREDICT]"
                all_rows_cleaned.append(cleaned_row)
            else:
                all_rows_cleaned.append(scrub_nan_values(row, preserve_none_in_keys=set()))
        all_rows = all_rows_cleaned

        logger.info(f"Total rows being sent to RPT-1: {len(all_rows)}")

        # Create RPT-1 request using native client
        client = RPTClient()

        # Create data schema based on training data structure
        # Valid dtypes: "string", "numeric", or "date"
        data_schema = {
            "Tenant_ID": {"dtype": "string"},
            "Company_Headcount": {"dtype": "string"},
            "Current_Space_Sqft": {"dtype": "numeric"},
            "Number_of_Prior_Renewals": {"dtype": "numeric"},
            "Current_Contract_Duration_Months": {"dtype": "numeric"},
            "Rental_Duration_Months": {"dtype": "numeric"},
            "Months_Left_in_Lease": {"dtype": "numeric"},
            "Tenant_Space_Utilisation_Rate": {"dtype": "numeric"},
            "Tenant_Satisfaction": {"dtype": "numeric"},
            "History_of_Late_Payments": {"dtype": "numeric"},
            "Local_Price_Momentum_Pct": {"dtype": "numeric"},
            "Current_Rent_PSF": {"dtype": "numeric"},
            "Proposed_Rent_PSF": {"dtype": "numeric"},
            "Rent_Increase_Pct": {"dtype": "numeric"},
            "Target_Renewed": {"dtype": "numeric"}
        }

        body = RPTRequest(
            prediction_config=PredictionConfig(
                target_columns=[
                    TargetColumn(
                        name="Target_Renewed",
                        task_type="classification",
                        prediction_placeholder="[PREDICT]",
                        top_k=1
                    )
                ]
            ),
            index_column="Tenant_ID",
            data_schema=data_schema,
            rows=all_rows
        )

        # Call RPT-1
        import time
        call_timestamp = time.time()

        # Get deployment ID from environment variable
        deployment_id = os.getenv('RPT1SMALL_DEPLOYMENT_ID')

        if not deployment_id:
            raise ValueError("RPT1SMALL_DEPLOYMENT_ID environment variable not set")

        logger.info(f"Calling RPT-1 with deployment_id: {deployment_id} at {call_timestamp}")
        logger.info(f"Prediction row Rent_Increase_Pct: {prediction_row['Rent_Increase_Pct']}")
        logger.info(f"Total training rows: {len(valid_training_rows)}")
        logger.info(f"Total rows in request: {len(all_rows)}")

        # Use deployment_id parameter instead of model_name
        try:
            response = client.predict(body=body, deployment_id=deployment_id)
            logger.info(f"RPT-1 call completed at {time.time()}")
        except Exception as e:
            logger.error(f"RPT-1 prediction failed: {e}")
            logger.error(f"Request body structure:")
            logger.error(f"  - index_column: {body.index_column}")
            logger.error(f"  - target columns: {[tc.name for tc in body.prediction_config.target_columns]}")
            logger.error(f"  - data schema columns: {list(body.data_schema.keys())}")
            logger.error(f"  - number of rows: {len(body.rows)}")
            logger.error(f"  - prediction row keys: {list(prediction_row.keys())}")

            # Try to get the actual HTTP response details
            if hasattr(e, '__cause__') and e.__cause__:
                cause = e.__cause__
                logger.error(f"Root cause: {type(cause).__name__}: {cause}")
                if hasattr(cause, 'response'):
                    resp = cause.response
                    logger.error(f"HTTP Status: {resp.status_code}")
                    logger.error(f"Response Headers: {dict(resp.headers)}")
                    logger.error(f"Response Body: {resp.text[:1000]}")  # First 1000 chars

            return {"error": str(e)}

        logger.info(f"RPT-1 response type: {type(response)}")
        logger.info(f"Predictions type: {type(response.predictions)}")
        if response.predictions:
            logger.info(f"First prediction type: {type(response.predictions[0])}")
            logger.info(f"Prediction attributes: {dir(response.predictions[0])}")

        # Parse predictions according to API documentation
        # predictions[i] corresponds to query row i
        # predictions[i].Target_Renewed is an array of predictions for that column
        # predictions[i].Target_Renewed[0].prediction is the predicted value
        # predictions[i].Target_Renewed[0].confidence is the confidence score
        predictions = response.predictions

        logger.info(f"Total predictions returned: {len(predictions)}")
        logger.info(f"Total rows sent: {len(all_rows)}")

        if predictions and len(predictions) > 0:
            # Get the prediction for our query row (the last row with [PREDICT])
            # Note: predictions are only returned for rows with [PREDICT], so index 0 is our row
            prediction = predictions[0]

            logger.info(f"Prediction object: {prediction}")
            logger.info(f"Prediction type: {type(prediction)}")

            # Access Target_Renewed predictions
            if hasattr(prediction, 'Target_Renewed'):
                target_predictions = prediction.Target_Renewed
            elif hasattr(prediction, '__getitem__'):
                target_predictions = prediction['Target_Renewed']
            else:
                prediction_dict = prediction.model_dump() if hasattr(prediction, 'model_dump') else dict(prediction)
                target_predictions = prediction_dict.get('Target_Renewed')

            logger.info(f"Target predictions: {target_predictions}")
            logger.info(f"Target predictions type: {type(target_predictions)}")

            # Get first prediction (top_k=1)
            if isinstance(target_predictions, list) and len(target_predictions) > 0:
                first_pred = target_predictions[0]
                logger.info(f"First prediction item: {first_pred}")

                # Extract prediction and confidence
                if hasattr(first_pred, 'prediction'):
                    label = int(first_pred.prediction)
                    confidence = float(first_pred.confidence) if hasattr(first_pred, 'confidence') else 0.5
                elif hasattr(first_pred, '__getitem__'):
                    label = int(first_pred['prediction'])
                    confidence = float(first_pred.get('confidence', 0.5))
                else:
                    pred_dict = first_pred.model_dump() if hasattr(first_pred, 'model_dump') else dict(first_pred)
                    label = int(pred_dict.get('prediction', 0))
                    confidence = float(pred_dict.get('confidence', 0.5))

                logger.info(f"Extracted - label: {label}, confidence: {confidence}")
            else:
                raise ValueError(f"Unexpected target_predictions format: {target_predictions}")

            # Determine predicted class
            predicted_class = "Renewed" if label == 1 else "Churned"

            # Calculate renewal probability from confidence
            # Confidence is the probability of the predicted class
            if label == 1:
                # Predicted renewed, confidence is P(renewed)
                renewal_probability = confidence * 100
            else:
                # Predicted churned, confidence is P(churned), so P(renewed) = 1 - confidence
                renewal_probability = (1 - confidence) * 100

            return {
                "renewal_probability": round(renewal_probability, 2),
                "predicted_class": predicted_class,
                "rent_increase_pct": round(rent_increase_pct * 100, 2)
            }
        else:
            raise ValueError(f"No predictions returned from RPT-1")

    except Exception as e:
        logger.error(f"RPT-1 prediction failed: {e}")
        import traceback
        traceback.print_exc()
        return {
            "error": str(e)
        }


def predict_renewal_rpt1_existing(
    tenant_id: str,
    proposed_rent_psf: float,
    conn_context,
    local_price_momentum_pct: float = None
) -> Dict[str, Any]:
    """Predict renewal for existing tenant using RPT-1. Fetches tenant data from database."""
    # Get connection based on type
    if hasattr(conn_context, 'connection'):
        # HANA ML ConnectionContext
        cursor = conn_context.connection.cursor()
        schema = conn_context.get_current_schema()
    else:
        # hdbcli connection
        cursor = conn_context.cursor()
        schema = os.getenv('HANA_USER', 'DBADMIN')

    try:
        # Fetch tenant data from preprocessed table
        query = f'''
        SELECT
            "Tenant_ID",
            "Company_Headcount_Encoded",
            "Current_Space_Sqft",
            "Number_of_Prior_Renewals",
            "Current_Contract_Duration_Months",
            "Rental_Duration_Months",
            "Months_Left_in_Lease",
            "Tenant_Space_Utilisation_Rate",
            "Tenant_Satisfaction",
            "History_of_Late_Payments_Encoded",
            "Local_Price_Momentum_Pct",
            "Current_Rent_PSF"
        FROM "{schema}"."CRE_TRAINING_PREPROCESSED"
        WHERE "Tenant_ID" = ?
        '''

        cursor.execute(query, (tenant_id,))
        row = cursor.fetchone()

        if not row:
            raise ValueError(f"Tenant {tenant_id} not found in database")

        # Map encoded values back to strings
        headcount_map = {0: "1-10", 1: "11-50", 2: "51-200", 3: "201-500", 4: "500+"}
        late_payments_map = {0: "No", 1: "Yes"}

        company_headcount = headcount_map.get(row[1], "11-50")
        history_of_late_payments = late_payments_map.get(row[9], "No")

        # Use provided market momentum or fetch from database
        market_momentum = local_price_momentum_pct if local_price_momentum_pct is not None else row[10]

        # Call RPT-1 predictor
        return predict_renewal_rpt1(
            tenant_id=tenant_id,
            company_headcount=company_headcount,
            current_space_sqft=float(row[2]),
            number_of_prior_renewals=int(row[3]),
            current_contract_duration_months=int(row[4]),
            rental_duration_months=int(row[5]),
            months_left_in_lease=int(row[6]),
            tenant_space_utilisation_rate=float(row[7]),
            tenant_satisfaction=float(row[8]),
            history_of_late_payments=history_of_late_payments,
            local_price_momentum_pct=float(market_momentum),
            current_rent_psf=float(row[11]),
            proposed_rent_psf=proposed_rent_psf
        )

    finally:
        cursor.close()
