import json

import numpy as np
from django.db.models import Count, F, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from .firebase_auth import firebase_auth_required
from .face_utils import recognize_faces_session, recognize_roll_numbers_from_base64_images
from .models import Attendance, FaceEncoding, Faculty, FeeRecord, PlacementRecord, Student


def _json_body(request):
    if not request.body:
        return {}
    try:
        return json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}


def _serialize_attendance(row):
    return {
        "id": row.id,
        "roll_number": row.student.roll_number,
        "student_name": f"{row.student.first_name} {row.student.last_name}".strip(),
        "subject": row.subject,
        "date": row.date.isoformat(),
        "period": row.period,
        "status": row.status,
        "faculty": row.faculty.name if row.faculty else None,
    }


@firebase_auth_required
@require_GET
def api_health(request):
    return JsonResponse({"status": "ok", "server_time": timezone.now().isoformat()})


@firebase_auth_required
@require_GET
def dashboard_data(request):
    total_fee_due = FeeRecord.objects.aggregate(total=Sum("amount_due"))["total"] or 0
    total_fee_paid = FeeRecord.objects.aggregate(total=Sum("amount_paid"))["total"] or 0
    fee_collection_pct = round((float(total_fee_paid) / float(total_fee_due)) * 100, 2) if total_fee_due else 0

    attendance_totals = Attendance.objects.aggregate(
        total=Count("id"),
        present=Count("id", filter=Q(status=Attendance.STATUS_PRESENT)),
    )
    attendance_pct = (
        round(((attendance_totals["present"] or 0) / (attendance_totals["total"] or 1)) * 100, 2)
        if attendance_totals["total"]
        else 0
    )

    stats = {
        "students": Student.objects.count(),
        "faculty": Faculty.objects.count(),
        "attendance": Attendance.objects.count(),
        "fees_pending": FeeRecord.objects.filter(amount_paid__lt=F("amount_due")).count(),
        "placements_selected": PlacementRecord.objects.filter(status="Selected").count(),
        "attendance_pct": attendance_pct,
        "fee_collection_pct": fee_collection_pct,
    }

    attendance_chart = list(Attendance.objects.values("status").annotate(total=Count("id")))
    placement_chart = list(PlacementRecord.objects.values("status").annotate(total=Count("id")))

    return JsonResponse(
        {
            "stats": stats,
            "attendance_chart": attendance_chart,
            "placement_chart": placement_chart,
        }
    )


@csrf_exempt
@firebase_auth_required
@require_http_methods(["POST"])
def mark_attendance_api(request):
    payload = _json_body(request)
    mode = (payload.get("mode") or "manual").strip().lower()
    subject = (payload.get("subject") or "").strip()
    period = (payload.get("period") or "P1").strip()
    date_str = (payload.get("date") or timezone.localdate().isoformat()).strip()

    if not subject:
        return JsonResponse({"detail": "subject is required."}, status=400)

    try:
        mark_date = timezone.datetime.fromisoformat(date_str).date()
    except ValueError:
        return JsonResponse({"detail": "date must be in ISO format (YYYY-MM-DD)."}, status=400)

    students = Student.objects.all().order_by("roll_number")
    faculty = None

    present_rolls = set()

    if mode == "manual":
        entries = payload.get("entries") or []
        status_by_roll = {}
        for item in entries:
            roll = (item.get("roll_number") or "").strip()
            status = (item.get("status") or Attendance.STATUS_PRESENT).strip()
            if status not in {Attendance.STATUS_PRESENT, Attendance.STATUS_ABSENT}:
                status = Attendance.STATUS_PRESENT
            if roll:
                status_by_roll[roll] = status

        if not status_by_roll:
            return JsonResponse({"detail": "entries are required for manual mode."}, status=400)

        for student in students:
            if student.roll_number not in status_by_roll:
                continue
            status = status_by_roll[student.roll_number]
            Attendance.objects.update_or_create(
                student=student,
                date=mark_date,
                period=period,
                subject=subject,
                defaults={"faculty": faculty, "status": status},
            )
            if status == Attendance.STATUS_PRESENT:
                present_rolls.add(student.roll_number)

    elif mode == "face":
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
            return JsonResponse({"detail": "No registered student faces found."}, status=400)

        images = payload.get("images") or []
        if images:
            recognized_rolls = recognize_roll_numbers_from_base64_images(known_encodings, labels, images)
        else:
            # Fallback for local setups where backend has webcam access.
            recognized_rolls = recognize_faces_session(known_encodings, labels)

        recognized_students = students.filter(roll_number__in=recognized_rolls)
        present_ids = set(recognized_students.values_list("id", flat=True))

        for student in students:
            status = Attendance.STATUS_PRESENT if student.id in present_ids else Attendance.STATUS_ABSENT
            Attendance.objects.update_or_create(
                student=student,
                date=mark_date,
                period=period,
                subject=subject,
                defaults={"faculty": faculty, "status": status},
            )
            if status == Attendance.STATUS_PRESENT:
                present_rolls.add(student.roll_number)
    else:
        return JsonResponse({"detail": "mode must be 'manual' or 'face'."}, status=400)

    return JsonResponse(
        {
            "ok": True,
            "mode": mode,
            "date": mark_date.isoformat(),
            "period": period,
            "subject": subject,
            "present_count": len(present_rolls),
            "present_roll_numbers": sorted(present_rolls),
        }
    )


@firebase_auth_required
@require_GET
def get_attendance_api(request):
    qs = Attendance.objects.select_related("student", "faculty").all()

    roll_number = (request.GET.get("roll_number") or "").strip()
    if roll_number:
        qs = qs.filter(student__roll_number__icontains=roll_number)

    subject = (request.GET.get("subject") or "").strip()
    if subject:
        qs = qs.filter(subject__icontains=subject)

    date_value = (request.GET.get("date") or "").strip()
    if date_value:
        qs = qs.filter(date=date_value)

    period = (request.GET.get("period") or "").strip()
    if period:
        qs = qs.filter(period=period)

    rows = [_serialize_attendance(row) for row in qs.order_by("-date")[:500]]
    return JsonResponse({"count": len(rows), "results": rows})


@firebase_auth_required
@require_http_methods(["GET"])
def generate_report_api(request):
    report_type = (request.GET.get("type") or "pdf").strip().lower()

    if report_type == "pdf":
        file_name = "attendance_report.pdf"
        response = HttpResponse(content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="{file_name}"'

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
        return response

    if report_type == "json":
        rows = Attendance.objects.select_related("student", "faculty").order_by("-date")[:500]
        data = [_serialize_attendance(row) for row in rows]
        return JsonResponse({"count": len(data), "results": data})

    return JsonResponse({"detail": "type must be pdf or json."}, status=400)
