from datetime import datetime, timedelta
import csv
from collections import defaultdict
from pathlib import Path
import json

BASE_DIR = Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent.parent
try:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    REPORTLAB_AVAILABLE = True

except ImportError:
    A4 = None
    canvas = None
    REPORTLAB_AVAILABLE = False

config_candidates = [
    BASE_DIR / "business_config.json",
    ROOT_DIR / "business_config.json",
    Path.cwd() / "business_config.json",
]
config_path = next((p for p in config_candidates if p.exists()), None)
if config_path is None:
    raise FileNotFoundError("business_config.json not found.")
with config_path.open("r", encoding="utf-8") as f:
    business = json.load(f)

def create_invoice_pdf(pdf_path, invoice_code, client, issue_date, due_date, rows, subtotal, vat_total, grand_total):
    if not REPORTLAB_AVAILABLE:
        return
    c = canvas.Canvas(pdf_path, pagesize=A4)
    width, height = A4

    y = height - 50
    # Business header (top-left)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, y, business["business_name"])
    y -= 18

    c.setFont("Helvetica", 10)
    for line in business.get("business_address_lines", []):
        c.drawString(50, y, line)
        y -= 12

    email = business.get("business_email")
    phone = business.get("business_phone")

    if email:
        c.drawString(50, y, f"Email: {email}")
        y -= 12
    if phone:
        c.drawString(50, y, f"Phone: {phone}")
        y -= 12

    y -= 10  # spacing before invoice title

    # Header
    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, y, f"INVOICE {invoice_code}")
    y -= 30

    c.setFont("Helvetica", 11)
    c.drawString(50, y, f"Issue date: {issue_date}")
    c.drawString(300, y, f"Due date: {due_date}")
    y -= 25

    # Client block
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Bill To:")
    y -= 15

    c.setFont("Helvetica", 11)
    c.drawString(50, y, client["name"]); y -= 15
    c.drawString(50, y, client["address_line1"]); y -= 15
    if client.get("address_line2"):
        c.drawString(50, y, client["address_line2"]); y -= 15
    c.drawString(50, y, client["city"]); y -= 15
    c.drawString(50, y, client["postcode"]); y -= 15
    c.drawString(50, y, client["country"]); y -= 25

    # Items header
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Items")
    y -= 18

    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Description")
    c.drawString(330, y, "Qty")
    c.drawString(370, y, "Unit")
    c.drawString(430, y, "VAT")
    c.drawString(480, y, "Total")
    y -= 14

    c.setFont("Helvetica", 10)

    # Items
    for r in rows:
        qty = float(r["quantity"])
        unit_price = float(r["unit_price"])
        vat_rate = float(r["vat_rate"])

        line_sub = qty * unit_price
        line_vat = line_sub * vat_rate
        line_total = line_sub + line_vat

        # Page break if needed
        if y < 120:
            c.showPage()
            y = height - 50
            c.setFont("Helvetica", 10)

        desc = r["description"][:45]  # keep it from overflowing
        c.drawString(50, y, desc)
        c.drawRightString(355, y, f"{qty:g}")
        c.drawRightString(410, y, f"£{unit_price:.2f}")
        c.drawRightString(460, y, f"£{line_vat:.2f}")
        c.drawRightString(540, y, f"£{line_total:.2f}")
        y -= 14

    # Totals
    y -= 20
    c.setFont("Helvetica-Bold", 11)
    c.drawRightString(460, y, "Subtotal:")
    c.drawRightString(540, y, f"£{subtotal:.2f}")
    y -= 15
    c.drawRightString(460, y, "VAT:")
    c.drawRightString(540, y, f"£{vat_total:.2f}")
    y -= 15
    c.drawRightString(460, y, "Total:")
    c.drawRightString(540, y, f"£{grand_total:.2f}")

    y -= 30
    c.setFont("Helvetica-Bold", 11)
    c.drawString(50, y, "Payment Details")
    y -= 15

    c.setFont("Helvetica", 10)
    for line in business.get("payment_details_lines", []):
        c.drawString(50, y, line)
        y -= 12
    c.save()


DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output" / "invoices"
LEDGER_DIR = BASE_DIR / "output" / "ledger"
EMAIL_OUTBOX_DIR = BASE_DIR / "output" / "email_outbox"
LEDGER_FILE = LEDGER_DIR / "invoices_ledger.csv"
INVOICES_PDF_DIR = BASE_DIR / "output" / "invoices_pdf"


OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
LEDGER_DIR.mkdir(parents=True, exist_ok=True)
EMAIL_OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
INVOICES_PDF_DIR.mkdir(parents=True, exist_ok=True)



def money(value: str) -> float:
    return float(str(value).strip())


def get_processed_invoice_refs() -> set:
    if not LEDGER_FILE.exists():
        return set()
    with LEDGER_FILE.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return {row["invoice_ref"].strip() for row in reader if row.get("invoice_ref")}


def get_next_invoice_number() -> int:
    if not LEDGER_FILE.exists():
        return 1000
    with LEDGER_FILE.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        return 1000
    return int(rows[-1]["invoice_number"]) + 1


def ensure_ledger_header() -> None:
    if LEDGER_FILE.exists():
        return
    with LEDGER_FILE.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["invoice_number", "invoice_ref", "client_name", "total", "date_created"])


def create_email_preview(client: dict, invoice_code: str, grand_total: float, due_date, filename: Path) -> None:
    subject = f"Invoice {invoice_code} from Your Business Name"
    body = (
        f"Hi {client['name']},\n\n"
        f"Please find attached your invoice {invoice_code}.\n"
        f"Total due: GBP{grand_total:.2f}\n"
        f"Due date: {due_date}\n\n"
        f"Attachment: {filename.name}\n\n"
        "Thank you,\n"
        "Your Business Name\n"
    )

    preview_path = EMAIL_OUTBOX_DIR / f"{invoice_code}_email_preview.txt"
    with preview_path.open("w", encoding="utf-8") as f:
        f.write("TO:\n")
        f.write(f"{client['email']}\n\n")
        f.write("SUBJECT:\n")
        f.write(f"{subject}\n\n")
        f.write("BODY:\n")
        f.write(body)

    print(f"Created email preview -> {preview_path}")


def main() -> None:
    with (DATA_DIR / "invoice_requests.csv").open(newline="", encoding="utf-8") as f:
        invoice_rows = list(csv.DictReader(f))
    with (DATA_DIR / "clients.csv").open(newline="", encoding="utf-8") as f:
        clients_list = list(csv.DictReader(f))

    clients = {c["client_id"].strip(): c for c in clients_list}
    groups = defaultdict(list)
    for row in invoice_rows:
        groups[row["invoice_ref"].strip()].append(row)

    ensure_ledger_header()
    processed_refs = get_processed_invoice_refs()

    print("INVOICE GROUPS:\n")
    for invoice_ref, rows in groups.items():
        if invoice_ref in processed_refs:
            print(f"Skipping {invoice_ref} (already in ledger)")
            continue

        client_id = rows[0]["client_id"].strip()
        if client_id not in clients:
            print(f"ERROR: Client {client_id} not found for invoice {invoice_ref}")
            continue

        issue_date = datetime.strptime(rows[0]["issue_date"].strip(), "%Y-%m-%d").date()
        due_days = int(float(rows[0]["due_days"]))
        due_date = issue_date + timedelta(days=due_days)

        subtotal = 0.0
        vat_total = 0.0
        for r in rows:
            line_subtotal = money(r["quantity"]) * money(r["unit_price"])
            line_vat = line_subtotal * money(r["vat_rate"])
            subtotal += line_subtotal
            vat_total += line_vat
        grand_total = subtotal + vat_total

        invoice_number = get_next_invoice_number()
        invoice_code = f"INV-{invoice_number}"
        client = clients[client_id]
        filename = OUTPUT_DIR / f"{invoice_code}.txt"

        print(f"Invoice {invoice_ref} -> {client['name']}")
        print(f"Email: {client['email']}")
        print(f"Subtotal: GBP{subtotal:.2f}")
        print(f"VAT:      GBP{vat_total:.2f}")
        print(f"Total:    GBP{grand_total:.2f}")

        with filename.open("w", encoding="utf-8") as f:
            f.write(f"INVOICE (Ref: {invoice_code})\n")
            f.write("=" * 40 + "\n\n")
            f.write("BILL TO:\n")
            f.write(f"{client['name']}\n")
            f.write(f"{client['address_line1']}\n")
            if client.get("address_line2"):
                f.write(f"{client['address_line2']}\n")
            f.write(f"{client['city']}\n")
            f.write(f"{client['postcode']}\n")
            f.write(f"{client['country']}\n\n")
            f.write(f"Email: {client['email']}\n\n")
            f.write(f"Issue date: {issue_date}\n")
            f.write(f"Due date:   {due_date}\n\n")
            f.write("ITEMS:\n")
            for r in rows:
                qty = money(r["quantity"])
                unit_price = money(r["unit_price"])
                vat_rate = money(r["vat_rate"])
                line_subtotal = qty * unit_price
                line_vat = line_subtotal * vat_rate
                line_total = line_subtotal + line_vat
                f.write(
                    f"- {r['description']}\n"
                    f"  qty {qty:g} @ GBP{unit_price:.2f} | sub GBP{line_subtotal:.2f} | "
                    f"VAT GBP{line_vat:.2f} | total GBP{line_total:.2f}\n"
                )
            f.write("\nTOTALS:\n")
            f.write(f"Subtotal: GBP{subtotal:.2f}\n")
            f.write(f"VAT:      GBP{vat_total:.2f}\n")
            f.write(f"TOTAL:    GBP{grand_total:.2f}\n")
            
            if REPORTLAB_AVAILABLE:
                pdf_path = INVOICES_PDF_DIR / f"{invoice_code}.pdf"
                create_invoice_pdf(str(pdf_path), invoice_code, client, issue_date, due_date, rows, subtotal, vat_total, grand_total)
                print(f"Saved PDF -> {pdf_path}")
            else:
                print("Skipped PDF generation (reportlab not installed)")

        with LEDGER_FILE.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([invoice_number, invoice_ref, client["name"], f"{grand_total:.2f}", datetime.now().date()])

        send_email_value = rows[0].get("send_email", "").strip().upper()
        should_send = send_email_value in {"TRUE", "YES", "1"}
        if should_send:
            create_email_preview(client, invoice_code, grand_total, due_date, filename)

        print(f"Saved invoice file -> {filename}\n")


if __name__ == "__main__":
    main()
