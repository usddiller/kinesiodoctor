from django import forms
from .models import DoctorPost

class DoctorPostForm(forms.ModelForm):
    class Meta:
        model = DoctorPost
        fields = ["title", "text", "published"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "Заголовок"}),
            "text": forms.Textarea(attrs={"rows": 6}),
        }
