# train_model.py

import pandas as pd
import numpy as np
import pickle
from pathlib import Path

from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder, StandardScaler
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix
from imblearn.over_sampling import SMOTE

# -------------------------------------------------------
# 1. Load dataset
# -------------------------------------------------------

CSV_PATH = Path("life_claims_dataset.csv")  # same filename

df = pd.read_csv(CSV_PATH)

# Basic sanity checks
required_cols = ["Claim_Status", "Claim_Limit", "Claim_Amount"]
for col in required_cols:
    if col not in df.columns:
        raise RuntimeError(f"Required column '{col}' not found in dataset.")

# -------------------------------------------------------
# 2. Feature engineering (extra signals for model)
# -------------------------------------------------------

# Utilization ratio: how much of the limit is being used
df["Utilization_Ratio"] = df["Claim_Amount"] / df["Claim_Limit"].replace(0, np.nan)
df["Utilization_Ratio"] = df["Utilization_Ratio"].fillna(0.0)

# Flag for high utilization (e.g., > 80% of limit)
df["High_Claim_Flag"] = (df["Utilization_Ratio"] > 0.8).astype(int)

# -------------------------------------------------------
# 3. Target & feature setup
# -------------------------------------------------------

# We now use REAL Claim_Status from dataset (no rule override!)
target_col = "Claim_Status"

# Columns to drop (ID-only, not helpful for prediction)
drop_cols = ["Policy_Number"] if "Policy_Number" in df.columns else []

# Categorical columns to label-encode
categorical_cols = [
    c for c in [
        "Policy_Type",
        "Premium_Payment_Status",
        "Nominee_Relation",
        "Cause_of_Claim",
        "Documents_Submitted"
    ]
    if c in df.columns
]

# -------------------------------------------------------
# 4. Label encoding (categoricals + target)
# -------------------------------------------------------

label_encoders = {}

# Encode categorical feature columns
for col in categorical_cols:
    le = LabelEncoder()
    df[col] = le.fit_transform(df[col].astype(str))
    label_encoders[col] = le

# Encode target (Approved / Rejected / etc.)
le_target = LabelEncoder()
df[target_col] = le_target.fit_transform(df[target_col].astype(str))
label_encoders[target_col] = le_target

# Features X and label y
X = df.drop(columns=drop_cols + [target_col], errors="ignore")
y = df[target_col]

# -------------------------------------------------------
# 5. Train-test split (BEFORE SMOTE)
# -------------------------------------------------------

X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.2,
    random_state=42,
    stratify=y
)

# -------------------------------------------------------
# 6. Handle class imbalance with SMOTE (on TRAIN only)
# -------------------------------------------------------

smote = SMOTE(random_state=42)
X_train_res, y_train_res = smote.fit_resample(X_train, y_train)

# -------------------------------------------------------
# 7. Scale numeric features
#    (RandomForest doesn't strictly need scaling, but you were already using it,
#     so we keep it for consistency.)
# -------------------------------------------------------

scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train_res)
X_test_scaled = scaler.transform(X_test)

# -------------------------------------------------------
# 8. Train Random Forest
# -------------------------------------------------------

model = RandomForestClassifier(
    n_estimators=200,
    random_state=42,
    class_weight='balanced'
)
model.fit(X_train_scaled, y_train_res)

# -------------------------------------------------------
# 9. Evaluation
# -------------------------------------------------------

y_pred = model.predict(X_test_scaled)

print("Classification Report:")
print(
    classification_report(
        y_test,
        y_pred,
        target_names=label_encoders[target_col].classes_
    )
)

print("Confusion matrix:")
print(confusion_matrix(y_test, y_pred))

# Optional: show top feature importances
feature_importances = sorted(
    zip(X.columns, model.feature_importances_),
    key=lambda x: x[1],
    reverse=True
)
print("\nTop 10 Feature Importances:")
for name, score in feature_importances[:10]:
    print(f"{name}: {score:.4f}")

# -------------------------------------------------------
# 10. Save model, encoders, scaler
# -------------------------------------------------------

pickle.dump(model, open("claim_model.pkl", "wb"))
pickle.dump(label_encoders, open("label_encoders.pkl", "wb"))
pickle.dump(scaler, open("scaler.pkl", "wb"))

print("\nSaved claim_model.pkl, label_encoders.pkl, scaler.pkl")