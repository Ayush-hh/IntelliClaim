import pytesseract
from PIL import Image
from pdf2image import convert_from_path
import re
import cv2
import os

# Path to Tesseract OCR (update if installed elsewhere)
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

def preprocess_image(file_path):
    """Enhance image for better OCR recognition."""
    img = cv2.imread(file_path)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    thresh = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)[1]
    return thresh

def extract_text(file_path):
    """Extract key claim details (Policy Number, Customer Name, Claim Amount) from image or PDF."""
    text = ""

    # --- Step 1: Extract text using OCR ---
    if file_path.lower().endswith(".pdf"):
        pages = convert_from_path(file_path)
        for page in pages:
            text += pytesseract.image_to_string(page)
    else:
        img = preprocess_image(file_path)
        text = pytesseract.image_to_string(img)

    # Clean up text for better matching
    text = text.replace("\n", " ").replace("\r", " ").strip()

    # --- Step 2: Regex extraction (cleaner and line-safe) ---
    policy_number = re.search(r"(Policy\s*Number|Policy\s*No)[:\-]?\s*([A-Z0-9]+)", text, re.I)
    customer_name = re.search(
        r"(Customer\s*Name)[:\-]?\s*([A-Za-z ]+?)(?=\s*(Claim|Policy|Amount|Sum|$))",
        text,
        re.I,
    )
    claim_amount = re.search(
        r"(Claim\s*Amount|Amount\s*Claimed|Total\s*Claim)[:\-]?\s*₹?\s*([\d,]+)", text, re.I
    )

    # --- Step 3: Create structured data output ---
    data = {
        "policy_number": policy_number.group(2).strip() if policy_number else "Not Found",
        "customer_name": customer_name.group(2).strip() if customer_name else "Not Found",
        "claim_amount": claim_amount.group(2).strip() if claim_amount else "Not Found",
        "raw_text": text,
    }

    return data
