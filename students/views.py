from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, user_passes_test
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.http import JsonResponse
from .models import Student, Company, Application, Notification, StatusHistory
import datetime


# ─── helpers ───────────────────────────────────────────────────────────────

def _is_staff(user):
    return user.is_staff


def _notify(student, message):
    """Create an in-app notification for a student."""
    Notification.objects.create(student=student, message=message)


def _send_status_email(student, company_name, new_status):
    """Send an email to the student when their status changes."""
    subject_map = {
        "Shortlisted": f"You've been Shortlisted at {company_name}! 🎯",
        "Selected":    f"Congratulations! You're Selected at {company_name} 🎉",
        "Rejected":    f"Application Update from {company_name}",
    }
    body_map = {
        "Shortlisted": (
            f"Hi {student.user.username},\n\n"
            f"Great news! You have been SHORTLISTED for {company_name}.\n"
            f"Stay tuned for further updates.\n\nBest of luck!\nPlacementPortal Team"
        ),
        "Selected": (
            f"Hi {student.user.username},\n\n"
            f"🎉 Congratulations! You have been SELECTED at {company_name}!\n"
            f"Our team will reach out with next steps.\n\nPlacementPortal Team"
        ),
        "Rejected": (
            f"Hi {student.user.username},\n\n"
            f"Thank you for applying to {company_name}. Unfortunately, "
            f"your application was not selected this time.\n"
            f"Keep applying — we're rooting for you!\n\nPlacementPortal Team"
        ),
    }
    subject = subject_map.get(new_status)
    body    = body_map.get(new_status)
    if subject and body and student.user.email:
        try:
            send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [student.user.email])
        except Exception:
            pass  # Don't crash the app if email fails


# ─── student views ──────────────────────────────────────────────────────────

@login_required
def profile_view(request):
    student = Student.objects.get(user=request.user)

    if request.method == "POST":
        student.branch = request.POST.get('branch')
        student.cgpa   = request.POST.get('cgpa')
        student.skills = request.POST.get('skills')
        if request.FILES.get('profile_picture'):
            student.profile_picture = request.FILES['profile_picture']
        student.save()
        return redirect('profile')

    return render(request, 'profile.html', {'student': student})


@login_required
def dashboard(request):
    student, _ = Student.objects.get_or_create(user=request.user)
    applications     = Application.objects.filter(student=student).select_related('company')
    all_branches     = (Company.objects
                        .exclude(branch__isnull=True).exclude(branch__exact='')
                        .values_list('branch', flat=True).distinct())
    selected_companies = []
    if not request.session.get('congrats_shown'):
        selected_companies = list(
            applications.filter(status="Selected").values_list('company__name', flat=True)
        )
        if selected_companies:
            request.session['congrats_shown'] = True

    unread_count = Notification.objects.filter(student=student, is_read=False).count()

    # Activity feed: status history entries for this student's apps
    activity = (StatusHistory.objects
                .filter(application__student=student)
                .select_related('application__company')
                .order_by('-changed_at')[:10])

    return render(request, "dashboard.html", {
        "student":            student,
        "applications":       applications,
        "all_branches":       all_branches,
        "selected_companies": selected_companies,
        "unread_count":       unread_count,
        "activity":           activity,
        "readiness":          student.readiness_score(),
    })


@login_required
def update_profile(request):
    student, _ = Student.objects.get_or_create(user=request.user)
    if request.method == "POST":
        student.branch = request.POST.get("branch")
        student.cgpa   = request.POST.get("cgpa")
        student.skills = request.POST.get("skills")
        if request.FILES.get("resume"):
            student.resume = request.FILES.get("resume")
        student.save()
        return redirect("dashboard")
    return render(request, "update_profile.html", {"student": student})


@login_required
def company_list(request):
    student   = Student.objects.get(user=request.user)
    companies = Company.objects.all()
    applications     = Application.objects.filter(student=student).select_related('company')
    applied_companies = set(app.company.id for app in applications)
    unread_count = Notification.objects.filter(student=student, is_read=False).count()

    context = {
        "companies":           companies,
        "student":             student,
        "applications":        applications,
        "applied_companies":   applied_companies,
        "unread_count":        unread_count,
        "today":               datetime.date.today(),
    }
    return render(request, "company_list.html", context)


@login_required
def apply_company(request, company_id):
    student = Student.objects.get(user=request.user)
    company = get_object_or_404(Company, id=company_id)

    if not Application.objects.filter(student=student, company=company).exists():
        if student.cgpa and float(student.cgpa) >= company.eligibility_cgpa:
            app = Application.objects.create(student=student, company=company)
            StatusHistory.objects.create(application=app, old_status='', new_status='Applied')
            _notify(student, f"You applied to {company.name}.")

    return redirect("company_list")


@login_required
def notifications_view(request):
    student = Student.objects.get(user=request.user)
    notifs  = Notification.objects.filter(student=student)
    # Mark all as read
    notifs.filter(is_read=False).update(is_read=True)
    unread_count = 0
    return render(request, "notifications.html", {
        "notifications": notifs,
        "unread_count":  unread_count,
    })


@login_required
def mark_notifications_read(request):
    """AJAX endpoint — mark all unread notifications as read."""
    student = Student.objects.get(user=request.user)
    Notification.objects.filter(student=student, is_read=False).update(is_read=True)
    return JsonResponse({"status": "ok"})


# ─── admin / staff views ────────────────────────────────────────────────────

@login_required
@user_passes_test(_is_staff)
def admin_applications(request):
    """Staff-only view: see all applications, change statuses."""
    companies    = Company.objects.prefetch_related('application_set__student__user').all()
    applications = Application.objects.select_related('student__user', 'company').order_by('company', 'student')

    if request.method == "POST":
        app_id     = request.POST.get("app_id")
        new_status = request.POST.get("status")
        try:
            app = Application.objects.select_related('student__user', 'company').get(id=app_id)
            old_status = app.status
            if old_status != new_status:
                app.status = new_status
                app.save()
                # Log history
                StatusHistory.objects.create(
                    application=app, old_status=old_status, new_status=new_status
                )
                # In-app notification
                msg_map = {
                    "Shortlisted": f"🎯 You have been Shortlisted at {app.company.name}!",
                    "Selected":    f"🎉 Congratulations! You've been Selected at {app.company.name}!",
                    "Rejected":    f"Your application to {app.company.name} was not selected.",
                    "Applied":     f"Your application to {app.company.name} has been reset to Applied.",
                }
                _notify(app.student, msg_map.get(new_status, f"Status updated to {new_status} at {app.company.name}."))
                # Email
                _send_status_email(app.student, app.company.name, new_status)
        except Application.DoesNotExist:
            pass
        return redirect("admin_applications")

    return render(request, "admin_applications.html", {
        "applications": applications,
        "companies":    companies,
        "status_choices": Application.STATUS_CHOICES,
    })