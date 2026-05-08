from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver


class Student(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    branch = models.CharField(max_length=100, blank=True, null=True)
    cgpa = models.DecimalField(max_digits=4, decimal_places=2, blank=True, null=True)
    skills = models.TextField(blank=True, null=True)
    resume = models.FileField(upload_to='resumes/', null=True, blank=True)
    profile_picture = models.ImageField(upload_to='profile_pics/', null=True, blank=True)

    def __str__(self):
        return self.user.username

    def readiness_score(self):
        """0-100 profile completeness score."""
        score = 0
        if self.branch:        score += 20
        if self.cgpa:          score += 20
        if self.skills:        score += 20
        if self.resume:        score += 20
        if self.profile_picture: score += 20
        return score


class Company(models.Model):
    name = models.CharField(max_length=200)
    branch = models.CharField(max_length=100, blank=True, null=True)
    description = models.TextField()
    eligibility_cgpa = models.FloatField()
    deadline = models.DateField()

    def __str__(self):
        return self.name


class Application(models.Model):

    STATUS_CHOICES = [
        ("Applied", "Applied"),
        ("Shortlisted", "Shortlisted"),
        ("Rejected", "Rejected"),
        ("Selected", "Selected"),
    ]

    student = models.ForeignKey(Student, on_delete=models.CASCADE)
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    applied_on = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Applied")

    def __str__(self):
        return f"{self.student.user.username} - {self.company.name}"


class StatusHistory(models.Model):
    """Tracks every status change on an Application."""
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name='history')
    old_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20)
    changed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-changed_at']

    def __str__(self):
        return f"{self.application} : {self.old_status} → {self.new_status}"


class Notification(models.Model):
    """In-app notifications for a student."""
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='notifications')
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{'read' if self.is_read else 'unread'}] {self.student} — {self.message[:40]}"


@receiver(post_save, sender=User)
def create_student_profile(sender, instance, created, **kwargs):
    if created:
        Student.objects.create(user=instance)