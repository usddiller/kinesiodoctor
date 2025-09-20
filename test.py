import smtplib, os
from email.mime.text import MIMEText

host = os.getenv("EMAIL_HOST", "smtp.gmail.com")
port = int(os.getenv("EMAIL_PORT", "587"))
user = os.getenv("EMAIL_HOST_USER")
pwd  = os.getenv("EMAIL_HOST_PASSWORD")
to   = "grutt2007@gmail.com"

print("HOST:", host, "PORT:", port)
print("USER:", user)

msg = MIMEText("Тестовое письмо SMTP.")
msg["Subject"] = "SMTP тест"
msg["From"] = user
msg["To"] = to

s = smtplib.SMTP(host, port, timeout=30)
s.set_debuglevel(1)
s.ehlo()
s.starttls()
s.ehlo()
s.login(user, pwd)
s.sendmail(user, [to], msg.as_string())
s.quit()
print("OK: письмо отправлено")
