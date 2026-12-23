# prescriptions/tests.py
from django.test import TestCase
from .models import Prescription, PrescriptionItem
from medical_records.models import Patient, Medicine, Consultation
from django.contrib.auth import get_user_model
from django.utils import timezone

class PrescriptionModelTest(TestCase):
    def setUp(self):
        # Create a user
        self.user = get_user_model().objects.create_user(username='testuser', password='testpassword')

        # Create a patient
        self.patient = Patient.objects.create(first_name='John', last_name='Doe', date_of_birth='1970-01-01', gender='male')

        # Create a consultation
        self.consultation = Consultation.objects.create(patient=self.patient, doctor=self.user, started_at=timezone.now())

        # Create a medicine
        self.medicine = Medicine.objects.create(Nom='Aspirin', Dci='Acetylsalicylic acid')

        # Create a prescription
        self.prescription = Prescription.objects.create(
            doctor=self.user,
            patient=self.patient,
            consultation=self.consultation
        )

    def test_prescription_creation(self):
        self.assertIsInstance(self.prescription, Prescription)
        self.assertEqual(self.prescription.__str__(), f"Prescription {self.prescription.prescription_id} for John Doe")

    def test_prescription_item_creation(self):
        prescription_item = PrescriptionItem.objects.create(
            prescription=self.prescription,
            medicine=self.medicine,
            dosage=1.0,
            form='comprime',
            frequency='jour',
            quantity=1,
            instructions='Take with food'
        )
        self.assertIsInstance(prescription_item, PrescriptionItem)
        self.assertEqual(prescription_item.__str__(), "Aspirin - jour")