from djongo import models
from django.contrib.auth.models import User
from django.db import models
import uuid
from djongo import models
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from django.utils import timezone



class LoginRecord(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    login_time = models.DateTimeField(auto_now_add=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    def __str__(self):
        return f"{self.user.username} - {self.login_time}"

    
class Property(models.Model):
    _id = models.ObjectIdField()
    property_name = models.CharField(max_length=255)

    def __str__(self):
        return self.property_name

class City(models.Model):
    _id = models.ObjectIdField()
    city_name = models.CharField(max_length=100)

    def __str__(self):
        return self.city_name

class PropertyDetail(models.Model):
    _id = models.ObjectIdField(max_length=24, primary_key=True, default=uuid.uuid4().hex, editable=False)
    user_id = models.CharField(max_length=100)
    property_category_type = models.CharField(max_length=50)
    property_owner_type = models.CharField(max_length=50)
    address = models.TextField()
    city_name = models.CharField(max_length=100)
    property_type = models.CharField(max_length=50)
    property_name = models.CharField(max_length=100)
    property_price = models.DecimalField(max_digits=10, decimal_places=2)
    safety_deposit = models.DecimalField(max_digits=10, decimal_places=2)
    property_description = models.TextField(null=True, blank=True)
    latitude = models.CharField(max_length=20)
    longitude = models.CharField(max_length=20)
    available_on_date = models.DateField()
    expiry_date = models.DateField()
    property_added_date = models.DateField()
    bhk_type = models.CharField(max_length=20)
    area_sq = models.CharField(max_length=20)
    units = models.IntegerField()
    available_status = models.CharField(
        max_length=10,
        default='Available',
    )
    active_status = models.CharField(max_length=20)
    cover_image = models.ImageField(upload_to='property_images/')
    bathroom_type = models.CharField(max_length=50)
   
    amenities = models.CharField(max_length=200)
    

    def __str__(self):
        return self.property_name

    class Meta:
        db_table = 'property1'







def validate_contact(value):
    if not value.isdigit() or len(value) != 10:
        raise ValidationError(_('Contact number must be exactly 10 digits.'))

def validate_name(value):
    if not value.replace(' ', '').isalpha():
        raise ValidationError(_('Name must contain only letters.'))

def validate_address(value):
    if len(value) < 10:
        raise ValidationError(_('Address must be at least 10 characters long.'))

def validate_area(value):
    if not value.isalpha():
        raise ValidationError(_('Area must contain only letters.'))

def validate_city(value):
    if not value.isalpha():
        raise ValidationError(_('City must contain only letters.'))

def validate_password(value):
    if len(value) < 8:
        raise ValidationError(_('Password must be at least 8 characters long.'))
    if ' ' in value:
        raise ValidationError(_('Password cannot contain spaces.'))

class Customer(models.Model):
    _id = models.ObjectIdField()
    profile_photo = models.ImageField(upload_to='profile_photos/', blank=False, null=False)
    name = models.CharField(max_length=100, validators=[validate_name])
    email = models.EmailField(unique=True)
    contact = models.CharField(max_length=10, unique=True, validators=[validate_contact])
    address = models.TextField(validators=[validate_address])
    area = models.CharField(max_length=100, validators=[validate_area])
    city = models.CharField(max_length=100, validators=[validate_city])
    password = models.CharField(max_length=128, validators=[validate_password], default='')
    approve = models.CharField(max_length=10, default='Disapproved',null=False)

    def __str__(self):
        return self.name



class Inquiry(models.Model):
    _id = models.ObjectIdField()
    name = models.CharField(max_length=255)
    contact = models.CharField(max_length=15)
    email = models.EmailField()
    message = models.TextField()

    def _str_(self):
        return self.name
    class Meta():
      db_table = 'Inquiry'



class Notification(models.Model):
    _id = models.ObjectIdField()
    title = models.CharField(max_length=255)
    message = models.TextField()
    timestamp = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f'Notification - {self.title[:20]}'




        


class Area(models.Model):
    _id = models.ObjectIdField()
    name = models.CharField(max_length=100, unique=True)
    number_of_customers = models.IntegerField(default=0)

    def _str_(self):
        return self.name 

class Feedback(models.Model):
    _id = models.ObjectIdField()
    name = models.CharField(max_length=100)
    email = models.EmailField(max_length=100)
    feedback = models.CharField(max_length=100)

    def __str__(self):
        return f'{self.name} - {self.email}' 
    
    
from djongo import models
import uuid
from django.utils import timezone

class PropertyTransaction(models.Model):
    _id = models.ObjectIdField()
    property = models.ForeignKey(PropertyDetail, on_delete=models.CASCADE, related_name='transactions')
    buyer_name = models.CharField(max_length=100)
    transaction_date = models.DateTimeField(default=timezone.now)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    tax = models.DecimalField(max_digits=10, decimal_places=2)
    total = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
     return f"Transaction for {self.property.property_name} by {self.buyer_name}"



class Property1(models.Model):
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    latitude = models.FloatField()
    longitude = models.FloatField()

    def __str__(self):
        return self.name 


# Dynamic Pricing Keys
class DynamicPricingKeys(models.Model):
    _id = models.ObjectIdField()
    keys = models.TextField()

    class Meta:
        db_table = "dynamic_pricing_keys"

   
