import firebase_admin
from firebase_admin import credentials, messaging
import os
from rest_framework.response import Response
from rest_framework import status

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIREBASE_CREDENTIALS_PATH = os.path.join(BASE_DIR, 'houzza-customer-app-firebase-adminsdk-aa5pa-e421ee356a.json')

# Initialize Firebase Admin SDK
if not firebase_admin._apps:
    cred = credentials.Certificate(FIREBASE_CREDENTIALS_PATH)
    firebase_admin.initialize_app(cred)

def send_push_notification(token, title, body, data=None):
    """
    Send a Firebase push notification.

    :param token: The device token to send the notification to.
    :param title: Title of the notification.
    :param body: Body of the notification.
    :param data: Additional data payload (optional).
    """
    try:
        # Create a message
        message = messaging.Message(
            notification=messaging.Notification(
                title=title,
                body=body,
            ),
            token=token,  # Target device token
            data=data or {}  # Optional additional data
        )
        # Send the notification
        response = messaging.send(message)
        print(f'Successfully sent message: {response}')
        return response  # Return the raw response
    except Exception as e:
        print(f'Error sending message: {e}')
        return None  # Return None in case of an error
