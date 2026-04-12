import csv
import json
from collections import defaultdict
from datetime import date

import numpy as np
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import slugify
from django.utils import timezone
from django.views.decorators.http import require_POST
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from .decorators import get_user_role
from .face_utils import capture_face_images, encode_faces, recognize_face, recognize_faces_session, store_encoding_cache
from .forms import (
	AnnouncementForm,
	ActivityLogForm,
	AttendanceBulkForm,
	AttendanceForm,
	ExamForm,
	ExamResultForm,
	FaceRegisterForm,
	FeeBulkDueForm,
	FeeSearchForm,
	FacultyForm,
	FeeRecordForm,
	InternalAssessmentForm,
	InternalMarkForm,
	LeaveRequestForm,
	LeaveReviewForm,
	LoginForm,
	NotificationForm,
	PlacementRecordForm,
	StudentForm,
	TimetableEntryForm,
)
from .models import (
	ActivityLog,
	Attendance,
	Exam,
	ExamResult,
	FaceEncoding,
	Faculty,
	FeeRecord,
	InternalAssessment,
	InternalMark,
	LeaveRequest,
	Notification,
	PlacementRecord,
	Student,
	TimetableEntry,
	UserProfile,
)


MODULE_CONFIG = {
	"students": {
		"model": Student,
		"form": StudentForm,
		"title": "Student Management",
		"fields": ["roll_number", "first_name", "last_name", "department", "semester"],
	},
	"faculty": {
		"model": Faculty,
		"form": FacultyForm,
		"title": "Faculty Management",
		"fields": ["employee_id", "name", "department", "designation"],
	},
	"attendance": {
		"model": Attendance,
		"form": AttendanceForm,
		"title": "Attendance System",
		"fields": ["student", "subject", "date", "period", "status"],
	},
	"exams": {
		"model": Exam,
		"form": ExamForm,
		"title": "Examinations",
		"fields": ["title", "subject", "exam_date", "max_marks"],
	},
	"exam-results": {
		"model": ExamResult,
		"form": ExamResultForm,
		"title": "Exam Results",
		"fields": ["exam", "student", "marks_obtained", "grade"],
	},
	"fees": {
		"model": FeeRecord,
		"form": FeeRecordForm,
		"title": "Fee Management",
		"fields": ["student", "academic_year", "branch", "department", "term", "amount_due", "amount_paid", "due_date"],
	},
	"placements": {
		"model": PlacementRecord,
		"form": PlacementRecordForm,
		"title": "Placement Management",
		"fields": ["student", "company", "package_lpa", "status", "drive_date"],
	},
	"notifications": {
		"model": Notification,
		"form": NotificationForm,
		"title": "Notification System",
		"fields": ["title", "target_role", "created_by", "created_at"],
	},
	"timetable": {
		"model": TimetableEntry,
		"form": TimetableEntryForm,
		"title": "Timetable",
		"fields": ["day", "period", "course", "start_time", "end_time", "room"],
	},
	"activity-logs": {
		"model": ActivityLog,
		"form": ActivityLogForm,
		"title": "Activity Logs",
		"fields": ["timestamp", "module", "action", "user", "ip_address"],
	},
}


def is_admin_or_hod(user):
	role = get_user_role(user)
	return user.is_superuser or role in {"ADMIN", "HOD"}


def announcement_queryset_for_user(user):
	role = get_user_role(user)
	queryset = Notification.objects.select_related("created_by")

	if user.is_superuser or role == "ADMIN":
		return queryset
	if role == "STUDENT":
		return queryset.filter(Q(target_role="ALL") | Q(target_role="STUDENT"))
	if role == "FACULTY":
		return queryset.filter(Q(target_role="ALL") | Q(target_role="FACULTY"))
	if role == "HOD":
		return queryset.filter(Q(target_role="ALL") | Q(target_role="HOD"))
	return queryset.filter(target_role="ALL")


def can_edit_module(user, module_slug):
	role = get_user_role(user)
	if user.is_superuser or role == "ADMIN":
		return True
	if role == "HOD":
		return module_slug != "activity-logs"
	if role == "FACULTY":
		return module_slug in {"attendance", "exam-results", "notifications"}
	return False


def log_activity(request, module, action, description=""):
	ActivityLog.objects.create(
		user=request.user if request.user.is_authenticated else None,
		module=module,
		action=action,
		description=description,
		ip_address=request.META.get("REMOTE_ADDR"),
	)


def send_low_attendance_alert(student, percentage, threshold=75):
	"""Send a warning email to the configured student/parent contact email."""
	to_email = (student.email or "").strip()
	if not to_email:
		return False

	subject = f"Low Attendance Alert - {student.roll_number}"
	message = (
		f"Dear Parent/Guardian,\n\n"
		f"This is to inform you that attendance for {student.first_name} {student.last_name} "
		f"(Roll No: {student.roll_number}) is currently {percentage:.2f}%, which is below the required {threshold}%.\n\n"
		"Please ensure regular attendance to avoid academic issues.\n\n"
		"Regards,\n"
		"VITS Academic Management System"
	)

	send_mail(
		subject,
		message,
		getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@vits-ams.local"),
		[to_email],
		fail_silently=False,
	)
	return True


def generate_unique_username(seed):
	base = slugify(seed).replace("-", "") or "user"
	username = base
	counter = 1
	while User.objects.filter(username=username).exists():
		username = f"{base}{counter}"
		counter += 1
	return username


def login_view(request):
	if request.user.is_authenticated:
		return redirect("dashboard")

	form = LoginForm(request, data=request.POST or None)
	if request.method == "POST" and form.is_valid():
		user = form.get_user()
		login(request, user)
		messages.success(request, "Welcome back.")
		return redirect("dashboard")

	return render(request, "auth/login.html", {"form": form})


@require_POST
def logout_view(request):
	if request.user.is_authenticated:
		log_activity(request, "Auth", "Logout", "User logged out")
	logout(request)
	return redirect("login")


@login_required
def dashboard(request):
	role = get_user_role(request.user)
	total_fee_due = FeeRecord.objects.aggregate(total=Sum("amount_due"))["total"] or 0
	total_fee_paid = FeeRecord.objects.aggregate(total=Sum("amount_paid"))["total"] or 0
	fee_collection_pct = round((float(total_fee_paid) / float(total_fee_due)) * 100, 2) if total_fee_due else 0

	attendance_totals = Attendance.objects.aggregate(
		total=Count("id"),
		present=Count("id", filter=Q(status=Attendance.STATUS_PRESENT)),
	)
	attendance_pct = round(((attendance_totals["present"] or 0) / (attendance_totals["total"] or 1)) * 100, 2) if attendance_totals["total"] else 0

	stats = {
		"students": Student.objects.count(),
		"faculty": Faculty.objects.count(),
		"attendance": Attendance.objects.count(),
		"exams": Exam.objects.count(),
		"fees_pending": FeeRecord.objects.filter(amount_paid__lt=F("amount_due")).count(),
		"placements_selected": PlacementRecord.objects.filter(status="Selected").count(),
		"attendance_pct": attendance_pct,
		"fee_collection_pct": fee_collection_pct,
	}

	attendance_chart_qs = Attendance.objects.values("status").annotate(total=Count("id"))
	attendance_labels = [entry["status"] for entry in attendance_chart_qs]
	attendance_data = [entry["total"] for entry in attendance_chart_qs]

	placement_chart_qs = PlacementRecord.objects.values("status").annotate(total=Count("id"))
	placement_labels = [entry["status"] for entry in placement_chart_qs]
	placement_data = [entry["total"] for entry in placement_chart_qs]

	recent_logs = ActivityLog.objects.select_related("user")[:8]
	recent_announcements = announcement_queryset_for_user(request.user)[:5]

	context = {
		"role": role,
		"stats": stats,
		"quick_actions": [
			{"label": "Mark Attendance", "url": "attendance_register", "variant": "primary"},
			{"label": "Gradebook", "url": "gradebook", "variant": "success"},
			{"label": "Approve Leaves", "url": "leave_management", "variant": "warning"},
			{"label": "Post Announcement", "url": "announcements", "variant": "info"},
		],
		"attendance_labels": attendance_labels,
		"attendance_data": attendance_data,
		"placement_labels": placement_labels,
		"placement_data": placement_data,
		"recent_logs": recent_logs,
		"recent_announcements": recent_announcements,
	}
	return render(request, "core/dashboard.html", context)


@login_required
def announcements(request):
	role = get_user_role(request.user)
	can_post = request.user.is_superuser or role in {"ADMIN", "HOD", "FACULTY"}
	form = AnnouncementForm(request.POST or None)

	if request.method == "POST":
		if not can_post:
			messages.error(request, "You do not have permission to post announcements.")
			return redirect("announcements")
		if form.is_valid():
			announcement = form.save(commit=False)
			announcement.created_by = request.user
			announcement.save()
			notify_users(announcement)
			log_activity(request, "Announcements", "Create", f"Created announcement: {announcement.title}")
			messages.success(request, "Announcement posted successfully.")
			return redirect("announcements")

	announcement_qs = announcement_queryset_for_user(request.user)
	paginator = Paginator(announcement_qs, 10)
	page_obj = paginator.get_page(request.GET.get("page"))

	return render(
		request,
		"core/announcements.html",
		{
			"form": form,
			"can_post": can_post,
			"page_obj": page_obj,
		},
	)


@login_required
def global_search(request):
	query = (request.GET.get("q") or "").strip()
	if len(query) < 2:
		return JsonResponse({"results": []})

	results = []

	for student in Student.objects.filter(
		Q(roll_number__icontains=query)
		| Q(first_name__icontains=query)
		| Q(last_name__icontains=query)
	).order_by("roll_number")[:5]:
		results.append(
			{
				"title": f"{student.roll_number} - {student.first_name} {student.last_name}",
				"subtitle": f"Student | {student.department}",
				"url": f"/module/students/?q={student.roll_number}",
			}
		)

	for faculty in Faculty.objects.filter(
		Q(employee_id__icontains=query)
		| Q(name__icontains=query)
		| Q(department__icontains=query)
	).order_by("employee_id")[:4]:
		results.append(
			{
				"title": f"{faculty.employee_id} - {faculty.name}",
				"subtitle": f"Faculty | {faculty.department}",
				"url": f"/module/faculty/?q={faculty.employee_id}",
			}
		)

	for note in Notification.objects.filter(
		Q(title__icontains=query) | Q(message__icontains=query)
	).order_by("-created_at")[:3]:
		results.append(
			{
				"title": note.title,
				"subtitle": f"Announcement | {note.get_target_role_display()}",
				"url": "/announcements/",
			}
		)

	return JsonResponse({"results": results[:10]})


def filtered_queryset_for_role(request, module_slug, queryset):
	role = get_user_role(request.user)
	if role != "STUDENT":
		return queryset

	student = Student.objects.filter(user=request.user).first()
	if module_slug == "students" and student:
		return queryset.filter(id=student.id)
	if module_slug == "attendance" and student:
		return queryset.filter(student=student)
	if module_slug == "exam-results" and student:
		return queryset.filter(student=student)
	if module_slug == "fees" and student:
		return queryset.filter(student=student)
	if module_slug == "placements" and student:
		return queryset.filter(student=student)
	if module_slug == "activity-logs":
		return queryset.filter(user=request.user)
	if module_slug == "notifications":
		return queryset.filter(Q(target_role="ALL") | Q(target_role="STUDENT"))
	return queryset


@login_required
def module_list(request, module_slug):
	role = get_user_role(request.user)
	if module_slug == "attendance" and role != "STUDENT":
		return redirect("attendance_register")
	if module_slug == "timetable":
		return redirect("timetable_grid")
	if module_slug == "fees":
		return redirect("fees_management")

	config = MODULE_CONFIG.get(module_slug)
	if not config:
		return redirect("dashboard")

	queryset = config["model"].objects.all()
	queryset = filtered_queryset_for_role(request, module_slug, queryset)

	search_term = (request.GET.get("q") or "").strip()
	if search_term:
		if module_slug == "students":
			queryset = queryset.filter(
				Q(roll_number__icontains=search_term)
				| Q(first_name__icontains=search_term)
				| Q(last_name__icontains=search_term)
				| Q(department__icontains=search_term)
			)
		elif module_slug == "faculty":
			queryset = queryset.filter(
				Q(employee_id__icontains=search_term)
				| Q(name__icontains=search_term)
				| Q(department__icontains=search_term)
			)

	page_size = request.GET.get("page_size", "10")
	try:
		page_size = max(5, min(100, int(page_size)))
	except ValueError:
		page_size = 10

	paginator = Paginator(queryset, page_size)
	page_obj = paginator.get_page(request.GET.get("page"))

	return render(
		request,
		"core/module_list.html",
		{
			"module_slug": module_slug,
			"module_title": config["title"],
			"page_obj": page_obj,
			"search_term": search_term,
			"page_size": page_size,
			"list_fields": config["fields"],
			"can_edit": can_edit_module(request.user, module_slug),
		},
	)


@login_required
def module_create(request, module_slug):
	config = MODULE_CONFIG.get(module_slug)
	if not config or not can_edit_module(request.user, module_slug):
		messages.error(request, "You do not have permission to create records.")
		return redirect("module_list", module_slug=module_slug)

	form = config["form"](request.POST or None)
	if request.method == "POST" and form.is_valid():
		obj = form.save()
		generated_credentials = getattr(form, "generated_credentials", None)
		if module_slug == "notifications":
			notify_users(obj)
		log_activity(request, config["title"], "Create", f"Created: {obj}")
		messages.success(request, f"{config['title']} record created.")
		if generated_credentials:
			messages.success(
				request,
				f"Login created. Username: {generated_credentials['username']} | Password: {generated_credentials['password']}",
			)
		return redirect("module_list", module_slug=module_slug)

	return render(
		request,
		"core/module_form.html",
		{"form": form, "module_slug": module_slug, "module_title": config["title"], "mode": "Create"},
	)


@login_required
def module_update(request, module_slug, pk):
	config = MODULE_CONFIG.get(module_slug)
	if not config or not can_edit_module(request.user, module_slug):
		messages.error(request, "You do not have permission to update records.")
		return redirect("module_list", module_slug=module_slug)

	instance = get_object_or_404(config["model"], pk=pk)
	form = config["form"](request.POST or None, instance=instance)
	if request.method == "POST" and form.is_valid():
		obj = form.save()
		if module_slug == "notifications":
			notify_users(obj)
		log_activity(request, config["title"], "Update", f"Updated: {obj}")
		messages.success(request, f"{config['title']} record updated.")
		return redirect("module_list", module_slug=module_slug)

	return render(
		request,
		"core/module_form.html",
		{"form": form, "module_slug": module_slug, "module_title": config["title"], "mode": "Update"},
	)


@login_required
def module_delete(request, module_slug, pk):
	config = MODULE_CONFIG.get(module_slug)
	if not config or not can_edit_module(request.user, module_slug):
		messages.error(request, "You do not have permission to delete records.")
		return redirect("module_list", module_slug=module_slug)

	instance = get_object_or_404(config["model"], pk=pk)
	if request.method == "POST":
		deleted_label = str(instance)
		instance.delete()
		log_activity(request, config["title"], "Delete", f"Deleted: {deleted_label}")
		messages.success(request, f"{config['title']} record deleted.")
		return redirect("module_list", module_slug=module_slug)

	return render(
		request,
		"core/module_delete.html",
		{"instance": instance, "module_slug": module_slug, "module_title": config["title"]},
	)


@login_required
def register_face(request):
	form = FaceRegisterForm(request.POST or None)
	if request.method == "POST" and form.is_valid():
		roll_number = form.cleaned_data["roll_number"].strip()
		student = Student.objects.filter(roll_number=roll_number).first()
		if not student:
			messages.error(request, "Student with this roll number does not exist.")
			return redirect("face_register")

		role = get_user_role(request.user)
		if role == "STUDENT" and student.user_id != request.user.id:
			messages.error(request, "Students can register only their own face.")
			return redirect("face_register")

		try:
			image_paths = capture_face_images(roll_number)
			encodings = encode_faces(image_paths)
		except RuntimeError as error:
			messages.error(request, str(error))
			return redirect("face_register")

		if not encodings:
			messages.error(request, "No valid face detected. Try again in good lighting.")
			return redirect("face_register")

		encoding = encodings[0]
		FaceEncoding.objects.update_or_create(
			student=student,
			defaults={"encoding": json.dumps(encoding.tolist())},
		)
		store_encoding_cache(roll_number, encoding)

		log_activity(request, "Face Recognition", "Face Register", f"Face registered for {roll_number}")
		messages.success(request, f"Face profile registered for {roll_number}.")
		return redirect("dashboard")

	return render(request, "core/face_register.html", {"form": form})


@login_required
def attendance_register(request):
	role = get_user_role(request.user)
	if role == "STUDENT":
		messages.info(request, "Students can view attendance in the Attendance module list.")
		return redirect("module_list", module_slug="attendance")

	students = Student.objects.all().order_by("roll_number")
	form = AttendanceBulkForm(request.POST or None)

	if request.method == "POST" and form.is_valid():
		action = request.POST.get("action", "manual_submit")
		date = form.cleaned_data["date"]
		period = form.cleaned_data["period"]
		subject = form.cleaned_data["subject"]
		faculty = Faculty.objects.filter(user=request.user).first()

		if action == "undo_last_bulk":
			undo_data = request.session.get("attendance_bulk_undo")
			if not undo_data:
				messages.info(request, "No bulk attendance action to undo.")
				return redirect("attendance_register")

			undo_date = date.fromisoformat(undo_data.get("date"))

			for item in undo_data.get("rows", []):
				student = Student.objects.filter(pk=item.get("student_id")).first()
				if not student:
					continue

				if item.get("existed"):
					Attendance.objects.update_or_create(
						student=student,
						date=undo_date,
						period=undo_data.get("period"),
						subject=undo_data.get("subject"),
						defaults={
							"status": item.get("status", Attendance.STATUS_PRESENT),
							"faculty_id": item.get("faculty_id"),
						},
					)
				else:
					Attendance.objects.filter(
						student=student,
						date=undo_date,
						period=undo_data.get("period"),
						subject=undo_data.get("subject"),
					).delete()

			request.session.pop("attendance_bulk_undo", None)
			messages.success(request, "Last bulk attendance update has been undone.")
			return redirect("attendance_register")

		existing_rows = {
			row.student_id: row
			for row in Attendance.objects.filter(date=date, period=period, subject=subject, student__in=students)
		}
		request.session["attendance_bulk_undo"] = {
			"date": date.isoformat(),
			"period": period,
			"subject": subject,
			"rows": [
				{
					"student_id": student.id,
					"existed": student.id in existing_rows,
					"status": existing_rows[student.id].status if student.id in existing_rows else Attendance.STATUS_PRESENT,
					"faculty_id": existing_rows[student.id].faculty_id if student.id in existing_rows else faculty.id if faculty else None,
				}
				for student in students
			],
		}

		if action == "face_submit":
			known_rows = FaceEncoding.objects.select_related("student").all()
			known_encodings = []
			labels = []
			for row in known_rows:
				try:
					vector = np.array(json.loads(row.encoding))
				except (ValueError, TypeError):
					continue
				known_encodings.append(vector)
				labels.append(row.student.roll_number)

			if not known_encodings:
				messages.error(request, "No registered student faces found. Please register faces first.")
				return redirect("attendance_register")

			try:
				recognized_rolls = recognize_faces_session(known_encodings, labels)
			except RuntimeError as error:
				messages.error(request, str(error))
				return redirect("attendance_register")

			if not recognized_rolls:
				messages.error(request, "No face recognized during scan. Attendance not submitted.")
				return redirect("attendance_register")

			recognized_students = students.filter(roll_number__in=recognized_rolls)
			present_ids = set(recognized_students.values_list("id", flat=True))
			if not present_ids:
				messages.error(request, "Recognized students were not found in active student records.")
				return redirect("attendance_register")

			saved = 0
			for student in students:
				status = Attendance.STATUS_PRESENT if student.id in present_ids else Attendance.STATUS_ABSENT
				Attendance.objects.update_or_create(
					student=student,
					date=date,
					period=period,
					subject=subject,
					defaults={"faculty": faculty, "status": status},
				)
				saved += 1

			log_activity(
				request,
				"Attendance",
				"Face + Bulk Update",
				f"Saved {saved} rows for {period} on {date}; recognized {len(present_ids)} students as Present",
			)
			messages.success(request, f"Face attendance submitted. {len(present_ids)} students marked Present for {period}.")
			return redirect("attendance_register")

		saved = 0
		for student in students:
			status = request.POST.get(f"status_{student.id}", Attendance.STATUS_PRESENT)
			if status not in {Attendance.STATUS_PRESENT, Attendance.STATUS_ABSENT}:
				status = Attendance.STATUS_PRESENT

			Attendance.objects.update_or_create(
				student=student,
				date=date,
				period=period,
				subject=subject,
				defaults={"faculty": faculty, "status": status},
			)
			saved += 1

		log_activity(request, "Attendance", "Bulk Update", f"Saved {saved} attendance rows for {period} on {date}")
		messages.success(request, f"Attendance submitted for {saved} students.")
		return redirect("attendance_register")

	latest_rows = Attendance.objects.select_related("student").order_by("-date")[:30]
	return render(
		request,
		"core/attendance_register.html",
		{
			"form": form,
			"students": students,
			"latest_rows": latest_rows,
			"has_attendance_undo": bool(request.session.get("attendance_bulk_undo")),
		},
	)


@login_required
def timetable_grid(request):
	days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
	periods = ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8"]

	entries = TimetableEntry.objects.select_related("faculty").all()
	grid = {day: {period: None for period in periods} for day in days}
	for entry in entries:
		if entry.day in grid and entry.period in grid[entry.day]:
			grid[entry.day][entry.period] = entry

	context = {
		"days": days,
		"periods": periods,
		"grid": grid,
		"can_edit": can_edit_module(request.user, "timetable"),
	}
	return render(request, "core/timetable_grid.html", context)


@login_required
def fees_management(request):
	search_form = FeeSearchForm(request.GET or None)
	bulk_form = FeeBulkDueForm(request.POST or None)
	role = get_user_role(request.user)

	queryset = FeeRecord.objects.select_related("student")
	if role == "STUDENT":
		student = Student.objects.filter(user=request.user).first()
		if student:
			queryset = queryset.filter(student=student)

	roll_number = ""
	if search_form.is_valid():
		roll_number = search_form.cleaned_data.get("roll_number", "").strip()
		if roll_number:
			queryset = queryset.filter(student__roll_number__icontains=roll_number)

	if request.method == "POST":
		action = request.POST.get("action", "bulk_add")

		if action == "undo_mark_paid":
			undo_data = request.session.get("fees_mark_paid_undo")
			if not undo_data:
				messages.info(request, "No fee payment action to undo.")
				return redirect("fees_management")

			fee_row = FeeRecord.objects.filter(pk=undo_data.get("fee_id")).first()
			if not fee_row:
				messages.error(request, "Undo failed because fee record no longer exists.")
				return redirect("fees_management")

			fee_row.amount_paid = undo_data.get("previous_amount_paid", fee_row.amount_paid)
			fee_row.save(update_fields=["amount_paid"])
			request.session.pop("fees_mark_paid_undo", None)
			messages.success(request, f"Reverted fee payment update for {fee_row.student.roll_number} ({fee_row.term}).")
			return redirect("fees_management")

		if action == "mark_paid":
			fee_id = request.POST.get("fee_id")
			fee_queryset = FeeRecord.objects.select_related("student", "student__user")

			if role == "STUDENT":
				student = Student.objects.filter(user=request.user).first()
				if not student:
					messages.error(request, "Student profile not found for this account.")
					return redirect("fees_management")
				fee_queryset = fee_queryset.filter(student=student)
			elif role not in {"ADMIN", "HOD"} and not request.user.is_superuser:
				messages.error(request, "You do not have permission to update fee payments.")
				return redirect("fees_management")

			fee_row = fee_queryset.filter(pk=fee_id).first()
			if not fee_row:
				messages.error(request, "Fee record not found.")
				return redirect("fees_management")

			if fee_row.amount_paid >= fee_row.amount_due:
				messages.info(request, f"Fee is already fully paid for {fee_row.student.roll_number} ({fee_row.term}).")
				return redirect("fees_management")

			request.session["fees_mark_paid_undo"] = {
				"fee_id": fee_row.id,
				"previous_amount_paid": str(fee_row.amount_paid),
			}

			fee_row.amount_paid = fee_row.amount_due
			fee_row.save(update_fields=["amount_paid"])
			log_activity(
				request,
				"Fees",
				"Mark Paid",
				f"Marked paid for {fee_row.student.roll_number}, {fee_row.academic_year}, {fee_row.term}",
			)
			messages.success(request, f"Fee cleared for {fee_row.student.roll_number} ({fee_row.term}).")
			return redirect("fees_management")

		if role not in {"ADMIN", "HOD"} and not request.user.is_superuser:
			messages.error(request, "Only Admin/HOD can add fee dues in bulk.")
			return redirect("fees_management")

		if bulk_form.is_valid():
			academic_year = bulk_form.cleaned_data["academic_year"]
			branch = bulk_form.cleaned_data["branch"]
			department = bulk_form.cleaned_data["department"].strip()
			target_roll_number = bulk_form.cleaned_data["roll_number"].strip()
			term = bulk_form.cleaned_data["term"]
			amount_due = bulk_form.cleaned_data["amount_due"]
			due_date = bulk_form.cleaned_data["due_date"]

			if target_roll_number:
				students = Student.objects.filter(roll_number__iexact=target_roll_number)
				if not students.exists():
					messages.error(request, f"No student found with roll number: {target_roll_number}")
					return redirect("fees_management")
			elif department:
				students = Student.objects.filter(department__iexact=department)
				if not students.exists():
					messages.error(request, f"No students found in department: {department}")
					return redirect("fees_management")
			else:
				messages.error(request, "Enter Department for bulk due, or provide a Roll Number for single-student due.")
				return redirect("fees_management")

			created = 0
			updated = 0
			for student in students:
				existing_rows = FeeRecord.objects.filter(
					student=student,
					academic_year=academic_year,
					term=term,
				)

				if existing_rows.exists():
					updated += existing_rows.update(
						branch=branch,
						department=department or student.department,
						amount_due=amount_due,
						due_date=due_date,
					)
				else:
					FeeRecord.objects.create(
						student=student,
						academic_year=academic_year,
						branch=branch,
						department=department or student.department,
						term=term,
						amount_due=amount_due,
						amount_paid=0,
						due_date=due_date,
					)
					created += 1

			target_label = target_roll_number or department
			log_activity(request, "Fees", "Bulk Due Add", f"Created {created}, updated {updated} fee dues for {target_label}")
			messages.success(request, f"Fee dues processed. Created: {created}, Updated: {updated}.")
			return redirect("fees_management")

	fee_rows = queryset.order_by("student__roll_number", "-due_date")
	summary = (
		queryset.values("academic_year", "branch", "department")
		.annotate(total_due=Sum("amount_due"), total_paid=Sum("amount_paid"), total_balance=Sum(F("amount_due") - F("amount_paid")))
		.order_by("academic_year", "branch", "department")
	)

	return render(
		request,
		"core/fees_management.html",
		{
			"search_form": search_form,
			"bulk_form": bulk_form,
			"fee_rows": fee_rows,
			"summary": summary,
			"roll_number": roll_number,
			"can_bulk_add": role in {"ADMIN", "HOD"} or request.user.is_superuser,
			"can_mark_paid": role in {"ADMIN", "HOD", "STUDENT"} or request.user.is_superuser,
			"can_undo_mark_paid": bool(request.session.get("fees_mark_paid_undo")),
		},
	)


@login_required
def attendance_analytics(request):
	role = get_user_role(request.user)
	can_send_alerts = request.user.is_superuser or role == "ADMIN"
	base_qs = Attendance.objects.select_related("student").all()

	if role == "STUDENT":
		student = Student.objects.filter(user=request.user).first()
		if not student:
			messages.error(request, "Student profile not found.")
			return redirect("dashboard")
		base_qs = base_qs.filter(student=student)

	if request.method == "POST" and request.POST.get("action") == "send_defaulter_email":
		if not can_send_alerts:
			messages.error(request, "Only Admin can send low-attendance emails from this page.")
			return redirect("attendance_analytics")

		roll_number = (request.POST.get("roll_number") or "").strip()
		student = Student.objects.filter(roll_number=roll_number).first()
		if not student:
			messages.error(request, "Student not found.")
			return redirect("attendance_analytics")

		stats = Attendance.objects.filter(student=student).aggregate(
			total=Count("id"),
			present=Count("id", filter=Q(status=Attendance.STATUS_PRESENT)),
		)
		total = stats["total"] or 0
		present = stats["present"] or 0
		percentage = round((present / total) * 100, 2) if total else 0

		if total == 0:
			messages.error(request, f"No attendance records found for {roll_number}.")
			return redirect("attendance_analytics")

		if percentage >= 75:
			messages.info(request, f"{roll_number} is not a defaulter (attendance {percentage}%).")
			return redirect("attendance_analytics")

		log_marker = f"roll={roll_number} date={timezone.localdate().isoformat()}"

		try:
			sent = send_low_attendance_alert(student, percentage, threshold=75)
		except Exception as error:
			log_activity(
				request,
				"Attendance",
				"Low Attendance Email Failed",
				f"{log_marker} error={error}",
			)
			messages.error(request, f"Failed to send email for {roll_number}.")
			return redirect("attendance_analytics")

		if not sent:
			messages.error(request, f"Email not sent for {roll_number}. Student email is missing.")
			return redirect("attendance_analytics")

		log_activity(
			request,
			"Attendance",
			"Low Attendance Email",
			f"{log_marker} pct={percentage:.2f}",
		)
		messages.success(request, f"Low-attendance email sent for {roll_number}.")
		return redirect("attendance_analytics")

	subject_rows = (
		base_qs.values("subject")
		.annotate(
			total=Count("id"),
			present=Count("id", filter=Q(status=Attendance.STATUS_PRESENT)),
		)
		.order_by("subject")
	)

	subject_stats = []
	for row in subject_rows:
		total = row["total"]
		present = row["present"]
		percentage = round((present / total) * 100, 2) if total else 0
		subject_stats.append(
			{
				"subject": row["subject"],
				"total": total,
				"present": present,
				"absent": total - present,
				"percentage": percentage,
			}
		)

	monthly_rows = (
		base_qs.values("date__year", "date__month")
		.annotate(total=Count("id"), present=Count("id", filter=Q(status=Attendance.STATUS_PRESENT)))
		.order_by("date__year", "date__month")
	)
	monthly_labels = []
	monthly_percentages = []
	for row in monthly_rows:
		total = row["total"]
		present = row["present"]
		monthly_labels.append(f"{row['date__month']:02d}-{row['date__year']}")
		monthly_percentages.append(round((present / total) * 100, 2) if total else 0)

	defaulters = []
	if role in {"ADMIN", "HOD", "FACULTY"} or request.user.is_superuser:
		student_rows = (
			Attendance.objects.values("student__roll_number", "student__first_name", "student__last_name", "student__email")
			.annotate(total=Count("id"), present=Count("id", filter=Q(status=Attendance.STATUS_PRESENT)))
		)
		for row in student_rows:
			total = row["total"]
			pct = round((row["present"] / total) * 100, 2) if total else 0
			if pct < 75:
				defaulters.append(
					{
						"roll_number": row["student__roll_number"],
						"name": f"{row['student__first_name']} {row['student__last_name']}",
						"percentage": pct,
						"email_available": bool((row["student__email"] or "").strip()),
					}
				)
		defaulters.sort(key=lambda item: item["percentage"])

	return render(
		request,
		"core/attendance_analytics.html",
		{
			"role": role,
			"subject_stats": subject_stats,
			"monthly_labels": monthly_labels,
			"monthly_percentages": monthly_percentages,
			"defaulters": defaulters[:20],
			"can_send_alerts": can_send_alerts,
		},
	)


@login_required
def leave_management(request):
	role = get_user_role(request.user)
	can_review = role in {"ADMIN", "HOD"} or request.user.is_superuser
	request_form = LeaveRequestForm(request.POST or None)
	review_form = LeaveReviewForm(request.POST or None)

	if request.method == "POST":
		action = request.POST.get("action")
		if action == "apply_leave":
			if request_form.is_valid():
				leave_obj = request_form.save(commit=False)
				leave_obj.applicant = request.user
				leave_obj.student = Student.objects.filter(user=request.user).first()
				leave_obj.faculty = Faculty.objects.filter(user=request.user).first()
				leave_obj.status = LeaveRequest.STATUS_PENDING
				leave_obj.save()
				log_activity(request, "Leave", "Apply", f"Leave applied from {leave_obj.start_date} to {leave_obj.end_date}")
				messages.success(request, "Leave request submitted.")
				return redirect("leave_management")

		if action == "review_leave":
			if not can_review:
				messages.error(request, "You do not have permission to review leaves.")
				return redirect("leave_management")

			leave_id = request.POST.get("leave_id")
			leave_obj = LeaveRequest.objects.filter(pk=leave_id).first()
			if not leave_obj:
				messages.error(request, "Leave request not found.")
				return redirect("leave_management")

			if review_form.is_valid():
				leave_obj.status = review_form.cleaned_data["status"]
				leave_obj.reviewer_remarks = review_form.cleaned_data["reviewer_remarks"]
				leave_obj.reviewer = request.user
				leave_obj.reviewed_at = timezone.now()
				leave_obj.save(update_fields=["status", "reviewer_remarks", "reviewer", "reviewed_at"])
				log_activity(request, "Leave", "Review", f"Leave #{leave_obj.id} marked {leave_obj.status}")
				messages.success(request, "Leave status updated.")
				return redirect("leave_management")

	leave_qs = LeaveRequest.objects.select_related("applicant", "reviewer", "student", "faculty")
	if not can_review:
		leave_qs = leave_qs.filter(applicant=request.user)

	pending_count = leave_qs.filter(status=LeaveRequest.STATUS_PENDING).count()
	return render(
		request,
		"core/leave_management.html",
		{
			"role": role,
			"can_review": can_review,
			"request_form": request_form,
			"review_form": review_form,
			"leave_rows": leave_qs,
			"pending_count": pending_count,
		},
	)


@login_required
def gradebook(request):
	role = get_user_role(request.user)
	can_manage = role in {"ADMIN", "HOD", "FACULTY"} or request.user.is_superuser
	assessment_form = InternalAssessmentForm(request.POST or None, prefix="assessment")
	mark_form = InternalMarkForm(request.POST or None, prefix="mark")

	if request.method == "POST":
		action = request.POST.get("action")

		if action == "create_assessment":
			if not can_manage:
				messages.error(request, "You do not have permission to create assessments.")
				return redirect("gradebook")
			if assessment_form.is_valid():
				assessment = assessment_form.save()
				log_activity(request, "Gradebook", "Assessment Create", f"Created {assessment}")
				messages.success(request, "Assessment created.")
				return redirect("gradebook")

		if action == "save_mark":
			if not can_manage:
				messages.error(request, "You do not have permission to update marks.")
				return redirect("gradebook")
			if mark_form.is_valid():
				cleaned = mark_form.cleaned_data
				assessment = cleaned["assessment"]
				student = cleaned["student"]
				marks_obtained = cleaned["marks_obtained"]
				if marks_obtained > assessment.max_marks:
					messages.error(request, f"Marks cannot exceed max marks ({assessment.max_marks}).")
					return redirect("gradebook")

				with transaction.atomic():
					InternalMark.objects.update_or_create(
						assessment=assessment,
						student=student,
						defaults={
							"marks_obtained": marks_obtained,
							"remarks": cleaned["remarks"],
						},
					)
				log_activity(request, "Gradebook", "Mark Save", f"Saved marks for {student.roll_number} in {assessment}")
				messages.success(request, "Mark saved successfully.")
				return redirect("gradebook")

	assessment_rows = InternalAssessment.objects.all()
	mark_rows = InternalMark.objects.select_related("assessment", "student")

	if role == "STUDENT":
		student = Student.objects.filter(user=request.user).first()
		if not student:
			messages.error(request, "Student profile not found.")
			return redirect("dashboard")
		mark_rows = mark_rows.filter(student=student)

	subject_perf = defaultdict(lambda: {"obtained": 0.0, "max": 0.0})
	for row in mark_rows:
		subject_perf[row.assessment.subject]["obtained"] += row.marks_obtained
		subject_perf[row.assessment.subject]["max"] += row.assessment.max_marks

	subject_summary = []
	for subject, data in sorted(subject_perf.items()):
		percentage = round((data["obtained"] / data["max"]) * 100, 2) if data["max"] else 0
		subject_summary.append(
			{
				"subject": subject,
				"obtained": round(data["obtained"], 2),
				"max": round(data["max"], 2),
				"percentage": percentage,
			}
		)

	return render(
		request,
		"core/gradebook.html",
		{
			"role": role,
			"can_manage": can_manage,
			"assessment_form": assessment_form,
			"mark_form": mark_form,
			"assessment_rows": assessment_rows,
			"mark_rows": mark_rows,
			"subject_summary": subject_summary,
		},
	)


def face_login(request):
	known_rows = FaceEncoding.objects.select_related("student", "student__user").all()
	if request.method == "POST":
		known_encodings = []
		labels = []
		for row in known_rows:
			try:
				vector = np.array(json.loads(row.encoding))
			except (ValueError, TypeError):
				continue
			known_encodings.append(vector)
			labels.append(row.student.roll_number)

		if not known_encodings:
			messages.error(request, "No registered student faces found.")
			return redirect("login")

		try:
			roll_number = recognize_face(known_encodings, labels)
		except RuntimeError as error:
			messages.error(request, str(error))
			return redirect("login")

		if not roll_number:
			messages.error(request, "Face not recognized.")
			return redirect("login")

		student = Student.objects.filter(roll_number=roll_number).select_related("user").first()
		if not student:
			messages.error(request, "Matched student record not found.")
			return redirect("login")

		if not student.user:
			username = generate_unique_username(student.roll_number)
			password = f"{student.roll_number}@123"
			user = User.objects.create_user(username=username, password=password)
			profile, _ = UserProfile.objects.get_or_create(user=user)
			profile.role = UserProfile.ROLE_STUDENT
			profile.save(update_fields=["role"])
			student.user = user
			student.save(update_fields=["user"])
			messages.info(
				request,
				f"Student login account auto-created. Username: {username} | Password: {password}",
			)

		role = get_user_role(student.user)
		if role != "STUDENT":
			messages.error(request, "Face login is allowed only for students.")
			return redirect("login")

		login(request, student.user)
		messages.success(request, f"Face authentication successful for {roll_number}.")
		ActivityLog.objects.create(user=student.user, module="Face Recognition", action="Face Login", description="Student face login")
		return redirect("dashboard")

	return render(request, "auth/face_login.html")


@login_required
def export_students_csv(request):
	if not is_admin_or_hod(request.user):
		messages.error(request, "You are not allowed to export student records.")
		return redirect("dashboard")

	response = HttpResponse(content_type="text/csv")
	response["Content-Disposition"] = 'attachment; filename="students_report.csv"'

	writer = csv.writer(response)
	writer.writerow(["Roll Number", "Name", "Department", "Semester", "Section", "Email"])
	for student in Student.objects.all():
		writer.writerow(
			[
				student.roll_number,
				f"{student.first_name} {student.last_name}",
				student.department,
				student.semester,
				student.section,
				student.email,
			]
		)

	log_activity(request, "Reports", "CSV Export", "Exported student CSV report")
	return response


@login_required
def attendance_pdf_report(request):
	if not is_admin_or_hod(request.user):
		messages.error(request, "You are not allowed to export attendance report.")
		return redirect("dashboard")

	response = HttpResponse(content_type="application/pdf")
	response["Content-Disposition"] = 'attachment; filename="attendance_report.pdf"'

	pdf = canvas.Canvas(response, pagesize=A4)
	width, height = A4
	y = height - 40
	pdf.setFont("Helvetica-Bold", 14)
	pdf.drawString(40, y, "VITS Academic Management System - Attendance Report")
	y -= 25
	pdf.setFont("Helvetica", 10)

	for row in Attendance.objects.select_related("student")[:120]:
		line = f"{row.date} | {row.student.roll_number} | {row.subject} | {row.status}"
		pdf.drawString(40, y, line)
		y -= 14
		if y <= 40:
			pdf.showPage()
			y = height - 40
			pdf.setFont("Helvetica", 10)

	pdf.save()
	log_activity(request, "Reports", "PDF Export", "Exported attendance PDF report")
	return response


@login_required
def test_email(request):
	receiver = request.GET.get("to", "receiver@gmail.com")
	send_mail(
		"Test Email",
		"This is a test email from Django.",
		settings.EMAIL_HOST_USER,
		[receiver],
		fail_silently=False,
	)
	return HttpResponse("Email sent successfully")


def notify_users(notification):
	from django.contrib.auth.models import User

	role_map = {
		"STUDENT": Q(profile__role="STUDENT"),
		"FACULTY": Q(profile__role="FACULTY"),
		"HOD": Q(profile__role="HOD"),
	}
	users_qs = User.objects.none()

	if notification.target_role == "ALL":
		users_qs = User.objects.exclude(email="")
	elif notification.target_role in role_map:
		users_qs = User.objects.filter(role_map[notification.target_role]).exclude(email="")

	recipient_list = list(users_qs.values_list("email", flat=True))
	if recipient_list:
		send_mail(
			subject=f"VITS Notification: {notification.title}",
			message=notification.message,
			from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@vits.local"),
			recipient_list=recipient_list,
			fail_silently=True,
		)
