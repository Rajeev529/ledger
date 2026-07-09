from django.urls import path
from . import views

urlpatterns = [
    # Public
    path('', views.home, name='home'),
    path('signup/', views.signup_view, name='signup'),
    path('verify-otp/', views.verify_otp_view, name='verify_otp'),
    path('signin/', views.signin_view, name='signin'),
    path('forgot-password/', views.forgot_password_view, name='forgot_password'),
    path('reset-password/', views.reset_password_view, name='reset_password'),
    path('logout/', views.logout_view, name='logout'),
    path('dashboard/', views.dashboard_redirect, name='dashboard_redirect'),

    # Owner
    path('owner/dashboard/', views.owner_dashboard, name='owner_dashboard'),
    path('owner/folder/create/', views.create_folder, name='create_folder'),
    path('owner/folder/<int:folder_id>/', views.folder_detail, name='folder_detail'),
    path('owner/folder/<int:folder_id>/invite/', views.invite_customer, name='invite_customer'),
    path('owner/folder/<int:folder_id>/collaborator/add/', views.add_collaborator, name='add_collaborator'),
    path('owner/folder/<int:folder_id>/collaborator/<int:collaborator_id>/remove/', views.remove_collaborator, name='remove_collaborator'),
    path('owner/folder/<int:folder_id>/remind/', views.remind_unpaid, name='remind_unpaid'),
    path('owner/folder/<int:folder_id>/delete/', views.delete_folder, name='delete_folder'),
    path('owner/folder/<int:folder_id>/edit/', views.edit_folder, name='edit_folder'),
    path('owner/bill/<int:bill_id>/mark-paid/', views.mark_bill_paid, name='mark_bill_paid'),
    path('owner/bill/<int:bill_id>/fill-variable/', views.fill_variable_bill, name='fill_variable_bill'),
    path('owner/membership/<int:membership_id>/remove/', views.remove_user, name='remove_user'),
    path('owner/membership/<int:membership_id>/edit-fee/', views.edit_membership_fee, name='edit_membership_fee'),
    path('owner/all-users/', views.all_users, name='all_users'),
    path('owner/customer/<int:customer_id>/', views.cust_details, name='cust_details'),
    path('owner/customer/<int:customer_id>/settle-all/', views.settle_all_bills, name='settle_all_bills'),
    path('owner/collaborators/', views.collaborator_page, name='collaborator_page'),
    path('owner/my-collaborations/', views.my_collaborations, name='my_collaborations'),
    path('owner/archive/', views.archive_page, name='archive_page'),
    path('owner/archive/membership/<int:membership_id>/', views.archive_membership_detail, name='archive_membership_detail'),
    path('owner/pending-invites/', views.pending_invites_page, name='pending_invites_page'),
    path('owner/leave-requests/', views.leave_requests_page, name='leave_requests_page'),
    path('owner/leave-requests/<int:membership_id>/approve/', views.approve_leave, name='approve_leave'),
    path('owner/leave-requests/<int:membership_id>/reject/', views.reject_leave, name='reject_leave'),
    path('owner/payment-queue/', views.payment_queue, name='payment_queue'),
    path('owner/payment-queue/<int:bill_id>/<str:decision>/', views.verify_payment, name='verify_payment'),

    # Shared
    path('theme/', views.theme_page, name='theme_page'),
    path('settings/', views.settings_page, name='settings_page'),
    path('settings/delete-account/', views.delete_account_view, name='delete_account'),
    path('notifications/', views.notifications_page, name='notifications_page'),
    path('bill/<int:bill_id>/qr/', views.generate_qr_code, name='generate_qr_code'),
    path('settings/upi-verify-qr/', views.generate_upi_verification_qr, name='generate_upi_verification_qr'),

    # Testing / demo
    path('test/control-panel/', views.test_control_panel, name='test_control_panel'),
    path('test/advance-month/<int:owner_id>/', views.advance_month, name='advance_month'),

    # Customer
    path('user/dashboard/', views.user_dashboard, name='user_dashboard'),
    path('user/invitations/', views.all_invitations, name='all_invitations'),
    path('user/invitations/<int:membership_id>/<str:decision>/', views.respond_invitation, name='respond_invitation'),
    path('user/folder/<int:membership_id>/', views.folder_bills, name='folder_bills'),
    path('user/folder/<int:membership_id>/leave/', views.request_leave, name='request_leave'),
    path('user/bill/<int:bill_id>/pay/', views.submit_payment, name='submit_payment'),
    path('user/payment-requests/', views.payment_requests, name='payment_requests'),
]
