from rest_framework import serializers
from .models import *
from bson import ObjectId
from Api.models import DynamicPricingKeys
from rest_framework import serializers
from .models import User
import re
from django.core.validators import RegexValidator


class UserSerializer(serializers.ModelSerializer):
    # Contact number shown on profile / admin. mobile_number stays the VERIFIED login identity; an Email Sign Up number lives in
    # unverified_mobile and is only ever exposed here as contact information (with its verification flags), never as a login id.
    contact_mobile = serializers.SerializerMethodField()
    contact_country_code = serializers.SerializerMethodField()
    needs_mobile = serializers.SerializerMethodField()
    # no case-sensitive UniqueValidator here: identity.py is the one rule (User.save enforces it)
    email = serializers.EmailField(required=False, allow_null=True, allow_blank=True)

    class Meta:
        model = User
        fields = ['_id', 'country_code', 'mobile_number', 'full_name', 'company_name', 'email', 'profile_image', 'city','user_type','account_type','experience','proprietorship','created_at','updated_at','deleted_at', 'status',
                  'contact_mobile', 'contact_country_code', 'needs_mobile', 'registration_method', 'email_verified', 'email_verified_at', 'mobile_verified', 'mobile_verified_at']
        read_only_fields = ['_id', 'contact_mobile', 'contact_country_code', 'needs_mobile', 'registration_method', 'email_verified', 'email_verified_at', 'mobile_verified', 'mobile_verified_at']

    @staticmethod
    def _contact(obj):
        m = re.sub(r'\D', '', str(getattr(obj, 'mobile_number', '') or ''))[-10:]
        if len(m) == 10:
            return m, getattr(obj, 'country_code', '') or '+91'
        u = re.sub(r'\D', '', str(getattr(obj, 'unverified_mobile', '') or ''))[-10:]
        if len(u) == 10:
            return u, getattr(obj, 'unverified_country_code', '') or '+91'
        return '', ''

    def get_contact_mobile(self, obj):
        return self._contact(obj)[0]

    def get_contact_country_code(self, obj):
        return self._contact(obj)[1]

    def get_needs_mobile(self, obj):
        return not self._contact(obj)[0]
        # Validate mobile number: Must be exactly 10 digits
    def validate_mobile_number(self, value):
        if not value.isdigit() or len(value) != 10:
            raise serializers.ValidationError("Mobile number must be exactly 10 digits.")
        return value


class VerifyOTPSerializer(serializers.Serializer):
    mobile_number = serializers.CharField(max_length=15)
    country_code = serializers.CharField(max_length=5)
    otp = serializers.CharField(max_length=10)
    status = models.CharField(max_length=100 , default='Unverified')

class UserLoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    token = serializers.CharField() 



 
        
class EditProfileSerializer(serializers.Serializer):
    user_id = serializers.CharField(max_length=100)
    full_name = serializers.CharField(max_length=100)
    email = serializers.EmailField(required=False, allow_null=True)
    profile_image = serializers.ImageField(required=False)
    experience = serializers.FloatField(required=False, allow_null=True)
    proprietorship = serializers.CharField(max_length=255, required=False, allow_null=True)
    company_name = serializers.CharField(
    max_length=255,
    required=False,
    allow_null=True,
    allow_blank=True
)  
    city = serializers.CharField(max_length=500, required=False, allow_null=True)
   
           
        

class PropertyImageSerializer(serializers.ModelSerializer):
    property_id = serializers.CharField(write_only=True) 
    
    class Meta:
        model = PropertyImage
        fields = ['_id', 'property_id', 'image','created_at']
    
    def validate(self, data):
     
        property_id = data.get('property_id')
        if not property_id:
            raise serializers.ValidationError("Property ID is required.")
        
       
        try:
            property_instance = Property.objects.get(_id=ObjectId(property_id))
        except Property.DoesNotExist:
            raise serializers.ValidationError("Invalid Property ID.")

      
        if 'image' not in data or not data['image']:
            raise serializers.ValidationError("Image is required.")
        
        data['property'] = property_instance
        return data

    def create(self, validated_data):
     
        property_instance = validated_data.get('property')
        image = validated_data.get('image')
        property_image = PropertyImage.objects.create(property=property_instance, image=image)
        return property_image
    
     
class PropertySerializer(serializers.ModelSerializer):
    property_images = PropertyImageSerializer(many=True, required=False)
    possession_date = serializers.DateField(format="%d/%m/%Y", input_formats=["%d/%m/%Y", "%Y-%m-%d"],required=False, allow_null=True)
    days_since_created = serializers.SerializerMethodField()
    is_favorite = serializers.SerializerMethodField()
    favorite_id = serializers.SerializerMethodField()
    

    class Meta:
        model = Property
        fields = '__all__'  

    def get_days_since_created(self, obj):
        if obj.created_at:
            return (now().date() - obj.created_at.date()).days
        return None 
    
     # --- Favorite logic ---
    def _get_favorite_object(self, obj):
        user_id = self.context.get('user_id')
        if not user_id:
            return None
        return Favorite.objects.filter(user_id=user_id, property_id=str(obj._id)).first()

    def get_is_favorite(self, obj):
        user_id = self.context.get('user_id')
        if not user_id:
            return False
        return Favorite.objects.filter(user_id=user_id, property_id=str(obj._id)).exists()

    def get_favorite_id(self, obj):
        favorite = self._get_favorite_object(obj)
        return str(favorite._id) if favorite else ''


class AmenitySerializer(serializers.ModelSerializer):
    class Meta:
        model = Amenity
        fields = '__all__'  

 
class FavoriteProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = FavoriteProjects
        fields = ['_id', 'project_id', 'user_id']
        
class AddToFavoriteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Favorite
        fields = ['property_id', 'user_id']

    def validate_property_id(self, value):
        # ObjectId वैध आहे का ते तपासा
        if not ObjectId.is_valid(value):
            raise serializers.ValidationError("A valid ObjectId is required.")
        return value

    
    
class RemoveFromFavoriteSerializer(serializers.Serializer):
    favorite_id = serializers.CharField()

    def validate(self, data):
        if 'favorite_id' not in data or not data['favorite_id']:
            raise serializers.ValidationError("Favorite ID is required.")
        return data
    

def _cached_owner(context, raw_user_id, only_active=False):
    """Per-request memo for the owner User lookup. Serializers ran one identical User query per row (69 per home-page call).
    Returns the User or None (the same cases that used to raise User.DoesNotExist). No cross-request caching: the memo
    lives on the DRF request object, so it is discarded when the request ends."""
    req = (context or {}).get('request')
    memo = None
    if req is not None:
        memo = getattr(req, '_ag_owner_memo', None)
        if memo is None:
            memo = {}
            try:
                req._ag_owner_memo = memo
            except Exception:
                memo = None
    key = (str(raw_user_id), only_active)
    if memo is not None and key in memo:
        return memo[key]
    try:
        kwargs = {'_id': ObjectId(raw_user_id)}
        if only_active:
            kwargs['deleted_at__isnull'] = True
        owner = User.objects.get(**kwargs)
    except User.DoesNotExist:
        owner = None
    if memo is not None:
        memo[key] = owner
    return owner


class PropertyListSerializer(serializers.ModelSerializer):
    property_images = serializers.SerializerMethodField()
    is_favorite = serializers.SerializerMethodField()
    favorite_id = serializers.SerializerMethodField()
    days_since_created = serializers.SerializerMethodField()
    property_owner_image = serializers.SerializerMethodField()
    property_owner_name = serializers.SerializerMethodField()
    connect_to_name = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = "__all__"

    
    def _get_favorite_object(self, obj):
        user_id = self.context.get('user_id')
        if not user_id:
            return None
        return Favorite.objects.filter(user_id=user_id, property_id=str(obj._id)).first()

    def get_is_favorite(self, obj):
        user_id = self.context.get('user_id')
        if not user_id:
            return False
        return Favorite.objects.filter(user_id=user_id, property_id=str(obj._id)).exists()

    def get_favorite_id(self, obj):
        favorite = self._get_favorite_object(obj)
        return str(favorite._id) if favorite else ''

    def get_days_since_created(self, obj):
        if obj.created_at:
            return (now().date() - obj.created_at.date()).days
        return None 

    def get_property_images(self, obj):
        images = PropertyImage.objects.filter(property_id=obj._id)
        return PropertyImageSerializer(images, many=True, context=self.context).data

    def get_property_owner_image(self, obj):
        owner = _cached_owner(self.context, obj.user_id)
        if owner is not None and owner.profile_image:
            return str(owner.profile_image)
        return ""
    def get_property_owner_name(self, obj):
        owner = _cached_owner(self.context, obj.user_id)
        return owner.full_name if owner is not None else obj.connect_to_name

    def get_connect_to_name(self, obj):
        owner = _cached_owner(self.context, obj.user_id, only_active=True)
        return owner.full_name if owner is not None else obj.connect_to_name
    
class PropertyDetailsSerializer(serializers.ModelSerializer):
    property_images = PropertyImageSerializer(many=True, read_only=True)
    property_owner_name = serializers.CharField(source='user.full_name', read_only=True)
    property_owner_mobile_number = serializers.CharField(source='user.contact.mobile_number', read_only=True)
    property_owner_image = serializers.SerializerMethodField()
    is_favorite = serializers.SerializerMethodField()
    favorite_id = serializers.SerializerMethodField()
   

    class Meta:
        model = Property
        fields = '__all__' 

    def _get_favorite(self, obj):
        user_id = self.context.get('user_id')
        return Favorite.objects.filter(user_id=user_id, property_id=str(obj._id)).first()

    def get_is_favorite(self, obj):
        return bool(self._get_favorite(obj))
    
    def get_favorite_id(self, obj):
        favorite = self._get_favorite(obj)
        return str(favorite._id) if favorite else ''

    def get_property_owner_image(self, obj):
        try:
            owner = User.objects.get(_id=ObjectId(obj.user_id))
            if owner.profile_image:
                return str(owner.profile_image)
        except User.DoesNotExist:
            pass
        return ""
        
      
class FavoriteSerializer(serializers.ModelSerializer):
    property = PropertySerializer()
    #is_favorite = serializers.BooleanField()

    class Meta:
        model = Favorite
        #fields = ['property']
        fields = ['property', 'is_favorite']


        
class ObjectIdField(serializers.Field):
    def to_internal_value(self, data):
        if not ObjectId.is_valid(data):
            raise serializers.ValidationError("Invalid ObjectId format.")
        return ObjectId(data)

    def to_representation(self, value):
        return str(value) if value else None
        
        
        

class RecentSearchPropertySerializer(serializers.ModelSerializer):
    class Meta:
        model = RecentSearch
        fields = [
            'user_id',
            'property_id',
        ]
        
        
class SaveSearchSerializer(serializers.ModelSerializer):
    city_name = serializers.SerializerMethodField()
    address = serializers.SerializerMethodField()

    class Meta:
        model = SaveSearch
        user_id = serializers.PrimaryKeyRelatedField(
            queryset=User.objects.all()
        )

        fields = [
            '_id', 'user_id',
            'property_id', 'property_name',
            'building_type', 'property_category_type',
            'search_by', 'saved_on',

            'city_name', 'address',
            'search_keyword',

            'property_type', 'office_type', 'sub_sub_property_type',
            'bhk_type', 'furnished_type',

            'min_price', 'max_price',
            'min_area', 'max_area', 'area_in',

            'user_type',
            'construction_status',

            'amenities',
            'no_of_bathrooms',
            'facing',

            'with_photo', 'with_videos',

            'available_for', 'sharing_type', 'available_from', 'available_beds',

            'investment_options', 'purchase_type',
        ]

    def get_city_name(self, obj):
        try:
            from .models import Property  # avoid circular import

            # Preserve original functionality:
            # Use property city if property exists,
            # otherwise fallback to saved search city_name
            if obj.property_id:
                property_obj = Property.objects.filter(
                    _id=ObjectId(obj.property_id)
                ).first()

                if property_obj:
                    return property_obj.city_name

            return getattr(obj, "city_name", None)

        except Exception:
            return getattr(obj, "city_name", None)

    def get_address(self, obj):
        try:
            from .models import Property

            if obj.property_id:
                property_obj = Property.objects.filter(
                    _id=ObjectId(obj.property_id)
                ).first()

                return property_obj.address if property_obj else None

        except Exception:
            return None




class propertyofferSerializer(serializers.ModelSerializer):
    offer_price = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = ['property_name', 'property_address', 'property_city', 'property_price', 'bhk_type', 'offer_price']

    def get_offer_price(self, obj):
        return getattr(obj, 'offer_price', None)

class OfferSerializer(serializers.ModelSerializer):
    offer_price = serializers.SerializerMethodField()

    class Meta:
        model = Property
        fields = ['_id', 'property_price', 'offer_price']  # Include other fields as needed

    def get_offer_price(self, obj):
        return getattr(obj, 'offer_price', None)

class FAQSerializer(serializers.ModelSerializer):
    class Meta:
        model = FAQ
        fields = ['_id', 'content', 'created_at', 'updated_at']

class PrivacyPolicySerializer(serializers.ModelSerializer):
    class Meta:
        model = PrivacyPolicy
        fields = ['_id', 'content', 'created_at', 'updated_at']
        
class TermConditionSerializer(serializers.ModelSerializer):
    class Meta:
        model = TermCondition
        fields = ['_id', 'content', 'created_at', 'updated_at']
        
class AboutUsSerializer(serializers.ModelSerializer):
    class Meta:
        model = AboutUs
        fields = ['_id', 'content', 'created_at', 'updated_at']

class PropertyFilterSerializer(serializers.ModelSerializer):
    property_images = PropertyImageSerializer(many=True, required=False)
  
    class Meta:
        model = Property
        fields = [
             '_id', 'user_id', 'property_category_type', 'property_owner_type', 'address', 'city_name', 'property_type', 'property_name', 'property_price', 'safety_deposit', 'property_description',
             'latitude', 'longitude', 'available_on_date', 'expiry_date', 'property_added_date', 'units', 'bhk_type', 'area_sq', 'furnished_type', 'bathroom_type', 'total_floor',
             'property_floor', 'security', 'category_price_type', 'active_status', 'rating', 'amenities', 'mark_as_featured', 'cover_image', 'admin_approval', 'connect_to_name',
             'connect_to_no', 'connect_to_email', 'added_by_type', 'property_images'         
        ]

class DevelopersSerializer(serializers.ModelSerializer):
    class Meta:
        model = TopDevelopers
        fields = [
            '_id', 
            'brand_img',
            'user_id',
            'developer_name',
            'designation',
            'address',
            'approval_status',
	        'priority_count'
        ]

class OfferPropertySerializer(serializers.ModelSerializer):
    class Meta:
        model = Offer
        fields =  ['_id', 'user_id', 'property_id', 'offer_name', 'offer_description', 'offer_img', 'status','reason','created_at', 'updated_at', 'deleted_at' ]

class UpcomingProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = UpcomingProject
        fields = ['_id', 'user_id', 'project_image', 'project_name', 'description']


# Property Enquiry..........................................................................................
class PropertyEnquirySerializer(serializers.ModelSerializer):
    enquiry_cover_image = serializers.CharField(required=False, allow_blank=True)  
    enquiry_bhk_type = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    property_owner_image = serializers.SerializerMethodField()
    property_details = serializers.SerializerMethodField()
    user_type = serializers.SerializerMethodField()

    class Meta:
        model = PropertyEnquiry
        fields = ['_id', 'property_id', 'user_id', 'name', 'contact_number', 'message', 'time_date', 'created_at', 'updated_at', 'customer_id', 'user_type', 'enquiry_property_category_type', 'enquiry_address', 'enquiry_cover_image', 'enquiry_property_price','enquiry_property_name', 'enquiry_property_city','enquiry_bhk_type','enquiry_building_type','enquiry_property_type','rent', 'rent_duration','property_owner_image','property_details']

    def get_property_owner_image(self, obj):
        try:
            owner = User.objects.get(_id=ObjectId(obj.customer_id))
            if owner.profile_image:
                return str(owner.profile_image)
        except User.DoesNotExist:
            pass
        return ""
    
    def get_property_details(self, obj):
        try:
            return PropertySerializer(Property.objects.get(_id=ObjectId(obj.property_id))).data
        except:
            return None
        
    def get_user_type(self, obj):
        try:
            owner = User.objects.get(_id=ObjectId(obj.customer_id))
            if owner.user_type:
                return str(owner.user_type)
        except User.DoesNotExist:
            pass
        return ""
    
# Project Enquiry Sirializer ..........................................................................................
class ProjectEnquirySerializer(serializers.ModelSerializer):
    enquiry_cover_image = serializers.CharField(required=False, allow_blank=True)  # Accepts path as string
    property_owner_image = serializers.SerializerMethodField()
    project_details = serializers.SerializerMethodField()
    user_type = serializers.SerializerMethodField()
    project_properties = serializers.SerializerMethodField() 

    class Meta:
        model = ProjectEnquiry
        fields = ['_id', 'project_id', 'user_id', 'name', 'contact_number', 'message', 'time_date', 'created_at', 'updated_at', 'customer_id', 'user_type', 'project_name','project_city', 'enquiry_project_type','enquiry_building_type','enquiry_address', 'enquiry_cover_image', 'enquiry_average_project_price','property_owner_image', 'project_details','project_properties']

    def get_property_owner_image(self, obj):
        try:
            owner = User.objects.get(_id=ObjectId(obj.customer_id))
            if owner.profile_image:
                return str(owner.profile_image)
        except User.DoesNotExist:
            pass
        return ""
    def get_project_details(self, obj):
        try:
            project = Project.objects.get(_id=ObjectId(obj.project_id))
            return ProjectSerializer(project).data
        except Project.DoesNotExist:
            return None
        
    def get_project_properties(self, obj):
        try:
            project_id = ObjectId(obj.project_id) if not isinstance(obj.project_id, ObjectId) else obj.project_id
            properties = ProjectProperty.objects.filter(project_id=project_id)
            return ProjectPropertySerializer(properties, many=True).data
        except Exception:
            return []
        
    def get_user_type(self, obj):
        try:
            owner = User.objects.get(_id=ObjectId(obj.customer_id))
            if owner.user_type:
                return str(owner.user_type)
        except User.DoesNotExist:
            pass
        return ""

# Developer Enquiry....................................
class DeveloperEnquirySerializer(serializers.ModelSerializer):
    class Meta:
        model = DeveloperEnquiry
        fields = ['_id', 'developer_id', 'user_id', 'name','contact_number', 'message', 'time_date']
        

class FeedbackSerializer(serializers.ModelSerializer):
    class Meta:
        model = Feedback
        fields = ['_id', 'rating', 'name', 'email', 'contact_number', 'property_name', 'feedback_msg']


class PlanPurchaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = PlanPurchase
        fields = ['_id', 'plan_auto_id','plan_name', 'user_id', 'user_name', 'payment_mode', 'transaction_id', 'transaction_status', 'plan_status', 'plan_purchase_date', 'plan_start_date','plan_expiry_date', 'category_type', 'no_of_units']

class PlansSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = [
            '_id', 'plan_name', 'category_type', 'features', 'plan_price',
            'final_price', 'plan_image', 'validity', 'validity_unit',
            'offer_percentage', 'description', 'no_of_units', 'status'
        ]
        read_only_fields = ['final_price']

    def create(self, validated_data):
        # Convert CharFields to float for calculation
        try:
            plan_price = float(validated_data.get('plan_price', 0))
            offer_percentage = float(validated_data.get('offer_percentage', 0))
        except ValueError:
            plan_price = 0
            offer_percentage = 0

        discount_amount = plan_price * (offer_percentage / 100)
        final_price = plan_price - discount_amount

        # Store as string (since model field is CharField)
        validated_data['final_price'] = str(round(final_price, 2))

        return super().create(validated_data)



class ViewPropertySerializer(serializers.ModelSerializer):
    timestamp = serializers.DateTimeField(read_only=True)
    class Meta:
        model = ViewProperty
        fields = ['_id', 'property_id', 'user_id', 'customer_id', 'timestamp'] 

class ViewProjectSerializer(serializers.ModelSerializer):
    timestamp = serializers.DateTimeField(read_only=True)
    class Meta:
        model = ViewProject
        fields = ['_id', 'project_id', 'user_id', 'customer_id', 'timestamp']


class ContactSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contact
        fields = ['_id', 'property_id', 'user_id']

class NotificationsSerializer(serializers.ModelSerializer):
    timestamp = serializers.DateTimeField(read_only=True)
    
    class Meta:
        model = Notifications
        fields = ['_id', 'notification_title', 'message', 'send_to', 'timestamp']

class ActivitySerializer(serializers.ModelSerializer):
    class Meta:
        model = Activity
        fields = ['_id', 'activity_id', 'type', 'sentance', 'username', 'user_profile', 'user_id']

class SettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Settings
        fields = ['_id', 'free_view_count', 'free_post_count', 'free_project_view_count','free_project_post_count','contact', 'address', 'emaild_id', 'facebook', 'instagram','twitter', 'youtube', 'linkedin', 'about_houzza', 'latitude', 'longitude','appstore','playstore']


class CountsSerializer(serializers.ModelSerializer):
    class Meta:
        model = Counts
        fields = ['_id', 'user_id', 'free_view_count', 'free_post_count', 'paid_view_count', 'paid_post_count', 'feature_count', 'offer_count', 'upcoming_project_count','mark_as_developer_count','free_project_view_count','free_project_post_count']

        
# Description serializer
class DescriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Descriptions
        fields = ['_id', 'category_type', 'description',]


# Virtual Tour serializer
class VirtualTourSerializer(serializers.ModelSerializer):
    timestamp = serializers.SerializerMethodField()

    def get_timestamp(self, obj):
        india_tz = timezone('Asia/Kolkata')
        return obj.timestamp.astimezone(india_tz).strftime("%Y-%m-%d %H:%M:%S")

    class Meta:
        model = VirtualTour
        fields = ['_id', 'user_id', 'agora_token', 'channel_name', 'property_owner_id', 'property_id', 'schedule_date', 'timeslot', 'time_unit', 'status','tour_type', 'timestamp','created_at', 'updated_at']




# user searches for recommendation
class UserSearchSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserSearch
        fields = ['user_id', 'search_keywords']




class ProjectSerializer(serializers.ModelSerializer):
    project_properties = serializers.SerializerMethodField()
    class Meta:
        model = Project
        fields = '__all__' 




    def get_project_properties(self, obj):
        try:
            project_id = ObjectId(obj._id) if not isinstance(obj._id, ObjectId) else obj._id
            properties = ProjectProperty.objects.filter(project_id=project_id)
            return ProjectPropertySerializer(properties, many=True, context=self.context).data
        except Exception:
            return []

    def to_representation(self, instance):
        """Customize the representation to format dates and include additional details"""
        representation = super().to_representation(instance)

        # Convert Date Fields to Readable Format
        representation['launch_date'] = instance.launch_date.strftime('%d/%m/%Y') if instance.launch_date else None
        representation['possession_start'] = instance.possession_start.strftime('%d/%m/%Y') if instance.possession_start else None
        representation['created_at'] = instance.created_at.strftime('%d/%m/%Y %H:%M:%S') if instance.created_at else None
        representation['updated_at'] = instance.updated_at.strftime('%d/%m/%Y %H:%M:%S') if instance.updated_at else None

        # Convert `deleted_at` to readable format if it exists, else set to None
        representation['deleted_at'] = instance.deleted_at.strftime('%d/%m/%Y %H:%M:%S') if instance.deleted_at else None 

        # 🛠 Preserve externally added fields like leads_count
        extra_fields = getattr(self, '_extra_fields', {})
        representation.update(extra_fields)

        return representation 
    
    def set_extra_fields(self, extra_fields):
        if not hasattr(self, '_extra_fields'):
            self._extra_fields = {}
        self._extra_fields.update(extra_fields)
    


class ProjectPropertySerializer(serializers.ModelSerializer):
    project_id = serializers.CharField(write_only=True)

    # Serialize ObjectIds as strings
    _id = serializers.SerializerMethodField()
    project = serializers.SerializerMethodField()

    class Meta:
        model = ProjectProperty
        fields = "__all__"
        read_only_fields = ["project"]

    def get__id(self, obj):
        return str(obj._id)

    def get_project(self, obj):
        return str(obj.project._id) if obj.project else None

    def create(self, validated_data):
        project_id = validated_data.pop("project_id", None)

        if not project_id:
            raise serializers.ValidationError(
                {"project_id": "Project ID is required."}
            )

        try:
            project_instance = Project.objects.get(_id=ObjectId(project_id))
        except Project.DoesNotExist:
            raise serializers.ValidationError(
                {"project_id": "Invalid Project ID."}
            )

        validated_data["project"] = project_instance

        return ProjectProperty.objects.create(**validated_data)

class ProjectImageSerializer(serializers.ModelSerializer):
    project_id = serializers.CharField(write_only=True) 
    
    class Meta:
        model = ProjectImage
        fields = ['_id', 'project_id', 'image','created_at']
    
    def validate(self, data):
     
        project_id = data.get('project_id')
        if not project_id:
            raise serializers.ValidationError("Project ID is required.")
        
       
        try:
            project_instance = Project.objects.get(_id=ObjectId(project_id))
        except Property.DoesNotExist:
            raise serializers.ValidationError("Invalid Project ID.")

      
        if 'image' not in data or not data['image']:
            raise serializers.ValidationError("Image is required.")
        
        data['project'] = project_instance
        return data

    def create(self, validated_data):
     
        project_instance = validated_data.get('project')
        image = validated_data.get('image')
        project_image = ProjectImage.objects.create(project=project_instance, image=image)
        return project_image

class ProjectListSerializer(serializers.ModelSerializer):
    project_images = ProjectImageSerializer(many=True, read_only=True)
    project_properties = serializers.SerializerMethodField()
    property_owner_image = serializers.SerializerMethodField()
    is_favorite = serializers.SerializerMethodField()
    favorite_id = serializers.SerializerMethodField()

    class Meta:
        model = Project
        fields = "__all__"

    def _get_favorite_object(self, obj):
        user_id = self.context.get('user_id')
        if not user_id:
            return None
        return FavoriteProjects.objects.filter(user_id=user_id, project_id=str(obj._id)).first()
    
    def get_project_properties(self, obj):
        try:
            project_id = ObjectId(obj._id) if not isinstance(obj._id, ObjectId) else obj._id
            properties = ProjectProperty.objects.filter(project_id=project_id)
            return ProjectPropertySerializer(properties, many=True, context=self.context).data
        except Exception:
            return []


    def get_is_favorite(self, obj):
        user_id = self.context.get('user_id')
        if not user_id:
            return False
        return FavoriteProjects.objects.filter(user_id=user_id, project_id=str(obj._id)).exists()

    def get_favorite_id(self, obj):
        favorite = self._get_favorite_object(obj)
        return str(favorite._id) if favorite else ''

    def get_property_owner_image(self, obj):
        owner = _cached_owner(self.context, obj.user_id)
        if owner is not None and owner.profile_image:
            return str(owner.profile_image)
        return ""
    
class AdvertisementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Advertisement
        fields = '__all__' 


class NRILeadSerializer(serializers.ModelSerializer):
    # Validate phone number format
    phone_regex = RegexValidator(
        regex=r'^\+?1?\d{9,15}$', 
        message="Phone number must be entered in the format: '+999999999'. Up to 15 digits allowed."
    )
    phone = serializers.CharField(validators=[phone_regex], max_length=17)
    
    # Ensure name is not too short
    name = serializers.CharField(min_length=2, max_length=255)

    class Meta:
        model = NRILeads
        fields = "__all__"
        read_only_fields = ['_id', 'created_at','updated_at']

    def validate_service(self, value):
        # Ensure they pick a valid service from the dropdown
        valid_services = [
            "To SELL your property",
            "To BUY a property",
            "To RENT out your property",
            "Legal Services",
            "Property Management Services"
        ]
        if value not in valid_services:
            raise serializers.ValidationError("Invalid service selected.")
        return value



