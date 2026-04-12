from django.contrib import admin

from .models import (
	ActivityLog,
	Attendance,
	Exam,
	ExamResult,
	FaceEncoding,
	Faculty,
	FeeRecord,
	Notification,
	PlacementRecord,
	Student,
	TimetableEntry,
	UserProfile,
)


admin.site.register(UserProfile)
admin.site.register(Student)
admin.site.register(Faculty)
admin.site.register(Attendance)
admin.site.register(Exam)
admin.site.register(ExamResult)
admin.site.register(FeeRecord)
admin.site.register(PlacementRecord)
admin.site.register(Notification)
admin.site.register(TimetableEntry)
admin.site.register(FaceEncoding)
admin.site.register(ActivityLog)
