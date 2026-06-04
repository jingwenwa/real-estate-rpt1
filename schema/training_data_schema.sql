-- SAP HANA Cloud Training Data Schema
-- Tenant Renewal Prediction Model

-- Main training data table with all features and target variable
CREATE COLUMN TABLE "CRE_TRAINING_DATA" (
    "Tenant_ID" VARCHAR(20) PRIMARY KEY,
    "Company_Headcount" VARCHAR(20) NOT NULL,
    "Current_Space_Sqft" DOUBLE NOT NULL,
    "Number_of_Prior_Renewals" INTEGER NOT NULL,
    "Current_Contract_Duration_Months" INTEGER NOT NULL,
    "Rental_Duration_Months" INTEGER NOT NULL,
    "Months_Left_in_Lease" INTEGER NOT NULL,
    "Tenant_Space_Utilisation_Rate" DOUBLE NOT NULL,
    "Tenant_Satisfaction" DOUBLE,
    "History_of_Late_Payments" VARCHAR(5) NOT NULL,
    "Local_Price_Momentum_Pct" DOUBLE NOT NULL,
    "Current_Rent_PSF" DOUBLE NOT NULL,
    "Proposed_Rent_PSF" DOUBLE NOT NULL,
    "Target_Renewed" INTEGER NOT NULL
);

-- Preprocessed training data with encoded categorical variables
CREATE COLUMN TABLE "CRE_TRAINING_PREPROCESSED" (
    "Tenant_ID" VARCHAR(20) PRIMARY KEY,
    "Company_Headcount_Encoded" INTEGER NOT NULL,
    "Current_Space_Sqft" DOUBLE NOT NULL,
    "Number_of_Prior_Renewals" INTEGER NOT NULL,
    "Current_Contract_Duration_Months" INTEGER NOT NULL,
    "Rental_Duration_Months" INTEGER NOT NULL,
    "Months_Left_in_Lease" INTEGER NOT NULL,
    "Tenant_Space_Utilisation_Rate" DOUBLE NOT NULL,
    "Tenant_Satisfaction" DOUBLE NOT NULL,
    "History_of_Late_Payments_Encoded" INTEGER NOT NULL,
    "Local_Price_Momentum_Pct" DOUBLE NOT NULL,
    "Current_Rent_PSF" DOUBLE NOT NULL,
    "Proposed_Rent_PSF" DOUBLE NOT NULL,
    "Rent_Increase_Pct" DOUBLE NOT NULL,
    "Target_Renewed" INTEGER NOT NULL
);

-- Column descriptions and constraints

-- Tenant_ID: Unique identifier (e.g., "T-00001")
-- Company_Headcount: "1-10", "11-50", "51-200", "201-500", "500+"
-- Company_Headcount_Encoded: 0-4 (encoded categorical)
-- Current_Space_Sqft: Leased space in square feet
-- Number_of_Prior_Renewals: Count of previous renewals
-- Current_Contract_Duration_Months: Length of current contract
-- Rental_Duration_Months: Total time as tenant
-- Months_Left_in_Lease: Time until lease expires
-- Tenant_Space_Utilisation_Rate: Space usage percentage (0-100)
-- Tenant_Satisfaction: Satisfaction score (0-10, nullable, median=7.0)
-- History_of_Late_Payments: "Yes" or "No"
-- History_of_Late_Payments_Encoded: 0 = No, 1 = Yes
-- Local_Price_Momentum_Pct: Market price trend as decimal (-0.026 to 0.054)
-- Current_Rent_PSF: Current rent per square foot
-- Proposed_Rent_PSF: Proposed new rent per square foot
-- Rent_Increase_Pct: Calculated as ((proposed - current) / current)
-- Target_Renewed: 0 = Churned, 1 = Renewed
