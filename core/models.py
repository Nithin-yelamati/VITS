from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone


class UserProfile(models.Model):
	ROLE_ADMIN = "ADMIN"
	ROLE_HOD = "HOD"
	ROLE_FACULTY = "FACULTY"
	ROLE_STUDENT = "STUDENT"

	ROLE_CHOICES = [
		(ROLE_ADMIN, "Admin"),
		(ROLE_HOD, "HOD"),
		(ROLE_FACULTY, "Faculty"),
		(ROLE_STUDENT, "Student"),
	]

	user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
	role = models.CharField(max_length=20, choices=ROLE_CHOICES, default=ROLE_STUDENT)
	phone = models.CharField(max_length=15, blank=True)

	def __str__(self):
		return f"{self.user.username} ({self.role})"


class Student(models.Model):
	user = models.OneToOneField(User, on_delete=models.SET_NULL, null=True, blank=True)
	roll_number = models.CharField(max_length=30, unique=True)
	first_name = models.CharField(max_length=100)
	last_name = models.CharField(max_length=100)
	department = models.CharField(max_length=120)
	semester = models.PositiveSmallIntegerField(default=1)
	section = models.CharField(max_length=10, blank=True)
	email = models.EmailField(blank=True)
	date_joined = models.DateField(default=timezone.now)

	class Meta:
		ordering = ["roll_number"]

	def __str__(self):
		return f"{self.roll_number} - {self.first_name} {self.last_name}"


class Faculty(models.Model):
	user = models.OneToOneField(User, on_delete=models.SET_NULL, null=True, blank=True)
	employee_id = models.CharField(max_length=30, unique=True)
	name = models.CharField(max_length=150)
	department = models.CharField(max_length=120)
	designation = models.CharField(max_length=120)
	email = models.EmailField(blank=True)

	class Meta:
		ordering = ["employee_id"]

	def __str__(self):
		return f"{self.employee_id} - {self.name}"


class Attendance(models.Model):
	STATUS_PRESENT = "Present"
	STATUS_ABSENT = "Absent"
	STATUS_CHOICES = [
		(STATUS_PRESENT, "Present"),
		(STATUS_ABSENT, "Absent"),
	]

	student = models.ForeignKey(Student, on_delete=models.CASCADE)
	faculty = models.ForeignKey(Faculty, on_delete=models.SET_NULL, null=True, blank=True)
	subject = models.CharField(max_length=120)
	date = models.DateField(default=timezone.now)
	period = models.CharField(max_length=30, default="P1")
	status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PRESENT)

	class Meta:
		ordering = ["-date"]

	def __str__(self):
		return f"{self.student.roll_number} - {self.subject} - {self.date}"


class Exam(models.Model):
	title = models.CharField(max_length=120)
	subject = models.CharField(max_length=120)
	exam_date = models.DateField()
	max_marks = models.PositiveIntegerField(default=100)

	class Meta:
		ordering = ["-exam_date", "title"]

	def __str__(self):
		return f"{self.title} ({self.subject})"


class ExamResult(models.Model):
	exam = models.ForeignKey(Exam, on_delete=models.CASCADE)
	student = models.ForeignKey(Student, on_delete=models.CASCADE)
	marks_obtained = models.FloatField()
	grade = models.CharField(max_length=5, blank=True)

	class Meta:
		unique_together = ("exam", "student")

	def __str__(self):
		return f"{self.student.roll_number} - {self.exam.title}"


class FeeRecord(models.Model):
	TERM_CHOICES = [("T1", "Term 1"), ("T2", "Term 2")]

	student = models.ForeignKey(Student, on_delete=models.CASCADE)
	academic_year = models.CharField(max_length=20, blank=True)
	branch = models.CharField(max_length=120, blank=True)
	department = models.CharField(max_length=120, blank=True)
	term = models.CharField(max_length=10, choices=TERM_CHOICES)
	amount_due = models.DecimalField(max_digits=10, decimal_places=2)
	amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
	due_date = models.DateField()

	class Meta:
		ordering = ["student__roll_number", "-due_date"]

	@property
	def balance(self):
		return self.amount_due - self.amount_paid

	def __str__(self):
		return f"{self.student.roll_number} - {self.term}"


class PlacementRecord(models.Model):
	STATUS_CHOICES = [
		("Applied", "Applied"),
		("Shortlisted", "Shortlisted"),
		("Selected", "Selected"),
		("Rejected", "Rejected"),
	]

	student = models.ForeignKey(Student, on_delete=models.CASCADE)
	company = models.CharField(max_length=150)
	package_lpa = models.FloatField(default=0)
	status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="Applied")
	drive_date = models.DateField(default=timezone.now)

	class Meta:
		ordering = ["-drive_date", "company"]

	def __str__(self):
		return f"{self.student.roll_number} - {self.company}"


class Notification(models.Model):
	TARGET_CHOICES = [
		("ALL", "All"),
		("STUDENT", "Students"),
		("FACULTY", "Faculty"),
		("HOD", "HOD"),
	]

	title = models.CharField(max_length=180)
	message = models.TextField()
	target_role = models.CharField(max_length=20, choices=TARGET_CHOICES, default="ALL")
	created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ["-created_at"]

	def __str__(self):
		return self.title


class TimetableEntry(models.Model):
	PERIOD_CHOICES = [
		("P1", "Period 1"),
		("P2", "Period 2"),
		("P3", "Period 3"),
		("P4", "Period 4"),
		("P5", "Period 5"),
		("P6", "Period 6"),
		("P7", "Period 7"),
		("P8", "Period 8"),
	]

	DAY_CHOICES = [
		("Monday", "Monday"),
		("Tuesday", "Tuesday"),
		("Wednesday", "Wednesday"),
		("Thursday", "Thursday"),
		("Friday", "Friday"),
		("Saturday", "Saturday"),
	]

	day = models.CharField(max_length=10, choices=DAY_CHOICES)
	period = models.CharField(max_length=10, choices=PERIOD_CHOICES, default="P1")
	start_time = models.TimeField()
	end_time = models.TimeField()
	course = models.CharField(max_length=120)
	faculty = models.ForeignKey(Faculty, on_delete=models.SET_NULL, null=True, blank=True)
	room = models.CharField(max_length=30)
	section = models.CharField(max_length=20, blank=True)

	class Meta:
		ordering = ["day", "period", "start_time"]

	def __str__(self):
		return f"{self.day} {self.course}"


class FaceEncoding(models.Model):
	student = models.OneToOneField(Student, on_delete=models.CASCADE)
	encoding = models.TextField()
	sample_image = models.ImageField(upload_to="faces/samples/", blank=True, null=True)
	updated_at = models.DateTimeField(auto_now=True)

	def __str__(self):
		return f"FaceEncoding({self.student.roll_number})"


class ActivityLog(models.Model):
	user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
	module = models.CharField(max_length=100)
	action = models.CharField(max_length=100)
	description = models.TextField(blank=True)
	ip_address = models.GenericIPAddressField(null=True, blank=True)
	timestamp = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ["-timestamp"]

	def __str__(self):
		return f"{self.module} - {self.action}"


class LeaveRequest(models.Model):
	STATUS_PENDING = "PENDING"
	STATUS_APPROVED = "APPROVED"
	STATUS_REJECTED = "REJECTED"

	STATUS_CHOICES = [
		(STATUS_PENDING, "Pending"),
		(STATUS_APPROVED, "Approved"),
		(STATUS_REJECTED, "Rejected"),
	]

	LEAVE_TYPE_CHOICES = [
		("SICK", "Sick Leave"),
		("PERSONAL", "Personal Leave"),
		("ON_DUTY", "On Duty"),
	]

	applicant = models.ForeignKey(User, on_delete=models.CASCADE, related_name="leave_requests")
	student = models.ForeignKey(Student, on_delete=models.CASCADE, null=True, blank=True)
	faculty = models.ForeignKey(Faculty, on_delete=models.CASCADE, null=True, blank=True)
	leave_type = models.CharField(max_length=20, choices=LEAVE_TYPE_CHOICES, default="PERSONAL")
	start_date = models.DateField()
	end_date = models.DateField()
	reason = models.TextField()
	status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_PENDING)
	reviewer = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviewed_leaves")
	reviewer_remarks = models.CharField(max_length=255, blank=True)
	reviewed_at = models.DateTimeField(null=True, blank=True)
	created_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ["-created_at"]

	def __str__(self):
		return f"{self.applicant.username} {self.start_date} to {self.end_date} ({self.status})"


class InternalAssessment(models.Model):
	title = models.CharField(max_length=120)
	subject = models.CharField(max_length=120)
	max_marks = models.PositiveIntegerField(default=100)
	assessment_date = models.DateField(default=timezone.now)

	class Meta:
		ordering = ["-assessment_date", "subject", "title"]

	def __str__(self):
		return f"{self.title} - {self.subject}"


class InternalMark(models.Model):
	assessment = models.ForeignKey(InternalAssessment, on_delete=models.CASCADE)
	student = models.ForeignKey(Student, on_delete=models.CASCADE)
	marks_obtained = models.FloatField(default=0)
	remarks = models.CharField(max_length=255, blank=True)
	updated_at = models.DateTimeField(auto_now=True)

	class Meta:
		ordering = ["assessment__subject", "student__roll_number"]
		unique_together = ("assessment", "student")

	@property
	def percentage(self):
		if not self.assessment.max_marks:
			return 0
		return (self.marks_obtained / self.assessment.max_marks) * 100

	def __str__(self):
		return f"{self.student.roll_number} - {self.assessment.title}"
