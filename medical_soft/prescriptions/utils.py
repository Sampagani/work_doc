# # prescriptions/utils.py
# from docxtpl import DocxTemplate
# from datetime import datetime, date
# import os
# from django.conf import settings
# import tempfile
# import win32print
# import win32api
# import time


# class WordTemplatePrescriptionGenerator:
#     def __init__(self, prescription):
#         self.prescription = prescription
#         self.template_path = os.path.join(settings.BASE_DIR, 'templates', 'prescription_template.docx')

#     def calculate_age(self):
#         """Calculates the age of the patient based on their date of birth."""
#         today = date.today()
#         if self.prescription.patient.date_of_birth:
#             birth_date = self.prescription.patient.date_of_birth
#             age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
#             return age
#         return None
    
#     def generate_docx(self):
#         # Load the template
#         doc = DocxTemplate(self.template_path)

#         # Prepare context data for the template
#         context = {
#             'prescription_id': self.prescription.prescription_id,
#             'date': datetime.now().strftime("%d/%m/%Y"),

#             # Doctor Information
#             'doctor_name': self.prescription.doctor.first_name + " " + self.prescription.doctor.last_name,
#             # 'doctor_credentials': "Doctor",  # Make this dynamic if you have a field for this
#             # 'doctor_license': "License",  # Make this dynamic if you have a field for this
#             # 'doctor_reg_number': "Registration",  # Make this dynamic if you have a field for this

#             # Hospital/Clinic Information
#             'hospital_name': settings.HOSPITAL_NAME,
#             'hospital_address': settings.HOSPITAL_ADDRESS,
#             'hospital_contact': settings.HOSPITAL_CONTACT,

#             # Patient Information
#             'patient_name': self.prescription.patient.first_name + " " + self.prescription.patient.last_name.upper(),
#             'patient_id': self.prescription.patient.id,
#             'patient_age': self.calculate_age(),
 
#             # Medications
#             'medications': [
#                 {
#                     'name': item.medicine.Nom,
#                     'dosage': item.quantity,  # assuming that the quantity will  act as a dosage for now
#                     'frequency': item.get_frequency_display(),
#                     'duration': "7 days",  # you may consider a different model filed for this .
#                     'instructions': item.instructions
#                 }
#                 for item in self.prescription.items.all()
#             ],
#         }

#         # Render the template with our context
#         doc.render(context)

#         # Save to a temporary file
#         with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp_docx:
#             doc.save(tmp_docx.name)
#             return tmp_docx.name

# prescriptions/utils.py
# prescriptions/utils.py
from docxtpl import DocxTemplate
from .models import PrescriptionItem
from datetime import datetime, date
import os
from django.conf import settings
import tempfile
import win32print
import win32api
import time
from docx2pdf import convert  # Import docx2pdf
import comtypes.client  # Import comtypes.client

class WordTemplatePrescriptionGenerator:
    def __init__(self, prescription):
        self.prescription = prescription
        self.template_path = os.path.join(settings.BASE_DIR, 'templates', 'prescription_template.docx')

    def calculate_age(self):
        """Calculates the age of the patient based on their date of birth."""
        today = date.today()
        if self.prescription.patient.date_of_birth:
            birth_date = self.prescription.patient.date_of_birth
            age = today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
            return age
        return None

    def generate_pdf(self):
        """Generates a PDF from a DOCX template using docx2pdf and returns the temporary file path."""
        # Initialize COM for Windows
        import pythoncom
        pythoncom.CoInitialize()

        doc = DocxTemplate(self.template_path)
        context = {
            'prescription_id': self.prescription.prescription_id,
            'date': datetime.now().strftime("%d/%m/%Y"),
            'doctor_name': f"{self.prescription.doctor.first_name} {self.prescription.doctor.last_name}",
            'hospital_name': settings.HOSPITAL_NAME,
            'hospital_address': settings.HOSPITAL_ADDRESS,
            'hospital_contact': settings.HOSPITAL_CONTACT,
            'patient_name': f"{self.prescription.patient.first_name} {self.prescription.patient.last_name}",
            'patient_id': self.prescription.patient.id,
            'patient_age': self.calculate_age(),
            'medications': [
                {
                    'name': item.medicine.Nom,
                    'dosage': item.dosage,
                    'form': dict(PrescriptionItem.MEDICINE_FORM_CHOICES).get(item.form, item.form),
                    'frequency': dict(PrescriptionItem.FREQUENCY_CHOICES).get(item.frequency, item.frequency),
                    'instructions': item.instructions
                }
                for item in self.prescription.items.all()
            ]
        }
        doc.render(context)

        # Create a temporary directory
        temp_dir = tempfile.mkdtemp()

        # Save to a temporary DOCX file within the temporary directory
        temp_docx_path = os.path.join(temp_dir, f"prescription_{self.prescription.prescription_id}.docx")
        doc.save(temp_docx_path)

        # Convert DOCX to PDF using docx2pdf
        temp_pdf_path = os.path.join(temp_dir, f"prescription_{self.prescription.prescription_id}.pdf")
        try:
            # Convert using docx2pdf with COM initialized
            convert(temp_docx_path, temp_pdf_path)
            return temp_pdf_path
        except Exception as e:
            print(f"Error during conversion with docx2pdf: {e}")
            # Fallback to using comtypes directly
            try:
                from comtypes import client
                word = client.CreateObject("Word.Application")
                word.Visible = False
                doc = word.Documents.Open(temp_docx_path)
                doc.SaveAs(temp_pdf_path, FileFormat=17)  # 17 = PDF format
                doc.Close()
                word.Quit()
                return temp_pdf_path
            except Exception as e2:
                print(f"Error during fallback conversion: {e2}")
                return None
        finally:
            # Clean up the temporary DOCX file
            if os.path.exists(temp_docx_path):
                os.remove(temp_docx_path)

        return temp_pdf_path