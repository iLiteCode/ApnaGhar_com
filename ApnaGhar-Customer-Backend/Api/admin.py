from django.contrib import admin
from .models import  Area, Customer, Feedback, Inquiry, LoginRecord, City, Property, PropertyDetail, Notification, PropertyTransaction

@admin.register(LoginRecord)
class LoginRecordAdmin(admin.ModelAdmin):
    list_display = ('user', 'login_time', 'ip_address')
    search_fields = ('user__username', 'ip_address')




@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ('property_name',)
    search_fields = ('property_name',)

@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = ('city_name',)
    search_fields = ('city_name',)

    # Optional: Add other configurations as needed
    ordering = ('city_name',)  # Order cities by n



admin.site.register(PropertyDetail)  

admin.site.register(Customer)

admin.site.register(Inquiry)

admin.site.register(Notification)

admin.site.register(Area)

admin.site.register(Feedback)

admin.site.register(PropertyTransaction)
