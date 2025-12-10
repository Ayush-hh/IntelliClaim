# app.py
from dotenv import load_dotenv
load_dotenv()

from flask import (
    Flask, request, jsonify, render_template,
    send_file, session, redirect, url_for
)
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import os
import logging
import pickle
import numpy as np
from fpdf import FPDF
from datetime import date
from config import UPLOAD_FOLDER, LOG_FILE
from ocr_service import extract_text
from db_connection import get_connection
import boto3
import re

# ========================
# AWS Lex config
# ========================
lex_client = boto3.client(
    'lexv2-runtime',
    region_name=os.getenv("AWS_REGION"),
    aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
    aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY")
)

LEX_BOT_ID = os.getenv("LEX_BOT_ID")
LEX_ALIAS_ID = os.getenv("LEX_ALIAS_ID")
LEX_LOCALE_ID = os.getenv("LEX_LOCALE_ID")


# ========================
# ML model loading
# ========================
model = pickle.load(open('claim_model.pkl', 'rb'))
label_encoders = pickle.load(open('label_encoders.pkl', 'rb'))
scaler = pickle.load(open('scaler.pkl', 'rb'))

# ========================
# Flask setup
# ========================
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY")  # change for production
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs('logs', exist_ok=True)

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format='%(asctime)s:%(levelname)s:%(message)s'
)

# ========================
# Helpers
# ========================

LAST_POLICY_FOR_SESSION = {}  # for chatbot memory


def extract_policy_number_from_text(text: str):
    """Detect policy numbers like LIC12345 or LIC 12345 in free text."""
    if not text:
        return None
    cleaned = text.replace(" ", "").upper()
    m = re.search(r"(LIC[0-9]{3,})", cleaned)
    return m.group(1) if m else None


def get_policy_details(policy_no):
    """
    Fetch policy details from policies table.
    Returns: (policy_number, customer_name, policy_type, policy_limit, status, premium_payment_status)
    """
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT policy_number, customer_name, policy_type,
               policy_limit, status, premium_payment_status
        FROM policies
        WHERE policy_number = %s
    """, (policy_no,))
    rec = cursor.fetchone()
    cursor.close()
    conn.close()
    return rec


def get_latest_claim(policy_no, customer_id=None):
    """
    Fetch latest claim for a policy.
    If customer_id is given, filter by that customer.
    """
    conn = get_connection()
    cursor = conn.cursor()
    if customer_id:
        cursor.execute("""
            SELECT claim_id, policy_number, claim_amount, claim_date, status
            FROM claims
            WHERE policy_number = %s AND customer_id = %s
            ORDER BY claim_id DESC
            LIMIT 1
        """, (policy_no, customer_id))
    else:
        cursor.execute("""
            SELECT claim_id, policy_number, claim_amount, claim_date, status
            FROM claims
            WHERE policy_number = %s
            ORDER BY claim_id DESC
            LIMIT 1
        """, (policy_no,))
    rec = cursor.fetchone()
    cursor.close()
    conn.close()
    return rec


def get_recent_claims_for_customer(customer_id, limit=5):
    """Recent claims for logged-in user."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT policy_number, claim_amount, status, claim_date
        FROM claims
        WHERE customer_id = %s
        ORDER BY claim_id DESC
        LIMIT %s
    """, (customer_id, limit))
    recs = cursor.fetchall()
    cursor.close()
    conn.close()
    return recs


def simplify_decision(text: str) -> str:
    """
    Convert status strings to simple 'approved' / 'rejected' / other.
    Examples:
      'Approved' -> 'approved'
      'Rejected (Policy not active)' -> 'rejected'
      'Manual Review Required' -> 'manual review required'
    """
    if not isinstance(text, str):
        return ""
    t = text.strip().lower()
    if t.startswith("approved"):
        return "approved"
    if t.startswith("rejected"):
        return "rejected"
    if "manual review" in t:
        return "manual review"
    return t


# ========================
# Routes
# ========================

@app.route('/')
def home():
    if 'customer_id' in session:
        return redirect('/dashboard')   # home page after login
    return redirect('/login')           # first screen


# ---------- Auth: Signup, Login, Logout ----------

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        phone = request.form['phone']
        password = request.form['password']

        hashed = generate_password_hash(password)

        conn = get_connection()
        cursor = conn.cursor()

        # Check if email exists
        cursor.execute("SELECT customer_id FROM customers WHERE email=%s", (email,))
        existing = cursor.fetchone()
        if existing:
            cursor.close()
            conn.close()
            return render_template('signup.html', message="Email already registered. Please login.")

        cursor.execute(
            "INSERT INTO customers (customer_name, email, contact_number, password_hash) VALUES (%s, %s, %s, %s)",
            (name, email, phone, hashed)
        )
        conn.commit()
        cursor.close()
        conn.close()

        return redirect(url_for('login'))

    return render_template('signup.html')


@app.route('/dashboard')
def dashboard():
    if 'customer_id' not in session:
        return redirect('/login')

    return render_template('upload.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT customer_id, customer_name, password_hash FROM customers WHERE email=%s", (email,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user and check_password_hash(user[2], password):
            session['customer_id'] = user[0]
            session['customer_name'] = user[1]
            return redirect('/dashboard')
        else:
            return render_template('login.html', message="Invalid email or password")

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('customer_id', None)
    session.pop('customer_name', None)
    return redirect(url_for('login'))


# ---------- Upload & Claim Processing ----------

@app.route('/upload', methods=['POST'])
def upload():
    # must be logged in
    if 'customer_id' not in session:
        return redirect(url_for('login'))

    try:
        file = request.files.get('document')
        if not file or file.filename == '':
            return render_template('upload.html', status="Please upload a document.")

        # Save uploaded file
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)

        # OCR extract
        extracted = extract_text(filepath)
        policy_no = extracted.get("policy_number", "Not Found")

        conn = get_connection()
        cursor = conn.cursor()

        # Fetch policy details
        cursor.execute("""
            SELECT policy_number, customer_name, policy_type,
                   policy_limit, status, premium_payment_status,
                   policy_start_date, policy_end_date
            FROM policies
            WHERE policy_number = %s
        """, (policy_no,))
        rec = cursor.fetchone()

        # default values
        final_status = "Policy not found."
        db_customer_name = extracted.get("customer_name", "Unknown")
        db_policy_type = extracted.get("policy_type", "Life Insurance")
        policy_limit = 0
        claim_amount = 0

        today = date.today()

        if rec:
            (pol_number, db_customer_name, db_policy_type,
             policy_limit, policy_status, premium_status,
             start_date, end_date) = rec

            # claim amount
            try:
                claim_amount = int(str(extracted.get("claim_amount", "0")).replace(",", "").strip())
            except Exception:
                claim_amount = 0

            # --------- RULE-BASED DECISION (UNCHANGED) ----------
            if policy_status.lower() != "active":
                final_status = "Rejected (Policy not active)"
            elif end_date and end_date < today:
                final_status = "Rejected (Policy expired)"
            elif premium_status.lower() != "paid":
                final_status = "Rejected (Premium unpaid)"
            elif claim_amount > policy_limit:
                final_status = "Rejected (Exceeds policy limit)"
            else:
                final_status = "Approved"

        # ---------- AI prediction (aligned with train_model.py: 15 features) ----------
        try:
            claim_limit = policy_limit

            # engineered features
            utilization_ratio = float(claim_amount) / claim_limit if claim_limit else 0.0
            high_claim_flag = 1 if utilization_ratio > 0.8 else 0

            # order of keys should match training X.columns
            input_data = {
                'Customer_Age': int(extracted.get("customer_age", 35)) if extracted.get("customer_age") else 35,
                'Policy_Term_Years': int(extracted.get("policy_term_years", 10)) if extracted.get("policy_term_years") else 10,
                'Policy_Type': db_policy_type,
                'Sum_Assured': int(policy_limit),
                'Claim_Amount': int(claim_amount),
                'Premium_Payment_Status': extracted.get("premium_payment_status", "Paid"),
                'Nominee_Relation': extracted.get("nominee_relation", "Spouse"),
                'Medical_History_Score': int(extracted.get("medical_history_score", 80)) if extracted.get("medical_history_score") else 80,
                'Cause_of_Claim': extracted.get("cause_of_claim", "Natural Death"),
                'Claim_Duration_Days': int(extracted.get("claim_duration_days", 15)) if extracted.get("claim_duration_days") else 15,
                'Documents_Submitted': extracted.get("documents_submitted", "Yes"),
                'Fraud_Flag': int(extracted.get("fraud_flag", 0)) if extracted.get("fraud_flag") else 0,
                'Claim_Limit': int(claim_limit),
                'Utilization_Ratio': float(utilization_ratio),
                'High_Claim_Flag': int(high_claim_flag)
            }

            # Encode categorical columns
            for col, val in list(input_data.items()):
                if col in label_encoders:
                    try:
                        input_data[col] = label_encoders[col].transform([val])[0]
                    except Exception:
                        input_data[col] = 0  # unseen label fallback

            features = np.array([list(input_data.values())])
            features_scaled = scaler.transform(features)
            pred_numeric = model.predict(features_scaled)[0]
            ml_status = label_encoders['Claim_Status'].inverse_transform([pred_numeric])[0]

        except Exception as e:
            ml_status = f"AI Prediction Error: {e}"

        # ---------- Hybrid Final Decision: Rule + AI ----------
        rb_simple = simplify_decision(final_status)
        ai_simple = simplify_decision(ml_status)

        if rb_simple in ("approved", "rejected") and ai_simple in ("approved", "rejected"):
            if rb_simple == ai_simple:
                # both agree -> final decision = that decision
                final_decision = "Approved" if rb_simple == "approved" else "Rejected"
            else:
                # conflict between rule & AI
                final_decision = "Manual Review Required"
        else:
            # cases like "Policy not found." or AI error
            final_decision = final_status

        # ---------- sanitize ai_prediction before DB insert ----------
        ai_prediction_for_db = ml_status
        if isinstance(ai_prediction_for_db, str) and ai_prediction_for_db.startswith("AI Prediction Error"):
            ai_prediction_for_db = None
        elif isinstance(ai_prediction_for_db, str) and len(ai_prediction_for_db) > 50:
            ai_prediction_for_db = ai_prediction_for_db[:50]

        # Insert claim only if policy exists
        if rec:
            cursor.execute("""
                INSERT INTO claims (
                    policy_number, customer_id, claim_amount,
                    cause_of_claim, incident_date,
                    documents_submitted, ai_prediction, fraud_score, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """, (
                policy_no,
                session['customer_id'],
                claim_amount,
                extracted.get("cause_of_claim", "Not Provided"),
                None,
                extracted.get("documents_submitted", "Yes"),
                ai_prediction_for_db,
                0.0,
                final_decision
            ))
            conn.commit()

        recent = get_recent_claims_for_customer(session['customer_id'])

        cursor.close()
        conn.close()

        logging.info(f"Processed policy: {policy_no} | Rule: {final_status} | AI: {ml_status} | Final: {final_decision}")

        return render_template(
            'upload.html',
            data=extracted,
            status=final_status,      # ✅ RULE-BASED status
            ml_status=ml_status,      # ✅ AI predicted decision
            final_decision=final_decision,  # ✅ Hybrid final decision
            recent=recent
        )


    except Exception as e:
        logging.exception("Error in /upload")
        return render_template(
            'upload.html',
            status=f"Error occurred: {e}",
            data={},
            ml_status=None,
            final_decision=None,
            recent=[]
        )



# ---------- Download Latest Claim Report ----------

@app.route('/download/<policy>')
def download(policy):
    if 'customer_id' not in session:
        return redirect(url_for('login'))

    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT policy_number, claim_amount, status
            FROM claims
            WHERE policy_number = %s AND customer_id = %s
            ORDER BY claim_id DESC
            LIMIT 1
        """, (policy, session['customer_id']))
        claim = cursor.fetchone()
        cursor.close()
        conn.close()

        if not claim:
            return "No claim record found for this policy under your account."

        policy_number, claim_amount, claim_status = claim

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Arial", size=12)
        pdf.cell(200, 10, txt="Claim Verification Report", ln=True, align='C')
        pdf.ln(5)
        pdf.cell(200, 10, txt=f"Policy Number: {policy_number}", ln=True)
        pdf.cell(200, 10, txt=f"Claim Amount: ₹{claim_amount}", ln=True)
        pdf.cell(200, 10, txt=f"Final Status: {claim_status}", ln=True)

        file_path = f"uploads/{policy}_report.pdf"
        os.makedirs("uploads", exist_ok=True)
        pdf.output(file_path)
        return send_file(file_path, as_attachment=True)

    except Exception as e:
        logging.error(str(e))
        return f"Error generating report: {e}"


# ---------- Chatbot (enhanced version with NLU + memory) ----------

@app.route("/api/chat", methods=["POST"])
def chat():
    """
    Chat endpoint with:
    - Natural language understanding
    - Small talk handling
    - General FAQs
    - Policy info queries using MySQL
    - Claim status/history queries using MySQL
    - Session memory for last policy number
    - Lex fallback for anything else
    """
    orig_message = request.json.get("message", "") or ""
    user_message = orig_message.strip()
    text_lower = user_message.lower()
    session_id = request.json.get("sessionId", "user123")

    # Small talk
    if any(word in text_lower for word in ["hi", "hello", "hey", "good morning", "good evening"]):
        return jsonify({"reply":
            "Hello! 👋 I'm the IntelliClaim Assistant.\n"
            "You can ask me things like:\n"
            "• Policy details\n"
            "• Claim status\n"
            "• Required documents\n"
            "• Claim history\n"
            "How can I help you today?"
        })

    if "thank" in text_lower:
        return jsonify({"reply": "You're welcome! 😊 Let me know if you need anything else!"})

    if any(word in text_lower for word in ["who are you", "what can you do", "help me"]):
        return jsonify({"reply":
            "I'm IntelliClaim's AI assistant 🤖\n"
            "I help you track insurance claims, view policy details,\n"
            "and understand the claim process!"
        })

    # Policy number detection + memory
    policy_no_extracted = extract_policy_number_from_text(user_message)
    last_policy_no = LAST_POLICY_FOR_SESSION.get(session_id)
    policy_no = policy_no_extracted or last_policy_no
    if policy_no_extracted:
        LAST_POLICY_FOR_SESSION[session_id] = policy_no_extracted

    # FAQs
    if "document" in text_lower or "documents" in text_lower:
        return jsonify({"reply":
            "📄 Required claim documents:\n"
            "• Policy document\n"
            "• Claim form\n"
            "• Hospital/Death certificate (if applicable)\n"
            "• ID proof & bank details\n"
            "• Medical bills/receipts if required"
        })

    if "processing" in text_lower or "how long" in text_lower or "time" in text_lower:
        return jsonify({"reply":
            "⏱ Claim processing usually takes *3–7 working days* after successful verification."
        })

    if "reject" in text_lower or "rejected" in text_lower:
        return jsonify({"reply":
            "❌ Claims may be rejected due to:\n"
            "• Missing or incorrect documents\n"
            "• Policy inactive or expired\n"
            "• Claim exceeds policy limit\n"
            "• Fraud suspicion"
        })

    if "intelliclaim" in text_lower or "what is this" in text_lower:
        return jsonify({"reply":
            "🤖 IntelliClaim is an AI-powered insurance portal.\n"
            "We automate claim verification using OCR + Machine Learning.\n"
            "Fast, secure, automated! 🚀"
        })

    if "how to claim" in text_lower or "file a claim" in text_lower or "raise a claim" in text_lower:
        return jsonify({"reply":
            "📝 To file a claim:\n"
            "1️⃣ Upload your claim document 📄\n"
            "2️⃣ System extracts and verifies details ✔\n"
            "3️⃣ AI evaluates eligibility 🤖\n"
            "4️⃣ Download your claim report 📑"
        })

    if "contact" in text_lower or "support" in text_lower:
        return jsonify({"reply":
            "📞 Support Info:\n"
            "Email: support@intelliclaim.com\n"
            "Phone: 1800-XXX-XXXX\n"
            "Mumbai, India 🇮🇳"
        })

    if "secure" in text_lower or "security" in text_lower or "safe" in text_lower:
        return jsonify({"reply":
            "🔐 All your data stays safe and encrypted.\n"
            "Used only for claim verification ✔"
        })

    # Ask for policy number if they ask for policy info
    if any(word in text_lower for word in ["policy detail", "policy details", "policy info", "policy information", "about my policy"]):
        if not policy_no:
            return jsonify({"reply":
                "Sure! 😊 Please provide your policy number (example: LIC12345)."
            })

    # Policy number but unclear what they want
    if policy_no and not any(word in text_lower for word in [
        "status", "claim", "detail", "details", "info", "information", "history"
    ]):
        return jsonify({"reply":
            f"Got your policy number: {policy_no} ✔\n"
            "What would you like to know?\n"
            "• Claim Status\n"
            "• Policy Details\n"
            "• Claim History"
        })

    # Policy data queries
    if policy_no:
        policy = get_policy_details(policy_no)
        if policy:
            pol_num, cust_name, pol_type, pol_limit, pol_status, premium_status = policy

            if any(k in text_lower for k in ["detail", "details", "info", "information"]):
                return jsonify({"reply":
                    f"📌 Policy Details for {pol_num}:\n"
                    f"• Holder: {cust_name}\n"
                    f"• Type: {pol_type}\n"
                    f"• Limit: ₹{pol_limit}\n"
                    f"• Status: {pol_status}\n"
                    f"• Premium Status: {premium_status}"
                })

            if any(k in text_lower for k in ["holder", "name", "customer"]):
                return jsonify({"reply": f"👤 Policy Holder → {cust_name}"})

            if "limit" in text_lower or "sum assured" in text_lower or "max claim" in text_lower:
                return jsonify({"reply": f"💰 Maximum claim limit for {pol_num}: ₹{pol_limit}"})

            if "active" in text_lower or ("policy" in text_lower and "status" in text_lower):
                return jsonify({"reply": f"📌 Policy {pol_num} is currently *{pol_status}*."})

    # Claim status using memory + DB
    if ("claim" in text_lower or "status" in text_lower or "track" in text_lower) and policy_no:
        customer_id = session.get('customer_id')
        latest = get_latest_claim(policy_no, customer_id=customer_id) if customer_id else get_latest_claim(policy_no)
        if latest:
            claim_id_db, pol_no_db, claim_amount, claim_date, status = latest
            return jsonify({"reply":
                f"🧾 Latest Claim for {pol_no_db}:\n"
                f"• ID: {claim_id_db}\n"
                f"• Amount: ₹{claim_amount}\n"
                f"• Date: {claim_date.strftime('%Y-%m-%d')}\n"
                f"• Status: {status}"
            })
        else:
            return jsonify({"reply":
                f"No claim records found for policy {policy_no} 😕"
            })

    # Recent claims for logged-in user
    if any(word in text_lower for word in ["recent claims", "claim history", "latest claims", "my claims"]):
        customer_id = session.get('customer_id')
        if not customer_id:
            return jsonify({"reply": "Please login to view your claim history."})
        recs = get_recent_claims_for_customer(customer_id)
        if recs:
            lines = ["📚 Recent claims:"]
            for p, amt, st, cdt in recs:
                lines.append(f"• {p}: ₹{amt} on {cdt.strftime('%Y-%m-%d')} ({st})")
            return jsonify({"reply": "\n".join(lines)})
        return jsonify({"reply": "No recent claims found in your account."})

    # Fallback -> Lex
    try:
        response = lex_client.recognize_text(
            botId=LEX_BOT_ID,
            botAliasId=LEX_ALIAS_ID,
            localeId=LEX_LOCALE_ID,
            sessionId=session_id,
            text=user_message
        )
        bot_reply = response.get("messages", [{}])[0].get("content", "Sorry, I didn't understand.")
    except Exception as e:
        app.logger.exception("Lex call failed")
        bot_reply = "⚠ Sorry, chatbot backend error!"

    return jsonify({"reply": bot_reply})


if __name__ == '__main__':
    app.run(debug=True)