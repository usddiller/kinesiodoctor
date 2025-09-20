# pages/forms.py
from django import forms


class RegisterForm(forms.Form):
    email = forms.EmailField(label="E-mail")
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput, min_length=8)


class VerifyEmailForm(forms.Form):
    email = forms.EmailField(label="E-mail")
    code = forms.CharField(label="Код", max_length=6, min_length=6)


class LoginForm(forms.Form):
    email = forms.EmailField(label="E-mail")
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput)


class ForgotPasswordForm(forms.Form):
    email = forms.EmailField(label="E-mail")


class ResetPasswordForm(forms.Form):
    email = forms.EmailField(label="E-mail")
    code = forms.CharField(label="Код", max_length=6, min_length=6)
    new_password = forms.CharField(label="Новый пароль", widget=forms.PasswordInput, min_length=8)
    new_password2 = forms.CharField(label="Повторите пароль", widget=forms.PasswordInput, min_length=8)

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("new_password")
        p2 = cleaned.get("new_password2")
        if p1 and p2 and p1 != p2:
            self.add_error("new_password2", "Пароли не совпадают.")
        return cleaned


class ChangePasswordForm(forms.Form):
    current_password = forms.CharField(label="Текущий пароль", widget=forms.PasswordInput)
    new_password = forms.CharField(label="Новый пароль", widget=forms.PasswordInput, min_length=8)
    new_password2 = forms.CharField(label="Повторите новый пароль", widget=forms.PasswordInput, min_length=8)

    def clean(self):
        cleaned = super().clean()
        p1 = cleaned.get("new_password")
        p2 = cleaned.get("new_password2")
        if p1 and p2 and p1 != p2:
            self.add_error("new_password2", "Пароли не совпадают.")
        return cleaned
class HomePageForm(forms.Form):
    title = forms.CharField(label="Заголовок", max_length=200)
    body = forms.CharField(label="Текст", widget=forms.Textarea(attrs={"rows": 12}))