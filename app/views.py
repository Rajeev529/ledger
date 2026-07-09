import io
from datetime import date

import qrcode
from django.conf import settings as django_settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from .forms import (
    SignUpForm, SignInForm, OTPVerifyForm, FolderCreateForm, FolderEditForm,
    ProfileUpdateForm, BillPaymentSubmitForm, SMTPSettingsForm,
    ForgotPasswordEmailForm, ResetPasswordForm,
)
from . import email_utils
from .models import (
    CustomUser, EmailOTP, Folder, Collaborator, Membership, Bill,
    Notification, SimulatedClock,
)

VALID_THEMES = ['Default', 'Classic Light', 'Midnight Dark', 'Ocean Blue', 'Forest Green', 'Sunset Orange', 'Slate Gray']


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_owner(user):
    return user.is_authenticated and user.user_type == CustomUser.OWNER


def _can_manage_folder(user, folder):
    """True if user owns the folder OR is an active collaborator on it."""
    if folder.owner_id == user.id:
        return True
    return Collaborator.objects.filter(folder=folder, user=user).exists()


def notify(user, message, link_name=None, link_kwargs=None):
    Notification.objects.create(recipient=user, message=message, link_name=link_name or '', link_kwargs=link_kwargs or {})


def generate_bill_for_membership(membership, month):
    """Create this month's bill for a membership if it doesn't already exist."""
    existing = Bill.objects.filter(membership=membership, month=month).first()
    if existing:
        return existing

    folder = membership.folder
    fixed_amount = membership.fixed_fee if membership.fixed_fee is not None else (folder.default_fixed_fee or 0)

    if folder.billing_type == Folder.FIXED:
        return Bill.objects.create(membership=membership, month=month, fixed_amount=fixed_amount)

    if folder.billing_type == Folder.FIXED_VARIABLE:
        zero_breakdown = {name: 0 for name in folder.variable_field_names}
        return Bill.objects.create(
            membership=membership, month=month,
            fixed_amount=fixed_amount,
            variable_breakdown=zero_breakdown,
            variable_amount=0,
        )

    # VARIABLE
    return Bill.objects.create(membership=membership, month=month, variable_amount=membership.variable_rate or 0)


def active_memberships_for_folder(folder):
    return Membership.objects.filter(folder=folder, status=Membership.ACCEPTED, is_removed=False)


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------

def home(request):
    return render(request, 'app/home.html')


def signup_view(request):
    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            otp_obj = EmailOTP.objects.create(email=user.email)
            email_utils.send_platform_email(
                subject='Verify your email - OTP',
                message=f'Your OTP is {otp_obj.otp}. It expires in 10 minutes.',
                recipient_list=[user.email],
            )
            request.session['pending_verification_email'] = user.email
            return redirect('verify_otp')
    else:
        form = SignUpForm()
    return render(request, 'app/signup.html', {'form': form})


def verify_otp_view(request):
    email = request.session.get('pending_verification_email')
    if not email:
        return redirect('signup')

    if request.method == 'POST':
        form = OTPVerifyForm(request.POST)
        if form.is_valid():
            otp_value = form.cleaned_data['otp']
            otp_obj = EmailOTP.objects.filter(email=email, otp=otp_value, is_used=False).order_by('-created_at').first()
            if otp_obj and not otp_obj.is_expired():
                otp_obj.is_used = True
                otp_obj.save()
                user = CustomUser.objects.get(email=email)
                user.email_verified = True
                user.is_active = True
                user.save()
                del request.session['pending_verification_email']
                messages.success(request, 'Email verified! You can now sign in.')
                return redirect('signin')
            else:
                messages.error(request, 'Invalid or expired OTP.')
    else:
        form = OTPVerifyForm()
    return render(request, 'app/verify_otp.html', {'form': form, 'email': email})


def signin_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard_redirect')

    if request.method == 'POST':
        form = SignInForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            password = form.cleaned_data['password']
            user = authenticate(request, username=email, password=password)
            if user is not None:
                login(request, user)
                request.session.set_expiry(1800)
                return redirect('dashboard_redirect')
            else:
                messages.error(request, 'Invalid email or password.')
    else:
        form = SignInForm()
    return render(request, 'app/signin.html', {'form': form})


def forgot_password_view(request):
    if request.method == 'POST':
        form = ForgotPasswordEmailForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email']
            if CustomUser.objects.filter(email=email).exists():
                otp_obj = EmailOTP.objects.create(email=email)
                email_utils.send_platform_email(
                    subject='Password Reset OTP',
                    message=f'Your password reset OTP is {otp_obj.otp}. It expires in 10 minutes.',
                    recipient_list=[email],
                )
            # Same message whether or not the account exists — avoids leaking which emails are registered.
            messages.success(request, 'If that email is registered, an OTP has been sent.')
            request.session['reset_email'] = email
            return redirect('reset_password')
    else:
        form = ForgotPasswordEmailForm()
    return render(request, 'app/forgot_password.html', {'form': form})


def reset_password_view(request):
    email = request.session.get('reset_email')
    if not email:
        return redirect('forgot_password')

    if request.method == 'POST':
        form = ResetPasswordForm(request.POST)
        if form.is_valid():
            otp_value = form.cleaned_data['otp']
            otp_obj = EmailOTP.objects.filter(email=email, otp=otp_value, is_used=False).order_by('-created_at').first()
            if otp_obj and not otp_obj.is_expired():
                otp_obj.is_used = True
                otp_obj.save()
                try:
                    user = CustomUser.objects.get(email=email)
                    user.set_password(form.cleaned_data['new_password1'])
                    user.save()
                    del request.session['reset_email']
                    messages.success(request, 'Password reset successfully. Please sign in.')
                    return redirect('signin')
                except CustomUser.DoesNotExist:
                    messages.error(request, 'Something went wrong.')
            else:
                messages.error(request, 'Invalid or expired OTP.')
    else:
        form = ResetPasswordForm()
    return render(request, 'app/reset_password.html', {'form': form, 'email': email})


@login_required
def logout_view(request):
    logout(request)
    return redirect('home')


@login_required
def dashboard_redirect(request):
    if request.user.user_type == CustomUser.OWNER:
        return redirect('owner_dashboard')
    return redirect('user_dashboard')


# ---------------------------------------------------------------------------
# Owner dashboard
# ---------------------------------------------------------------------------

@login_required
def pending_invites_page(request):
    """Owner-side view of every invite sent that hasn't been accepted/rejected yet."""
    if not _is_owner(request.user):
        return redirect('user_dashboard')
    invites = Membership.objects.filter(
        folder__owner=request.user, status=Membership.PENDING, is_removed=False
    ).select_related('customer', 'folder')
    return render(request, 'app/pending_invites.html', {'invites': invites, 'active': 'pending_invites'})


@login_required
def leave_requests_page(request):
    """Owner-side view of customers who've asked to leave — owner must approve."""
    if not _is_owner(request.user):
        return redirect('user_dashboard')
    requests_qs = Membership.objects.filter(
        folder__owner=request.user, leave_requested=True, is_removed=False
    ).select_related('customer', 'folder')
    return render(request, 'app/leave_requests.html', {'leave_requests': requests_qs, 'active': 'leave_requests'})


@login_required
def approve_leave(request, membership_id):
    membership = get_object_or_404(Membership, id=membership_id, folder__owner=request.user, leave_requested=True)
    membership.is_removed = True
    membership.removed_at = timezone.now()
    membership.save()
    notify(membership.customer, f'Your request to leave "{membership.folder.name}" was approved.')
    messages.success(request, f'{membership.customer.email} has left "{membership.folder.name}" and moved to Archive.')
    return redirect('leave_requests_page')


@login_required
def reject_leave(request, membership_id):
    membership = get_object_or_404(Membership, id=membership_id, folder__owner=request.user, leave_requested=True)
    membership.leave_requested = False
    membership.leave_requested_at = None
    membership.save()
    notify(membership.customer, f'Your request to leave "{membership.folder.name}" was declined by the owner.')
    messages.info(request, 'Leave request rejected.')
    return redirect('leave_requests_page')


@login_required
def archive_membership_detail(request, membership_id):
    """Read-only history page for one archived/removed membership: joined date, leave date, full payment history."""
    if not _is_owner(request.user):
        return redirect('user_dashboard')
    membership = get_object_or_404(Membership, id=membership_id, folder__owner=request.user, is_removed=True)
    bills = Bill.objects.filter(membership=membership).order_by('-month')
    return render(request, 'app/archive_membership_detail.html', {'membership': membership, 'bills': bills})


@login_required
def request_leave(request, membership_id):
    """Customer requests to leave a folder — only allowed if current dues are settled."""
    membership = get_object_or_404(Membership, id=membership_id, customer=request.user, status=Membership.ACCEPTED, is_removed=False)
    current_month = SimulatedClock.get_current_month()
    current_bill = Bill.objects.filter(membership=membership, month=current_month).first()
    outstanding = (current_bill.total_due - current_bill.amount_paid) if current_bill else 0

    if outstanding > 0:
        messages.error(request, 'You have pending dues. Please clear them before requesting to leave.')
        return redirect('user_dashboard')

    membership.leave_requested = True
    membership.leave_requested_at = timezone.now()
    membership.save()
    notify(membership.folder.owner, f'{request.user.email} requested to leave "{membership.folder.name}".', 'leave_requests_page')
    messages.success(request, 'Leave request sent. Waiting for owner approval.')
    return redirect('user_dashboard')


@login_required
def owner_dashboard(request):
    if not _is_owner(request.user):
        return redirect('user_dashboard')

    folders = Folder.objects.filter(owner=request.user, is_archived=False)

    total_revenue = 0
    expected_amount = 0
    need_to_collect = 0
    for folder in folders:
        for bill in Bill.objects.filter(membership__folder=folder, membership__is_removed=False):
            expected_amount += bill.total_due
            total_revenue += bill.amount_paid
            if bill.status != Bill.PAID:
                need_to_collect += (bill.total_due - bill.amount_paid)

    # Last 3 months' revenue for the bar chart
    current_month = SimulatedClock.get_current_month()
    month_labels = []
    month_revenue = []
    for i in range(2, -1, -1):
        year = current_month.year
        month = current_month.month - i
        while month <= 0:
            month += 12
            year -= 1
        month_start = current_month.replace(year=year, month=month, day=1)
        revenue = 0
        for bill in Bill.objects.filter(membership__folder__owner=request.user, month=month_start, membership__is_removed=False):
            revenue += bill.amount_paid
        month_labels.append(month_start.strftime('%b %Y'))
        month_revenue.append(float(revenue))

    max_revenue = max(month_revenue) if any(month_revenue) else 1
    peak_index = month_revenue.index(max(month_revenue)) if any(month_revenue) else -1

    points = []
    for i, (label, revenue) in enumerate(zip(month_labels, month_revenue)):
        x = 40 + i * 110
        y = 100 - round((revenue / max_revenue) * 80) if max_revenue else 100
        points.append({'x': x, 'y': y, 'label': label, 'revenue': revenue, 'is_peak': i == peak_index})

    # Smooth curve through the 3 points using quadratic bezier segments
    if len(points) >= 2:
        path_d = f"M {points[0]['x']},{points[0]['y']} "
        for i in range(1, len(points)):
            prev, cur = points[i - 1], points[i]
            mid_x = (prev['x'] + cur['x']) / 2
            path_d += f"Q {mid_x},{prev['y']} {mid_x},{(prev['y']+cur['y'])/2} "
            path_d += f"Q {mid_x},{cur['y']} {cur['x']},{cur['y']} "
    else:
        path_d = ""

    context = {
        'folders': folders,
        'total_revenue': total_revenue,
        'expected_amount': expected_amount,
        'need_to_collect': need_to_collect,
        'active': 'dashboard',
        'chart_points': points,
        'chart_path_d': path_d,
    }
    return render(request, 'app/owner_dashboard.html', context)


@login_required
def create_folder(request):
    if not _is_owner(request.user):
        return redirect('user_dashboard')

    if request.method == 'POST':
        form = FolderCreateForm(request.POST)
        if form.is_valid():
            folder = Folder.objects.create(
                owner=request.user,
                name=form.cleaned_data['name'],
                billing_type=form.cleaned_data['billing_type'],
                variable_field_names=form.cleaned_data['variable_field_names'],
                default_fixed_fee=form.cleaned_data.get('default_fixed_fee'),
            )
            messages.success(request, f'Folder "{folder.name}" created.')
            return redirect('folder_detail', folder_id=folder.id)
    else:
        form = FolderCreateForm()
    return render(request, 'app/create_folder.html', {'form': form, 'active': 'create_folder'})


@login_required
def edit_membership_fee(request, membership_id):
    """Update a customer's fee — takes effect from the next bill generated, past bills untouched."""
    membership = get_object_or_404(Membership, id=membership_id)
    if not _can_manage_folder(request.user, membership.folder):
        messages.error(request, "You don't have access to that folder.")
        return redirect('dashboard_redirect')

    if request.method == 'POST':
        if membership.folder.billing_type in (Folder.FIXED, Folder.FIXED_VARIABLE):
            membership.fixed_fee = request.POST.get('fixed_fee') or membership.fixed_fee
        else:
            membership.variable_rate = request.POST.get('variable_rate') or membership.variable_rate
        membership.save()
        messages.success(request, 'Fee updated — applies from the next bill onward.')
    return redirect('folder_detail', folder_id=membership.folder.id)


@login_required
def edit_folder(request, folder_id):
    folder = get_object_or_404(Folder, id=folder_id, owner=request.user)  # editing terms stays owner-only
    if request.method == 'POST':
        form = FolderEditForm(request.POST)
        if form.is_valid():
            folder.name = form.cleaned_data['name']
            if folder.billing_type in (Folder.FIXED, Folder.FIXED_VARIABLE):
                folder.default_fixed_fee = form.cleaned_data.get('default_fixed_fee')
            if folder.billing_type == Folder.FIXED_VARIABLE:
                new_fields = form.cleaned_data['variable_field_names']
                old_fields = folder.variable_field_names
                folder.variable_field_names = new_fields
                # Any newly-added field name should default to 0 on bills that
                # haven't been filled/paid yet, so future "Fill This Month's Bill"
                # forms show it correctly.
                added = [f for f in new_fields if f not in old_fields]
                if added:
                    open_bills = Bill.objects.filter(membership__folder=folder).exclude(status=Bill.PAID)
                    for bill in open_bills:
                        for f in added:
                            bill.variable_breakdown.setdefault(f, 0)
                        bill.save()
            folder.save()
            messages.success(request, 'Folder updated.')
            return redirect('folder_detail', folder_id=folder.id)
    else:
        form = FolderEditForm(initial={
            'name': folder.name,
            'default_fixed_fee': folder.default_fixed_fee,
            'variable_field_names': ', '.join(folder.variable_field_names),
        })
    return render(request, 'app/edit_folder.html', {'form': form, 'folder': folder})


@login_required
def folder_detail(request, folder_id):
    folder = get_object_or_404(Folder, id=folder_id)
    is_collaborator = Collaborator.objects.filter(folder=folder, user=request.user).exists()
    if folder.owner != request.user and not is_collaborator:
        messages.error(request, "You don't have access to that folder.")
        return redirect('dashboard_redirect')
    memberships = active_memberships_for_folder(folder)
    current_month = SimulatedClock.get_current_month()

    rows = []
    unpaid_total = 0
    gathered_revenue = 0
    for m in memberships:
        bill = Bill.objects.filter(membership=m, month=current_month).first()
        if bill:
            if bill.status != Bill.PAID:
                unpaid_total += (bill.total_due - bill.amount_paid)
        rows.append({'membership': m, 'current_bill': bill})

    for bill in Bill.objects.filter(membership__folder=folder, membership__is_removed=False):
        gathered_revenue += bill.amount_paid

    context = {
        'folder': folder,
        'rows': rows,
        'unpaid_total': unpaid_total,
        'collaborators': folder.collaborators.all(),
        'gathered_revenue': gathered_revenue,
        'current_month': current_month,
    }
    return render(request, 'app/folder_detail.html', context)


@login_required
def invite_customer(request, folder_id):
    folder = get_object_or_404(Folder, id=folder_id)
    if not _can_manage_folder(request.user, folder):
        messages.error(request, "You don't have access to that folder.")
        return redirect('dashboard_redirect')

    if request.method == 'POST':
        email = request.POST.get('email')
        # Fixed & Fixed+Variable: fee is set once at folder creation, never asked at invite time.
        # Variable: rate is still per-customer, entered here.
        fixed_fee = folder.default_fixed_fee
        variable_rate = request.POST.get('variable_rate') or None
        try:
            customer = CustomUser.objects.get(email=email, user_type=CustomUser.CUSTOMER)
        except CustomUser.DoesNotExist:
            messages.error(request, 'No customer account found with that email.')
            return redirect('folder_detail', folder_id=folder.id)

        existing = Membership.objects.filter(folder=folder, customer=customer).first()
        if existing:
            if existing.is_removed:
                # Re-inviting someone who was removed before: reactivate with fresh terms,
                # old bills stay as history (not deleted).
                existing.is_removed = False
                existing.removed_at = None
                existing.leave_requested = False
                existing.leave_requested_at = None
                existing.status = Membership.PENDING
                existing.fixed_fee = fixed_fee
                existing.variable_rate = variable_rate
                existing.responded_at = None
                existing.save()
            else:
                messages.info(request, f'{email} is already part of this folder.')
                return redirect('folder_detail', folder_id=folder.id)
        else:
            Membership.objects.create(
                folder=folder, customer=customer, fixed_fee=fixed_fee, variable_rate=variable_rate,
            )
        email_utils.send_owner_email(
            folder.owner,
            subject=f'Invitation to join {folder.name}',
            text_body=f'You have been invited to join "{folder.name}". Log in to accept or reject.',
            recipient_list=[customer.email],
        )
        notify(customer, f'You were invited to join "{folder.name}".', 'all_invitations')
        messages.success(request, f'Invitation sent to {email}.')
    return redirect('folder_detail', folder_id=folder.id)


@login_required
def add_collaborator(request, folder_id):
    folder = get_object_or_404(Folder, id=folder_id, owner=request.user)
    if request.method == 'POST':
        email = request.POST.get('email')
        try:
            collab_user = CustomUser.objects.get(email=email)
            Collaborator.objects.get_or_create(folder=folder, user=collab_user, invited_email=email)
            notify(collab_user, f'You were added as a collaborator on "{folder.name}".', 'collaborator_page')
            messages.success(request, f'{email} added as collaborator.')
        except CustomUser.DoesNotExist:
            messages.error(request, 'No account found with that email.')
    return redirect('folder_detail', folder_id=folder.id)


@login_required
def remove_collaborator(request, folder_id, collaborator_id):
    folder = get_object_or_404(Folder, id=folder_id, owner=request.user)
    Collaborator.objects.filter(id=collaborator_id, folder=folder).delete()
    return redirect('folder_detail', folder_id=folder.id)


@login_required
def mark_bill_paid(request, bill_id):
    bill = get_object_or_404(Bill, id=bill_id)
    if not _can_manage_folder(request.user, bill.membership.folder):
        messages.error(request, "You don't have access to that folder.")
        return redirect('dashboard_redirect')
    bill.status = Bill.PAID
    bill.amount_paid = bill.total_due
    bill.paid_at = timezone.now()
    if bill.payment_screenshot:
        bill.payment_screenshot.delete(save=False)
        bill.payment_screenshot = None
    bill.save()
    email_utils.send_owner_email(
        bill.membership.folder.owner,
        subject=f'Payment Received - {bill.membership.folder.name}',
        text_body=f'Your payment of Rs.{bill.total_due} for {bill.month.strftime("%B %Y")} has been received. Thank you!',
        recipient_list=[bill.membership.customer.email],
        html_body=email_utils.build_invoice_html(bill),
    )
    messages.success(request, 'Bill marked as paid.')
    return redirect('folder_detail', folder_id=bill.membership.folder.id)


@login_required
def fill_variable_bill(request, bill_id):
    """Owner/collaborator fills in this month's variable charges (e.g. mess, water) per customer."""
    bill = get_object_or_404(Bill, id=bill_id)
    folder = bill.membership.folder
    if not _can_manage_folder(request.user, folder):
        messages.error(request, "You don't have access to that folder.")
        return redirect('dashboard_redirect')
    if folder.billing_type != Folder.FIXED_VARIABLE:
        messages.error(request, 'This bill has no variable fields to fill.')
        return redirect('folder_detail', folder_id=folder.id)

    if request.method == 'POST':
        from decimal import Decimal
        breakdown = {}
        total_variable = Decimal('0')
        for field_name in folder.variable_field_names:
            raw = request.POST.get(f'field_{field_name}', '0') or '0'
            try:
                amount = Decimal(raw)
            except Exception:
                amount = Decimal('0')
            breakdown[field_name] = float(amount)
            total_variable += amount
        bill.variable_breakdown = breakdown
        bill.variable_amount = total_variable
        bill.save()
        messages.success(request, f'Variable charges saved. New total due: ₹{bill.total_due}')
        return redirect('folder_detail', folder_id=folder.id)

    return render(request, 'app/fill_variable_bill.html', {
        'bill': bill,
        'folder': folder,
        'field_rows': [(name, bill.variable_breakdown.get(name, 0)) for name in folder.variable_field_names],
    })


@login_required
def remind_unpaid(request, folder_id):
    """
    Two filter tabs:
      - 'due'        -> everyone with an outstanding balance > 0 (any month, unpaid/partial)
      - 'not_billed' -> members active this month who don't have a bill for the
                        current month yet (owner probably forgot to bill them)
    """
    folder = get_object_or_404(Folder, id=folder_id)
    if not _can_manage_folder(request.user, folder):
        messages.error(request, "You don't have access to that folder.")
        return redirect('dashboard_redirect')
    current_month = SimulatedClock.get_current_month()
    filter_type = request.GET.get('filter', 'due') if request.method == 'GET' else request.POST.get('filter', 'due')

    if not folder.owner.has_smtp_configured():
        messages.error(request, 'Connect your Gmail in Settings → Email Settings before sending reminders.')
        return redirect('folder_detail', folder_id=folder.id)

    sent_count = 0
    if filter_type == 'not_billed':
        members_without_bill = []
        for m in active_memberships_for_folder(folder):
            if not Bill.objects.filter(membership=m, month=current_month).exists():
                members_without_bill.append(m)
        for m in members_without_bill:
            ok = email_utils.send_owner_email(
                folder.owner,
                subject=f'Reminder - {folder.name}',
                text_body=f'This is a reminder that your billing for {current_month.strftime("%B %Y")} at "{folder.name}" is upcoming.',
                recipient_list=[m.customer.email],
            )
            if ok:
                sent_count += 1
    else:
        due_bills = Bill.objects.filter(
            membership__folder=folder, membership__is_removed=False
        ).exclude(status=Bill.PAID)
        for bill in due_bills:
            if bill.total_due - bill.amount_paid <= 0:
                continue
            ok = email_utils.send_owner_email(
                folder.owner,
                subject=f'Payment reminder - {folder.name}',
                text_body=f'Your bill of Rs.{bill.total_due} for {folder.name} ({bill.month.strftime("%B %Y")}) is due/partially paid. '
                          f'Amount pending: Rs.{bill.total_due - bill.amount_paid}.',
                recipient_list=[bill.membership.customer.email],
            )
            if ok:
                sent_count += 1

    messages.success(request, f'Reminders sent to {sent_count} customers.')
    return redirect('folder_detail', folder_id=folder.id)


@login_required
def all_users(request):
    if not _is_owner(request.user):
        return redirect('user_dashboard')

    query = request.GET.get('q', '').strip()
    results = []
    if query:
        owner_folder_ids = Folder.objects.filter(owner=request.user).values_list('id', flat=True)
        customer_ids = Membership.objects.filter(
            folder_id__in=owner_folder_ids
        ).values_list('customer_id', flat=True).distinct()
        results = CustomUser.objects.filter(id__in=customer_ids, email__icontains=query)

    return render(request, 'app/all_users.html', {'results': results, 'query': query, 'active': 'all_users'})


@login_required
def cust_details(request, customer_id):
    if not _is_owner(request.user):
        return redirect('user_dashboard')

    customer = get_object_or_404(CustomUser, id=customer_id, user_type=CustomUser.CUSTOMER)
    owner_folder_ids = Folder.objects.filter(owner=request.user).values_list('id', flat=True)
    memberships = Membership.objects.filter(folder_id__in=owner_folder_ids, customer=customer)
    bills = Bill.objects.filter(membership__in=memberships).order_by('-month')

    total_unpaid = sum((b.total_due - b.amount_paid) for b in bills if b.status != Bill.PAID)

    context = {
        'customer': customer,
        'memberships': memberships,
        'bills': bills,
        'total_unpaid': total_unpaid,
    }
    return render(request, 'app/cust_details.html', context)


@login_required
def settle_all_bills(request, customer_id):
    """Mark every unpaid/partially-paid bill for this customer (within this owner's folders) as fully paid."""
    customer = get_object_or_404(CustomUser, id=customer_id, user_type=CustomUser.CUSTOMER)
    owner_folder_ids = Folder.objects.filter(owner=request.user).values_list('id', flat=True)
    unpaid_bills = Bill.objects.filter(
        membership__folder_id__in=owner_folder_ids, membership__customer=customer
    ).exclude(status=Bill.PAID)

    count = 0
    total_settled = 0
    for bill in unpaid_bills:
        remaining = bill.total_due - bill.amount_paid
        bill.status = Bill.PAID
        bill.amount_paid = bill.total_due
        bill.paid_at = timezone.now()
        bill.save()
        count += 1
        total_settled += remaining

    if count > 0:
        email_utils.send_owner_email(
            request.user,
            subject='Account Settled',
            text_body=f'Your account has been fully settled. Rs.{total_settled} across {count} bill(s) marked as paid. Thank you!',
            recipient_list=[customer.email],
        )
    messages.success(request, f'Settled {count} bill(s) for {customer.email}.')
    return redirect('cust_details', customer_id=customer.id)


@login_required
def remove_user(request, membership_id):
    """Soft-remove a customer from a folder — moves them to the Archive (static, read-only)."""
    membership = get_object_or_404(Membership, id=membership_id)
    if not _can_manage_folder(request.user, membership.folder):
        messages.error(request, "You don't have access to that folder.")
        return redirect('dashboard_redirect')
    membership.is_removed = True
    membership.removed_at = timezone.now()
    membership.save()
    email_utils.send_owner_email(
        membership.folder.owner,
        subject=f'Removed from {membership.folder.name}',
        text_body=f'You have been removed from "{membership.folder.name}". Contact the owner if you believe this is a mistake.',
        recipient_list=[membership.customer.email],
    )
    messages.success(request, f'{membership.customer.email} removed and moved to Archive.')
    return redirect('folder_detail', folder_id=membership.folder.id)


@login_required
def delete_folder(request, folder_id):
    """Soft-delete a folder — archives it along with ALL its members, frozen/static."""
    folder = get_object_or_404(Folder, id=folder_id, owner=request.user)
    folder.is_archived = True
    folder.archived_at = timezone.now()
    folder.save()
    Membership.objects.filter(folder=folder).update(is_removed=True, removed_at=timezone.now())
    messages.success(request, f'Folder "{folder.name}" deleted and moved to Archive.')
    return redirect('owner_dashboard')


@login_required
def archive_page(request):
    if not _is_owner(request.user):
        return redirect('user_dashboard')

    archived_folders = Folder.objects.filter(owner=request.user, is_archived=True).prefetch_related('memberships__customer')
    # Users removed individually from folders that are still active (not the whole folder archived)
    removed_from_active_folders = Membership.objects.filter(
        folder__owner=request.user, folder__is_archived=False, is_removed=True
    ).select_related('customer', 'folder')

    return render(request, 'app/archive_page.html', {
        'archived_folders': archived_folders,
        'removed_from_active_folders': removed_from_active_folders,
        'active': 'archive',
    })


@login_required
def my_collaborations(request):
    """Folders where the logged-in user has been added as a collaborator (not owned by them)."""
    collabs = Collaborator.objects.filter(user=request.user).select_related('folder', 'folder__owner')
    return render(request, 'app/my_collaborations.html', {'collabs': collabs, 'active': 'my_collaborations'})


@login_required
def collaborator_page(request):
    if not _is_owner(request.user):
        return redirect('user_dashboard')
    folders = Folder.objects.filter(owner=request.user, is_archived=False).prefetch_related('collaborators')
    return render(request, 'app/collaborator_page.html', {'folders': folders, 'active': 'collaborators'})


@login_required
def theme_page(request):
    if request.method == 'POST':
        chosen = request.POST.get('theme')
        if chosen in VALID_THEMES:
            request.user.theme = chosen
            request.user.save()
            messages.success(request, f'Theme "{chosen}" applied.')
        return redirect('theme_page')
    template = 'app/theme_page.html' if _is_owner(request.user) else 'app/theme_page_user.html'
    return render(request, template, {'themes': VALID_THEMES, 'active': 'theme'})


@login_required
def delete_account_view(request):
    """Owner-only: permanently deletes the account and ALL related data (folders, memberships,
    bills, collaborators — via cascading FKs). Customers are not deleted, only unlinked."""
    if not _is_owner(request.user):
        messages.error(request, 'Only owner accounts can be deleted this way.')
        return redirect('dashboard_redirect')

    if request.method == 'POST':
        confirm_email = request.POST.get('confirm_email', '').strip().lower()
        if confirm_email != request.user.email.lower():
            messages.error(request, 'Email confirmation did not match. Account not deleted.')
            return redirect('delete_account')
        user = request.user
        logout(request)
        user.delete()  # cascades: Folder -> Membership -> Bill, and Collaborator rows
        messages.success(request, 'Your account and all related data have been permanently deleted.')
        return redirect('home')

    return render(request, 'app/delete_account.html', {'active': 'settings'})


@login_required
def settings_page(request):
    smtp_form = SMTPSettingsForm(initial={'smtp_email': request.user.smtp_email}) if _is_owner(request.user) else None

    if request.method == 'POST':
        if request.POST.get('form_type') == 'smtp' and _is_owner(request.user):
            smtp_form = SMTPSettingsForm(request.POST)
            if smtp_form.is_valid():
                request.user.smtp_email = smtp_form.cleaned_data['smtp_email']
                new_password = smtp_form.cleaned_data.get('smtp_app_password')
                if new_password:
                    request.user.set_smtp_app_password(new_password)
                request.user.save()
                if email_utils.send_owner_test_email(request.user):
                    messages.success(request, 'Email connected! A test email was sent to your inbox.')
                else:
                    messages.error(request, 'Saved, but the test email failed — double check your Gmail address and App Password.')
                return redirect('settings_page')
            form = ProfileUpdateForm(instance=request.user)
        else:
            form = ProfileUpdateForm(request.POST, request.FILES, instance=request.user)
            if form.is_valid():
                form.save()
                messages.success(request, 'Profile updated.')
                return redirect('settings_page')
    else:
        form = ProfileUpdateForm(instance=request.user)

    template = 'app/settings_page.html' if _is_owner(request.user) else 'app/settings_page_user.html'
    return render(request, template, {
        'form': form, 'smtp_form': smtp_form, 'active': 'settings',
        'is_smtp_connected': request.user.has_smtp_configured() if _is_owner(request.user) else False,
    })


@login_required
@login_required
def payment_queue(request):
    owned_ids = Folder.objects.filter(owner=request.user).values_list('id', flat=True)
    collab_ids = Collaborator.objects.filter(user=request.user).values_list('folder_id', flat=True)
    folder_ids = list(owned_ids) + list(collab_ids)
    if not folder_ids:
        return redirect('user_dashboard' if not _is_owner(request.user) else 'owner_dashboard')
    pending_bills = Bill.objects.filter(
        membership__folder_id__in=folder_ids, status=Bill.PENDING_VERIFICATION, membership__is_removed=False
    ).select_related('membership__customer', 'membership__folder')
    return render(request, 'app/payment_queue.html', {'pending_bills': pending_bills, 'active': 'payment_queue'})


@login_required
def verify_payment(request, bill_id, decision):
    bill = get_object_or_404(Bill, id=bill_id)
    if not _can_manage_folder(request.user, bill.membership.folder):
        messages.error(request, "You don't have access to that folder.")
        return redirect('dashboard_redirect')
    if decision == 'accept':
        bill.status = Bill.PAID
        bill.amount_paid = bill.total_due
        bill.paid_at = timezone.now()
        if bill.payment_screenshot:
            bill.payment_screenshot.delete(save=False)
            bill.payment_screenshot = None
        bill.save()
        email_utils.send_owner_email(
            bill.membership.folder.owner,
            subject=f'Payment Received - {bill.membership.folder.name}',
            text_body=f'Your payment of Rs.{bill.total_due} for {bill.month.strftime("%B %Y")} has been received. Thank you!',
            recipient_list=[bill.membership.customer.email],
            html_body=email_utils.build_invoice_html(bill),
        )
        messages.success(request, 'Payment accepted, bill marked paid.')
    else:
        bill.status = Bill.UNPAID
        bill.payment_screenshot = None
        bill.save()
        messages.info(request, 'Payment rejected.')
    return redirect('payment_queue')


@login_required
def notifications_page(request):
    notifs = Notification.objects.filter(recipient=request.user)
    notifs.filter(is_read=False).update(is_read=True)
    template = 'app/notifications_page.html' if _is_owner(request.user) else 'app/notifications_page_user.html'
    return render(request, template, {'notifications': notifs, 'active': 'notifications'})


# ---------------------------------------------------------------------------
# QR code generation (real, server-rendered)
# ---------------------------------------------------------------------------

def generate_qr_code(request, bill_id):
    bill = get_object_or_404(Bill, id=bill_id)
    upi_id = bill.membership.folder.owner.upi_id or 'demo@upi'
    amount = bill.total_due - bill.amount_paid
    payee_name = bill.membership.folder.owner.business_name or 'Merchant'
    upi_string = f"upi://pay?pa={upi_id}&pn={payee_name}&am={amount}&cu=INR"

    qr = qrcode.QRCode(box_size=6, border=2)
    qr.add_data(upi_string)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return HttpResponse(buf.getvalue(), content_type='image/png')


@login_required
def generate_upi_verification_qr(request):
    """Owner scans this to send themselves ₹1 — a quick way to confirm the UPI ID they typed is real/working."""
    if not request.user.upi_id:
        return HttpResponse(status=404)
    payee_name = request.user.business_name or request.user.email
    upi_string = f"upi://pay?pa={request.user.upi_id}&pn={payee_name}&am=1&cu=INR&tn=UPI ID Verification"

    qr = qrcode.QRCode(box_size=6, border=2)
    qr.add_data(upi_string)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return HttpResponse(buf.getvalue(), content_type='image/png')


# ---------------------------------------------------------------------------
# Testing / demo control panel — simulate months passing
# ---------------------------------------------------------------------------

@login_required
def test_control_panel(request):
    """
    DEV-ONLY. Lists all owners. Clicking 'Advance Month' next to an owner
    fast-forwards the global simulated billing month by one and generates
    this month's bill for every active membership across ALL owners (so
    dashboards stay consistent), making manual QA fast. Disabled entirely
    when DEBUG=False so this never ships to production.
    """
    if not django_settings.DEBUG:
        return HttpResponse(status=404)

    owners = CustomUser.objects.filter(user_type=CustomUser.OWNER)
    current_month = SimulatedClock.get_current_month()

    owner_stats = []
    for owner in owners:
        folders = Folder.objects.filter(owner=owner, is_archived=False)
        customer_count = Membership.objects.filter(folder__owner=owner, status=Membership.ACCEPTED, is_removed=False).count()
        owner_stats.append({'owner': owner, 'folder_count': folders.count(), 'customer_count': customer_count})

    return render(request, 'app/test_control_panel.html', {
        'owner_stats': owner_stats,
        'current_month': current_month,
    })


@login_required
def advance_month(request, owner_id):
    """DEV-ONLY. Advance the global simulated month by one and generate bills for every owner's active memberships."""
    if not django_settings.DEBUG:
        return HttpResponse(status=404)

    new_month = SimulatedClock.advance_one_month()

    all_memberships = Membership.objects.filter(status=Membership.ACCEPTED, is_removed=False, folder__is_archived=False)
    created_count = 0
    for m in all_memberships:
        bill = generate_bill_for_membership(m, new_month)
        if bill.month == new_month:
            created_count += 1

    messages.success(request, f'Advanced to {new_month.strftime("%B %Y")}. Generated/verified {created_count} bills across all owners.')
    return redirect('test_control_panel')


# ---------------------------------------------------------------------------
# Customer (user) dashboard
# ---------------------------------------------------------------------------

@login_required
def user_dashboard(request):
    if request.user.user_type != CustomUser.CUSTOMER:
        return redirect('owner_dashboard')

    memberships = Membership.objects.filter(customer=request.user, status=Membership.ACCEPTED, is_removed=False)
    current_month = SimulatedClock.get_current_month()
    total_due = 0
    for m in memberships:
        bill = Bill.objects.filter(membership=m, month=current_month).first()
        if bill and bill.status != Bill.PAID:
            total_due += (bill.total_due - bill.amount_paid)

    return render(request, 'app/user_dashboard.html', {'memberships': memberships, 'total_due': total_due, 'active': 'dashboard'})


@login_required
def all_invitations(request):
    memberships = Membership.objects.filter(customer=request.user, is_removed=False)
    return render(request, 'app/all_invitations.html', {'memberships': memberships, 'active': 'invitations'})


@login_required
def respond_invitation(request, membership_id, decision):
    membership = get_object_or_404(Membership, id=membership_id, customer=request.user)
    membership.status = Membership.ACCEPTED if decision == 'accept' else Membership.REJECTED
    membership.responded_at = timezone.now()
    membership.save()
    # NOTE: no bill is generated here on purpose — customers are usually billed only
    # after their first month of service. Use the Test Control Panel's "Advance Month"
    # to generate the first bill once a billing cycle has actually passed.
    if membership.status == Membership.ACCEPTED:
        email_utils.send_owner_email(
            membership.folder.owner,
            subject=f'Welcome to {membership.folder.name}!',
            text_body=f'Hi {request.user.first_name or request.user.email}, welcome to "{membership.folder.name}"! '
                      f'You currently have no dues. Billing starts from your next cycle.',
            recipient_list=[request.user.email],
        )
    messages.success(request, f'Invitation {decision}ed.')
    return redirect('all_invitations')


@login_required
def folder_bills(request, membership_id):
    membership = get_object_or_404(Membership, id=membership_id, customer=request.user, status=Membership.ACCEPTED, is_removed=False)
    bills = Bill.objects.filter(membership=membership).order_by('-month')

    context = {
        'membership': membership,
        'bills': bills,
        'upi_id': membership.folder.owner.upi_id,
    }
    return render(request, 'app/folder_bills.html', context)


@login_required
def submit_payment(request, bill_id):
    bill = get_object_or_404(Bill, id=bill_id, membership__customer=request.user)
    if request.method == 'POST':
        form = BillPaymentSubmitForm(request.POST, request.FILES, instance=bill)
        if form.is_valid():
            bill = form.save(commit=False)
            bill.status = Bill.PENDING_VERIFICATION
            bill.save()
            messages.success(request, 'Payment screenshot submitted for verification.')
            return redirect('folder_bills', membership_id=bill.membership.id)
    return redirect('folder_bills', membership_id=bill.membership.id)


@login_required
def payment_requests(request):
    pending = Bill.objects.filter(
        membership__customer=request.user, status=Bill.PENDING_VERIFICATION
    ).select_related('membership__folder')
    return render(request, 'app/payment_requests.html', {'pending': pending, 'active': 'payment_requests'})
