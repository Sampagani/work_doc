from django.contrib import admin

from .models import AnalysesTest, MedicalTest, ReferenceRange, TestPanel


class ReferenceRangeInline(admin.TabularInline):
    model = ReferenceRange
    extra = 0


@admin.register(MedicalTest)
class MedicalTestAdmin(admin.ModelAdmin):
    list_display = ('name_fr', 'category', 'unit', 'role')
    list_filter = ('category',)
    search_fields = ('name_fr', 'name_en')
    inlines = [ReferenceRangeInline]


@admin.register(TestPanel)
class TestPanelAdmin(admin.ModelAdmin):
    filter_horizontal = ('tests',)


admin.site.register(AnalysesTest)
