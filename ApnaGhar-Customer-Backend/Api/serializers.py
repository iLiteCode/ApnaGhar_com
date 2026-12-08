from rest_framework import serializers
from django.contrib.auth.models import User
from .models import  Area, Feedback, Property,City, Property1,  PropertyDetail ,Customer ,Inquiry,Notification, PropertyTransaction, DynamicPricingKeys


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(required=True)
    password = serializers.CharField(required=True, write_only=True)


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'last_name']          # role flags are deliberately not editable here

    def validate_email(self, value):
        from RealEstateApp_Api.staff_admin import email_taken
        if value and self.instance is not None and value.lower() != (self.instance.email or '').lower() and email_taken(value, self.instance.pk):
            raise serializers.ValidationError('Another admin account already uses this e-mail.')
        return value

    def update(self, instance, validated_data):
        user = super().update(instance, validated_data)
        if user.is_staff and not user.is_superuser and user.email:
            from RealEstateApp_Api import rbac
            rbac.db().staff_profiles.update_one({'_id': user.pk}, {'$set': {'email_lower': user.email.lower()}})
        return user

        

class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True)




class PropertySerializer(serializers.ModelSerializer):
    class Meta:
        model = Property
        fields = '__all__'



class PropertySerializer1(serializers.ModelSerializer):
    class Meta:
        model = PropertyDetail
        fields = ('_id', 'user_id', 'property_category_type', 'property_owner_type', 'address',
                  'city_name', 'property_type', 'property_name', 'property_price', 'safety_deposit',
                  'property_description', 'latitude', 'longitude', 'available_on_date', 'expiry_date',
                  'property_added_date', 'bhk_type', 'area_sq', 'units', 'available_status', 'active_status',
                  'cover_image', 'bathroom_type', 'amenities', )

                    

class CitySerializer(serializers.ModelSerializer):
    class Meta:
        model = City
        fields = ['_id','city_name']



class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = '__all__'




class InquirySerializer(serializers.ModelSerializer):
    class Meta:
        model = Inquiry
        fields =['_id', 'name', 'contact', 'email', 'message']


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = '__all__'

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['timestamp'] = instance.timestamp.strftime("%Y-%m-%d %H:%M:%S")
        return data

class PropertySerializer2(serializers.ModelSerializer):
    class Meta:
        model = PropertyDetail
        fields = '__all__'






class AreaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Area
        fields = ['_id', 'name', 'number_of_customers']        


class FeedbackSerializer(serializers.ModelSerializer):
    class Meta:
        model = Feedback
        fields = ['_id', 'name', 'email', 'feedback']

class PropertyTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PropertyTransaction
        fields = '__all__'



class PropertySerializer3(serializers.ModelSerializer):
    class Meta:
        model = Property1
        fields = '__all__'

    
# Dynamic Pricing Keys
class DynamicPricingKeysSerializer(serializers.ModelSerializer):
    class Meta:
        model = DynamicPricingKeys
        fields =['_id', 'keys']