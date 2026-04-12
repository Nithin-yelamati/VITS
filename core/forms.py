from django import forms
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.utils.text import slugify

from .models import (
    ActivityLog,
    Attendance,
    Exam,
    ExamResult,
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


class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault("class", "form-check-input")
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs.setdefault("class", "form-select")
            elif isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault("class", "form-control")
            else:
                field.widget.attrs.setdefault("class", "form-control")
            field.widget.attrs.setdefault("aria-label", field.label)
            if isinstance(field.widget, forms.TextInput):
                field.widget.attrs.setdefault("placeholder", f"Enter {field.label.lower()}")
            if field.required:
                field.widget.attrs.setdefault("required", "required")
            field.help_text = field.help_text or f"Provide valid {field.label.lower()}."


class LoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Username"}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Password"}))


class FaceRegisterForm(forms.Form):
    roll_number = forms.CharField(
        max_length=30,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Enter roll number"}),
    )


def _unique_username(seed):
    base = slugify(seed).replace("-", "") or "user"
    username = base
    counter = 1
    while User.objects.filter(username=username).exists():
        username = f"{base}{counter}"
        counter += 1
    return username


class StudentForm(StyledModelForm):
    create_login = forms.BooleanField(
        required=False,
        initial=True,
        label="Create login account automatically",
        help_text="If user is empty and this is checked, a new login will be created.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.generated_credentials = None
        field = self.fields["user"]
        field.required = False

        queryset = User.objects.filter(student__isnull=True).order_by("username")
        if self.instance and self.instance.pk and self.instance.user_id:
            queryset = User.objects.filter(id=self.instance.user_id) | queryset

        field.queryset = queryset.distinct()
        field.empty_label = "---------"
        field.help_text = "Optional. Pick an existing unassigned user, or leave empty for auto-create."

        # On records without linked user, keep auto-create enabled by default.
        if self.instance and self.instance.pk:
            self.fields["create_login"].initial = not bool(self.instance.user_id)

    def save(self, commit=True):
        instance = super().save(commit=False)
        selected_user = self.cleaned_data.get("user")
        should_create_login = self.cleaned_data.get("create_login")

        if not selected_user and should_create_login and not instance.user_id:
            username = _unique_username(instance.roll_number)
            password = f"{instance.roll_number}@123"
            user = User.objects.create_user(username=username, password=password)
            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.role = UserProfile.ROLE_STUDENT
            profile.save(update_fields=["role"])
            instance.user = user
            self.generated_credentials = {"username": username, "password": password}

        if commit:
            instance.save()
            self.save_m2m()
        return instance

    class Meta:
        model = Student
        fields = [
            "user",
            "create_login",
            "roll_number",
            "first_name",
            "last_name",
            "department",
            "semester",
            "section",
            "email",
            "date_joined",
        ]


class FacultyForm(StyledModelForm):
    create_login = forms.BooleanField(
        required=False,
        initial=True,
        label="Create login account automatically",
        help_text="If user is empty and this is checked, a new login will be created.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.generated_credentials = None
        field = self.fields["user"]
        field.required = False

        queryset = User.objects.filter(faculty__isnull=True).order_by("username")
        if self.instance and self.instance.pk and self.instance.user_id:
            queryset = User.objects.filter(id=self.instance.user_id) | queryset

        field.queryset = queryset.distinct()
        field.empty_label = "---------"
        field.help_text = "Optional. Pick an existing unassigned user, or leave empty for auto-create."

        # On records without linked user, keep auto-create enabled by default.
        if self.instance and self.instance.pk:
            self.fields["create_login"].initial = not bool(self.instance.user_id)

    def save(self, commit=True):
        instance = super().save(commit=False)
        selected_user = self.cleaned_data.get("user")
        should_create_login = self.cleaned_data.get("create_login")

        if not selected_user and should_create_login and not instance.user_id:
            username = _unique_username(instance.employee_id)
            password = f"{instance.employee_id}@123"
            user = User.objects.create_user(username=username, password=password)
            profile, _ = UserProfile.objects.get_or_create(user=user)
            profile.role = UserProfile.ROLE_FACULTY
            profile.save(update_fields=["role"])
            instance.user = user
            self.generated_credentials = {"username": username, "password": password}

        if commit:
            instance.save()
            self.save_m2m()
        return instance

    class Meta:
        model = Faculty
        fields = ["user", "create_login", "employee_id", "name", "department", "designation", "email"]


class AttendanceForm(StyledModelForm):
    class Meta:
        model = Attendance
        fields = ["student", "faculty", "subject", "date", "period", "status"]


class ExamForm(StyledModelForm):
    class Meta:
        model = Exam
        fields = ["title", "subject", "exam_date", "max_marks"]


class ExamResultForm(StyledModelForm):
    class Meta:
        model = ExamResult
        fields = ["exam", "student", "marks_obtained", "grade"]


class FeeRecordForm(StyledModelForm):
    class Meta:
        model = FeeRecord
        fields = ["student", "term", "amount_due", "amount_paid", "due_date"]


class PlacementRecordForm(StyledModelForm):
    class Meta:
        model = PlacementRecord
        fields = ["student", "company", "package_lpa", "status", "drive_date"]


class NotificationForm(StyledModelForm):
    class Meta:
        model = Notification
        fields = ["title", "message", "target_role", "created_by"]


class AnnouncementForm(StyledModelForm):
    class Meta:
        model = Notification
        fields = ["title", "message", "target_role"]


class TimetableEntryForm(StyledModelForm):
    class Meta:
        model = TimetableEntry
        fields = ["day", "period", "start_time", "end_time", "course", "faculty", "room", "section"]


class ActivityLogForm(StyledModelForm):
    class Meta:
        model = ActivityLog
        fields = ["user", "module", "action", "description", "ip_address"]


class AttendanceBulkForm(forms.Form):
    date = forms.DateField(widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}))
    period = forms.ChoiceField(
        choices=TimetableEntry.PERIOD_CHOICES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    subject = forms.CharField(max_length=120, widget=forms.TextInput(attrs={"class": "form-control"}))


class FeeSearchForm(forms.Form):
    roll_number = forms.CharField(
        required=False,
        max_length=30,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Search by roll number"}),
    )


class FeeBulkDueForm(forms.Form):
    academic_year = forms.CharField(max_length=20, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "2025-26"}))
    branch = forms.CharField(max_length=120, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "CSE"}))
    department = forms.CharField(
        required=False,
        max_length=120,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Computer Science"}),
        help_text="Required when adding dues by department.",
    )
    roll_number = forms.CharField(
        required=False,
        max_length=30,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Optional: single student roll no"}),
        help_text="If provided, due is added only for this student.",
    )
    term = forms.ChoiceField(choices=FeeRecord.TERM_CHOICES, widget=forms.Select(attrs={"class": "form-select"}))
    amount_due = forms.DecimalField(max_digits=10, decimal_places=2, widget=forms.NumberInput(attrs={"class": "form-control"}))
    due_date = forms.DateField(widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}))


class LeaveRequestForm(StyledModelForm):
    class Meta:
        model = LeaveRequest
        fields = ["leave_type", "start_date", "end_date", "reason"]
        widgets = {
            "start_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "end_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "reason": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        end_date = cleaned_data.get("end_date")
        if start_date and end_date and end_date < start_date:
            self.add_error("end_date", "End date cannot be before start date.")
        return cleaned_data


class LeaveReviewForm(forms.Form):
    status = forms.ChoiceField(
        choices=[
            (LeaveRequest.STATUS_APPROVED, "Approve"),
            (LeaveRequest.STATUS_REJECTED, "Reject"),
        ],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    reviewer_remarks = forms.CharField(
        required=False,
        max_length=255,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Optional remarks"}),
    )


class InternalAssessmentForm(StyledModelForm):
    class Meta:
        model = InternalAssessment
        fields = ["title", "subject", "max_marks", "assessment_date"]
        widgets = {
            "assessment_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        }


class InternalMarkForm(StyledModelForm):
    class Meta:
        model = InternalMark
        fields = ["assessment", "student", "marks_obtained", "remarks"]
