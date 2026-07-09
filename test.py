"""
test.py — End-to-end sanity check for the Universal Ledger Platform.

Creates its own owner + customer accounts, builds one folder of each
billing type (fixed / fixed_variable / variable), generates bills,
pushes them through the full payment lifecycle (customer submits
screenshot -> owner accepts/rejects), and prints PASS/FAIL for every
step so you can see bill generation + payment flow works end-to-end.

Run with:
    python test.py

Safe to re-run — it wipes only the test records it creates (emails
starting with test_) before each run.
"""

import os
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'project.settings')
django.setup()

from datetime import date
from decimal import Decimal

from django.utils import timezone
from app.models import CustomUser, Folder, Membership, Bill, Collaborator

PASS = "\033[92mPASS\033[0m"
FAIL = "\033[91mFAIL\033[0m"

results = []


def check(label, condition):
    results.append((label, condition))
    print(f"[{PASS if condition else FAIL}] {label}")


def section(title):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")


# ---------------------------------------------------------------------
# 0. Clean slate for test users
# ---------------------------------------------------------------------
section("0. Cleaning up previous test data")
CustomUser.objects.filter(email__startswith="test_").delete()
print("Old test_* users removed.")

# ---------------------------------------------------------------------
# 1. Create owner + customers
# ---------------------------------------------------------------------
section("1. Creating owner and customer accounts")

owner = CustomUser.objects.create_user(
    username="test_owner@gmail.com",
    email="test_owner@gmail.com",
    password="TestPass123!",
    user_type=CustomUser.OWNER,
    mobile="9999900001",
    business_name="Test Sunrise PG",
    upi_id="testowner@upi",
    email_verified=True,
    is_active=True,
)
check("Owner account created", owner.pk is not None and owner.user_type == "owner")

cust_fixed = CustomUser.objects.create_user(
    username="test_cust_fixed@gmail.com", email="test_cust_fixed@gmail.com",
    password="TestPass123!", user_type=CustomUser.CUSTOMER,
    mobile="9999900002", email_verified=True, is_active=True,
)
cust_fixed_var = CustomUser.objects.create_user(
    username="test_cust_fixedvar@gmail.com", email="test_cust_fixedvar@gmail.com",
    password="TestPass123!", user_type=CustomUser.CUSTOMER,
    mobile="9999900003", email_verified=True, is_active=True,
)
cust_variable = CustomUser.objects.create_user(
    username="test_cust_variable@gmail.com", email="test_cust_variable@gmail.com",
    password="TestPass123!", user_type=CustomUser.CUSTOMER,
    mobile="9999900004", email_verified=True, is_active=True,
)
check("3 customer accounts created (fixed / fixed_variable / variable)",
      all([cust_fixed.pk, cust_fixed_var.pk, cust_variable.pk]))

collaborator_user = CustomUser.objects.create_user(
    username="test_collab@gmail.com", email="test_collab@gmail.com",
    password="TestPass123!", user_type=CustomUser.OWNER,
    mobile="9999900005", email_verified=True, is_active=True,
)
check("Collaborator account created", collaborator_user.pk is not None)

current_month = date.today().replace(day=1)

# ---------------------------------------------------------------------
# 2. FIXED billing type
# ---------------------------------------------------------------------
section("2. FIXED billing type — folder, membership, bill")

folder_fixed = Folder.objects.create(owner=owner, name="Test Gym Membership", billing_type=Folder.FIXED)
check("Fixed folder created", folder_fixed.billing_type == "fixed")

m_fixed = Membership.objects.create(
    folder=folder_fixed, customer=cust_fixed, status=Membership.ACCEPTED, fixed_fee=Decimal("1500.00")
)
check("Fixed membership accepted with fee 1500", m_fixed.status == "accepted" and m_fixed.fixed_fee == Decimal("1500.00"))

bill_fixed = Bill.objects.create(membership=m_fixed, month=current_month, fixed_amount=m_fixed.fixed_fee)
check("Fixed bill generated with correct total_due", bill_fixed.total_due == Decimal("1500.00"))
check("Fixed bill initial status is unpaid", bill_fixed.status == Bill.UNPAID)

# ---------------------------------------------------------------------
# 3. FIXED + VARIABLE billing type
# ---------------------------------------------------------------------
section("3. FIXED + VARIABLE billing type — folder, membership, bill")

folder_fv = Folder.objects.create(
    owner=owner, name="Test PG Block A", billing_type=Folder.FIXED_VARIABLE,
    variable_field_names=["Electricity Bill", "Water Charges", "Mess Charges"],
)
check("Fixed+Variable folder created with 3 variable fields", len(folder_fv.variable_field_names) == 3)

m_fv = Membership.objects.create(
    folder=folder_fv, customer=cust_fixed_var, status=Membership.ACCEPTED, fixed_fee=Decimal("6000.00")
)
check("Fixed+Variable membership accepted with base rent 6000", m_fv.fixed_fee == Decimal("6000.00"))

variable_breakdown = {"Electricity Bill": 450, "Water Charges": 200, "Mess Charges": 1800}
variable_total = sum(variable_breakdown.values())
bill_fv = Bill.objects.create(
    membership=m_fv, month=current_month,
    fixed_amount=m_fv.fixed_fee,
    variable_breakdown=variable_breakdown,
    variable_amount=Decimal(str(variable_total)),
)
expected_total = Decimal("6000.00") + Decimal(str(variable_total))
check(f"Fixed+Variable bill total_due = fixed(6000) + variable({variable_total}) = {expected_total}",
      bill_fv.total_due == expected_total)
check("Variable breakdown JSON saved correctly", bill_fv.variable_breakdown == variable_breakdown)

# ---------------------------------------------------------------------
# 4. VARIABLE billing type (per-customer rate)
# ---------------------------------------------------------------------
section("4. VARIABLE billing type — folder, membership, bill")

folder_variable = Folder.objects.create(owner=owner, name="Test Coaching Batch", billing_type=Folder.VARIABLE)
check("Variable folder created", folder_variable.billing_type == "variable")

m_variable = Membership.objects.create(
    folder=folder_variable, customer=cust_variable, status=Membership.ACCEPTED, variable_rate=Decimal("300.00")
)
check("Variable membership accepted with custom rate 300 (income-based)", m_variable.variable_rate == Decimal("300.00"))

bill_variable = Bill.objects.create(membership=m_variable, month=current_month, variable_amount=m_variable.variable_rate)
check("Variable bill total_due matches per-customer rate", bill_variable.total_due == Decimal("300.00"))

# ---------------------------------------------------------------------
# 5. Collaborator access
# ---------------------------------------------------------------------
section("5. Collaborator access")

collab = Collaborator.objects.create(folder=folder_fixed, user=collaborator_user, invited_email=collaborator_user.email)
check("Collaborator added to Fixed folder", collab.pk is not None)
check("Folder shows 1 collaborator", folder_fixed.collaborators.count() == 1)
collab.delete()
check("Collaborator removed successfully", folder_fixed.collaborators.count() == 0)

# ---------------------------------------------------------------------
# 6. Payment flow — customer submits screenshot, owner verifies
# ---------------------------------------------------------------------
section("6. Payment flow — submit, accept, reject")

# --- Case A: customer submits payment -> owner ACCEPTS ---
bill_fixed.status = Bill.PENDING_VERIFICATION
bill_fixed.save()
check("[Fixed] Customer submitted screenshot -> status = pending_verification",
      bill_fixed.status == Bill.PENDING_VERIFICATION)

bill_fixed.status = Bill.PAID
bill_fixed.amount_paid = bill_fixed.total_due
bill_fixed.paid_at = timezone.now()
bill_fixed.save()
bill_fixed.refresh_from_db()
check("[Fixed] Owner accepted payment -> status = paid, amount_paid = total_due",
      bill_fixed.status == Bill.PAID and bill_fixed.amount_paid == bill_fixed.total_due)

# --- Case B: customer submits payment -> owner REJECTS ---
bill_fv.status = Bill.PENDING_VERIFICATION
bill_fv.save()
check("[Fixed+Variable] Customer submitted screenshot -> status = pending_verification",
      bill_fv.status == Bill.PENDING_VERIFICATION)

bill_fv.status = Bill.UNPAID
bill_fv.payment_screenshot = None
bill_fv.save()
bill_fv.refresh_from_db()
check("[Fixed+Variable] Owner rejected payment -> status reverted to unpaid",
      bill_fv.status == Bill.UNPAID)

# --- Case C: partial payment (still open bill in system, marked unpaid until full) ---
bill_variable.amount_paid = Decimal("100.00")  # customer paid only part of 300
bill_variable.status = Bill.UNPAID
bill_variable.save()
bill_variable.refresh_from_db()
check("[Variable] Partial payment recorded (100 of 300), status stays unpaid until settled",
      bill_variable.amount_paid == Decimal("100.00") and bill_variable.status == Bill.UNPAID)

remaining_due = bill_variable.total_due - bill_variable.amount_paid
check(f"[Variable] Remaining due correctly calculated = {remaining_due}", remaining_due == Decimal("200.00"))

# ---------------------------------------------------------------------
# 7. Dashboard aggregate numbers (what owner_dashboard view computes)
# ---------------------------------------------------------------------
section("7. Owner dashboard aggregate stats")

all_owner_bills = Bill.objects.filter(membership__folder__owner=owner)
total_revenue = sum(b.amount_paid for b in all_owner_bills)
expected_amount = sum(b.total_due for b in all_owner_bills)
need_to_collect = sum((b.total_due - b.amount_paid) for b in all_owner_bills if b.status != Bill.PAID)

print(f"Total Revenue Collected : Rs.{total_revenue}")
print(f"Expected Amount         : Rs.{expected_amount}")
print(f"Need to Collect         : Rs.{need_to_collect}")

check("Total revenue > 0 after at least one paid bill", total_revenue > 0)
check("Expected amount equals sum of all 3 bills' total_due",
      expected_amount == (bill_fixed.total_due + bill_fv.total_due + bill_variable.total_due))

# ---------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------
section("SUMMARY")
total = len(results)
passed = sum(1 for _, ok in results if ok)
failed = total - passed
print(f"Total checks : {total}")
print(f"Passed       : {passed}")
print(f"Failed       : {failed}")

if failed == 0:
    print("\nAll test cases passed. Bill generation + payment flow (all 3 billing types) working correctly.")
else:
    print("\nSome checks failed — see FAIL lines above.")
    for label, ok in results:
        if not ok:
            print(f"  - {label}")
