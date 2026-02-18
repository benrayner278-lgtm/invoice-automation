# Invoice Automation System

A Python automation tool that generates professional PDF invoices from spreadsheet data.

## Problem
Many small businesses manually create invoices, track invoice numbers, and email clients.  
This process is repetitive, time-consuming, and prone to human error.

## Solution
This project automates the full invoicing workflow:

Spreadsheet → Invoice generation → Ledger logging → Email preview → PDF output

## Features
- Reads client and invoice data from CSV files
- Automatically groups line items into invoices
- Calculates totals and VAT
- Generates professional PDF invoices
- Maintains an invoice ledger to prevent duplicates
- Creates email previews ready to send to clients
- Safe to run multiple times (idempotent)

## Example Workflow
1. Add invoice data to `invoice_requests.csv`
2. Run:
   ```bash
   python main.py
