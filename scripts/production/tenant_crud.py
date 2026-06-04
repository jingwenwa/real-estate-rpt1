"""
Tenant CRUD Operations
Provides create, read, update, and delete functions for tenant records in HANA Cloud.
"""

import os
import json
import logging
import hdbcli.dbapi as hana_db
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

logger = logging.getLogger(__name__)


def get_hana_connection():
    """Get HANA database connection."""
    try:
        return hana_db.connect(
            address=os.getenv('HANA_HOST'),
            port=int(os.getenv('HANA_PORT', 443)),
            user=os.getenv('HANA_USER'),
            password=os.getenv('HANA_PASSWORD'),
            encrypt='true' if os.getenv('HANA_ENCRYPT', 'true').lower() == 'true' else 'false',
            sslValidateCertificate='false'
        )
    except Exception as e:
        logger.error(f"Database connection failed: {e}")
        return None


def read_tenant(tenant_id: str) -> dict:
    """Read a single tenant record from HANA Cloud database.

    Args:
        tenant_id: Tenant ID to fetch (required)

    Returns:
        Dictionary with tenant data, or error dict if not found
    """
    conn = get_hana_connection()
    if not conn:
        return {"error": "Database not connected"}

    try:
        schema = os.getenv('HANA_USER', 'DBADMIN')
        cursor = conn.cursor()

        sql = f'''
            SELECT *
            FROM "{schema}"."CRE_TRAINING_DATA"
            WHERE "Tenant_ID" = ?
        '''
        cursor.execute(sql, (tenant_id,))

        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()

        cursor.close()

        if len(rows) == 0:
            return {"error": f"Tenant {tenant_id} not found"}

        # Return single tenant record as dictionary
        return dict(zip(columns, rows[0]))

    except Exception as e:
        return {"error": f"Query execution failed: {str(e)}"}
    finally:
        if conn:
            conn.close()


def create_tenant(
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
) -> dict:
    """Create a new tenant record in HANA Cloud database."""
    conn = get_hana_connection()
    if not conn:
        return {"error": "Database not connected"}

    try:
        schema = os.getenv('HANA_USER', 'DBADMIN')
        cursor = conn.cursor()

        insert_sql = f'''
        INSERT INTO "{schema}"."CRE_TRAINING_DATA"
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        '''

        cursor.execute(insert_sql, (
            tenant_id,
            company_headcount,
            current_space_sqft,
            number_of_prior_renewals,
            current_contract_duration_months,
            rental_duration_months,
            months_left_in_lease,
            tenant_space_utilisation_rate,
            tenant_satisfaction,
            history_of_late_payments,
            local_price_momentum_pct,
            current_rent_psf,
            proposed_rent_psf,
            rent_increase_pct,
            target_renewed
        ))

        conn.commit()
        cursor.close()

        return {"tenant_id": tenant_id}

    except Exception as e:
        logger.error(f"Tenant creation failed: {e}")
        return {"error": f"Failed to create tenant: {str(e)}"}
    finally:
        if conn:
            conn.close()


def update_tenant(
    tenant_id: str,
    company_headcount: str = None,
    current_space_sqft: float = None,
    number_of_prior_renewals: int = None,
    current_contract_duration_months: int = None,
    rental_duration_months: int = None,
    months_left_in_lease: int = None,
    tenant_space_utilisation_rate: float = None,
    tenant_satisfaction: float = None,
    history_of_late_payments: str = None,
    local_price_momentum_pct: float = None,
    current_rent_psf: float = None,
    proposed_rent_psf: float = None,
    rent_increase_pct: float = None,
    target_renewed: int = None
) -> dict:
    """Update an existing tenant record in HANA Cloud database.

    Only updates fields that are provided (not None). Other fields remain unchanged."""
    conn = get_hana_connection()
    if not conn:
        return {"error": "Database not connected"}

    try:
        schema = os.getenv('HANA_USER', 'DBADMIN')
        cursor = conn.cursor()

        # Build UPDATE statement dynamically based on provided fields
        updates = []
        params = []
        updated_fields = {}  # Track which fields are being updated

        if company_headcount is not None:
            updates.append('"Company_Headcount" = ?')
            params.append(company_headcount)
            updated_fields['Company_Headcount'] = company_headcount
        if current_space_sqft is not None:
            updates.append('"Current_Space_Sqft" = ?')
            params.append(current_space_sqft)
            updated_fields['Current_Space_Sqft'] = current_space_sqft
        if number_of_prior_renewals is not None:
            updates.append('"Number_of_Prior_Renewals" = ?')
            params.append(number_of_prior_renewals)
            updated_fields['Number_of_Prior_Renewals'] = number_of_prior_renewals
        if current_contract_duration_months is not None:
            updates.append('"Current_Contract_Duration_Months" = ?')
            params.append(current_contract_duration_months)
            updated_fields['Current_Contract_Duration_Months'] = current_contract_duration_months
        if rental_duration_months is not None:
            updates.append('"Rental_Duration_Months" = ?')
            params.append(rental_duration_months)
            updated_fields['Rental_Duration_Months'] = rental_duration_months
        if months_left_in_lease is not None:
            updates.append('"Months_Left_in_Lease" = ?')
            params.append(months_left_in_lease)
            updated_fields['Months_Left_in_Lease'] = months_left_in_lease
        if tenant_space_utilisation_rate is not None:
            updates.append('"Tenant_Space_Utilisation_Rate" = ?')
            params.append(tenant_space_utilisation_rate)
            updated_fields['Tenant_Space_Utilisation_Rate'] = tenant_space_utilisation_rate
        if tenant_satisfaction is not None:
            updates.append('"Tenant_Satisfaction" = ?')
            params.append(tenant_satisfaction)
            updated_fields['Tenant_Satisfaction'] = tenant_satisfaction
        if history_of_late_payments is not None:
            updates.append('"History_of_Late_Payments" = ?')
            params.append(history_of_late_payments)
            updated_fields['History_of_Late_Payments'] = history_of_late_payments
        if local_price_momentum_pct is not None:
            updates.append('"Local_Price_Momentum_Pct" = ?')
            params.append(local_price_momentum_pct)
            updated_fields['Local_Price_Momentum_Pct'] = local_price_momentum_pct
        if current_rent_psf is not None:
            updates.append('"Current_Rent_PSF" = ?')
            params.append(current_rent_psf)
            updated_fields['Current_Rent_PSF'] = current_rent_psf
        if proposed_rent_psf is not None:
            updates.append('"Proposed_Rent_PSF" = ?')
            params.append(proposed_rent_psf)
            updated_fields['Proposed_Rent_PSF'] = proposed_rent_psf
        if rent_increase_pct is not None:
            updates.append('"Rent_Increase_Pct" = ?')
            params.append(rent_increase_pct)
            updated_fields['Rent_Increase_Pct'] = rent_increase_pct
        if target_renewed is not None:
            updates.append('"Target_Renewed" = ?')
            params.append(target_renewed)
            updated_fields['Target_Renewed'] = target_renewed

        if not updates:
            return {"error": "No fields provided to update"}

        params.append(tenant_id)
        update_sql = f'''
        UPDATE "{schema}"."CRE_TRAINING_DATA"
        SET {', '.join(updates)}
        WHERE "Tenant_ID" = ?
        '''

        cursor.execute(update_sql, params)
        rows_affected = cursor.rowcount
        conn.commit()
        cursor.close()

        if rows_affected == 0:
            return {"error": f"Tenant {tenant_id} not found"}

        return {"tenant_id": tenant_id, "fields_updated": updated_fields}

    except Exception as e:
        logger.error(f"Tenant update failed: {e}")
        return {"error": f"Failed to update tenant: {str(e)}"}
    finally:
        if conn:
            conn.close()


def delete_tenant(tenant_id: str) -> dict:
    """Delete a tenant record from HANA Cloud database."""
    conn = get_hana_connection()
    if not conn:
        return {"error": "Database not connected"}

    try:
        schema = os.getenv('HANA_USER', 'DBADMIN')
        cursor = conn.cursor()

        delete_sql = f'''
        DELETE FROM "{schema}"."CRE_TRAINING_DATA"
        WHERE "Tenant_ID" = ?
        '''

        cursor.execute(delete_sql, (tenant_id,))
        rows_affected = cursor.rowcount
        conn.commit()
        cursor.close()

        if rows_affected == 0:
            return {"error": f"Tenant {tenant_id} not found"}

        return {"tenant_id": tenant_id}

    except Exception as e:
        logger.error(f"Tenant deletion failed: {e}")
        return {"error": f"Failed to delete tenant: {str(e)}"}
    finally:
        if conn:
            conn.close()


