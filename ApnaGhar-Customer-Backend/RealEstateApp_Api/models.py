from bson import ObjectId
from djongo import models
from django.contrib.auth.hashers import make_password, check_password as django_check_password
from django.utils.timezone import now
from pytz import timezone
from django.core.validators import RegexValidator
 # Import timezone for current time
from datetime import datetime
import pytz
from django.core.validators import MinValueValidator, MaxValueValidator

  
class User(models.Model):
   
    USER_TYPE_CHOICES = [
        ('Owner', 'Owner'),
        ('Agent', 'Agent'),
        ('Builder', 'Builder'),
        ('Cp','Cp'),
    ]
      
    _id = models.ObjectIdField()
    full_name = models.CharField(max_length=100, null=False, blank=True)  
    company_name = models.CharField(max_length=255, null=True, blank=True)
    email = models.EmailField(unique=True, null=True, blank=True)  
    profile_image = models.ImageField(upload_to='profile_images/', null=True, blank=True)
    country_code = models.CharField(max_length=5)
    mobile_number = models.CharField(max_length=15, validators=[
            RegexValidator(
                regex=r"^\+91\d{10}$|^\d{10}$",
                message="Contact number should be 10 digits or 12 digits starting with +91."
            )
        ])
    otp = models.CharField(max_length=4, blank=True, null=True)
    token = models.CharField(max_length=500, null=True, blank=True)
    # Email Sign Up: the address is verified with an e-mail OTP before the account exists. Absent on older records (= not recorded).
    email_verified = models.IntegerField(null=True, blank=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    # Optional mobile given at Email Sign Up. NOT a login identity until verified, so it is kept apart from mobile_number.
    unverified_mobile = models.CharField(max_length=15, null=True, blank=True)
    unverified_country_code = models.CharField(max_length=5, null=True, blank=True)
    # Which channel the account was created and verified through: "email" | "mobile". Absent on records created before this field.
    registration_method = models.CharField(max_length=10, null=True, blank=True)
    mobile_verified = models.IntegerField(null=True, blank=True)
    mobile_verified_at = models.DateTimeField(null=True, blank=True)
    city = models.CharField(max_length=500, null=True, blank=True)
    status = models.CharField(max_length=100, default='Unverified')
    account_type = models.CharField(max_length=200, default='public', null=True, blank=True)
    user_type = models.CharField(
        max_length=10, 
        choices=USER_TYPE_CHOICES, 
        default='Owner'
    )
    experience=models.FloatField(blank=True)
    proprietorship=models.CharField(max_length=255,blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    # Admin account management (all optional; absent on older records). `status` stays the source of truth: 'Block' while blocked.
    is_blocked = models.IntegerField(null=True, blank=True)
    block_reason = models.CharField(max_length=500, null=True, blank=True)
    blocked_at = models.DateTimeField(null=True, blank=True)
    blocked_by = models.CharField(max_length=40, null=True, blank=True)
    blocked_until = models.DateTimeField(null=True, blank=True)
    status_before_block = models.CharField(max_length=100, null=True, blank=True)
    unblocked_at = models.DateTimeField(null=True, blank=True)
    unblocked_by = models.CharField(max_length=40, null=True, blank=True)
    delete_reason = models.CharField(max_length=500, null=True, blank=True)
    deleted_by = models.CharField(max_length=40, null=True, blank=True)
    sessions_revoked_at = models.DateTimeField(null=True, blank=True)
    # Canonical E.164 mobile / lower-case e-mail with unique indexes (see identity.py). Empty on accounts in an unresolved duplicate.
    mobile_key = models.CharField(max_length=20, null=True, blank=True, editable=False)
    email_key = models.CharField(max_length=254, null=True, blank=True, editable=False)
    class Meta:
        db_table = "users"

    def __str__(self):
        return f"{self.country_code} {self.mobile_number}"

    def save(self, *args, **kwargs):
        """Every create / save of a customer goes through the identity rules. queryset.update() does not: use identity.keys_for there."""
        from . import identity
        fields = ('mobile_number', 'country_code', 'unverified_mobile', 'unverified_country_code', 'email')
        keys = identity.keys_for(self._id, {f: getattr(self, f) for f in fields})
        self.mobile_key, self.email_key = keys['mobile_key'], keys['email_key']
        if kwargs.get('update_fields') and set(kwargs['update_fields']) & set(fields):
            kwargs['update_fields'] = list(set(kwargs['update_fields']) | set(keys))
        with identity.guard():
            super().save(*args, **kwargs)

    def soft_delete(self):
        kolkata_tz = pytz.timezone('Asia/Kolkata')  
        self.deleted_at = now().astimezone(kolkata_tz)  
        self.save()

    def restore(self):
        """Restore the property by setting deleted_at to None."""
        self.deleted_at = None
        self.save()




  
class Property(models.Model):
    PROPERTY_OWNER_CHOICES = [
        ('Owner', 'Owner'),
        ('Builder', 'Builder'),
        ('Agent', 'Agent'),
        ('Cp','Cp'),
      
    ]
    # 1. Ownership Field
    OWNERSHIP_CHOICES = [
        ('Freehold', 'Freehold'),
        ('Leasehold', 'Leasehold'),
        ('Co-operative Society', 'Co-operative Society'),
        ('Power of Attorney', 'Power of Attorney'),
    ]
   

    CATEGORY_CHOICES = [
        ('Commercial Buy', 'Commercial Buy'),
        ('Commercial Lease', 'Commercial Lease'),
        ('Rent', 'Rent'),
        ('PG/Co-living', 'PG/Co-living'),
        ('Buy', 'Buy'),
    ]
  
    PANTRY_CHOICES = [
        ('Wet', 'Wet'),
        ('Dry', 'Dry'),
        ('None', 'None'),
    ]
    
    PURCHASE_TYPE_CHOICES = [
        ('Resale', 'Resale'),
        ('New bookings', 'New bookings'),
    ]
    TYPE_OF_CONSTRUCTION_CHOICES = [
        ('Shed', 'Shed'),
        ('Rooms', 'Rooms'),
        ('Washroom', 'Washroom'),
        ('Others', 'Others'),
    ]
    NO_OF_PEOPLES_CHOICES = [
        ('1', '1'),
        ('2', '2'),
        ('3', '3'),
        ('4', '4'),
        ('4+', '4+'),
    ]
    QUALITY_RATING_CHOICES = [
        ('No Rating', 'No Rating'),
        ('1 Star', '1 Star'),
        ('2 Star', '2 Star'),
        ('3 Star', '3 Star'),
        ('4 Star', '4 Star'),
        ('5 Star', '5 Star'),
        ('6 Star', '6 Star'),
        ('7 Star', '7 Star'),
    ]
    CENTRAL_AC_CHOICES = (
        ('Duct Only', 'Duct Only'),
        ('Available', 'Available'),
        ('Not Available', 'Not Available'),
    )

    AVAILABLE_STATUS_CHOICES = [
        ('Available', 'Available'),
        ('Sold', 'Sold'),
    ]

    PROPERTY_TYPE_CHOICES = [
        ('Apartment', 'Apartment'),
        ('Flat/Apartment', 'Flat/Apartment'),
        ('Builder Floor', 'Builder Floor'),
        ('Independent House/Villa', 'Independent House/Villa'),
        ('Independent/Builder Floor', 'Independent/Builder Floor'),
        ('1RK/Studio Apartment', '1RK/Studio Apartment'),
        ('Service Apartment', 'Service Apartment'),
        ('Farmhouse', 'Farmhouse'),
        ('Other', 'Other'),
        ('Office', 'Office'),
        ('Retail', 'Retail'),
        ('Plot/Land', 'Plot/Land'),
        ('Storage', 'Storage'),
        ('Industry', 'Industry'),
        ('Hospitality', 'Hospitality'),
    ]
    SUB_PROPERTY_TYPE_CHOICES = [
        ('Ready to move office space', 'Ready to move office space'),
        ('Bare shell office space', 'Bare shell office space'),
        ('Co-working office space', 'Co-working office space'),
        ('Commercial Shops', 'Commercial Shops'),
        ('Commercial Showrooms', 'Commercial Showrooms'),
        ('Commercial Land/Inst. Land', 'Commercial Land/Inst. Land'),
        ('Industrial Lands/Plots', 'Industrial Lands/Plots'),
        ('Agricultural/Farm Land', 'Agricultural/Farm Land'),
        ('Ware House', 'Ware House'),
        ('Cold Storage', 'Cold Storage'),
        ('Factory', 'Factory'),
        ('Manufacturing', 'Manufacturing'),
        ('Hotel/Resorts', 'Hotel/Resorts'),
        ('Guest-House/Banquet-Halls', 'Guest-House/Banquet-Halls'),
    ]
    SUB_SUB_PROPERTY_TYPE_CHOICES = [
        ('Mall', 'Mall'),
        ('Commercial Project', 'Commercial Project'),
        ('Residential Project', 'Residential Project'),
        ('Retail Complex/Building', 'Retail Complex/Building'),
        ('Market/High Street', 'Market/High Street'),
        ('Others', 'Others'),
    ]
    
    
    
    BUILDING_TYPE_CHOICES = [
        ('Residential', 'Residential'),
        ('Commercial', 'Commercial'),
    ]

    BHK_TYPE_CHOICES = [
        ('Studio/Single Room', 'Studio/Single Room'),
        ('1 RK', '1 RK'),
        ('1 BHK', '1 BHK'),
        ('1.5 BHK', '1.5 BHK'),
        ('2 BHK', '2 BHK'),
        ('2.5 BHK', '2.5 BHK'),
        ('3 BHK', '3 BHK'),
        ('3.5 BHK', '3.5 BHK'),
        ('4 BHK', '4 BHK'),
        ('5 BHK', '5 BHK'),
        ('6 BHK', '6 BHK'),
        ('6+ BHK', '6+ BHK'), 
    ]

    FURNISHED_TYPE_CHOICES = [
        ('Furnished', 'Furnished'),
        ('Unfurnished', 'Unfurnished'),
        ('Semi-Furnished', 'Semi-Furnished'),
    ]

    ADMIN_APPROVAL_CHOICES = [
        ('Pending', 'Pending'),
        ('Approved', 'Approved'),
        ('Disapproved', 'Disapproved'),
    ]

    YES_NO_CHOICES = [
        ('Yes', 'Yes'),
        ('No', 'No'),
    ]
    WASHROOM_CHOICES = [
        ('Private Washrooms', 'Private Washrooms'),
        ('Public Washrooms', 'Public Washrooms'),
        ('Not Available', 'Not Available'),
        ('None', 'None'),
        ('Shared', 'Shared'),
        ('1', '1'),
        ('2', '2'),
        ('3', '3'),
        ('4', '4'),
        ('4+', '4+'),
    ]

    AREA_UNITS = [
        ('sq.ft', 'sq.ft'),
        ('sq.yards', 'sq.yards'),
        ('sq.m', 'sq.m'),
        ('acre', 'acre'),
        ('marla', 'marla'),
        ('cents', 'cents'),
        ('bigha', 'bigha'),
        ('kottah', 'kottah'),
        ('kanal', 'kanal'),
        ('grounds', 'grounds'),
        ('ares', 'ares'),
        ('biswa', 'biswa'),
        ('guntha', 'guntha'),
        ('aankadam', 'aankadam'),
        ('hectares', 'hectares'),
        ('rood', 'rood'),
        ('chataks', 'chataks'),
        ('perch', 'perch'),
    ]

    AREA_TYPES = [
        ("Carpet Area", "Carpet Area"),
        ("Plot Area", "Plot Area"),
        ("Saleable Area", "Saleable Area"),
        ("Built-up Area", "Built-up Area"),
    ]
    
    BUILDER_FLOOR_TYPE_CHOICES = [
        ('Single Floor', 'Single Floor'),
        ('Duplex', 'Duplex'),
        ('Triplex', 'Triplex'),
    ]

    POSSESSION_STATUS_TYPE_CHOICES = [
        ('Ready To Move', 'Ready To Move'),
        ('Under Construction', 'Under Construction'),
        ('New Launch', 'New Launch'),
    ]

    PROPERTY_AGE_CHOICES = [
    ('New Construction', 'New Construction'),
    ('1 to 5 Years', '1 to 5 Years'),
    ('5 to 10 Years', '5 to 10 Years'),
    ('10 to 15 Years', '10 to 15 Years'),
    ('15 to 20 Years', '15 to 20 Years'),
    ('Above 20 Years', 'Above 20 Years'),
]

    PARKING_CHOICES=[
        ('1','1'),
        ('2','2'),
        ('3','3'),
        ('4','4'),
        ('5','5'),
        ('6','6'),
        ('6+','6+'),
        ('NA','NA'),
    ]


    POWER_CHOICES=[
        ('No Back-up','No Back-up'),
        ('Available','Available'),

    ]

    FACING_CHOICES=[
        ('East', 'East'),
        ('West', 'West'),
        ('North', 'North'),
        ('South', 'South'),
        ('North East', 'North East'),
        ('North West', 'North West'),
        ('South East', 'South East'),
        ('South West', 'South West'),
    ]


    VIEW_CHOICES=[
        ('Beach View', 'Beach View'),
        ('Garden View', 'Garden View'),
        ('Golf View', 'Golf View'),
        ('Lake View', 'Lake View'),
        ('Park View', 'Park View'),
        ('Road View', 'Road View'),
        ('Community View', 'Community View'),
        ('Pool View', 'Pool View'),
        ('Creek View', 'Creek View'),
        ('Sea View', 'Sea View'),
    ]


    FLOORING_CHOICES=[
        ('Marble', 'Marble'),
        ('Concrete', 'Concrete'),
        ('Cemented', 'Cemented'),
        ('Carpeted', 'Carpeted'),
        ('Wooden', 'Wooden'),
        ('Others', 'Others'),
    ]

    OFFICE_SPACE_TYPE_CHOICES=[
        ('Semi-Fitted', 'Semi-Fitted'),
        ('Fitted Space', 'Fitted Space'),
        ('Shell and Core', 'Shell and Core'),
    ]

    SEATS_TYPE_CHOICES=[
        ('Open Seat', 'Open Seat'),
        ('Private Cabin', 'Private Cabin'),
        ('Conference Cabin', 'Conference Cabin'),
    ]

    MAINTENANCE_FREQUENCY_CHOICES = [
        ('Per Sqft', 'Per Sqft'),
        ('Monthly', 'Monthly'),
        ('Quarterly', 'Quarterly'),
        ('Yearly', 'Yearly'),
        ('One-Time', 'One-Time'),
    ]
    
    SECURITY_DEPOSIT_CHOICES = [
        ('Zero Deposit', 'Zero Deposit'),
        ('One Month', 'One Month'),
        ('Two Months', 'Two Months'),
        ('Other', 'Other'),
    ]
    
    SECURITY_DEPOSIT_CHOICES = [
        ('Zero Deposit', 'Zero Deposit'),
        ('One Month', 'One Month'),
        ('Two Months', 'Two Months'),
        ('Other', 'Other'),
    ]

    AVAILABLE_FROM_CHOICES=[
        ('Immediately', 'Immediately'),
        ('Any Time', 'Any Time'),
        ('Within 1 Month', 'Within 1 Month'),
        ('After 1 Month', 'After 1 Month'),
        ('Within 3 Month', 'Within 3 Month'),
        ('After 3 Month', 'After 3 Month'),
    ]

    RENT_DURATION_CHOICES = [
        ('Per Month', 'Per Month'),
        ('Per Year', 'Per Year'),
    ]
    

    AVAILABLE_FOR_CHOICES = [
       ('Boys', 'Boys'),
       ('Girls', 'Girls'),
       ('Working', 'Working'),
       ('Family', 'Family'),
       ('Single women', 'Single women'),
       ('Single Men', 'Single Men'),
       ('Company Guest House', 'Company Guest House'),
    ]


    SUITED_FOR_CHOICES = [
        ('Students', 'Students'),
        ('Working Professionals', 'Working Professionals'),
        ('Any', 'Any'),
    ]               


    NOTICE_PERIOD_CHOICES = [
        ('15', '15 '),
        ('30', '30 '),
        ('45', '45 '),
        ('Others', 'Others'),
    ]

    PROPERTY_AGE_CHOICES = [
    ('New Construction', 'New Construction'),
    ('1 to 5 Years', '1 to 5 Years'),
    ('5 to 10 Years', '5 to 10 Years'),
    ('10 to 15 Years', '10 to 15 Years'),
    ('15 to 20 Years', '15 to 20 Years'),
    ('Above 20 Years', 'Above 20 Years'),
    # ranges offered by the "Age of Property" and "Operating Since" dropdowns on the website and in the admin panel
    ('0-1', '0-1'),
    ('2-4', '2-4'),
    ('5-7', '5-7'),
    ('5-8', '5-8'),
    ('8-10', '8-10'),
    ('9-12', '9-12'),
    ('10+', '10+'),
    ('13+', '13+'),
]
    
    DYNAMIC_PRICING_CHOICES = [
        ('ON', 'ON'),
        ('OFF', 'OFF'),
    ]


    _id = models.ObjectIdField(primary_key=True)  
    user_id = models.CharField(max_length=50)
    property_name = models.CharField(max_length=225)
    mark_as_featured = models.CharField(max_length=5, choices=YES_NO_CHOICES)
    building_type = models.CharField(max_length=50, choices=BUILDING_TYPE_CHOICES)
    property_type = models.CharField(max_length=50, choices=PROPERTY_TYPE_CHOICES)
    office_type = models.CharField(max_length=100, choices=SUB_PROPERTY_TYPE_CHOICES, null=True, blank=True)
    sub_sub_property_type = models.CharField(max_length=100, choices=SUB_SUB_PROPERTY_TYPE_CHOICES, null=True, blank=True)
    user_type = models.CharField(max_length=50, choices=PROPERTY_OWNER_CHOICES, blank=True, null=True, default='') 
    address = models.TextField()
    address_area = models.TextField(null=True,blank=True)
    city_name = models.CharField(max_length=50, blank=True, null=True)
    country=models.CharField(max_length=500, )
    state=models.CharField(max_length=500,)
    zip_code = models.CharField(max_length=10)
    latitude = models.CharField(max_length=100, null=True, default='')
    longitude = models.CharField(max_length=100, null=True, default='')
    
    property_price = models.FloatField(null=True,blank=True)
    property_description = models.TextField(null=True, default='')
    bhk_type = models.CharField(max_length=100, choices=BHK_TYPE_CHOICES, default='' )
    bathroom = models.PositiveIntegerField(default=1 , validators=[MinValueValidator(1), MaxValueValidator(9)]) 
    attached_bathroom = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    attached_balcony = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    units = models.CharField(max_length=10, null=True)
    ownership = models.CharField(max_length=50, choices=OWNERSHIP_CHOICES, null=True, blank=True)
    area = models.FloatField(validators=[MinValueValidator(0.1), MaxValueValidator(9999999999.999)])
    area_in = models.CharField(max_length=10, choices=  AREA_UNITS ,default="Sq Ft")
    carpet_area = models.FloatField(validators=[MinValueValidator(0.1), MaxValueValidator(9999999999.999)],null=True, blank=True ) 
    carpet_area_unit = models.CharField(max_length=20, choices=AREA_UNITS, default="sq.ft", null=True, blank=True)
    area_type = models.CharField(max_length=50, choices=AREA_TYPES,default='')
    furnished_type = models.CharField(max_length=100, choices=FURNISHED_TYPE_CHOICES, blank=True, null=True, default='') 
    isImmediateAvailable = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    total_floor = models.CharField(max_length=20, null=True, default='')
    total_number_of_rooms = models.CharField(max_length=20, null=True, default='')
    property_floor = models.CharField(max_length=20, null=True, default='')
    pantry_option = models.CharField(max_length=10, choices=PANTRY_CHOICES, default='None', blank=True, null=True)
    parking_types = models.TextField(blank=True, null=True)
    possession_by = models.TextField(blank=True, null=True)
    investment_options = models.TextField(blank=True, null=True)
    purchase_type = models.CharField(max_length=50, choices=PURCHASE_TYPE_CHOICES, null=True, blank=True)
    all_inclusive_price = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    price_onwards = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True,null=True,)
    price_negotiable = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    tax_and_goverment_charges = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    electricity_and_water_charges = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    property_dimensions_length = models.IntegerField(null=True, blank=True)
    property_dimensions_breadth = models.IntegerField(null=True, blank=True)
    no_of_open_sides = models.IntegerField(null=True, blank=True)
    no_of_peoples = models.CharField(max_length=10, choices=NO_OF_PEOPLES_CHOICES, null=True, blank=True)
    type_of_construction = models.CharField(max_length=50, choices=TYPE_OF_CONSTRUCTION_CHOICES, null=True, blank=True)
    quality_rating = models.CharField(max_length=50, choices=QUALITY_RATING_CHOICES, null=True, blank=True)
    central_AC = models.CharField(max_length=50, choices=CENTRAL_AC_CHOICES, null=True, blank=True)
    total_number_parking = models.IntegerField(null=True, blank=True)
    block = models.CharField(max_length=20, null=True, default='')
    available_status = models.CharField(max_length=200, choices=AVAILABLE_STATUS_CHOICES, default='Available')
    amenities = models.TextField()
    developer = models.CharField(max_length=255,default='')
    project_type = models.CharField(max_length=255,default='')
    transaction_type = models.CharField(max_length=255,default='')
    cover_image = models.ImageField(upload_to='property_images/')
    admin_approval = models.CharField(max_length=50, choices=ADMIN_APPROVAL_CHOICES, default='Approved') 
    connect_to_name = models.CharField(max_length=50)
    connect_to_no = models.CharField(max_length=50)
    connect_to_email = models.CharField(max_length=50, default='')
    property_added_date = models.CharField(max_length=20, editable=False)
    builder_floor_type = models.CharField(max_length=50, choices=BUILDER_FLOOR_TYPE_CHOICES, blank=True, null=True,default='')
    possession_status = models.CharField(max_length=50, choices=POSSESSION_STATUS_TYPE_CHOICES, default='')
    operating_since = models.CharField(max_length=50, choices=PROPERTY_AGE_CHOICES, default='',null=True, blank=True)
    possession_date = models.DateField(null=True, blank=True)
    age_of_property = models.CharField( max_length=50, choices=PROPERTY_AGE_CHOICES, default='', null=True, blank=True)
    covered_parking = models.CharField(max_length=5, default='', null=True, blank=True)
    uncovered_parking = models.CharField(max_length=5, default='', null=True, blank=True)
    balcony = models.TextField( blank=True, null=True)
    power_backup = models.CharField(max_length=20, choices=POWER_CHOICES, default='')
    facing = models.CharField(max_length=20, choices=FACING_CHOICES, default='')
    view = models.CharField(max_length=20, choices=VIEW_CHOICES, default='') 
    flooring = models.CharField( max_length=20, choices=FLOORING_CHOICES, default='')
    property_video = models.FileField(upload_to='property_videos/',blank=True, null=True)
    water_source = models.TextField( blank=True, null=True)
    additional_rooms = models.TextField(blank=True, null=True)
    lift_availability = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    loan_availability=models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    property_no=models.CharField(max_length=100,default='')
    plot_no=models.CharField(max_length=100 , blank=True, null=True ,default='')
    office_space_type = models.CharField(max_length=50, choices=OFFICE_SPACE_TYPE_CHOICES, blank=True, null=True)
    office_type = models.CharField(max_length=255, blank=True, null=True, default='')
    land_type = models.CharField(max_length=255, blank=True, null=True, default='')
    selectedConstructionOnLand  = models.CharField(max_length=255, blank=True, null=True, default='')
    openSidesOfLand = models.CharField(max_length=255, blank=True, null=True, default='')
    selectedConstructionOnLand = models.CharField(max_length=255, blank=True, null=True, default='')
    length_of_land = models.CharField(max_length=50, blank=True, null=True)
    breadthOfLand = models.CharField(max_length=50, blank=True, null=True)  
    personal_washroom = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    commercial_washroom = models.TextField(blank=True, null=True)
    ceiling_height=models.CharField(max_length=10,blank=True, null=True )
    parking_availability=models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    seat_type=models.CharField(max_length=100, choices=SEATS_TYPE_CHOICES,blank=True, null=True )
    number_of_seats_available=models.CharField(max_length=100,blank=True, null=True )
    number_of_minimum_bathrooms = models.IntegerField(default=1, null=True, blank=True)
    rent = models.FloatField(null=True,blank=True)
    rent_duration = models.CharField(max_length=10, choices=RENT_DURATION_CHOICES, default='')
    maintenance_cost = models.CharField(max_length=10,null=True, blank=True)
    maintenance_frequency = models.CharField(max_length=20, choices=MAINTENANCE_FREQUENCY_CHOICES, null=True, blank=True)
    maintenance_included = models.BooleanField(default=False) 
    security_deposit_type = models.CharField(max_length=20, choices=SECURITY_DEPOSIT_CHOICES, default='')
    custom_deposit_amount = models.FloatField(null=True,blank=True)
    available_beds = models.IntegerField(null=True, blank=True)
    available_for_company_lease = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    available_for = models.TextField(blank=True, null=True)
    available_from = models.CharField(max_length=225, choices=AVAILABLE_FROM_CHOICES, default='')
    available_on = models.CharField(max_length=225, default='',null=True, blank=True)
    suited_for = models.CharField(max_length=25, choices=SUITED_FOR_CHOICES, default='')
    room_type = models.TextField(max_length=255, blank=True)
    food_available = models.CharField(max_length=255, blank=True)
    food_charges_included = models.CharField(max_length=10, choices=YES_NO_CHOICES, default='')
    notice_period = models.CharField(max_length=20, choices=NOTICE_PERIOD_CHOICES, default='')
    notice_period_other_days = models.PositiveIntegerField(null=True, blank=True) 
    electricity_charges_included = models.CharField(max_length=10, choices=YES_NO_CHOICES, default='')
    total_beds = models.CharField(max_length=3,default='')
    pg_rules = models.TextField(blank=True ,null=True)
    gate_closing_time = models.CharField(max_length=10, choices=YES_NO_CHOICES, default='')
    gate_closing_hour = models.TimeField(null=True, blank=True)
    pg_services = models.TextField(blank=True,null=True)
    min_lockin_period = models.TextField(null=True,  blank=True)
    virtual_tour_availability=models.CharField(max_length=10, choices=YES_NO_CHOICES, default='No')
    property_category_type = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default='',blank=True)
    video_url_type=models.CharField(max_length=255,blank=True)
    video_url=models.CharField(max_length=255,blank=True)
    flat_name=models.CharField(max_length=255,blank=True)
    no_of_cabines = models.PositiveIntegerField(null=True, blank=True)
    no_of_meeting_Rooms = models.PositiveIntegerField(null=True, blank=True)
    no_of_conference_room = models.PositiveIntegerField(null=True, blank=True)
    near_landmark=models.CharField(max_length=255,blank=True)
    posted_by_admin=models.CharField(max_length=10, choices=YES_NO_CHOICES, default='No')
    constructionOnLand = models.CharField(
        max_length=255,
        choices=YES_NO_CHOICES,
        default='No',
        blank=True,
        null=True
    )
    ups = models.CharField(
        max_length=255,
        choices=YES_NO_CHOICES,
        default='No',
        blank=True,
        null=True
    )
    oxygenDuct = models.CharField(
        max_length=255,
        choices=YES_NO_CHOICES,
        default='No',
        blank=True,
        null=True
    )
    centralAC = models.CharField(
        max_length=255,
        choices=YES_NO_CHOICES,
        default='No',
        blank=True,
        null=True
    )
    pantry  = models.CharField(
        max_length=255,
        choices=YES_NO_CHOICES,
        default='No',
        blank=True,
        null=True
    )
    conferenceRoom  = models.CharField(
        max_length=255,
        choices=YES_NO_CHOICES,
        default='No',
        blank=True,
        null=True
    )
    washroom = models.CharField(
        max_length=255,
        choices=YES_NO_CHOICES,
        default='No',
        blank=True,
        null=True
    )
    washroom_Check = models.CharField(
        max_length=50, 
        choices=YES_NO_CHOICES, 
        default='No', 
        blank=True, 
        null=True
    )
    reception_area = models.CharField(
        max_length=10, 
        choices=YES_NO_CHOICES, 
        default='No', 
        blank=True, 
        null=True
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    # Admin property management (all optional; absent on older records). `admin_approval` stays the single PUBLIC GATE:
    #   Approved / Pending = listed (Pending is how new properties are listed today) | Review = new submission held for approval (hidden)
    #   Disapproved = rejected | Unpublished = approved but hidden | Blocked = blocked by an admin. Sold / Rented live in available_status.
    rejection_reason = models.CharField(max_length=500, null=True, blank=True)
    approved_by = models.CharField(max_length=40, null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.CharField(max_length=40, null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    verification_status = models.CharField(max_length=20, null=True, blank=True)
    verified_by = models.CharField(max_length=40, null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)
    featured_until = models.DateTimeField(null=True, blank=True)
    featured_by = models.CharField(max_length=40, null=True, blank=True)
    status_before_block = models.CharField(max_length=50, null=True, blank=True)
    block_reason = models.CharField(max_length=500, null=True, blank=True)
    blocked_by = models.CharField(max_length=40, null=True, blank=True)
    blocked_at = models.DateTimeField(null=True, blank=True)
    status_before_delete = models.CharField(max_length=50, null=True, blank=True)
    deleted_by = models.CharField(max_length=40, null=True, blank=True)
    delete_reason = models.CharField(max_length=500, null=True, blank=True)


    class Meta:
        db_table = "property"

    def save(self, *args, **kwargs):
        if not self.property_added_date: 
            kolkata_tz = pytz.timezone('Asia/Kolkata')  
            self.property_added_date = now().astimezone(kolkata_tz).strftime("%d/%m/%Y")
        super().save(*args, **kwargs)


    def __str__(self):
        return f"{self.property_name} - {self.city_name}"
    
    def soft_delete(self):
        kolkata_tz = pytz.timezone('Asia/Kolkata')  
        self.deleted_at = now().astimezone(kolkata_tz)  
        self.save()

    def restore(self):
        """Restore the property by setting deleted_at to None."""
        self.deleted_at = None
        self.save()
        
class PropertyImage(models.Model):
    _id = models.ObjectIdField(primary_key=True, default=ObjectId)
    property = models.ForeignKey(Property, related_name='images', on_delete=models.CASCADE, null=True)
    image = models.ImageField(upload_to='property_images/')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        db_table = "property_images"


    def __str__(self):
        return f"Image for {self.property.property_name}"
    
    
    
class Amenity(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=255)
    amenity_icon = models.ImageField(upload_to='amenity_icons/')
    amenity_name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    # Category-wise catalog fields. All nullable: older records have none of them and are read as
    # "uncategorised, active, both, order 0" (see amenity_catalog.py).
    category = models.CharField(max_length=100, null=True, blank=True, default='')
    applicable_to = models.CharField(max_length=20, null=True, blank=True, default='both')   # property | project | both
    display_order = models.IntegerField(null=True, blank=True, default=0)
    is_active = models.BooleanField(null=True, blank=True, default=True)
    class Meta:
        db_table = "property_aminities"




class Favorite(models.Model):
    _id = models.ObjectIdField(primary_key=True)  # Use ObjectIdField instead of id
    property_id = models.CharField(max_length=100) 
    user_id = models.CharField(max_length=100) 

    class Meta:
        db_table = "favourite_property"


class FavoriteProjects(models.Model):
    _id = models.ObjectIdField(primary_key=True)  # Use ObjectIdField instead of id
    project_id = models.CharField(max_length=100) 
    user_id = models.CharField(max_length=100) 

    class Meta:
        db_table = "favourite_project"

class Contact(models.Model):
    _id = models.ObjectIdField(primary_key=True)  # Use ObjectIdField instead of id
    property_id = models.CharField(max_length=100) 
    user_id = models.CharField(max_length=100) 

    class Meta:
        db_table = "contact_property"




class ContactedProperty(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    property = models.ForeignKey(Property, on_delete=models.CASCADE)
    contacted_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "contacted_property"

    def __str__(self):
        return f"{self.user.full_name} contacted {self.property.property_name}"
    

class RecentSearch(models.Model):
    _id = models.ObjectIdField(default=ObjectId, unique=True)
    user_id = models.CharField(max_length=100,null=True, blank=True) 
    property_id = models.CharField(max_length=100,null=True, blank=True)

    class Meta:
        db_table = "recent_search_property"
  
 
    def __str__(self):
        return f"{self.property_name} ({self.property_id}) - {self.city_name}"
    
   
   
class SaveSearch(models.Model):

    SEARCH_BY_CHOICES = [
        ('Normal', 'Normal'),
        ('AI', 'AI'),
    ]

    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=100)

    # Property info
    property_id = models.CharField(max_length=255, null=True, blank=True)
    property_name = models.CharField(max_length=255, null=True, blank=True)
    building_type = models.CharField(max_length=255, null=True, blank=True)
    property_category_type = models.CharField(max_length=255, null=True, blank=True)

    # Search info
    city_name = models.CharField(max_length=255, null=True, blank=True)
    search_keyword = models.TextField(null=True, blank=True)

    # Core filters
    property_type = models.CharField(max_length=255, null=True, blank=True)
    office_type = models.CharField(max_length=255, null=True, blank=True)
    sub_sub_property_type = models.CharField(max_length=255, null=True, blank=True)

    bhk_type = models.CharField(max_length=255, null=True, blank=True)
    furnished_type = models.CharField(max_length=255, null=True, blank=True)

    min_price = models.CharField(max_length=255, null=True, blank=True)
    max_price = models.CharField(max_length=255, null=True, blank=True)

    min_area = models.CharField(max_length=255, null=True, blank=True)
    max_area = models.CharField(max_length=255, null=True, blank=True)
    area_in = models.CharField(max_length=50, null=True, blank=True)

    user_type = models.CharField(max_length=255, null=True, blank=True)

    construction_status = models.CharField(max_length=255, null=True, blank=True)

    amenities = models.TextField(null=True, blank=True)

    no_of_bathrooms = models.CharField(max_length=255, null=True, blank=True)
    facing = models.CharField(max_length=255, null=True, blank=True)

    with_photo = models.CharField(max_length=50, null=True, blank=True)
    with_videos = models.CharField(max_length=50, null=True, blank=True)

    # PG / Rental filters
    available_for = models.CharField(max_length=255, null=True, blank=True)
    sharing_type = models.CharField(max_length=255, null=True, blank=True)
    available_from = models.CharField(max_length=255, null=True, blank=True)
    available_beds = models.CharField(max_length=255, null=True, blank=True)

    # Commercial / investment
    investment_options = models.CharField(max_length=255, null=True, blank=True)
    purchase_type = models.CharField(max_length=255, null=True, blank=True)

    search_by = models.CharField(max_length=10, choices=SEARCH_BY_CHOICES, default='Normal')
    saved_on = models.DateTimeField(default=now)

    class Meta:
        db_table = "save_search_property"



class FAQ(models.Model):
    _id = models.ObjectIdField(primary_key=True)  # ObjectId field for MongoDB
    content = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "faqs"


    def __str__(self):
        return self.question
    
    
    
class PrivacyPolicy(models.Model):
    _id = models.ObjectIdField(primary_key=True)  # MongoDB ObjectId field
    content = models.TextField(blank=True, null=True)  # Field to store the privacy policy content
    created_at = models.DateTimeField(auto_now_add=True)  # Auto-generated field to store the creation timestamp
    updated_at = models.DateTimeField(auto_now=True)  # Auto-updated field to store the last updated timestamp

    class Meta:
        db_table = "privacy_policy"


    def __str__(self):
        return f"Privacy Policy {_id}" # type: ignore
    
class TermCondition(models.Model):
    _id = models.ObjectIdField(primary_key=True)  # MongoDB ObjectId field
    content = models.TextField(blank=True, null=True)  # Field to store the terms and conditions content
    created_at = models.DateTimeField(auto_now_add=True)  # Auto-generated field to store the creation timestamp
    updated_at = models.DateTimeField(auto_now=True)  # Auto-updated field to store the last updated timestamp

    class Meta:
        db_table = "term_conditions"


    def __str__(self):
        return f"Term Condition {_id}" # type: ignore
    
    
    
class AboutUs(models.Model):
    _id = models.ObjectIdField(primary_key=True)  # MongoDB ObjectId field
    content = models.TextField(blank=True, null=True)  # Field to store the "About Us" content
    created_at = models.DateTimeField(auto_now_add=True)  # Auto-generated field for creation timestamp
    updated_at = models.DateTimeField(auto_now=True)  # Auto-updated field for last update timestamp

    class Meta:
        db_table = "about_us"

    def __str__(self):
        return f"About Us {_id}" # type: ignore

class TopDevelopers(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=100,null=True, blank=True) 
    brand_img = models.ImageField(upload_to='brand_imgs/')
    developer_name = models.CharField(max_length=255)
    designation = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    approval_status = models.CharField(max_length=255,default='Pending')
    priority_count = models.CharField(max_length=255,default='')
    class Meta:
        db_table = "top_developers"

class Offer(models.Model):

    ADMIN_APPROVAL_CHOICES = [
        ('Pending', 'Pending'),
        ('Approved', 'Approved'),
        ('Disapproved', 'Disapproved'),
    ]

    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=100,null=True, blank=True) 
    offer_img = models.ImageField(upload_to='offer_imgs/',null=True, blank=True) 
    offer_name = models.CharField(max_length=255)
    # offer_time = models.TextField(max_length=255)
    offer_description = models.CharField(max_length=255)
    property_id = models.CharField(max_length=255)
    status = models.CharField(max_length=255,choices=ADMIN_APPROVAL_CHOICES,default='Pending')
    reason=models.CharField(max_length=100,null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True) 
    deleted_at = models.DateTimeField(null=True, blank=True)


    class Meta:
        db_table = "offers"

    def soft_delete(self):
        kolkata_tz = pytz.timezone('Asia/Kolkata')  
        self.deleted_at = now().astimezone(kolkata_tz)  
        self.save()


    def restore(self):
        """Restore the property by setting deleted_at to None."""
        self.deleted_at = None
        self.save()

class UpcomingProject(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=100,null=True, blank=True) 
    project_image = models.ImageField(upload_to='project_images/')
    project_name = models.CharField(max_length=255)
    description = models.CharField(max_length=255)


    class Meta:
        db_table = "upcoming_projects"

# Property Enquiry....................................
class PropertyEnquiry(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    property_id = models.CharField(max_length=100)
    user_id = models.CharField(max_length=100)
    name = models.CharField(max_length=255)
    customer_id = models.CharField(max_length=255, null=True, blank=True)
    user_type = models.CharField(max_length=255, null=True, blank=True)
    enquiry_property_category_type = models.CharField(max_length=100, default='', blank=True)
    enquiry_address = models.TextField()
    enquiry_cover_image = models.ImageField(null=True, blank=True)
    enquiry_property_price = models.FloatField(null=True,blank=True)
    rent =  models.FloatField(null=True,blank=True)
    rent_duration =  models.CharField(max_length=100, default='', blank=True)
    enquiry_property_name =  models.CharField(max_length=255)
    enquiry_property_city =  models.CharField(max_length=255)
    enquiry_bhk_type =  models.CharField(max_length=255,blank=True,null=True)
    enquiry_building_type =  models.CharField(max_length=255)
    enquiry_property_type =  models.CharField(max_length=255)
    contact_number = models.CharField(max_length=15)
    message = models.CharField(max_length=255)
    # Store the time_date as a string formatted as "YYYY-MM-DD HH:MM:SS"
    time_date = models.CharField(max_length=255, default='')
    # Timestamp fields
    created_at = models.DateTimeField(auto_now_add=True)  # Creation timestamp
    updated_at = models.DateTimeField(auto_now=True)  # Update timestamp

    def save(self, *args, **kwargs):
        # Get the Indian time zone
        india_tz = pytz.timezone('Asia/Kolkata')
        # Get the current time in the Indian timezone
        india_time = datetime.now(india_tz)
        # Format the time as "YYYY-MM-DD HH:MM:SS"
        self.time_date = india_time.strftime('%Y-%m-%d %H:%M:%S')
        super().save(*args, **kwargs)

    class Meta:
        db_table = "property_enquiry"
              
        

class DeveloperEnquiry(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    developer_id = models.CharField(max_length=100) 
    user_id = models.CharField(max_length=100) 
    name = models.CharField(max_length=255)
    # Indian phone number validator
    contact_number = models.CharField(
        max_length=15,
        validators=[
            RegexValidator(
                regex=r"^\+91\d{10}$|^\d{10}$",
                message="Contact number must be a valid Indian phone number. It should be 10 digits or 12 digits starting with +91."
            )
        ]
    )
    
    message = models.CharField(max_length=255)
    
    # Store the time_date as a string formatted as "YYYY-MM-DD HH:MM:SS"
    time_date = models.CharField(max_length=255, default='')

    def save(self, *args, **kwargs):
        # Get the Indian time zone
        india_tz = pytz.timezone('Asia/Kolkata')
        # Get the current time in the Indian timezone
        india_time = datetime.now(india_tz)
        # Format the time as "YYYY-MM-DD HH:MM:SS"
        self.time_date = india_time.strftime('%Y-%m-%d %H:%M:%S')
        super().save(*args, **kwargs)

    class Meta:
        db_table = "developer_enquiry"


class Feedback(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    rating = models.CharField(max_length=100) 
    name = models.CharField(max_length=255)
    email = models.CharField(max_length=255)
    contact_number = models.CharField(max_length=255)
    feedback_msg = models.CharField(max_length=555)
    property_name = models.CharField(max_length=255)



    class Meta:
        db_table = "customer_feedback"




class SubscriptionPlan(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    plan_name = models.CharField(max_length=100) 
    category_type = models.CharField(max_length=100) 
    features = models.CharField(max_length=255)
    plan_price = models.CharField(max_length=255)
    final_price = models.CharField(max_length=255)
    validity = models.CharField(max_length=555)
    plan_image = models.ImageField(upload_to='plan_images/')
    offer_percentage = models.CharField(max_length=555)
    description = models.CharField(max_length=555)
    no_of_units = models.CharField(max_length=555)
    status = models.CharField(max_length=555)
    validity_unit = models.CharField(max_length=555)


    class Meta:
        db_table = "subscription_plans"


class PlanPurchase(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    plan_auto_id = models.CharField(max_length=100) 
    user_id = models.CharField(max_length=100)
    payment_mode = models.CharField(max_length=255)
    plan_name = models.CharField(max_length=255, blank=True, null=True, default='') 
    user_name = models.CharField(max_length=255, blank=True, null=True, default='')
    transaction_id = models.CharField(max_length=255)
    transaction_status = models.CharField(max_length=255)
    plan_status = models.CharField(max_length=555)
    plan_start_date = models.CharField(max_length=555, blank=True, null=True, default='')
    plan_purchase_date = models.CharField(max_length=555)
    plan_expiry_date = models.CharField(max_length=555)
    category_type = models.CharField(max_length=555)
    no_of_units = models.CharField(max_length=555)

    class Meta:
        db_table = "purchase_plan_orders"


class ViewProperty(models.Model):
    def get_india_time():
        return now().astimezone(timezone('Asia/Kolkata'))

    _id = models.ObjectIdField(primary_key=True)
    property_id = models.CharField(max_length=100) 
    user_id = models.CharField(max_length=100) 
    customer_id = models.CharField(max_length=100) 
    timestamp = models.DateTimeField(default=get_india_time)

    class Meta:
        db_table = "viewed_property" 


class ViewProject(models.Model):
    def get_india_time():
        return now().astimezone(timezone('Asia/Kolkata'))

    _id = models.ObjectIdField(primary_key=True)
    project_id = models.CharField(max_length=100) 
    user_id = models.CharField(max_length=100) 
    customer_id = models.CharField(max_length=100) 
    timestamp = models.DateTimeField(default=get_india_time)

    class Meta:
        db_table = "viewed_project"


class Notifications(models.Model):
    def get_india_time():
        return now().astimezone(timezone('Asia/Kolkata'))

    _id = models.ObjectIdField(primary_key=True)
    notification_title = models.CharField(max_length=200) 
    message = models.CharField(max_length=500) 
    send_to = models.TextField() 
    timestamp = models.DateTimeField(default=get_india_time)
    class Meta:
        db_table = "notifications"


class Activity(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    activity_id = models.CharField(max_length=200) 
    type = models.CharField(max_length=200) 
    sentance = models.CharField(max_length=200) 
    username = models.CharField(max_length=200, blank=True, null=True, default='') 
    user_profile = models.CharField(max_length=400, blank=True, null=True, default='') 
    user_id = models.CharField(max_length=200, blank=True, null=True, default='') 
    
    

    class Meta:
        db_table = "activities"


class Settings(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    free_view_count = models.CharField(max_length=400, blank=True, null=True, default='') 
    free_post_count = models.CharField(max_length=400, blank=True, null=True, default='')
    free_project_view_count = models.CharField(max_length=400, blank=True, null=True, default='') 
    free_project_post_count = models.CharField(max_length=400, blank=True, null=True, default='') 
    contact = models.CharField(max_length=400, blank=True, null=True, default='') 
    address = models.CharField(max_length=400, blank=True, null=True, default='') 
    emaild_id = models.CharField(max_length=400, blank=True, null=True, default='') 
    facebook = models.CharField(max_length=400, blank=True, null=True, default='') 
    instagram = models.CharField(max_length=400, blank=True, null=True, default='') 
    twitter = models.CharField(max_length=400, blank=True, null=True, default='') 
    appstore = models.CharField(max_length=400, blank=True, null=True, default='') 
    playstore = models.CharField(max_length=400, blank=True, null=True, default='') 
    youtube = models.CharField(max_length=400, blank=True, null=True, default='') 
    linkedin = models.CharField(max_length=400, blank=True, null=True, default='') 
    about_houzza = models.CharField(max_length=400, blank=True, null=True, default='') 
    latitude = models.CharField(max_length=400, blank=True, null=True, default='') 
    longitude = models.CharField(max_length=400, blank=True, null=True, default='') 

    class Meta:
        db_table = "settings"


class Counts(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=400) 
    free_view_count = models.PositiveIntegerField(default=0)
    free_post_count = models.PositiveIntegerField(default=0)
    free_project_view_count=models.PositiveIntegerField(default=0)
    free_project_post_count=models.PositiveIntegerField(default=0)
    paid_view_count = models.PositiveIntegerField(default=0)
    paid_post_count = models.PositiveIntegerField(default=0)
    feature_count = models.PositiveIntegerField(default=0)
    offer_count = models.PositiveIntegerField(default=0)
    upcoming_project_count = models.PositiveIntegerField(default=0)
    mark_as_developer_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "counts"


# Model for property description suggestion
class Descriptions(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    category_type = models.CharField(max_length=100) 
    description = models.TextField() 

    class Meta:
        db_table = "description_suggestions"


# Model for Virtual Tour
class VirtualTour(models.Model):

    def get_india_time(): 
        return now().astimezone(timezone('Asia/Kolkata'))
    

    STATUS_CHOICES = [
        ('Pending', 'Pending'),
        ('Accepted', 'Accepted'),
        ('Rejected', 'Rejected'),
        ('Expired','Expired'),
        ('In Progress', 'In Progress'),        # set from Admin > Virtual Tours (see tour_admin.py)
        ('Completed', 'Completed'),
        ('Cancelled', 'Cancelled'),
    ]
    TIME_UNIT_CHOICES = [
        ('AM', 'AM'),
        ('PM', 'PM'),
    ]

    TOUR_TYPE_CHOICES = [
        ('Property', 'Property'),
        ('Project', 'Project'),
    ]

    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=225) 
    property_owner_id = models.CharField(max_length=225)
    property_id = models.CharField(max_length=225)
    agora_token = models.TextField() 
    channel_name = models.TextField() 
    schedule_date = models.CharField(max_length=225)
    timeslot = models.CharField(max_length=225)
    time_unit = models.CharField(max_length=20, choices=TIME_UNIT_CHOICES) 
    status = models.CharField(max_length=200, choices=STATUS_CHOICES, default='Pending') 
    tour_type = models.CharField(max_length=200)
    timestamp = models.DateTimeField(default=now)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)     # soft delete by an admin; absent on older records

    class Meta:
        db_table = "virtual_tour_schedules"





# user searches 
class UserSearch(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=255)  # Assuming user_id is stored as a string
    search_keywords = models.TextField()

    class Meta:
        db_table = "user_search_history"

    def __str__(self):
        return self.user_id
    


class Project(models.Model):

    PROJECT_OWNER_CHOICES = [
        ('Owner', 'Owner'),
        ('Builder', 'Builder'),
        ('Agent', 'Agent'),
        ('Cp','Cp'),
      
    ]
    OWNERSHIP_CHOICES = [
        ('Freehold', 'Freehold'),
        ('Leasehold', 'Leasehold'),
        ('Co-operative Society', 'Co-operative Society'),
        ('Power of Attorney', 'Power of Attorney'),
    ]
    AREA_UNITS = [
        ('sq.ft', 'sq.ft'),
        ('sq.yards', 'sq.yards'),
        ('sq.m', 'sq.m'),
        ('acre', 'acre'),
        ('marla', 'marla'),
        ('cents', 'cents'),
        ('bigha', 'bigha'),
        ('kottah', 'kottah'),
        ('kanal', 'kanal'),
        ('grounds', 'grounds'),
        ('ares', 'ares'),
        ('biswa', 'biswa'),
        ('guntha', 'guntha'),
        ('aankadam', 'aankadam'),
        ('hectares', 'hectares'),
        ('rood', 'rood'),
        ('chataks', 'chataks'),
        ('perch', 'perch'),
    ]
    


    PROJECT_TYPE_CHOICES = [
        ('Apartment', 'Apartment'),
        ('Flat/Apartment', 'Flat/Apartment'),
        ('Builder Floor', 'Builder Floor'),
        ('Independent House/Villa', 'Independent House/Villa'),
        ('Independent/Builder Floor', 'Independent/Builder Floor'),
        ('1RK/Studio Apartment', '1RK/Studio Apartment'),
        ('Service Apartment', 'Service Apartment'),
        ('Farmhouse', 'Farmhouse'),
        ('Other', 'Other'),
        ('plot/Land', 'plot/Land'),
        ('Office', 'Office'),
        ('Retail', 'Retail'),
        ('Plot/Land', 'Plot/Land'),
        ('Storage', 'Storage'),
        ('Industry', 'Industry'),
        ('Hospitality', 'Hospitality'),
    ]
    
    SUB_PROPERTY_TYPE_CHOICES = [
        ('Ready to move office space', 'Ready to move office space'),
        ('Bare shell office space', 'Bare shell office space'),
        ('Co-working office space', 'Co-working office space'),
        ('Commercial Shops', 'Commercial Shops'),
        ('Commercial Showrooms', 'Commercial Showrooms'),
        ('Commercial Land/Inst. Land', 'Commercial Land/Inst. Land'),
        ('Industrial Lands/Plots', 'Industrial Lands/Plots'),
        ('Agricultural/Farm Land', 'Agricultural/Farm Land'),
        ('Ware House', 'Ware House'),
        ('Cold Storage', 'Cold Storage'),
        ('Factory', 'Factory'),
        ('Manufacturing', 'Manufacturing'),
        ('Hotel/Resorts', 'Hotel/Resorts'),
        ('Guest-House/Banquet-Halls', 'Guest-House/Banquet-Halls'),
    ]
    SUB_SUB_PROJECT_TYPE_CHOICES = [
        ('Mall', 'Mall'),
        ('Commercial Project', 'Commercial Project'),
        ('Residential Project', 'Residential Project'),
        ('Retail Complex/Building', 'Retail Complex/Building'),
        ('Market/High Street', 'Market/High Street'),
        ('Others', 'Others'),
    ]
    
    
    FURNISHED_TYPE_CHOICES = [
        ('Furnished', 'Furnished'),
        ('Unfurnished', 'Unfurnished'),
        ('Semi-Furnished', 'Semi-Furnished'),
    ]
    
    PURCHASE_TYPE_CHOICES = [
        ('Resale', 'Resale'),
        ('New bookings', 'New bookings'),
    ]
    
    TYPE_OF_CONSTRUCTION_CHOICES = [
        ('Shed', 'Shed'),
        ('Rooms', 'Rooms'),
        ('Washroom', 'Washroom'),
        ('Others', 'Others'),
    ]
    
    QUALITY_RATING_CHOICES = [
        ('No Rating', 'No Rating'),
        ('1 Star', '1 Star'),
        ('2 Star', '2 Star'),
        ('3 Star', '3 Star'),
        ('4 Star', '4 Star'),
        ('5 Star', '5 Star'),
        ('6 Star', '6 Star'),
        ('7 Star', '7 Star'),
    ]
    
    NO_OF_PEOPLES_CHOICES = [
        ('1', '1'),
        ('2', '2'),
        ('3', '3'),
        ('4', '4'),
        ('4+', '4+'),
    ]
    
    CENTRAL_AC_CHOICES = [
        ('Duct Only', 'Duct Only'),
        ('Available', 'Available'),
        ('Not Available', 'Not Available'),
    ]
    
    BUILDING_TYPE_CHOICES = [
        ('Residential', 'Residential'),
        ('Commercial', 'Commercial'),
    ]
    
    
    PANTRY_CHOICES = [
        ('Wet', 'Wet'),
        ('Dry', 'Dry'),
        ('None', 'None'),
    ]
    
    BUILDER_FLOOR_TYPE_CHOICES = [
        ('Single Floor', 'Single Floor'),
        ('Duplex', 'Duplex'),
        ('Triplex', 'Triplex'),
    ]



    ADMIN_APPROVAL_CHOICES = [
        ('Pending', 'Pending'),
        ('Approved', 'Approved'),
        ('Disapproved', 'Disapproved'),
    ]

    YES_NO_CHOICES = [
        ('Yes', 'Yes'),
        ('No', 'No'),
    ]



    CONSTRUCTION_STATUS_CHOICES=[
        ('Completed','Completed'),
        ('Ongoing','Ongoing'),
        ('Ready to move','Ready to move'),
        ('New Launch','New Launch'),
        ('Under Construction','Under Construction'),
    ]

    AVAILABLE_STATUS_CHOICES = [
        ('Available', 'Available'),
        ('Sold', 'Sold'),
    ]
    BHK_TYPE_CHOICES = [
        ('Studio/Single Room', 'Studio/Single Room'),
        ('1 RK', '1 RK'),
        ('1 BHK', '1 BHK'),
        ('1.5 BHK', '1.5 BHK'),
        ('2 BHK', '2 BHK'),
        ('2.5 BHK', '2.5 BHK'),
        ('3 BHK', '3 BHK'),
        ('3.5 BHK', '3.5 BHK'),
        ('4 BHK', '4 BHK'),
        ('5 BHK', '5 BHK'),
        ('6 BHK', '6 BHK'),
        ('6+ BHK', '6+ BHK'), 
    ]
    AREA_TYPES = [
        ("Carpet Area", "Carpet Area"),
        ("Plot Area", "Plot Area"),
        ("Saleable Area", "Saleable Area"),
        ("Built-up Area", "Built-up Area"),
    ]
    POSSESSION_STATUS_TYPE_CHOICES = [
        ('Ready To Move', 'Ready To Move'),
        ('Under Construction', 'Under Construction'),
    ]
    
    OPERATING_SINCE_CHOICES = [
        ('0-1', '0-1 '),
        ('2-4', '2-4 '),
        ('5-8', '5-8 '),
        ('9-12', '9-12 '),
        ('13+', '13+ '),
    ]
    PROPERTY_AGE_CHOICES = [
    ('new_construction', 'New Construction'),
    ('1-5', '1 to 5 Years'),
    ('5-10', '5 to 10 Years'),
    ('10-15', '10 to 15 Years'),
    ('15-20', '15 to 20 Years'),
    ('20+', 'Above 20 Years'),
]

    PARKING_CHOICES=[
        ('1','1'),
        ('2','2'),
        ('3','3'),
        ('4','4'),
        ('5','5'),
        ('6','6'),
        ('6+','6+'),
        ('NA','NA'),
    ]
    POWER_CHOICES=[
        ('No Back-up','No Back-up'),
        ('Available','Available'),

    ]
    FACING_CHOICES=[
        ('East', 'East'),
        ('West', 'West'),
        ('North', 'North'),
        ('South', 'South'),
        ('North East', 'North East'),
        ('North West', 'North West'),
        ('South East', 'South East'),
        ('South West', 'South West'),
    ]
    VIEW_CHOICES=[
        ('Beach View', 'Beach View'),
        ('Garden View', 'Garden View'),
        ('Golf View', 'Golf View'),
        ('Lake View', 'Lake View'),
        ('Park View', 'Park View'),
        ('Road View', 'Road View'),
        ('Community View', 'Community View'),
        ('Pool View', 'Pool View'),
        ('Creek View', 'Creek View'),
        ('Sea View', 'Sea View'),
    ]
    FLOORING_CHOICES=[
        ('Marble', 'Marble'),
        ('Concrete', 'Concrete'),
        ('Cemented', 'Cemented'),
        ('Carpeted', 'Carpeted'),
        ('Wooden', 'Wooden'),
        ('Others', 'Others'),
    ]
    OFFICE_SPACE_TYPE_CHOICES=[
        ('Semi-Fitted', 'Semi-Fitted'),
        ('Fitted Space', 'Fitted Space'),
        ('Shell and Core', 'Shell and Core'),
    ]
    SEATS_TYPE_CHOICES=[
        ('Open Seat', 'Open Seat'),
        ('Private Cabin', 'Private Cabin'),
        ('Conference Cabin', 'Conference Cabin'),
    ]
    RENT_DURATION_CHOICES = [
        ('Per Month', 'Per Month'),
        ('Per Year', 'Per Year'),
    ]
    MAINTENANCE_FREQUENCY_CHOICES = [
        ('Per Sqft', 'Per Sqft'),
        ('Monthly', 'Monthly'),
        ('Quarterly', 'Quarterly'),
        ('Yearly', 'Yearly'),
        ('One-Time', 'One-Time'),
    ]
    SECURITY_DEPOSIT_CHOICES = [
        ('Zero Deposit', 'Zero Deposit'),
        ('One Month', 'One Month'),
        ('Two Months', 'Two Months'),
        ('Other', 'Other'),
    ]
    AVAILABLE_FROM_CHOICES = [
        ('Immediate', 'Immediate'),
        ('Later', 'Later'),
    ]
    
    SUITED_FOR_CHOICES = [
        ('Students', 'Students'),
        ('Working Professionals', 'Working Professionals'),
        ('Any', 'Any'),
    ]
    
    NOTICE_PERIOD_CHOICES = [
        ('15', '15 '),
        ('30', '30 '),
        ('45', '45 '),
        ('Others', 'Others'),
    ]
    CATEGORY_CHOICES = [
        ('Commercial Buy', 'Commercial Buy'),
        ('Commercial Lease', 'Commercial Lease'),
        ('Rent', 'Rent'),
        ('PG/Co-living', 'PG/Co-living'),
        ('Buy', 'Buy'),
    ] 
    

    _id = models.ObjectIdField(primary_key=True)  
    user_id = models.CharField(max_length=50)
    admin_approval = models.CharField(max_length=50, choices=ADMIN_APPROVAL_CHOICES, default='Approved') 
    project_name = models.CharField(max_length=100)
    mark_as_featured = models.CharField(max_length=5, choices=YES_NO_CHOICES,default="No")
    building_type = models.CharField(max_length=50, choices=BUILDING_TYPE_CHOICES)
    #project_type = models.CharField(max_length=50, choices=PROJECT_TYPE_CHOICES) 
    user_type = models.CharField(max_length=50, choices=PROJECT_OWNER_CHOICES, blank=True, null=True, default='') 
    address = models.TextField()
    maintenance_cost = models.CharField(max_length=10,null=True, blank=True)
    maintenance_frequency = models.CharField(max_length=20, choices=MAINTENANCE_FREQUENCY_CHOICES, null=True, blank=True)
    maintenance_included = models.BooleanField(default=False)
    security_deposit_type = models.CharField(max_length=20, choices=SECURITY_DEPOSIT_CHOICES, default='') 
    custom_deposit_amount = models.FloatField(null=True,blank=True)
    address_area = models.TextField(null=True,blank=True)
    city_name = models.CharField(max_length=50)
    country=models.CharField(max_length=500)
    state=models.CharField(max_length=500,)
    total_beds = models.CharField(max_length=3,default='')
    notice_period_other_days = models.PositiveIntegerField(null=True, blank=True) 
    electricity_charges_included = models.CharField(max_length=10, choices=YES_NO_CHOICES, default='')
    food_available = models.CharField(max_length=255, blank=True)
    area = models.FloatField(null=True,blank=True,validators=[MinValueValidator(0.1), MaxValueValidator(9999999999.999)])
    area_in = models.CharField(max_length=10, choices=  AREA_UNITS ,default="Sq Ft")
    ownership = models.CharField(max_length=50, choices=OWNERSHIP_CHOICES, null=True, blank=True)
    area_in = models.CharField(max_length=10, choices=  AREA_UNITS ,default="Sq Ft")
    furnished_type = models.CharField(max_length=100, choices=FURNISHED_TYPE_CHOICES, blank=True, null=True, default='') 
    office_type = models.CharField(max_length=100, choices=SUB_PROPERTY_TYPE_CHOICES, null=True, blank=True) 
    sub_sub_project_type = models.CharField(max_length=100, choices=SUB_SUB_PROJECT_TYPE_CHOICES, null=True, blank=True)
    washroom = models.CharField( max_length=255,choices=YES_NO_CHOICES,default='No',blank=True,null=True)
    project_floor = models.CharField(max_length=20, null=True, default='')
    food_charges_included = models.CharField(max_length=10, choices=YES_NO_CHOICES, default='')
    notice_period = models.CharField(max_length=20, choices=NOTICE_PERIOD_CHOICES, default='')
    parking_types = models.TextField(blank=True, null=True)
    gate_closing_hour = models.TimeField(null=True, blank=True)
    property_category_type = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default='',blank=True)
    pg_rules = models.TextField(blank=True ,null=True)
    pg_services = models.TextField(blank=True,null=True)
    min_lockin_period = models.TextField(null=True,  blank=True)
    gate_closing_time = models.CharField(max_length=10, choices=YES_NO_CHOICES, default='')
    investment_options = models.TextField(blank=True, null=True)
    number_of_minimum_bathrooms = models.IntegerField(default=1, null=True, blank=True)
    purchase_type = models.CharField(max_length=50, choices=PURCHASE_TYPE_CHOICES, null=True, blank=True)
    all_inclusive_price = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    price_negotiable = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    tax_and_goverment_charges = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    electricity_and_water_charges = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    bhk_type = models.CharField(max_length=100, choices=BHK_TYPE_CHOICES, default='' )
    bathroom = models.PositiveIntegerField(default=1 , validators=[MinValueValidator(1), MaxValueValidator(9)])
    loan_availability=models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    units = models.CharField(max_length=10, null=True)
    available_for_company_lease = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    rent = models.FloatField(null=True,blank=True)
    suited_for = models.CharField(max_length=25, choices=SUITED_FOR_CHOICES, default='')
    available_from = models.CharField(max_length=10, choices=AVAILABLE_FROM_CHOICES, default='')
    available_on = models.CharField(max_length=225, default='',null=True, blank=True)
    rent_duration = models.CharField(max_length=10, choices=RENT_DURATION_CHOICES, default='')
    property_no=models.CharField(max_length=100,default='')
    ceiling_height=models.CharField(max_length=10,blank=True, null=True )
    land_type = models.CharField(max_length=255, blank=True, null=True, default='')
    plot_no=models.CharField(max_length=100 , blank=True, null=True ,default='')
    parking_availability=models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    seat_type=models.CharField(max_length=100, choices=SEATS_TYPE_CHOICES,blank=True, null=True )
    number_of_seats_available=models.CharField(max_length=100,blank=True, null=True )
    office_space_type = models.CharField(max_length=50, choices=OFFICE_SPACE_TYPE_CHOICES, blank=True, null=True)
    selectedConstructionOnLand  = models.CharField(max_length=255, blank=True, null=True, default='')
    openSidesOfLand = models.CharField(max_length=255, blank=True, null=True, default='')
    additional_rooms = models.TextField(blank=True, null=True)
    personal_washroom = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    lift_availability = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    flooring = models.CharField( max_length=20, choices=FLOORING_CHOICES, default='')
    water_source = models.TextField( blank=True, null=True)
    breadthOfLand = models.CharField(max_length=50, blank=True, null=True)  
    length_of_land = models.CharField(max_length=50, blank=True, null=True)
    developer = models.CharField(max_length=255,default='')
    view = models.CharField(max_length=20, choices=VIEW_CHOICES, default='') 
    total_floor = models.CharField(max_length=20, null=True, default='')
    block = models.CharField(max_length=20, null=True, default='')
    facing = models.CharField(max_length=20, choices=FACING_CHOICES, default='')
    area_type = models.CharField(max_length=50, choices=AREA_TYPES,default='')
    property_dimensions_breadth = models.IntegerField(null=True, blank=True)
    property_dimensions_length = models.IntegerField(null=True, blank=True)
    no_of_open_sides = models.IntegerField(null=True, blank=True)
    type_of_construction = models.CharField(max_length=50, choices=TYPE_OF_CONSTRUCTION_CHOICES, null=True, blank=True)
    quality_rating = models.CharField(max_length=50, choices=QUALITY_RATING_CHOICES, null=True, blank=True)
    central_AC = models.CharField(max_length=50, choices=CENTRAL_AC_CHOICES, null=True, blank=True)
    total_number_parking = models.IntegerField(null=True, blank=True)
    possession_date = models.DateField(null=True, blank=True)
    age_of_property = models.CharField( max_length=30, choices=PROPERTY_AGE_CHOICES, default='')
    property_added_date = models.CharField(max_length=20, editable=False)
    room_type = models.TextField(max_length=255, blank=True)
    operating_since = models.CharField(max_length=50, choices=OPERATING_SINCE_CHOICES, default='',null=True, blank=True)
    transaction_type = models.CharField(max_length=255,default='')
    no_of_peoples = models.CharField(max_length=10, choices=NO_OF_PEOPLES_CHOICES, null=True, blank=True)
    available_beds = models.IntegerField(null=True, blank=True)
    covered_parking = models.CharField(max_length=5, choices=PARKING_CHOICES, default='')
    uncovered_parking = models.CharField(max_length=5, choices=PARKING_CHOICES, default='')
    attached_bathroom = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    attached_balcony = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    available_for = models.TextField(blank=True, null=True)
    isImmediateAvailable = models.CharField(max_length=5, choices=YES_NO_CHOICES,blank=True, null=True )
    carpet_area = models.FloatField(validators=[MinValueValidator(0.1), MaxValueValidator(9999999999.999)],null=True, blank=True ) 
    carpet_area_unit = models.CharField(max_length=20, choices=AREA_UNITS, default="sq.ft", null=True, blank=True)
    pantry_option = models.CharField(max_length=10, choices=PANTRY_CHOICES, default='None', blank=True, null=True)
    no_of_cabines = models.PositiveIntegerField(null=True, blank=True)
    no_of_meeting_Rooms = models.PositiveIntegerField(null=True, blank=True)
    no_of_conference_room = models.PositiveIntegerField(null=True, blank=True)
    builder_floor_type = models.CharField(max_length=50, choices=BUILDER_FLOOR_TYPE_CHOICES, blank=True, null=True,default='')
    washroom_Check = models.CharField( max_length=50, choices=YES_NO_CHOICES, default='No', blank=True,  null=True)
    commercial_washroom = models.TextField(blank=True, null=True)
    possession_status = models.CharField(max_length=50, choices=POSSESSION_STATUS_TYPE_CHOICES, default='')
    possession_by = models.TextField(blank=True, null=True)
    total_number_of_rooms = models.CharField(max_length=20, null=True, default='')
    reception_area = models.CharField( max_length=10, choices=YES_NO_CHOICES, default='No', blank=True, null=True)
    zip_code = models.CharField(max_length=10)
    balcony = models.TextField( blank=True, null=True)
    power_backup = models.CharField(max_length=20, choices=POWER_CHOICES, default='')
    latitude = models.CharField(max_length=100, null=True, default='')
    longitude = models.CharField(max_length=100, null=True, default='')
    connect_to_name = models.CharField(max_length=50)
    connect_to_no = models.CharField(max_length=50)
    connect_to_email = models.CharField(max_length=50, default='')
    total_project_size=models.PositiveIntegerField(blank=True)
    average_project_price =models.CharField(max_length=255,blank=True,null=True, default='')
    congfigurations=models.TextField(blank=True, null=True, default='')
    launch_date=models.DateField(blank=True)
    possession_start=models.DateField(blank=True)
    construction_status=models.CharField(max_length=100,choices=CONSTRUCTION_STATUS_CHOICES,blank=True)
    rera_id=models.TextField(blank=True)
    floor_living_dining=models.CharField(max_length=255,blank=True)
    floor_kitchen_toilet=models.CharField(max_length=255,blank=True)
    floor_bedroom=models.CharField(max_length=255,blank=True)
    floor_balcony=models.CharField(max_length=255,blank=True)
    walls_living_dining=models.CharField(max_length=255,blank=True)
    walls_kitchen_toilet=models.CharField(max_length=255,blank=True)
    walls_servant_room=models.CharField(max_length=255,blank=True)
    ceiling=models.CharField(max_length=255,blank=True)
    ceilings_servant_room=models.CharField(max_length=255,blank=True)
    counters_kitchen_toilet=models.CharField(max_length=255,blank=True)
    fittings_fixtures_kitchen_toilet=models.CharField(max_length=255,blank=True)
    fittings_fixtures_servant_room_toilet=models.CharField(max_length=255,blank=True)
    door_window_internal_door=models.CharField(max_length=255,blank=True)
    door_window_external_glazing=models.CharField(max_length=255,blank=True)
    electrical=models.CharField(max_length=255,blank=True)
    backup=models.CharField(max_length=255,blank=True)
    security_system=models.CharField(max_length=255,blank=True)
    project_description = models.TextField(blank=True)    
    amenities = models.TextField(blank=True)
    cover_image = models.ImageField(upload_to='project_images/',blank=True)
    logo = models.ImageField(upload_to='project_images/',blank=True)
    brochure_doc = models.FileField(upload_to='project_docs/', blank=True)
    property_video = models.FileField(upload_to='propject_videos/', null=True, blank=True)
    video_url_type=models.CharField(max_length=255,blank=True)
    video_url=models.CharField(max_length=255,blank=True)
    virtual_tour_availability=models.CharField(max_length=10, choices=YES_NO_CHOICES, default='No')
    available_status = models.CharField(max_length=200, choices=AVAILABLE_STATUS_CHOICES, default='Available')
    flat_name=models.CharField(max_length=255,blank=True)
    near_landmark=models.CharField(max_length=255,blank=True)
    posted_by_admin=models.CharField(max_length=10, choices=YES_NO_CHOICES, default='No')
    constructionOnLand = models.CharField(max_length=255,choices=YES_NO_CHOICES,default='No',blank=True,null=True)
    ups = models.CharField(max_length=255,choices=YES_NO_CHOICES,default='No',blank=True,null=True)
    oxygenDuct = models.CharField(max_length=255,choices=YES_NO_CHOICES,default='No',  blank=True,null=True)
    pantry  = models.CharField(max_length=255,choices=YES_NO_CHOICES,default='No',blank=True,null=True)
    conferenceRoom  = models.CharField(
    max_length=255,choices=YES_NO_CHOICES,default='No',blank=True,null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    # Admin project management (all optional; absent on older records). `admin_approval` stays the single public gate:
    #   Approved = approved + published (public) | Unpublished = approved, hidden | Pending = awaiting review | Disapproved = rejected
    rejection_reason = models.CharField(max_length=500, null=True, blank=True)
    approved_by = models.CharField(max_length=40, null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    rejected_by = models.CharField(max_length=40, null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    featured_until = models.DateTimeField(null=True, blank=True)
    featured_by = models.CharField(max_length=40, null=True, blank=True)
    status_before_delete = models.CharField(max_length=50, null=True, blank=True)
    deleted_by = models.CharField(max_length=40, null=True, blank=True)
    delete_reason = models.CharField(max_length=500, null=True, blank=True)

    class Meta:
        db_table = "project"

    def __str__(self):
        return f"{self.project_name} - {self.city_name}"
    
    def soft_delete(self):
        kolkata_tz = pytz.timezone('Asia/Kolkata')  
        self.deleted_at = now().astimezone(kolkata_tz)  
        self.save()

    def restore(self):
        """Restore the property by setting deleted_at to None."""
        self.deleted_at = None
        self.save()


        
class ProjectImage(models.Model):
    _id = models.ObjectIdField(primary_key=True, default=ObjectId)
    project = models.ForeignKey(Project, related_name='images', on_delete=models.CASCADE, null=True)
    image = models.ImageField(upload_to='project_images/')
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        db_table = "project_images"


    def __str__(self):
        return f"Image for {self.project.project_name}"



class ProjectProperty(models.Model):
    # AREA_UNITS = [
    #     ("Sq Ft", "Sq Ft"),
    #     ("Sq Yd", "Sq Yd"),
    #     ("Sq Mt", "Sq Mt"),
    #     ("Acre", "Acre"),
    # ]

    # AREA_TYPES = [
    #     ("Carpet Area", "Carpet Area"),
    #     ("Plot Area", "Plot Area"),
    #     ("Saleable Area", "Saleable Area"),
    #     ("Built-up Area", "Built-up Area"),
    # ]

    # BHK_TYPE_CHOICES = [
    #     ('Studio/Single Room', 'Studio/Single Room'),
    #     ('1 RK', '1 RK'),
    #     ('1 BHK', '1 BHK'),
    #     ('1.5 BHK', '1.5 BHK'),
    #     ('2 BHK', '2 BHK'),
    #     ('2.5 BHK', '2.5 BHK'),
    #     ('3 BHK', '3 BHK'),
    #     ('3.5 BHK', '3.5 BHK'),
    #     ('4 BHK', '4 BHK'),
    #     ('5 BHK', '5 BHK'),
    #     ('6 BHK', '6 BHK'),
    #     ('6+ BHK', '6+ BHK'),
    # ]

    # _id = models.ObjectIdField(primary_key=True, default=ObjectId)
    # project = models.ForeignKey("Project", related_name='properties', on_delete=models.CASCADE)  
    # price = models.FloatField(validators=[MinValueValidator(0.0)])
    # bhk = models.CharField(max_length=100, choices=BHK_TYPE_CHOICES,default='')
    # area = models.FloatField(validators=[MinValueValidator(0.1), MaxValueValidator(99999999.999)])
    # area_in = models.CharField(max_length=20, choices=AREA_UNITS)
    # area_type = models.CharField(max_length=50, choices=AREA_TYPES, default='')
    # image = models.ImageField(upload_to='project_properties_images/', null=True, default='')
    # created_at = models.DateTimeField(auto_now_add=True)
    # updated_at = models.DateTimeField(auto_now=True)

    _id = models.ObjectIdField(primary_key=True, default=ObjectId)
    project = models.ForeignKey(
        "Project",
        related_name="properties",
        on_delete=models.CASCADE
    )
    price = models.FloatField(validators=[MinValueValidator(0.0)])
    project_type = models.CharField(max_length=50, choices=Project.PROJECT_TYPE_CHOICES,blank=True,null=True,)
    sub_project_type = models.CharField(max_length=100,blank=True,null=True,)
    retail_location = models.CharField(max_length=100,choices=Project.SUB_SUB_PROJECT_TYPE_CHOICES,blank=True,null=True,)
    bhk = models.CharField(max_length=100, choices=Project.BHK_TYPE_CHOICES, default='')
    bhk_type = models.CharField(max_length=100, choices=Project.BHK_TYPE_CHOICES, default='')
    units = models.CharField(max_length=10, null=True)
    carpet_area = models.FloatField(validators=[MinValueValidator(0.1), MaxValueValidator(9999999999.999)], null=True, blank=True)
    area = models.FloatField(validators=[MinValueValidator(0.1), MaxValueValidator(9999999999.999)])
    area_in = models.CharField(max_length=10, choices=Project.AREA_UNITS, default="Sq Ft")
    area_type = models.CharField(max_length=50, choices=Project.AREA_TYPES, default='')
    bathroom = models.CharField(max_length=20, blank=True, null=True)
    furnished_type = models.CharField(max_length=100, choices=Project.FURNISHED_TYPE_CHOICES, blank=True, null=True, default='')
    length_of_land = models.CharField(max_length=50, blank=True, null=True)
    breadthOfLand = models.CharField(max_length=50, blank=True, null=True)
    project_floor = models.CharField(max_length=20, null=True, default='')
    possession_status = models.CharField(max_length=50, choices=Project.POSSESSION_STATUS_TYPE_CHOICES, default='')
    age_of_property = models.CharField(max_length=50, choices=Project.PROPERTY_AGE_CHOICES, default='', blank=True, null=True)
    balcony = models.TextField(blank=True, null=True)
    facing = models.CharField(max_length=20, choices=Project.FACING_CHOICES, default='')
    conferenceRoom = models.CharField(max_length=255, choices=Project.YES_NO_CHOICES, default='No', blank=True, null=True)
    constructionOnLand = models.CharField(max_length=255, choices=Project.YES_NO_CHOICES, default='No', blank=True, null=True)
    washroom_Check = models.CharField(max_length=50, choices=Project.YES_NO_CHOICES, default='No', blank=True, null=True)
    reception_area = models.CharField(max_length=10, choices=Project.YES_NO_CHOICES, default='No', blank=True, null=True)
    pantry = models.CharField(max_length=255, choices=Project.YES_NO_CHOICES, default='No', blank=True, null=True)
    oxygenDuct = models.CharField(max_length=255, choices=Project.YES_NO_CHOICES, default='No', blank=True, null=True)
    ups = models.CharField(max_length=255, choices=Project.YES_NO_CHOICES, default='No', blank=True, null=True)
    selectedConstructionOnLand = models.CharField(max_length=255, blank=True, null=True, default='')
    office_space_type = models.CharField(max_length=50, choices=Project.OFFICE_SPACE_TYPE_CHOICES, blank=True, null=True)
    personal_washroom = models.CharField(max_length=5, choices=Project.YES_NO_CHOICES, blank=True, null=True)
    investment_options = models.TextField(blank=True, null=True)
    property_dimensions_length = models.IntegerField(null=True, blank=True)
    property_dimensions_breadth = models.IntegerField(null=True, blank=True)
    central_AC = models.CharField(max_length=50, choices=Project.CENTRAL_AC_CHOICES, null=True, blank=True)
    commercial_washroom = models.TextField(blank=True, null=True)
    no_of_cabines = models.PositiveIntegerField(null=True, blank=True)
    pantry_option = models.CharField(max_length=10, choices=Project.PANTRY_CHOICES, default='None', blank=True, null=True)
    no_of_meeting_Rooms = models.PositiveIntegerField(null=True, blank=True)
    no_of_conference_room = models.PositiveIntegerField(null=True, blank=True)
    possession_date = models.DateField(null=True, blank=True)
    possession_by = models.TextField(blank=True, null=True)
    total_number_of_rooms = models.CharField(max_length=20, null=True, default='')
    image = models.ImageField(upload_to='project_properties_images/', null=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "project_properties"

    def __str__(self):
        return f"{self.bhk} - {self.area} {self.area_in} for {self.project.project_name}"


class ProjectEnquiry(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    project_id = models.CharField(max_length=100)
    user_id = models.CharField(max_length=100)
    name = models.CharField(max_length=255)
    customer_id = models.CharField(max_length=255, null=True, blank=True)
    user_type = models.CharField(max_length=255, null=True, blank=True)
    enquiry_average_project_price = models.CharField(max_length=255, null=True, blank=True)
    project_name = models.CharField(max_length=255, default='', blank=True)
    project_city = models.CharField(max_length=255, default='', blank=True)
    enquiry_project_type = models.CharField(max_length=255, default='', blank=True)
    enquiry_building_type = models.CharField(max_length=255, default='', blank=True)
    enquiry_address = models.TextField()
    enquiry_cover_image = models.ImageField(null=True, blank=True)
    contact_number = models.CharField(max_length=15)
    message = models.CharField(max_length=255)
    # Store the time_date as a string formatted as "YYYY-MM-DD HH:MM:SS"
    time_date = models.CharField(max_length=255, default='')
    # Timestamp fields
    created_at = models.DateTimeField(auto_now_add=True)  # Creation timestamp
    updated_at = models.DateTimeField(auto_now=True)  # Update timestamp

    def save(self, *args, **kwargs):
        # Get the Indian time zone
        india_tz = pytz.timezone('Asia/Kolkata')
        # Get the current time in the Indian timezone
        india_time = datetime.now(india_tz)
        # Format the time as "YYYY-MM-DD HH:MM:SS"
        self.time_date = india_time.strftime('%Y-%m-%d %H:%M:%S')
        super().save(*args, **kwargs)

    class Meta:
        db_table = "project_enquiry"

class Advertisement(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=100,null=True, blank=True) 
    adv_large_image = models.ImageField(upload_to='adv_large_image/')
    adv_mobile_image = models.ImageField(upload_to='adv_mobile_image/')
    adv_name = models.CharField(max_length=255)
    adv_time = models.TextField()
    property_id = models.CharField(max_length=255)
    status = models.CharField(max_length=255,default='Pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True) 
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "advertisements"

    def soft_delete(self):
        kolkata_tz = pytz.timezone('Asia/Kolkata')  
        self.deleted_at = now().astimezone(kolkata_tz)  
        self.save()


    def restore(self):
        """Restore the property by setting deleted_at to None."""
        self.deleted_at = None
        self.save()

class NRILeads(models.Model):
    _id = models.ObjectIdField(primary_key=True)
    name = models.CharField(max_length=255)
    phone = models.CharField(max_length=20)
    email = models.EmailField()
    service = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True) 

    class Meta:
        db_table = "nrileads"

    def __str__(self):
        return f"{self.name} - {self.service}"


# Offer appointments (Hot Deals & Exclusive Offers "Book Now") ...............................................
class OfferAppointment(models.Model):
    """A customer's appointment request for ONE offer. Only references (ids) to the existing
    offer / property / user records are stored; display data is joined at read time."""

    STATUS_CHOICES = [
        ('PENDING', 'PENDING'),
        ('ACCEPTED', 'ACCEPTED'),
        ('REJECTED', 'REJECTED'),
        ('RESCHEDULED', 'RESCHEDULED'),
        ('CANCELLED', 'CANCELLED'),
        ('COMPLETED', 'COMPLETED'),
    ]

    _id = models.ObjectIdField(primary_key=True)
    appointment_id = models.CharField(max_length=40)              # public id, e.g. APT-20261120-K3F9QX
    offer_id = models.CharField(max_length=40)                    # offers._id
    property_id = models.CharField(max_length=40)                 # property._id (one of the offer's properties)
    customer_id = models.CharField(max_length=40)                 # users._id of the booker
    owner_id = models.CharField(max_length=40)                    # users._id of the offer's owner / builder (offer.user_id)
    owner_type = models.CharField(max_length=20, blank=True, default='')   # users.user_type at booking time (Owner / Builder / ...)
    offer_name = models.CharField(max_length=255, blank=True, default='')      # snapshot: survives offer edits / removal
    property_name = models.CharField(max_length=255, blank=True, default='')   # snapshot
    appointment_date = models.CharField(max_length=10)            # YYYY-MM-DD (IST)
    appointment_time = models.CharField(max_length=5)             # HH:MM, 24h (IST)
    customer_name = models.CharField(max_length=100)
    customer_phone = models.CharField(max_length=20)
    customer_email = models.CharField(max_length=254, blank=True, default='')
    customer_message = models.TextField(blank=True, default='')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    rejection_reason = models.TextField(blank=True, default='')
    cancellation_reason = models.TextField(blank=True, default='')
    reschedule_proposal = models.TextField(blank=True, default='')   # JSON: {date, time, message, proposed_by, proposed_at}
    appointment_history = models.TextField(blank=True, default='[]')  # JSON list, append-only
    accepted_at = models.DateTimeField(null=True, blank=True)
    rejected_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    version = models.IntegerField(default=0)                      # optimistic-concurrency counter for status changes
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "offer_appointments"


class AppointmentNotification(models.Model):
    """In-app notification for one user about an offer appointment. Nothing is sent by e-mail / SMS / push."""

    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=40)          # recipient
    appointment_id = models.CharField(max_length=40)   # offer_appointments.appointment_id
    event = models.CharField(max_length=40)            # e.g. APPOINTMENT_REQUESTED
    title = models.CharField(max_length=200)
    message = models.CharField(max_length=500)
    is_read = models.IntegerField(default=0)           # 0 / 1 (djongo cannot filter a BooleanField)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "appointment_notifications"



# Nearby Connectivity: shared (all replicas) cache of provider results ......................................
class NearbyCache(models.Model):
    """One cached provider response: places of one category around one ~100 m grid cell, for one radius.
    Raw places only (distances are recomputed per request from the property's own coordinates)."""

    _id = models.ObjectIdField(primary_key=True)
    cache_key = models.CharField(max_length=120)       # "<category>|<lat3>,<lon3>|<radius_km>"
    payload = models.TextField()                       # JSON: {places, radius_km, truncated, source, fetched_at}
    source = models.CharField(max_length=20, blank=True, default='')   # google | osm
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "nearby_cache"



# Dynamic API configuration (Razorpay + Mobile OTP) managed from the Admin panel ...............................
class ApiConfiguration(models.Model):
    """One configuration row. config_key: razorpay:test | razorpay:live | razorpay:state | otp:main.
    public_json holds NON-secret fields; secret_blob is a Fernet token (encrypted) holding the secrets."""

    _id = models.ObjectIdField(primary_key=True)
    config_key = models.CharField(max_length=60)
    kind = models.CharField(max_length=20)
    public_json = models.TextField(blank=True, default='{}')
    secret_blob = models.TextField(blank=True, default='')
    version = models.IntegerField(default=0)             # compare-and-set counter for updates
    validated_at = models.DateTimeField(null=True, blank=True)
    updated_by = models.CharField(max_length=150, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "api_configurations"


class ConfigurationAuditLog(models.Model):
    """Who changed / tested what and when. Stores field NAMES only, never values."""

    _id = models.ObjectIdField(primary_key=True)
    actor_id = models.CharField(max_length=40, blank=True, default='')
    actor_username = models.CharField(max_length=150, blank=True, default='')
    action = models.CharField(max_length=60)
    target = models.CharField(max_length=60)
    changed_fields = models.TextField(blank=True, default='[]')
    ok = models.IntegerField(default=1)                   # 0 / 1
    detail = models.CharField(max_length=300, blank=True, default='')
    ip_address = models.CharField(max_length=60, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "configuration_audit_log"


class MobileOtpState(models.Model):
    """Per-mobile OTP bookkeeping shared by every backend instance: issue time, resend cooldown, attempts, daily count."""

    _id = models.ObjectIdField(primary_key=True)
    otp_key = models.CharField(max_length=60)             # last 10 digits of the mobile number (or "admin-test:<id>")
    issued_at = models.DateTimeField(null=True, blank=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)
    failed_attempts = models.IntegerField(default=0)
    sent_day = models.CharField(max_length=10, blank=True, default='')
    sent_today = models.IntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "mobile_otp_state"


class RazorpayWebhookEvent(models.Model):
    """Verified Razorpay webhook deliveries (idempotency + audit). The raw payload is not stored."""

    _id = models.ObjectIdField(primary_key=True)
    event_id = models.CharField(max_length=100)
    event = models.CharField(max_length=100, blank=True, default='')
    environment = models.CharField(max_length=10, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "razorpay_webhook_events"


# --------------------------------------------------------------------------------------------------
# E-mail + password sign-in support. Kept in NEW collections so the existing `users` documents are never altered.
# --------------------------------------------------------------------------------------------------
class UserCredential(models.Model):
    """One row per user that has a password. The hash is Django's PBKDF2 (make_password); it is never returned by any API."""

    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=40)              # str(User._id)
    password_hash = models.CharField(max_length=256, blank=True, default='')
    email_verified = models.IntegerField(default=0)        # 0 / 1: e-mail ownership proven through an e-mail OTP
    verified_email = models.CharField(max_length=254, blank=True, default='')   # the address that was verified
    whatsapp_consent = models.IntegerField(default=0)      # optional marketing consent, 0 / 1
    whatsapp_consent_at = models.DateTimeField(null=True, blank=True)
    password_changed_at = models.DateTimeField(null=True, blank=True)
    last_login_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "user_credentials"


class AuthChallenge(models.Model):
    """Short-lived e-mail OTP / reset token. Only SHA-256 digests are stored; a challenge can be used once."""

    _id = models.ObjectIdField(primary_key=True)
    purpose = models.CharField(max_length=30)              # verify_email | reset_password | reset_token
    email = models.CharField(max_length=254)
    user_id = models.CharField(max_length=40)
    secret_hash = models.CharField(max_length=64)
    attempts = models.IntegerField(default=0)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "auth_challenges"


class AuthThrottle(models.Model):
    """Counter shared by every backend instance: failed logins, reset requests, OTP attempts (rate limiting)."""

    _id = models.ObjectIdField(primary_key=True)
    key = models.CharField(max_length=120)
    count = models.IntegerField(default=0)
    window_start = models.DateTimeField()
    locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "auth_throttle"


# --------------------------------------------------------------------------------------------------
# Email & Authentication settings (Admin panel). Provider settings / authentication controls themselves live in
# ApiConfiguration rows (email:<environment>, email:state, auth:settings) so they share the encrypted store, version
# counter and cache invalidation of the Razorpay / OTP / AI settings.
# --------------------------------------------------------------------------------------------------
class EmailTemplate(models.Model):
    """An administrator-edited template. Absent row = the built-in default for that key + language."""

    _id = models.ObjectIdField(primary_key=True)
    template_key = models.CharField(max_length=60)
    language = models.CharField(max_length=5)
    template_name = models.CharField(max_length=120, blank=True, default='')
    subject = models.CharField(max_length=300)
    html_body = models.TextField()
    text_body = models.TextField()
    is_enabled = models.IntegerField(default=1)
    version = models.IntegerField(default=1)
    updated_by = models.CharField(max_length=150, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "email_templates"


class EmailDeliveryLog(models.Model):
    """One row per send attempt. Never holds the message body, an OTP, a reset token or the full recipient address."""

    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=40, blank=True, default='')
    recipient_masked = models.CharField(max_length=254, blank=True, default='')
    provider_name = models.CharField(max_length=40, blank=True, default='')
    environment = models.CharField(max_length=20, blank=True, default='')
    template_key = models.CharField(max_length=60, blank=True, default='')
    email_type = models.CharField(max_length=40, blank=True, default='')
    delivery_status = models.CharField(max_length=20, default='pending')   # pending | accepted | failed (delivered/bounced only with provider evidence)
    message_id = models.CharField(max_length=200, blank=True, default='')  # OUR Message-ID header, not a provider receipt
    retry_count = models.IntegerField(default=0)
    error_code = models.CharField(max_length=40, blank=True, default='')
    error_message = models.CharField(max_length=300, blank=True, default='')
    requested_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "email_delivery_logs"


class AuthAuditLog(models.Model):
    """Customer authentication security events. No passwords, OTPs or tokens; no IP address is kept."""

    _id = models.ObjectIdField(primary_key=True)
    user_id = models.CharField(max_length=40, blank=True, default='')
    event_type = models.CharField(max_length=40)
    authentication_method = models.CharField(max_length=20, blank=True, default='')
    result = models.CharField(max_length=10, default='ok')
    reason = models.CharField(max_length=120, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "authentication_audit_logs"


class PendingSignup(models.Model):
    """An Email Sign Up waiting for its e-mail OTP. No User exists until the code is verified. Holds only a password HASH."""

    _id = models.ObjectIdField(primary_key=True)
    email = models.CharField(max_length=254)                 # normalised (lower-case)
    full_name = models.CharField(max_length=100)
    company_name = models.CharField(max_length=255, blank=True, default='')
    city = models.CharField(max_length=500, blank=True, default='')
    user_type = models.CharField(max_length=10, default='Owner')
    unverified_mobile = models.CharField(max_length=15, blank=True, default='')
    unverified_country_code = models.CharField(max_length=5, blank=True, default='')
    password_hash = models.CharField(max_length=256)
    language = models.CharField(max_length=5, blank=True, default='en')
    challenge_id = models.CharField(max_length=64, blank=True, default='')    # secure id of this sign-up session (binds OTP -> session)
    registration_method = models.CharField(max_length=10, default='email')
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "pending_signups"

class UserAdminAudit(models.Model):
    """Append-only record of Admin actions on customer accounts. Never holds passwords, hashes, OTPs or tokens."""

    _id = models.ObjectIdField(primary_key=True)
    actor_id = models.CharField(max_length=40, blank=True, default='')
    actor_username = models.CharField(max_length=150, blank=True, default='')
    target_user_id = models.CharField(max_length=40, blank=True, default='')
    action = models.CharField(max_length=40)
    previous_json = models.TextField(blank=True, default='{}')
    updated_json = models.TextField(blank=True, default='{}')
    reason = models.CharField(max_length=500, blank=True, default='')
    ok = models.IntegerField(default=1)
    detail = models.CharField(max_length=300, blank=True, default='')
    ip_address = models.CharField(max_length=60, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "user_admin_audit_log"


class ProjectAdminAudit(models.Model):
    """Append-only record of Admin actions on projects. Never holds passwords, tokens or other credentials."""

    _id = models.ObjectIdField(primary_key=True)
    actor_id = models.CharField(max_length=40, blank=True, default='')
    actor_username = models.CharField(max_length=150, blank=True, default='')
    project_id = models.CharField(max_length=40, blank=True, default='')
    action = models.CharField(max_length=40)
    previous_json = models.TextField(blank=True, default='{}')
    updated_json = models.TextField(blank=True, default='{}')
    reason = models.CharField(max_length=500, blank=True, default='')
    ok = models.IntegerField(default=1)
    detail = models.CharField(max_length=300, blank=True, default='')
    ip_address = models.CharField(max_length=60, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "project_admin_audit_log"
